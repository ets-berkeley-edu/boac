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
import calendar
import re
from datetime import datetime
from itertools import groupby

from flask import current_app as app
from sqlalchemy import text

from bea.models.advisor_role import AdvisorRole, PeerAdvisingRole
from bea.models.alert import Alert
from bea.models.cohorts_and_groups.cohort import Cohort
from bea.models.cohorts_and_groups.filtered_cohort import FilteredCohort
from bea.models.degree_progress.degree_check_perms import DegreeCheckPerms
from bea.models.department import Department, PeerAdvisingDepartment
from bea.models.department_membership import DepartmentMembership
from bea.models.notes_and_appts.comment import Comment
from bea.models.notes_and_appts.note import Note
from bea.models.notes_and_appts.note_attachment import NoteAttachment
from bea.models.notes_and_appts.note_comment import NoteComment
from bea.models.notes_and_appts.note_template import NoteTemplate
from bea.models.notes_and_appts.timeline_record_source import TimelineRecordSource
from bea.models.student import Student
from bea.models.user import User
from bea.models.user_tag import UserTag
from bea.test_utils import utils
from boac import db, std_commit


def get_boa_base_url(api=False):
    return app.config['BASE_URL_API'] if api else app.config['BASE_URL']


def get_peer_dept_id(peer_dept):
    sql = f"SELECT id FROM peer_advising_departments WHERE name = '{peer_dept.value['name']}'"
    app.logger.info(sql)
    result = db.session.execute(text(sql)).mappings().first()
    std_commit(allow_test_environment=True)
    return result['id']


def unique_students_in_batch(students, cohorts, groups):
    uniques = []
    uniques.extend(students)
    for cohort in cohorts:
        for c_member in cohort.members:
            if c_member not in uniques:
                uniques.append(c_member)
    for group in groups:
        for g_member in group.members:
            if g_member not in uniques:
                uniques.append(g_member)
    return uniques


# USERS

def get_user_login_count(user):
    sql = f"SELECT COUNT(uid) FROM user_logins WHERE uid = '{user.uid}'"
    app.logger.info(sql)
    result = db.session.execute(text(sql)).mappings().first()
    std_commit(allow_test_environment=True)
    return result['count']


def create_admin_user(user):
    sql = f"""INSERT INTO authorized_users (created_at, updated_at, uid, is_admin, in_demo_mode,
                                            can_access_canvas_data, created_by, is_blocked)
              SELECT now(), now(), '{user.uid}', true, false, true, '{utils.get_admin_uid()}', false
               WHERE NOT EXISTS (SELECT id FROM authorized_users WHERE uid = '{user.uid}')"""
    app.logger.info(sql)
    db.session.execute(text(sql))
    std_commit(allow_test_environment=True)


def soft_delete_users(users):
    uids = utils.in_op([u.uid for u in users])
    if uids:
        sql = f'UPDATE authorized_users SET deleted_at = now() WHERE uid IN ({uids})'
        app.logger.info(sql)
        db.session.execute(text(sql))
        std_commit(allow_test_environment=True)


def soft_delete_peer_memberships(users):
    uids = utils.in_op([u.uid for u in users])
    if uids:
        sql = f"""UPDATE peer_advising_department_members
                     SET deleted_at = now()
                    FROM authorized_users
                   WHERE peer_advising_department_members.authorized_user_id = authorized_users.id
                     AND authorized_users.uid IN ({uids})"""
        app.logger.info(sql)
        db.session.execute(text(sql))
        std_commit(allow_test_environment=True)


def hard_delete_user(user):
    sql_1 = f"DELETE FROM authorized_users WHERE uid = '{user.uid}'"
    app.logger.info(sql_1)
    db.session.execute(text(sql_1))
    std_commit(allow_test_environment=True)
    sql_2 = f"DELETE FROM json_cache WHERE key = 'calnet_user_for_uid_{user.uid}'"
    app.logger.info(sql_2)
    db.session.execute(text(sql_2))
    std_commit(allow_test_environment=True)


def disable_user(user):
    sql = f"UPDATE authorized_users SET disabled_at = now() WHERE uid = '{user.uid}'"
    app.logger.info(sql)
    db.session.execute(text(sql))
    std_commit(allow_test_environment=True)


def restore_user(user):
    sql = f"UPDATE authorized_users SET deleted_at = NULL WHERE uid = '{user.uid}'"
    app.logger.info(sql)
    db.session.execute(text(sql))
    std_commit(allow_test_environment=True)


