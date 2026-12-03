"""
Copyright ©2025. The Regents of the University of California (Regents). All Rights Reserved.

Permission to use, copy, modify, and distribute this software and its documentation
for educational, research, and not-for-profit purposes, without fee and without a
signed licensing agreement, is hereby granted, provided that the above copyright
notice, this paragraph and the following two paragraphs appear in all copies,
modifications, and distributions.

Contact The Office of Technology Licensing, UC Berkeley, 2150 Shattuck Avenue,
Suite 510, Berkeley, CA 94720-1620, (510) 643-7201, otl@berkeley.edu,
http://ipira.berkeley.edu/industry-info for commercial licensing opportunities.

IN NO EVENT SHALL REGENTS BE LIABLE TO ANY PARTY FOR DIRECT, INDIRECT, SPECIAL,
INCIDENTAL, OR CONSEQUENTIAL DAMAGES, INCLUDING LOST PROFITS, ARISING OUT OF
THE USE OF THIS SOFTWARE AND ITS DOCUMENTATION, EVEN IF REGENTS HAS BEEN ADVISED
OF THE POSSIBILITY OF SUCH DAMAGE.

REGENTS SPECIFICALLY DISCLAIMS ANY WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE. THE
SOFTWARE AND ACCOMPANYING DOCUMENTATION, IF ANY, PROVIDED HEREUNDER IS PROVIDED
"AS IS". REGENTS HAS NO OBLIGATION TO PROVIDE MAINTENANCE, SUPPORT, UPDATES,
ENHANCEMENTS, OR MODIFICATIONS.
"""

import csv
import io
from datetime import datetime
from itertools import groupby
from operator import itemgetter
from os import path

import pytz
import zipstream
from flask import current_app as app
from flask import g, has_request_context
from flask_login import current_user

from boac.externals import data_loch, s3
from boac.lib.berkeley import BERKELEY_DEPT_CODE_TO_NAME, has_peer_advising_role_type, is_peer_advisor, is_peer_advisor_manager
from boac.lib.sis_advising import (
    get_legacy_attachment_stream,
    get_sis_advising_attachments,
    get_sis_advising_topics,
    resolve_sis_created_at,
    resolve_sis_updated_at,
)
from boac.lib.util import (
    get_benchmarker,
    is_int,
    join_if_present,
    safe_strftime,
    to_iso_format,
)
from boac.merged.advisor_attributes import add_advisor_attributes
from boac.merged.user_tag import get_tagged_users_by_body, replace_tags_with_names
from boac.models.authorized_user import AuthorizedUser
from boac.models.note import Note
from boac.models.note_attachment import NoteAttachment
from boac.models.note_read import NoteRead
from boac.models.peer_advising_department_member import PeerAdvisingDepartmentMember

"""Provide advising note data from local and external sources."""


def can_current_user_access_note(note):
    is_author = get_author_uid(note) == current_user.uid
    is_draft = note.get('is_draft') or note.get('isDraft') if isinstance(note, dict) else note.is_draft
    if is_peer_advisor(current_user):
        peer_advising_department_id = note.get('peer_advising_department_id') or \
            note['peerAdvisingDepartmentId'] if isinstance(note, dict) else note.peer_advising_department_id
        if peer_advising_department_id:
            return has_peer_advising_role_type(
                    peer_advising_department_id=peer_advising_department_id,
                    peer_advising_role_type='peer_advisor',
                    user_id=current_user.get_id(),
                )
    elif current_user.is_admin or (current_user.can_access_advising_data and (not is_draft or is_author)):
        return True


def can_current_user_edit_note(note):
    can_edit_note = False
    is_author = get_author_uid(note) == current_user.uid
    if current_user.can_access_advising_data and is_author:
        can_edit_note = True
    elif note.peer_advising_department_id:
        def _has_peer_advising_role_type(_role_type):
            return has_peer_advising_role_type(
                peer_advising_department_id=note.peer_advising_department_id,
                peer_advising_role_type=_role_type,
                user_id=current_user.get_id(),
            )
        if is_peer_advisor_manager(current_user, note.peer_advising_department_id):
            # A PAM oversees the peer advisors' notes and comments, not those of other PAMs in the department.
            # We check the author's membership because author_role is copied from a free-text CalNet title.
            if is_author or _is_peer_advisor_in_department(note.author_uid, note.peer_advising_department_id):
                can_edit_note = _has_peer_advising_role_type('peer_advisor_manager')
        elif is_author and is_peer_advisor(current_user):
            can_edit_note = _has_peer_advising_role_type('peer_advisor')
    return can_edit_note