def get_authorized_users():
    auth_users = []
    sql = """SELECT authorized_users.uid AS uid,
                    authorized_users.can_access_advising_data AS can_access_advising_data,
                    authorized_users.can_access_canvas_data AS can_access_canvas_data,
                    authorized_users.deleted_at AS deleted_at,
                    authorized_users.disabled_at AS disabled_at,
                    authorized_users.is_admin AS is_admin,
                    authorized_users.is_blocked AS is_blocked,
                    authorized_users.degree_progress_permission AS deg_prog_perm,
                    authorized_users.automate_degree_progress_permission AS deg_prog_automated,
                    university_dept_members.automate_membership AS is_automated,
                    university_dept_members.role AS advisor_role,
                    university_depts.dept_code AS dept_code,
                    peer_advising_department_members.role_type AS peer_role,
                    peer_advising_departments.name AS peer_dept
               FROM authorized_users
          LEFT JOIN university_dept_members
                 ON authorized_users.id = university_dept_members.authorized_user_id
          LEFT JOIN university_depts
                 ON university_dept_members.university_dept_id = university_depts.id
          LEFT JOIN peer_advising_department_members
                 ON authorized_users.id = peer_advising_department_members.authorized_user_id
          LEFT JOIN peer_advising_departments
                 ON peer_advising_department_members.peer_advising_department_id = peer_advising_departments.id
           WHERE authorized_users.disabled_at IS NULL
           ORDER BY uid ASC;"""
    app.logger.info(sql)
    results = db.session.execute(text(sql))
    std_commit(allow_test_environment=True)

    advisors = groupby(results.mappings(), key=lambda u: u.uid)
    for k, v in advisors:
        app.logger.info(f'Getting advisor role(s) for UID {k}')
        v = list(v)
        active = False if v[0]['deleted_at'] else True
        can_access_advising_data = v[0]['can_access_advising_data']
        can_access_canvas_data = v[0]['can_access_canvas_data']
        disabled_at = v[0]['disabled_at']
        is_admin = v[0]['is_admin']
        is_blocked = v[0]['is_blocked']
        degree_progress_automated = v[0]['deg_prog_automated']
        if v[0]['deg_prog_perm'] == 'read':
            degree_progress_perm = DegreeCheckPerms.READ
        elif v[0]['deg_prog_perm'] == 'read_write':
            degree_progress_perm = DegreeCheckPerms.WRITE
        else:
            degree_progress_perm = None

        memberships = []
        for dept_memb in v:
            role = dept_memb['advisor_role'] and next(
                filter(lambda r: (r.value['code'] == dept_memb['advisor_role']), AdvisorRole))
            dept = dept_memb['dept_code'] and next(
                filter(lambda d: (d.value['code'] == dept_memb['dept_code']), Department))
            is_automated = dept_memb['is_automated'] or False
            peer_role = dept_memb['peer_role'] and next(
                filter(lambda r: r.value['code'] == dept_memb['peer_role'], PeerAdvisingRole))
            peer_dept = dept_memb['peer_dept'] and next(
                filter(lambda d: d.value['name'] == dept_memb['peer_dept'], PeerAdvisingDepartment))

            membership = DepartmentMembership(advisor_role=role,
                                              dept=dept,
                                              is_automated=is_automated,
                                              peer_advising_dept=peer_dept,
                                              peer_advising_role=peer_role)
            memberships.append(membership)
        depts = [m.dept for m in memberships if m.dept]

        user = User({
            'uid': str(k),
            'can_access_advising_data': can_access_advising_data,
            'can_access_canvas_data': can_access_canvas_data,
            'degree_progress_perm': degree_progress_perm,
            'degree_progress_automated': degree_progress_automated,
            'dept_memberships': memberships,
            'depts': depts,
            'disabled_at': disabled_at,
            'is_active': active,
            'is_admin': is_admin,
            'is_blocked': is_blocked,
        })
        auth_users.append(user)

    app.logger.info(f'There are {len(auth_users)} authorized users')
    return auth_users


def get_dept_advisors(dept, membership=None):
    clause = ''
    # "Notes Only" isn't a real department, so it's a special case
    if dept == Department.NOTES_ONLY:
        if membership:
            role_code = membership.advisor_role.value['code']
            clause = f"AND university_dept_members.role = '{role_code}'"
        sql = f"""SELECT authorized_users.uid AS uid,
                         authorized_users.can_access_advising_data AS can_access_advising_data,
                         authorized_users.can_access_canvas_data AS can_access_canvas_data,
                         authorized_users.degree_progress_permission AS deg_prog_perm,
                         string_agg(ud.dept_code,',') AS depts,
                         university_dept_members.role
                    FROM authorized_users
                    JOIN university_dept_members
                      ON authorized_users.id = university_dept_members.authorized_user_id
                    JOIN university_depts ud
                      ON university_dept_members.university_dept_id = ud.id
                   WHERE authorized_users.deleted_at IS NULL
                     AND authorized_users.disabled_at IS NULL
                     AND authorized_users.can_access_canvas_data IS FALSE
                        {clause}
                GROUP BY authorized_users.uid,
                         authorized_users.can_access_advising_data,
                         authorized_users.can_access_canvas_data,
                         authorized_users.degree_progress_permission,
                         university_dept_members.role"""
    else:
        if membership:
            role_code = membership.advisor_role.value['code']
            clause = f"AND udm1.role = '{role_code}'"
        sql = f"""SELECT authorized_users.uid AS uid,
                         authorized_users.can_access_advising_data AS can_access_advising_data,
                         authorized_users.can_access_canvas_data AS can_access_canvas_data,
                         authorized_users.degree_progress_permission AS deg_prog_perm,
                         string_agg(ud2.dept_code,',') AS depts,
                         udm1.role
                    FROM authorized_users
                    JOIN university_dept_members udm1
                      ON authorized_users.id = udm1.authorized_user_id
                    JOIN university_depts ud1
                      ON udm1.university_dept_id = ud1.id
                     AND ud1.dept_code = '{dept.value['code']}'
                    JOIN university_dept_members udm2
                      ON authorized_users.id = udm2.authorized_user_id
                    JOIN university_depts ud2
                      ON udm2.university_dept_id = ud2.id
                   WHERE authorized_users.deleted_at IS NULL
                     AND authorized_users.disabled_at IS NULL
                        {clause}
                GROUP BY authorized_users.uid,
                         authorized_users.can_access_advising_data,
                         authorized_users.can_access_canvas_data,
                         authorized_users.degree_progress_permission,
                         udm1.role"""

    app.logger.info(sql)
    result = db.session.execute(text(sql))
    std_commit(allow_test_environment=True)
    advisors = []
    for row in result.mappings():

        depts = []
        dept_memberships = []
        dept_codes = row['depts'].split(',')
        for dc in dept_codes:
            for dept in Department:
                if dept.value['code'] == dc:
                    depts.append(dept)
                    dept_memb = DepartmentMembership(advisor_role=row['role'],
                                                     dept=dept,
                                                     is_automated=None)
                    dept_memberships.append(dept_memb)

        if row['deg_prog_perm'] == 'read':
            degree_progress_perm = DegreeCheckPerms.READ
        elif row['deg_prog_perm'] == 'read_write':
            degree_progress_perm = DegreeCheckPerms.WRITE
        else:
            degree_progress_perm = None

        user = User({
            'uid': str(row['uid']),
            'can_access_advising_data': row['can_access_advising_data'],
            'can_access_canvas_data': row['can_access_canvas_data'],
            'degree_progress_perm': degree_progress_perm,
            'depts': depts,
            'dept_memberships': dept_memberships,
            'is_active': True,
        })
        advisors.append(user)
    return advisors


def get_peer_advisors(peer_dept=None):
    clause = f"AND peer_advising_departments.name = '{peer_dept.value['name']}'" if peer_dept else ''
    sql = f"""SELECT authorized_users.uid AS uid,
                     authorized_users.deleted_at AS user_deleted_at,
                     peer_advising_department_members.role_type AS peer_role,
                     peer_advising_department_members.deleted_at AS peer_deleted_at,
                     peer_advising_departments.name AS peer_dept
                FROM authorized_users
           LEFT JOIN peer_advising_department_members
                  ON authorized_users.id = peer_advising_department_members.authorized_user_id
           LEFT JOIN peer_advising_departments
                  ON peer_advising_department_members.peer_advising_department_id = peer_advising_departments.id
               WHERE peer_advising_department_members.role_type = 'peer_advisor'
                {clause}
            ORDER BY uid ASC;"""

    app.logger.info(sql)
    result = db.session.execute(text(sql))
    std_commit(allow_test_environment=True)
    advisors = []
    for row in result.mappings():
        active = False if row['user_deleted_at'] or row['peer_deleted_at'] else True
        peer_role = row['peer_role'] and next(
            filter(lambda r: r.value['code'] == row['peer_role'], PeerAdvisingRole))
        peer_dept = peer_dept or row['peer_dept'] and next(
            filter(lambda d: d.value['name'] == row['peer_dept'], PeerAdvisingDepartment))
        membership = DepartmentMembership(advisor_role=None,
                                          dept=None,
                                          is_automated=False,
                                          peer_advising_dept=peer_dept,
                                          peer_advising_role=peer_role)
        user = User({
            'uid': str(row['uid']),
            'is_active': active,
            'dept_memberships': [membership],
        })
        advisors.append(user)
    return advisors


def get_advisor_names(advisor):
    sql = f"""SELECT author_name,
                     created_at
                FROM notes
               WHERE author_uid = '{advisor.uid}'
            ORDER BY created_at DESC"""
    app.logger.info(sql)
    result = db.session.execute(text(sql))
    std_commit(allow_test_environment=True)

    names = [row['author_name'] for row in result.mappings()]
    names = list(set(names))
    if names:
        advisor.full_name = names[0]
        advisor.alt_names = names[1::]


def get_director(auth_users):
    directors = []
    for u in auth_users:
        if u.disabled_at:
            continue
        for m in u.dept_memberships:
            if m.advisor_role and m.advisor_role.value['code'] == AdvisorRole.DIRECTOR.value['code']:
                directors.append(u)
    return directors[0] if directors else None


def get_advising_data_advisor(dept, test_advisor):
    dept_advisors = get_dept_advisors(dept)
    dept_advisors.reverse()
    app.logger.info(f'Dept advisor UIDs are {list(map(lambda adv: adv.uid, dept_advisors))}')
    for a in dept_advisors:
        if a.can_access_advising_data and a.uid != test_advisor.uid and len(a.uid) == 7:
            return a


def get_user_filtered_cohorts(user, admits=False):
    cohorts = []
    domain = 'admitted_students' if admits else 'default'
    sql = f"""SELECT cohort_filters.id AS cohort_id,
                     cohort_filters.name AS cohort_name,
                     cohort_filters.filter_criteria AS criteria
                FROM cohort_filters
                JOIN authorized_users ON authorized_users.id = cohort_filters.owner_id
               WHERE cohort_filters.domain = '{domain}'
                 AND authorized_users.uid = '{user.uid}'"""
    app.logger.info(sql)
    results = db.session.execute(text(sql))
    std_commit(allow_test_environment=True)
    for row in results.mappings():
        cohort = FilteredCohort({
            'cohort_id': row['cohort_id'],
            'is_ce3': admits,
            'name': row['cohort_name'],
            'owner_uid': user.uid,
        })
        cohorts.append(cohort)
    return cohorts