def _is_peer_advisor_in_department(uid, peer_advising_department_id):
    # Deleted memberships count, so a PAM can still edit notes written by a peer advisor who has since left the department.
    memo = g.setdefault('peer_advisor_department_ids_by_uid', {}) if has_request_context() else {}
    if uid not in memo:
        user_id = AuthorizedUser.get_id_per_uid(uid) if uid else None
        memberships = PeerAdvisingDepartmentMember.find_peer_advising_memberships_by_user_id(user_id, include_deleted=True) if user_id else []
        memo[uid] = {m['peer_advising_department_id'] for m in memberships if m['role_type'] == 'peer_advisor'}
    return peer_advising_department_id in memo[uid]


def get_advising_notes(sid, exclude_draft_notes=False):
    benchmark = get_benchmarker(f'get_advising_notes {sid}')
    benchmark('begin')
    notes_by_id = {}
    benchmark('begin SIS advising notes query')
    notes_by_id.update(get_sis_advising_notes(sid))
    benchmark('begin ASC advising notes query')
    notes_by_id.update(get_asc_advising_notes(sid))
    benchmark('begin Data Science advising notes query')
    notes_by_id.update(get_data_science_advising_notes(sid))
    benchmark('begin E&I advising notes query')
    notes_by_id.update(get_e_i_advising_notes(sid))
    benchmark('begin EOP advising notes query')
    notes_by_id.update(get_eop_advising_notes(sid))
    benchmark('begin History Dept advising notes query')
    notes_by_id.update(get_history_dept_advising_notes(sid))
    benchmark('begin native BOA advising notes query')
    native_boa_notes = get_native_boa_notes(exclude_draft_notes=exclude_draft_notes, sid=sid)
    for note_id in native_boa_notes:
        note = native_boa_notes[note_id]
        if can_current_user_access_note(note):
            notes_by_id[note_id] = note
    benchmark('begin SIS "Late Drop" eForms query')
    notes_by_id.update(get_sis_late_drop_eforms(sid))
    benchmark('begin SIS "Career Program Plan" eForms query')
    notes_by_id.update(get_sis_career_program_plan_eforms(sid))
    benchmark('begin SIS "Reduced Course Load" eForms query')
    notes_by_id.update(get_sis_reduced_course_load_eforms(sid))

    if not notes_by_id.values():
        return None
    # Legacy authors arrive without role or department. One loch query fills them in for the whole timeline.
    add_advisor_attributes([note.get('author') for note in notes_by_id.values()])
    notes_read = NoteRead.get_notes_read_by_user(current_user.get_id(), notes_by_id.keys())
    for note_read in notes_read:
        note_feed = notes_by_id.get(note_read.note_id)
        if note_feed:
            note_feed['read'] = True
        else:
            app.logger.error(f'DB query mismatch for note id {note_read.note_id}')
    benchmark('end')
    return list(notes_by_id.values())


def get_sis_advising_notes(sid):
    notes_by_id = {}
    legacy_notes = data_loch.get_sis_advising_notes(sid)
    note_ids = [n['id'] for n in legacy_notes]
    legacy_topics = get_sis_advising_topics(note_ids)
    legacy_attachments = get_sis_advising_attachments(note_ids)
    for legacy_note in legacy_notes:
        note_id = legacy_note['id']
        notes_by_id[note_id] = note_to_compatible_json(
            note=legacy_note,
            topics=legacy_topics.get(note_id),
            attachments=legacy_attachments.get(note_id),
        )
        notes_by_id[note_id]['legacySource'] = 'SIS'
    return notes_by_id


def get_asc_advising_notes(sid):
    notes_by_id = {}
    legacy_topics = _get_asc_advising_note_topics(sid)
    for legacy_note in data_loch.get_asc_advising_notes(sid):
        note_id = legacy_note['id']
        legacy_note['dept_code'] = ['UWASC']
        notes_by_id[note_id] = note_to_compatible_json(
            note=legacy_note,
            topics=legacy_topics.get(note_id),
        )
        notes_by_id[note_id]['legacySource'] = 'ASC'
    return notes_by_id


def get_author_uid(note):
    return note.get('author_uid') or note['author']['uid'] if isinstance(note, dict) else note.author_uid