def get_user_curated_groups(user, admits=False):
    groups = []
    domain = 'admitted_students' if admits else 'default'
    sql = f"""SELECT student_groups.id AS cohort_id,
                     student_groups.name AS group_name
                FROM student_groups
                JOIN authorized_users ON authorized_users.id = student_groups.owner_id
               WHERE student_groups.domain = '{domain}'
                 AND authorized_users.uid = '{user.uid}'"""
    app.logger.info(sql)
    results = db.session.execute(text(sql))
    std_commit(allow_test_environment=True)
    for row in results.mappings():
        group = Cohort({
            'cohort_id': row['cohort_id'],
            'is_ce3': admits,
            'name': row['group_name'],
            'owner_uid': user.uid,
        })
        groups.append(group)
    return groups


def get_everyone_filtered_cohorts(dept=None, admin=False, admits=False):
    cohorts = []
    dept_join = """JOIN university_dept_members
                     ON university_dept_members.authorized_user_id = authorized_users.id
                   JOIN university_depts
                     ON university_depts.id = university_dept_members.university_dept_id"""
    if dept:
        dept_cond = f"AND university_depts.dept_code = '{dept.value['code']}'"
    else:
        dept_cond = ''

    if admin:
        admin_cond = 'AND authorized_users.is_admin IS TRUE'
        dept_join = ''
    else:
        admin_cond = ''

    domain = 'admitted_students' if admits else 'default'

    sql = f"""SELECT cohort_filters.id AS cohort_id,
                     cohort_filters.name AS cohort_name,
                     cohort_filters.filter_criteria AS criteria,
                     authorized_users.uid AS uid
                FROM cohort_filters
                JOIN authorized_users
                  ON authorized_users.id = cohort_filters.owner_id
                 AND authorized_users.deleted_at IS NULL
                {dept_join}
               WHERE cohort_filters.domain = '{domain}'
                 {admin_cond}
                 {dept_cond}
            ORDER BY uid, cohort_id ASC"""
    app.logger.info(sql)
    results = db.session.execute(text(sql))
    std_commit(allow_test_environment=True)
    for row in results.mappings():
        cohort = FilteredCohort({
            'cohort_id': row['cohort_id'],
            'is_ce3': admits,
            'name': re.sub(r'\s+', ' ', row['cohort_name']).strip(),
            'owner_uid': row['uid'],
        })
        cohorts.append(cohort)
    cohorts.sort(key=lambda c: [int(c.owner_uid), c.name])
    return cohorts


def get_everyone_curated_groups(dept=None, admin=False, admits=False):
    groups = []
    dept_join = """JOIN university_dept_members
                     ON university_dept_members.authorized_user_id = authorized_users.id
                   JOIN university_depts
                     ON university_depts.id = university_dept_members.university_dept_id"""
    if dept:
        dept_cond = f"AND university_depts.dept_code = '{dept.value['code']}'"
    else:
        dept_cond = ''

    if admin:
        admin_cond = 'AND authorized_users.is_admin IS TRUE'
        dept_join = ''
    else:
        admin_cond = ''

    domain = 'admitted_students' if admits else 'default'

    sql = f"""SELECT student_groups.id AS group_id,
                     student_groups.name AS group_name,
                     authorized_users.uid AS uid
                FROM student_groups
                JOIN authorized_users
                  ON authorized_users.id = student_groups.owner_id
                 AND authorized_users.deleted_at IS NULL
                {dept_join}
               WHERE student_groups.domain = '{domain}'
                 {admin_cond}
                 {dept_cond}
            ORDER BY uid, group_id ASC"""
    app.logger.info(sql)
    results = db.session.execute(text(sql))
    std_commit(allow_test_environment=True)
    for row in results.mappings():
        group = Cohort({
            'cohort_id': row['group_id'],
            'is_ce3': admits,
            'name': re.sub(r'\s+', ' ', row['group_name']).strip(),
            'owner_uid': row['uid'],
        })
        groups.append(group)
    groups.sort(key=lambda c: [int(c.owner_uid), c.name])
    return groups


# NOTES


def get_sids_with_notes_of_src_boa(drafts=False):
    sql = f"""SELECT DISTINCT sid
                FROM notes
               WHERE deleted_at IS NULL
                 AND is_private IS FALSE
                 AND parent_note_id IS NULL
                 AND is_draft IS {'TRUE' if drafts else 'FALSE'}"""
    app.logger.info(sql)
    results = db.session.execute(text(sql))
    std_commit(allow_test_environment=True)
    return list(map(lambda r: r['sid'], results.mappings()))


def get_note_ids_by_subject(note, student=None):
    text_clause = f" AND subject = '{note.subject}'" if note.subject else f" AND body LIKE '%{note.body[0:20]}%'"
    sid_clause = f" AND sid = '{student.sid}'" if student else ''
    sql = f"""SELECT id
                FROM notes
               WHERE deleted_at IS NULL
                 AND notes.parent_note_id IS NULL{text_clause}{sid_clause}"""
    app.logger.info(sql)
    results = db.session.execute(text(sql))
    std_commit(allow_test_environment=True)
    return list(map(lambda r: str(r['id']), results.mappings()))


def get_note_sids_by_subject(note):
    sql = f"""SELECT sid
                FROM notes
               WHERE subject = '{note.subject}'
                 AND deleted_at IS NULL
                 AND notes.parent_note_id IS NULL"""
    app.logger.info(sql)
    results = db.session.execute(text(sql))
    std_commit(allow_test_environment=True)
    return list(map(lambda r: str(r['sid']), results.mappings()))


def get_student_notes(student):
    sql = f"SELECT * FROM notes WHERE sid = '{student.sid}' AND parent_note_id IS NULL"
    app.logger.info(sql)
    results = db.session.execute(text(sql))
    std_commit(allow_test_environment=True)
    return get_notes_from_pg_db_result(results, student)


def get_note_comments(note):
    sql = f"""SELECT id, body FROM notes
               WHERE parent_note_id = '{note.record_id}'
                 AND deleted_at IS NULL
            ORDER BY created_at ASC, id ASC"""
    app.logger.info(sql)
    results = db.session.execute(text(sql))
    std_commit(allow_test_environment=True)
    return [NoteComment({'comment_id': str(row['id']),
                         'body': utils.strip_tags_and_whitespace(row['body'])})
            for row in results.mappings()]


def get_appt_comments(appt):
    sql = f"""SELECT c.id, c.body, c.author_uid, c.created_at, c.updated_at, cp.parent_type
               FROM comments c
               JOIN comment_parents cp ON c.comment_parent_id = cp.id
              WHERE cp.parent_type = 'appointment'
                AND cp.parent_id = '{appt.record_id}'
                AND c.deleted_at IS NULL
           ORDER BY c.created_at ASC, c.id ASC"""
    app.logger.info(sql)
    results = db.session.execute(text(sql))
    std_commit(allow_test_environment=True)
    return [_comment_from_row(row, appt) for row in results.mappings()]


def get_e_form_comments(e_form):
    sql = f"""SELECT c.id, c.body, c.author_uid, c.created_at, c.updated_at, cp.parent_type
               FROM comments c
               JOIN comment_parents cp ON c.comment_parent_id = cp.id
              WHERE cp.parent_type IN ('late_drop_eform', 'cpp_change_eform', 'course_load_eform')
                AND cp.parent_id = '{e_form.record_id}'
                AND c.deleted_at IS NULL
           ORDER BY c.created_at ASC, c.id ASC"""
    app.logger.info(sql)
    results = db.session.execute(text(sql))
    std_commit(allow_test_environment=True)
    return [_comment_from_row(row, e_form) for row in results.mappings()]


def _comment_from_row(row, parent):
    # Builds a Comment from a comments row joined to its comment_parents row. Only the author's UID is known here.
    return Comment({
        'advisor': User({'uid': row['author_uid']}),
        'body': utils.strip_tags_and_whitespace(row['body']),
        'comment_id': str(row['id']),
        'created_date': row['created_at'],
        'parent': parent,
        'parent_type': row['parent_type'],
        'updated_date': row['updated_at'],
    })


def get_notes_by_ids(ids):
    sql = f'SELECT * FROM notes WHERE id IN ({utils.in_op(ids)})'
    app.logger.info(sql)
    results = db.session.execute(text(sql))
    std_commit(allow_test_environment=True)
    return get_notes_from_pg_db_result(results)


def get_peer_note_ids(peer, peer_dept_id, date=None):
    if date:
        _, last = calendar.monthrange(date.year, date.month)
        start_date = datetime(date.year, date.month, 1)
        end_date = datetime(date.year, date.month, last)
        cond = f"AND notes.created_at BETWEEN '{start_date.strftime('%Y-%m-%d')}' AND '{end_date.strftime('%Y-%m-%d')}'"
    else:
        cond = ''
    sql = f"""SELECT id
                FROM notes
               WHERE author_uid = '{peer.uid}'
                 AND peer_advising_department_id = '{peer_dept_id}'
                 AND deleted_at IS NULL
                 AND parent_note_id IS NULL
                 {cond}
            ORDER BY updated_at DESC"""
    app.logger.info(sql)
    results = db.session.execute(text(sql))
    std_commit(allow_test_environment=True)
    return [str(row['id']) for row in results.mappings()]


def get_peer_dept_note_ids(peer_dept_id=None):
    clause = f"= '{peer_dept_id}'" if peer_dept_id else 'IS NOT NULL'
    sql = f"""SELECT id
                FROM notes
               WHERE peer_advising_department_id {clause}
                 AND parent_note_id IS NULL
                 AND deleted_at IS NULL
            ORDER BY updated_at DESC"""
    app.logger.info(sql)
    results = db.session.execute(text(sql))
    std_commit(allow_test_environment=True)
    return [str(row['id']) for row in results.mappings()]


def get_peer_dept_author_ct(peer_dept_id=None):
    clause = f"= '{peer_dept_id}'" if peer_dept_id else 'IS NOT NULL'
    sql = f"""SELECT COUNT(DISTINCT notes.author_uid)
                FROM notes
                JOIN authorized_users
                  ON authorized_users.uid = notes.author_uid
               WHERE notes.peer_advising_department_id {clause}
                 AND notes.deleted_at IS NULL
                 AND notes.parent_note_id IS NULL"""
    app.logger.info(sql)
    result = db.session.execute(text(sql)).mappings().first()
    std_commit(allow_test_environment=True)
    return result['count']