def get_data_science_advising_notes(sid):
    notes_by_id = {}
    for legacy_note in data_loch.get_data_science_advising_notes(sid):
        note_id = legacy_note['id']
        legacy_note['dept_code'] = ['DSDDO']
        notes_by_id[note_id] = note_to_compatible_json(
            note=legacy_note,
            topics=list(filter(None, [t.strip() for t in legacy_note.get('reason_for_appointment', '').split(',')])),
        )
        notes_by_id[note_id]['legacySource'] = 'Data Science'
    return notes_by_id


def get_e_i_advising_notes(sid):
    notes_by_id = {}
    legacy_topics = _get_e_i_advising_note_topics(sid)
    for legacy_note in data_loch.get_e_i_advising_notes(sid):
        note_id = legacy_note['id']
        legacy_note['dept_code'] = ['ZCEEE']
        notes_by_id[note_id] = note_to_compatible_json(
            note=legacy_note,
            topics=legacy_topics.get(note_id),
        )
        notes_by_id[note_id]['legacySource'] = 'CE3'
    return notes_by_id


def get_eop_advising_notes(sid):
    notes_by_id = {}
    topics = _get_eop_advising_note_topics(sid)
    for note in data_loch.get_eop_advising_notes(sid):
        note['dept_code'] = ['ZCEEE']
        note_id = note['id']
        attachments = None
        if note['attachment']:
            display_name = note['attachment']
            s3_name = f'{note_id}_{display_name}'
            attachments = [
                {
                    'id': note_id,
                    'displayName': display_name,
                    'fileName': s3_name,
                },
            ]
        notes_by_id[note_id] = note_to_compatible_json(
            note=note,
            topics=topics.get(note_id),
            attachments=attachments,
        )
        notes_by_id[note_id]['legacySource'] = 'EOP'
    return notes_by_id


def get_eop_attachment_stream(note_id):
    # Ensure the attachment ID is valid
    attachment = data_loch.get_eop_advising_note_attachment(note_id, include_private=current_user.can_access_private_notes)
    if not attachment:
        return None
    s3_key = '_'.join([note_id, attachment['display_name']])
    s3_key = '/'.join([app.config['DATA_LOCH_S3_EOP_NOTE_ATTACHMENTS_PATH'], s3_key])
    return {
        'filename': attachment['display_name'],
        'stream': s3.stream_object(app.config['DATA_LOCH_S3_EOP_ADVISING_NOTE_BUCKET'], s3_key),
    }


def get_history_dept_advising_notes(sid):
    notes_by_id = {}
    for note in data_loch.get_history_dept_advising_notes(sid):
        note['dept_code'] = ['SHIST']
        note_id = note['id']
        notes_by_id[note_id] = note_to_compatible_json(note=note)
        notes_by_id[note_id]['legacySource'] = 'History Dept'
    return notes_by_id


def get_native_boa_notes(sid, exclude_draft_notes=False):
    notes_by_id = {}
    rows = Note.get_notes_by_sid(exclude_draft_notes=exclude_draft_notes, sid=sid)
    accessible_rows = [row for row in rows if can_current_user_access_note(row.__dict__)]
    # One lookup names the tags of every note on the timeline, instead of one per note.
    tagged_users_per_row = get_tagged_users_by_body([row.body for row in accessible_rows])
    for row, tagged_users in zip(accessible_rows, tagged_users_per_row, strict=True):
        note = row.__dict__
        notes_by_id[str(note['id'])] = note_to_compatible_json(
            note=note,
            attachments=[a.to_api_json() for a in row.attachments if not a.deleted_at],
            topics=[t.to_api_json() for t in row.topics if not t.deleted_at],
            tagged_users=tagged_users,
        )
    return notes_by_id


def get_sis_eforms_by_parent_ids(parent_type_to_ids):
    """Return eForms keyed by (comment parent type, string id), in the same JSON the student timeline uses.

    `parent_type_to_ids` maps a comment parent type such as 'late_drop_eform' to eForm ids. The by-id query selects the
    same columns as the per-student eForm queries, so the rows convert the same way.
    """
    eforms_by_key = {}
    for row in data_loch.get_sis_eforms_by_ids(parent_type_to_ids):
        eform = {
            **note_to_compatible_json(row),
            'legacySource': 'SIS',
        }
        eforms_by_key[(eform['parentType'], str(eform['id']))] = eform
    return eforms_by_key