def get_parent_dept_peer_note_ct(dept):
    sql = f"""SELECT COUNT(*)
                FROM notes
                JOIN peer_advising_departments
                  ON peer_advising_departments.id = notes.peer_advising_department_id
                JOIN university_depts
                  ON peer_advising_departments.university_dept_id = university_depts.id
               WHERE notes.deleted_at IS NULL
                 AND notes.parent_note_id IS NULL
                 AND university_depts.dept_code = '{dept.value['code']}'"""
    app.logger.info(sql)
    result = db.session.execute(text(sql)).mappings().first()
    std_commit(allow_test_environment=True)
    return result['count']


def get_advisor_note_drafts(advisor=None):
    adv_clause = f" AND author_uid = '{advisor.uid}'" if advisor else ''
    sql = f"""SELECT *
                FROM notes
               WHERE is_draft IS TRUE
                 AND deleted_at IS NULL{adv_clause}"""
    app.logger.info(sql)
    results = db.session.execute(text(sql))
    std_commit(allow_test_environment=True)
    return get_notes_from_pg_db_result(results)


def get_notes_from_pg_db_result(results, student=None):
    notes = []
    for row in results.mappings():
        app.logger.info(f"Gathering data for BOA note ID {row['id']}")

        depts = list(filter(lambda d: d.value['code'] in row['author_dept_codes'], Department))
        advisor = User({
            'depts': list(map(lambda d: d.value['name'], depts)),
            'full_name': row['author_name'],
            'role': row['author_role'],
            'uid': row['author_uid'],
        })
        student = student or row['sid'] and Student({'sid': row['sid']})
        if row['set_date']:
            set_date_str = row['set_date'].strftime('%Y-%m-%d')
            set_date = datetime.strptime(set_date_str, '%Y-%m-%d')
        else:
            set_date = row['set_date']
        note_data = {
            'advisor': advisor,
            'body': (utils.strip_tags_and_whitespace(row['body']) if row['body'] else None),
            'created_date': (row['created_at'] and utils.date_to_local_tz(row['created_at'])),
            'deleted_date': (row['deleted_at'] and utils.date_to_local_tz(row['deleted_at'])),
            'is_draft': row['is_draft'],
            'is_private': row['is_private'],
            'record_id': str(row['id']),
            'set_date': (set_date and utils.date_to_local_tz(set_date)),
            'source': TimelineRecordSource.BOA,
            'student': student,
            'subject': utils.strip_tags_and_whitespace(row['subject']),
            'updated_date': (row['updated_at'] and utils.date_to_local_tz(row['updated_at'])),
        }

        attachments = []
        attach_query = f"SELECT * FROM note_attachments WHERE note_id = '{row['id']}' AND deleted_at IS NULL"
        app.logger.info(attach_query)
        attach_results = db.session.execute(text(attach_query))
        std_commit(allow_test_environment=True)
        for a in attach_results.mappings():
            if a['note_id'] == row['id']:
                file_name = a['path_to_attachment'].split('/')[-1]
                if not re.sub(r'(20)\d{6}(_)\d{6}(_)', '', file_name[0:16]):
                    visible_file_name = file_name[16:]
                else:
                    visible_file_name = file_name
                attachments.append(NoteAttachment({
                    'attachment_id': a['id'],
                    'file_name': visible_file_name.lower(),
                    'deleted_at': a['deleted_at'],
                }))

        topics = []
        topic_query = f"SELECT note_id, topic FROM note_topics WHERE note_id = '{row['id']}' AND deleted_at IS NULL"
        app.logger.info(topic_query)
        topic_results = db.session.execute(text(topic_query))
        std_commit(allow_test_environment=True)
        for t in topic_results.mappings():
            if t['note_id'] == row['id']:
                topics.append(t['topic'])

        notes.append(Note(attachments=attachments,
                          data=note_data,
                          topics=topics))
    return notes


def is_note_private(note):
    sql = f"SELECT is_private FROM notes WHERE id = '{note.record_id}'"
    app.logger.info(sql)
    result = db.session.execute(text(sql))
    std_commit(allow_test_environment=True)
    return [row['is_private'] for row in result.mappings()][0]


def get_attachment_id_by_file_name(note, attachment):
    sql = f"""SELECT id
                FROM note_attachments
               WHERE note_id = {note.record_id}
                 AND path_to_attachment LIKE '%{attachment.file_name}'"""
    app.logger.info(sql)
    result = db.session.execute(text(sql))
    std_commit(allow_test_environment=True)
    ids = [row['id'] for row in result.mappings()]
    attachment.attachment_id = ids[-1]


def get_topic_id(topic):
    sql = f"""SELECT id
                FROM topics
               WHERE topic = '{topic.name}'"""
    app.logger.info(sql)
    result = db.session.execute(text(sql))
    std_commit(allow_test_environment=True)
    topic.topic_id = [row['id'] for row in result.mappings()][0]
    return topic.topic_id


def get_user_note_templates(user):
    sql = f"""SELECT note_templates.id
                FROM note_templates
               JOIN authorized_users ON note_templates.creator_id = authorized_users.id
              WHERE authorized_users.uid = '{user.uid}'
                AND note_templates.peer_advising_department_id IS NULL
                AND note_templates.deleted_at IS NULL"""
    app.logger.info(sql)
    results = db.session.execute(text(sql))
    std_commit(allow_test_environment=True)
    templates = []
    for row in results.mappings():
        templates.append(NoteTemplate({'record_id': row['id']}))
    return templates


def get_peer_note_templates(peer_dept):
    sql = f"""SELECT note_templates.id,
                     note_templates.title
                FROM note_templates
                JOIN peer_advising_departments ON note_templates.peer_advising_department_id = peer_advising_departments.id
               WHERE peer_advising_departments.name = '{peer_dept.value['name']}'
                 AND note_templates.deleted_at IS NULL"""
    app.logger.info(sql)
    results = db.session.execute(text(sql))
    std_commit(allow_test_environment=True)
    templates = []
    for row in results.mappings():
        templates.append(NoteTemplate({'record_id': row['id'], 'title': row['title']}))
    return templates


def get_note_template_ids(template):
    sql = f"SELECT id FROM note_templates WHERE title = '{template.title}'"
    app.logger.info(sql)
    results = db.session.execute(text(sql))
    std_commit(allow_test_environment=True)
    return list(map(lambda r: str(r['id']), results.mappings()))


def generate_note_search_query(note):
    search_string = ''
    if note.subject:
        string = note.subject
    elif note.body and 'http' not in note.body:
        string = note.body
    else:
        string = None
    if string:
        phrases = re.split(r'(<\w+>|<\/\w+>)', string)
        for phrase in phrases:
            if len(phrase) > 24:
                phrase = phrase.split()[:4]
                search_string = ' '.join(phrase).strip()
    return search_string


def generate_e_form_text_search_query(e_form):
    # Unlike generate_e_form_search_query, which returns only the form ID for timeline search, this builds a phrase for
    # global search. eForm search text ends with the form type, form ID and status, so take the form ID and the three
    # words before it. That is a phrase an advisor could type, and the form ID keeps it from matching other eForms.
    words = (e_form.body or '').split()
    if e_form.form_id and e_form.form_id in words:
        index = words.index(e_form.form_id)
        return ' '.join(words[max(0, index - 3):index + 1])
    return ''


def generate_appt_search_query(appt):
    search_string = ''
    if appt.detail:
        phrases = re.split(r'(<\w+>|<\/\w+>)', appt.detail)
        for phrase in phrases:
            if len(phrase) > 24:
                phrase = phrase.split()[:4]
                search_string = ' '.join(phrase).strip()
    return search_string


def generate_e_form_search_query(e_form):
    return e_form.form_id or ''


# USER TAGS

def delete_user_tags(user):
    sql = """UPDATE user_tags
                SET deleted_at = NOW()
              WHERE deleted_at IS NULL
                AND user_id = (SELECT id FROM authorized_users WHERE uid = :uid)"""
    app.logger.info(f'Deleting user tags of UID {user.uid}')
    db.session.execute(text(sql), {'uid': user.uid})
    std_commit(allow_test_environment=True)


def get_user_tags(user, archived=False):
    sql = """SELECT ut.id, ut.object_id, ut.object_type, ut.read_by_user, ut.archived_by_user, ut.created_at
               FROM user_tags ut
               JOIN authorized_users au ON au.id = ut.user_id
              WHERE au.uid = :uid
                AND ut.archived_by_user = :archived
                AND ut.deleted_at IS NULL
           ORDER BY ut.created_at DESC, ut.id DESC"""
    results = db.session.execute(text(sql), {'uid': user.uid, 'archived': archived})
    std_commit(allow_test_environment=True)
    return [UserTag({
        'created_date': row['created_at'],
        'id': row['id'],
        'is_archived': row['archived_by_user'],
        'is_read': row['read_by_user'],
        'object_id': str(row['object_id']),
        'object_type': row['object_type'],
        'tagged_user': user,
    }) for row in results.mappings()]


def get_all_user_tags(user):
    # Unlike get_user_tags, this keeps archived and soft-deleted rows, so tests can see a tag removed by an edit or delete.
    sql = """SELECT ut.id, ut.object_id, ut.object_type, ut.read_by_user, ut.archived_by_user, ut.created_at, ut.deleted_at
               FROM user_tags ut
               JOIN authorized_users au ON au.id = ut.user_id
              WHERE au.uid = :uid
           ORDER BY ut.created_at DESC, ut.id DESC"""
    results = db.session.execute(text(sql), {'uid': user.uid})
    std_commit(allow_test_environment=True)
    return [UserTag({
        'created_date': row['created_at'],
        'deleted_date': row['deleted_at'],
        'id': row['id'],
        'is_archived': row['archived_by_user'],
        'is_read': row['read_by_user'],
        'object_id': str(row['object_id']),
        'object_type': row['object_type'],
        'tagged_user': user,
    }) for row in results.mappings()]


def get_user_tag_rows(user, object_id, object_type=None):
    # Every user_tags row for this user on one note or comment, deleted ones included, newest first.
    return [t for t in get_all_user_tags(user)
            if t.object_id == str(object_id) and (object_type is None or t.object_type == object_type)]


def can_access_advising_data(user):
    sql = 'SELECT can_access_advising_data FROM authorized_users WHERE uid = :uid AND deleted_at IS NULL'
    row = db.session.execute(text(sql), {'uid': user.uid}).mappings().first()
    std_commit(allow_test_environment=True)
    return bool(row and row['can_access_advising_data'])


def is_advisor_or_director(user):
    # Tag eligibility needs an advisor or director role in some department, on top of advising-data access.
    sql = """SELECT 1
               FROM university_dept_members m
               JOIN authorized_users au ON au.id = m.authorized_user_id
              WHERE au.uid = :uid
                AND au.deleted_at IS NULL
                AND m.role IN ('advisor', 'director')
              LIMIT 1"""
    row = db.session.execute(text(sql), {'uid': user.uid}).first()
    std_commit(allow_test_environment=True)
    return row is not None