def get_sis_career_program_plan_eforms(sid):
    eforms_by_id = {}
    for eform in data_loch.get_sis_career_program_plan_eforms(sid):
        eform_id = eform['id']
        eforms_by_id[eform_id] = {
            **note_to_compatible_json(eform),
            'legacySource': 'SIS',
        }
    return eforms_by_id


def get_sis_reduced_course_load_eforms(sid):
    eforms_by_id = {}
    for eform in data_loch.get_sis_reduced_course_load_eforms(sid):
        eform_id = eform['id']
        eforms_by_id[eform_id] = {
            **note_to_compatible_json(eform),
            'legacySource': 'SIS',
        }
    return eforms_by_id


def get_sis_late_drop_eforms(sid):
    eforms_by_id = {}
    for eform in data_loch.get_sis_late_drop_eforms(sid):
        eform_id = eform['id']
        eforms_by_id[eform_id] = {
            **note_to_compatible_json(eform),
            'legacySource': 'SIS',
        }
    return eforms_by_id


def get_boa_attachment_stream(attachment):
    if attachment:
        path = attachment.path_to_attachment
        return {
            'filename': attachment.get_user_filename(),
            'stream': s3.stream_object(app.config['DATA_LOCH_S3_ADVISING_NOTE_BUCKET'], path),
        }
    else:
        return None


def get_note_author_summary(note):
    def _get(key, fallback_key):
        return note.get(key) or note.get(fallback_key)
    departments = []
    dept_codes = _get('dept_code', 'deptCode') or _get('author_dept_codes', 'authorDeptCodes') or []
    for dept_code in dept_codes:
        departments.append({
            'deptCode': dept_code,
            'deptName': BERKELEY_DEPT_CODE_TO_NAME.get(dept_code, dept_code),
        })
    return {
        'id': _get('author_id', 'authorId'),
        'uid': _get('author_uid', 'authorUid'),
        'sid': _get('advisor_sid', 'advisorSid'),
        'name': _get('author_name', 'authorName'),
        'role': _get('author_role', 'authorRole'),
        'departments': departments,
        'email': _get('advisor_email', 'advisorEmail'),
    }


def get_zip_stream(
        download_type,
        filename,
        notes,
        student,
):
    app_timezone = pytz.timezone(app.config['TIMEZONE'])
    notes = _filter_notes(download_type, notes)

    def iter_csv():
        def csv_line(_list):
            csv_output = io.StringIO()
            csv.writer(csv_output).writerow(_list)
            return csv_output.getvalue().encode('utf-8')
            csv_output.close()

        csv_headers = [
            'date_created',
            'student_sid',
            'student_name',
            'author_uid',
            'author_csid',
            'author_name',
            'subject',
            'body',
            'topics',
            'attachments',
            'is_private',
        ]

        yield csv_line(csv_headers)

        for note in notes:
            # strptime expects a timestamp without timezone; ancient date-only legacy notes get a bogus time appended.
            timestamp_created = f"{note['createdAt']}T12:00:00" if len(note['createdAt']) == 10 else note['createdAt'][:19]
            datetime_created = pytz.utc.localize(datetime.strptime(timestamp_created, '%Y-%m-%dT%H:%M:%S'))
            localized_created_at = datetime_created.astimezone(app_timezone).strftime('%Y-%m-%d')

            omit_note_body = note.get('isPrivate') and not current_user.can_access_private_notes
            column_data = [
                localized_created_at,
                student['sid'],
                join_if_present(' ', [student.get('first_name', ''), student.get('last_name', '')]),
                note['author']['uid'],
                note['author']['sid'],
                note['author']['name'],
                note['subject'],
                # Downloads show a tagged person's name, never their UID. Legacy notes carry no taggedUsers and stay as written.
                '' if omit_note_body else replace_tags_with_names(note['body'], note.get('taggedUsers') or {}),
                '; '.join([t for t in note['topics'] or []]),
                '' if omit_note_body else '; '.join([a['displayName'] for a in note['attachments'] or []]),
                note.get('isPrivate'),
            ]
            yield csv_line(column_data)

    z = zipstream.ZipFile(mode='w', compression=zipstream.ZIP_DEFLATED)
    csv_filename = f'{filename}.csv'
    z.write_iter(csv_filename, iter_csv())

    if notes:
        all_attachment_filenames = {csv_filename}
        for note in notes:
            if not note.get('isPrivate') or current_user.can_access_private_notes:
                for attachment in note['attachments'] or []:
                    is_legacy_attachment = not is_int(attachment['id'])
                    id_ = attachment['id'] if is_legacy_attachment else int(attachment['id'])
                    if is_legacy_attachment:
                        stream_data = get_legacy_attachment_stream(id_)
                    else:
                        attachment = NoteAttachment.find_by_id(id_)
                        stream_data = get_boa_attachment_stream(attachment)
                    if stream_data:
                        attachment_filename = stream_data['filename']
                        basename, extension = path.splitext(attachment_filename)
                        suffix = 1
                        while attachment_filename in all_attachment_filenames:
                            attachment_filename = f'{basename} ({suffix}){extension}'
                            suffix += 1
                        all_attachment_filenames.add(attachment_filename)
                        z.write_iter(attachment_filename, stream_data['stream'])
    return z


_EFORM_DATA_SOURCE_TO_PARENT_TYPE = {
    'student_late_drop_eforms': 'late_drop_eform',
    'student_cpp_change_eforms': 'cpp_change_eform',
    'student_course_load_eforms': 'course_load_eform',
}


def note_to_compatible_json(
        note,
        topics=(),
        attachments=None,
        note_read=False,
        tagged_users=None,
):
    # We have legacy notes and notes created via BOA. The following sets a standard for the front-end.
    data_source = note.get('data_source') if note.get('eform_id') else None

    # A private note's text is hidden from advisors who can't read private notes, in 'message' as well as 'body'.
    omit_note_body = note.get('is_private') and not current_user.can_access_private_notes

    api_json = {
        'appointmentId': note.get('appointmentId'),
        'attachments': None if omit_note_body else attachments,
        'author': get_note_author_summary(note),
        'body': None if omit_note_body else note.get('body') or note.get('note_body'),
        'category': note.get('note_category'),
        'contactType': note.get('contact_type'),
        'createdAt': resolve_sis_created_at(note),
        'createdBy': note.get('created_by'),
        'eForm': _eform_to_json(note) if note.get('eform_id') else None,
        'id': note.get('id'),
        'isPrivate': note.get('is_private') or False,
        'isDraft': note.get('is_draft'),
        'peerAdvisingDepartmentId': note.get('peer_advising_department_id'),
        'parentNoteId': note.get('parent_note_id'),
        'parentType': _EFORM_DATA_SOURCE_TO_PARENT_TYPE.get(data_source) if data_source else None,
        'read': bool(note_read),
        'setDate': safe_strftime(note.get('set_date'), '%Y-%m-%d'),
        'sid': note.get('sid') or note.get('student_sid'),
        'subcategory': note.get('note_subcategory'),
        'subject': note.get('subject'),
        'topics': topics,
        'updatedAt': to_iso_format(note.get('updated_at')) if note.get('parent_note_id') else resolve_sis_updated_at(note),
        'updatedBy': note.get('updated_by'),
    }
    peer_advising_department_id = note.get('peer_advising_department_id')
    if peer_advising_department_id:
        api_json['author']['isPeerAdvisorInDepartment'] = _is_peer_advisor_in_department(
            api_json['author']['uid'],
            peer_advising_department_id,
        )
    if tagged_users is not None:
        # Names behind the @<UID> tags in the body. Loch notes pass nothing and get no key. A hidden body hides its names too.
        api_json['taggedUsers'] = {} if omit_note_body else tagged_users
    return api_json