def is_active_peer_dept_member(user, peer_dept_id):
    # Any active role in the peer department counts, whether peer advisor or manager.
    sql = """SELECT 1
               FROM peer_advising_department_members m
               JOIN authorized_users au ON au.id = m.authorized_user_id
              WHERE au.uid = :uid
                AND m.peer_advising_department_id = :peer_dept_id
                AND m.deleted_at IS NULL
                AND au.deleted_at IS NULL
              LIMIT 1"""
    row = db.session.execute(text(sql), {'uid': user.uid, 'peer_dept_id': peer_dept_id}).first()
    std_commit(allow_test_environment=True)
    return row is not None


def get_active_peer_advisor_manager():
    # Any active peer advising manager will do for tests that only need to open the peer template editor.
    sql = """SELECT au.uid
               FROM authorized_users au
               JOIN peer_advising_department_members m ON m.authorized_user_id = au.id
              WHERE m.role_type = 'peer_advisor_manager'
                AND m.deleted_at IS NULL
                AND au.deleted_at IS NULL
           ORDER BY au.uid
              LIMIT 1"""
    row = db.session.execute(text(sql)).mappings().first()
    std_commit(allow_test_environment=True)
    return User({'uid': str(row['uid'])}) if row else None


def set_user_calnet_name(user):
    sql = "SELECT json->>'name' AS name FROM json_cache WHERE key = :key"
    row = db.session.execute(text(sql), {'key': f'calnet_user_for_uid_{user.uid}'}).mappings().first()
    std_commit(allow_test_environment=True)
    if not row or not row['name']:
        raise ValueError(f'No cached CalNet name for UID {user.uid}; log the user in first')
    user.full_name = row['name']


# COHORTS

def set_filtered_cohort_id(cohort):
    sql = f"""SELECT id
                FROM cohort_filters
               WHERE name = '{cohort.name}'"""
    app.logger.info(sql)
    result = db.session.execute(text(sql))
    std_commit(allow_test_environment=True)
    cohort_id = [row['id'] for row in result.mappings()][0]
    app.logger.info(f'Filtered cohort {cohort.name} ID is {cohort_id}')
    cohort.cohort_id = cohort_id


# GROUPS

def append_new_members_to_group(group, members):
    for m in members:
        if m not in group.members:
            group.members.append(m)


def set_curated_group_id(group):
    sql = f"""SELECT id
                FROM student_groups
               WHERE name = '{group.name}'"""
    app.logger.info(sql)
    result = db.session.execute(text(sql))
    std_commit(allow_test_environment=True)
    group_id = [row['id'] for row in result.mappings()][0]
    app.logger.info(f'Curated group {group.name} ID is {group_id}')
    group.cohort_id = group_id


# ALERTS

def get_students_alerts(users):
    sids = utils.in_op(list(map(lambda u: u.sid, users)))
    sql = f"""SELECT id,
                     sid,
                     alert_type,
                     message,
                     created_at,
                     updated_at
                FROM alerts
               WHERE sid IN ({sids})
                 AND deleted_at IS NULL
                 AND key LIKE '{utils.get_current_term().sis_id}%'
                 AND alert_type != 'hold'"""
    app.logger.info(sql)
    results = db.session.execute(text(sql))
    std_commit(allow_test_environment=True)
    alerts = []
    for r in results.mappings():
        if r['alert_type'] in ['midterm', 'withdrawal']:
            date = r['created_at']
        else:
            date = r['updated_at']
        student = Student({
            'sid': r['sid'],
        })
        alert = Alert({
            'alert_id': r['id'],
            'date': date,
            'message': re.sub(r'\s+', ' ', r['message']),
            'student': student,
            'alert_type': r['alert_type'],
        })
        alerts.append(alert)
    alerts.sort(key=lambda a: a.message)
    return alerts


def get_un_dismissed_users_alerts(students, advisor=None):
    alerts = get_students_alerts(students)
    dismissed = get_dismissed_alerts(alerts, advisor)
    return list(set(alerts) - set(dismissed))


def get_dismissed_alerts(alerts, advisor=None):
    if alerts:
        alert_ids = utils.in_op(list(map(lambda a: a.alert_id, alerts)))
        uid = advisor.uid if advisor else utils.get_admin_uid()
        sql = f"""SELECT alert_views.alert_id
                    FROM alert_views
                    JOIN authorized_users ON authorized_users.id = alert_views.viewer_id
                   WHERE alert_views.alert_id IN ({alert_ids})
                     AND authorized_users.uid = '{uid}'"""
        app.logger.info(sql)
        results = db.session.execute(text(sql))
        std_commit(allow_test_environment=True)
        dismissed = []
        for r in results.mappings():
            dismissed.append(str(r['alert_id']))
        return list(filter(lambda a: a.alert_id in dismissed, alerts))
    else:
        return []


def get_members_with_alerts(cohort, cohort_member_alerts):
    alert_members = []
    for member in cohort.members:
        member.alert_count = len(list(filter(lambda a: a.student.sid == member.sid, cohort_member_alerts)))
        if member.alert_count != 0:
            alert_members.append(member)
    return alert_members