def _eform_to_json(eform):
    api_json = None
    if eform.get('data_source') == 'student_late_drop_eforms':
        api_json = {
            'id': eform.get('eform_id'),
            'action': eform.get('requested_action'),
            'courseName': eform.get('course_display_name'),
            'courseTitle': eform.get('course_title'),
            'dataSource': eform.get('data_source'),
            'gradingBasis': eform.get('grading_basis_description'),
            'requestedAction': eform['requested_action'],
            'requestedGradingBasis': eform.get('requested_grading_basis_description'),
            'requestedUnitsTaken': eform.get('requested_units_taken'),
            'section': eform.get('section_num'),
            'sectionId': eform.get('section_id'),
            'status': eform.get('eform_status'),
            'term': eform.get('term_id'),
            'type': eform.get('eform_type'),
            'unitsTaken': eform.get('units_taken'),
            'updatedAt': eform.get('updated_at').astimezone(pytz.timezone(app.config['TIMEZONE'])).strftime('%Y-%m-%d'),
        }
    elif eform.get('data_source') == 'student_cpp_change_eforms':
        overlap_courses = []
        for index in range(5):
            overlap_course = (eform.get(f'overlap_course_{index + 1}') or '').strip()
            if overlap_course:
                overlap_courses.append(overlap_course)
        api_json = {
            'id': eform['eform_id'],
            'academicCareerCode': eform['academic_career_code'],
            'academicPlanCode': eform['academic_plan_code'],
            'academicPlanName': eform['academic_plan_name'],
            'academicPlanTypeDescription': eform['academic_plan_type_description'],
            'academicProgramCode': eform['academic_program_code'],
            'academicProgramName': eform['academic_program_name'],
            'academicSubplanCode': eform['academic_subplan_code'],
            'academicSubplanName': eform['academic_subplan_name'],
            'action': eform['eform_action_description'],
            'dataSource': eform['data_source'],
            'degreeExpectedTermId': eform['degree_expected_term_id'],
            'overlapCourses': overlap_courses,
            'requirementTermId': eform['requirement_term_id'],
            'status': eform['eform_status'],
            'toAcademicPlanCode': eform['to_academic_plan_code'],
            'toAcademicPlanName': eform['to_academic_plan_name'],
            'toAcademicPlanRequirementTermId': eform['to_academic_plan_requirement_term_id'],
            'toAcademicProgramCode': eform['to_academic_program_code'],
            'toAcademicProgramName': eform['to_academic_program_name'],
            'toAcademicSubplanCode': eform['to_academic_subplan_code'],
            'toAcademicSubplanName': eform['to_academic_subplan_name'],
            'toAcademicSubplanRequirementTermId': eform['to_academic_subplan_requirement_term_id'],
            'toDegreeExpectedTermId': eform['to_degree_expected_term_id'],
            'toRequirementTermId': eform['to_requirement_term_id'],
            'type': eform['eform_type'],
            'updatedAt': eform['updated_at'].astimezone(pytz.timezone(app.config['TIMEZONE'])).strftime('%Y-%m-%d'),
        }
    elif eform.get('data_source') == 'student_course_load_eforms':
        api_json = {
            'id': eform['eform_id'],
            'academicCareerCode': eform['academic_career_code'],
            'academicStandingStatus': eform['academic_standing_status'],
            'academicStandingDescription': eform['academic_standing_description'],
            'action': eform['action'],
            'dataSource': eform['data_source'],
            'lastUserName': eform['eform_last_user_name'],
            'lastUserUid': eform['eform_last_user_uid'],
            'originalUserName': eform['eform_orig_user_name'],
            'requestedReducedUnits': eform['requested_reduced_units'],
            'requestType': eform['request_type'],
            'requestTypeDescription': eform['request_type_description'],
            'sid': eform['sid'],
            'status': eform['eform_status'],
            'termEnrolledUnits': eform['term_enrolled_units'],
            'termId': eform['term_id'],
            'termWaitlistUnits': eform['term_waitlist_units'],
            'type': eform['eform_type'],
            'createdAt': eform['created_at'].astimezone(pytz.timezone(app.config['TIMEZONE'])).strftime('%Y-%m-%d'),
            'updatedAt': eform['updated_at'].astimezone(pytz.timezone(app.config['TIMEZONE'])).strftime('%Y-%m-%d'),
        }
    for key, value in api_json.items():
        if isinstance(value, str):
            api_json[key] = value.strip()
    return api_json


def _filter_notes(download_type, notes):
    def _filter_rule(note):
        is_eform = bool(note.get('eForm', False))
        return is_eform if download_type == 'eForm' else not is_eform
    return list(filter(_filter_rule, notes))


def _get_asc_advising_note_topics(sid):
    topics = data_loch.get_asc_advising_note_topics(sid)
    topics_by_id = {}
    for advising_note_id, topics in groupby(topics, key=itemgetter('id')):  # noqa: B020
        topics_by_id[advising_note_id] = [topic['topic'] for topic in topics]
    return topics_by_id


def _get_e_i_advising_note_topics(sid):
    topics = data_loch.get_e_i_advising_note_topics(sid)
    topics_by_id = {}
    for advising_note_id, topics in groupby(topics, key=itemgetter('id')):  # noqa: B020
        topics_by_id[advising_note_id] = [topic['topic'] for topic in topics]
    return topics_by_id


def _get_eop_advising_note_topics(sid):
    topics = data_loch.get_eop_advising_note_topics(sid)
    topics_by_id = {}
    for advising_note_id, topics in groupby(topics, key=itemgetter('id')):  # noqa: B020
        topics_by_id[advising_note_id] = [topic['topic'] for topic in topics]
    return topics_by_id
