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

import json

from flask import current_app as app
from flask import request
from flask_login import current_user

from boac.api.auth_utils import is_authorized_peer_advisor_manager
from boac.api.decorators import peer_advisor_manager_in_department, peer_advisor_manager_required, peer_advisor_required
from boac.api.errors import BadRequestError, ForbiddenRequestError, ResourceNotFoundError
from boac.api.util import authorized_users_api_feed
from boac.externals import data_loch
from boac.lib.http import tolerant_jsonify
from boac.lib.util import to_bool_or_none
from boac.merged.user_session import UserSession
from boac.models.authorized_user import AuthorizedUser
from boac.models.note import Note
from boac.models.peer_advising_department import PeerAdvisingDepartment
from boac.models.peer_advising_department_member import PeerAdvisingDepartmentMember
from boac.models.university_dept import UniversityDept


@app.route('/api/peer_advising/create_peer_advisor', methods=['POST'])
@peer_advisor_manager_in_department
def create_peer_advisor():
    params = request.get_json()
    peer_advising_department_id = params.get('peerAdvisingDepartmentId')
    uid = params.get('uid')
    if not uid:
        raise BadRequestError('Required parameters are missing.')
    # A manager may enroll new accounts, or accounts that are already peer advisors in this department. Any other existing account
    # (an admin, an advisor, a blocked user, a member of another peer department) belongs to someone else to manage.
    existing_user = AuthorizedUser.find_by_uid(uid, ignore_deleted=False)
    if existing_user and (
        _is_protected_account(existing_user)
        or _has_peer_advising_membership_outside(existing_user.id, peer_advising_department_id)
    ):
        raise ForbiddenRequestError('Sorry, this account cannot be added as a peer advisor.')
    peer_advisor = AuthorizedUser.create_or_restore(
        uid,
        automate_degree_progress_permission=False,
        can_access_advising_data=False,
        can_access_canvas_data=False,
        created_by=current_user.uid,
        degree_progress_permission=None,
    )
    PeerAdvisingDepartmentMember.create_or_update_membership(
        authorized_user_id=peer_advisor.id,
        peer_advising_department_id=peer_advising_department_id,
        role_type='peer_advisor',
    )
    UserSession.flush_cached_user_session(peer_advisor.id)
    api_json = authorized_users_api_feed([peer_advisor])[0]
    return tolerant_jsonify(api_json)


@app.route('/api/peer_advising/department/<peer_advising_department_id>/<role_type>')
@peer_advisor_manager_in_department
def get_peer_advising_department(peer_advising_department_id, role_type):
    include_deleted = request.args.get('includeDeleted', False)
    include_note_counts = to_bool_or_none(request.args.get('includeNoteCounts')) or False
    peer_advising_department = PeerAdvisingDepartment.get_department_by_id(peer_advising_department_id)
    university_dept = UniversityDept.find_by_id(peer_advising_department.university_dept_id)
    users = AuthorizedUser.get_peer_advising_users(
        peer_advising_department_id=peer_advising_department_id,
        role_type=role_type,
    )
    if include_deleted:
        users = users + AuthorizedUser.get_peer_advising_users(
            peer_advising_department_id=peer_advising_department_id,
            role_type=role_type,
            status='deleted',
        )
    users = authorized_users_api_feed(users)
    if include_note_counts:
        note_counts_per_uid = Note.get_note_counts_per_uid(
            peer_advising_department_id=peer_advising_department.id,
            uids=[u['uid'] for u in users],
        )
        for user in users:
            user['noteCount'] = note_counts_per_uid.get(user['uid'], 0)
    users = sorted([{**user, 'role': role_type} for user in users], key=lambda u: u['lastName'] or u['uid'])
    api_json = {
        **peer_advising_department.to_api_json(),
        'peerAdvisingDepartmentMembers': users,
        'universityDeptCode': university_dept.dept_code,
        'universityDeptName': university_dept.dept_name,
    }
    return tolerant_jsonify(api_json)


@app.route('/api/peer_advising/student/<sid>')
@peer_advisor_required
def get_basic_student(sid):
    students = data_loch.get_basic_student_data([sid])
    if len(students) == 1:
        student = students[0]
        profile_rows = data_loch.get_student_profiles([sid])
        sis_profile = json.loads(profile_rows[0]['profile']).get('sisProfile', {}) if profile_rows else {}
        majors = sorted({
            plan.get('description')
            for plan in sis_profile.get('plans', [])
            if plan.get('status') == 'Active' and plan.get('description')
        })
        return tolerant_jsonify({
            'firstName': student['first_name'],
            'lastName': student['last_name'],
            'majors': majors,
            'sid': student['sid'],
            'uid': student['uid'],
        })
    else:
        raise ResourceNotFoundError('Student not found.')


@app.route('/api/peer_advising/delete_peer_advisor/<peer_advising_department_id>/<peer_advisor_user_id>', methods=['DELETE'])
@peer_advisor_manager_required
def delete_peer_advisor(peer_advising_department_id, peer_advisor_user_id):
    if current_user.is_admin or is_authorized_peer_advisor_manager(
            peer_advising_department_id=peer_advising_department_id,
            peer_advisor_manager_user_id=current_user.get_id(),
            peer_advisor_user_id=int(peer_advisor_user_id),
    ):
        peer_advisor_user_id = int(peer_advisor_user_id)
        uid = AuthorizedUser.get_uid_per_id(peer_advisor_user_id)
        if not uid:
            raise ResourceNotFoundError('User not found.')
        PeerAdvisingDepartmentMember.delete_membership(
            authorized_user_id=peer_advisor_user_id,
            peer_advising_department_id=peer_advising_department_id,
        )
        # Removing a peer advisor ends their peer advising membership. The BOA account itself is deleted only when peer advising
        # was all it was used for; an admin, an advisor or a member of another peer department keeps their account.
        user = AuthorizedUser.find_by_id(peer_advisor_user_id)
        has_other_roles = user.is_admin or user.department_memberships or PeerAdvisingDepartmentMember.find_peer_advising_memberships_by_user_id(
            authorized_user_id=peer_advisor_user_id,
        )
        if not has_other_roles:
            AuthorizedUser.delete(uid)
        UserSession.flush_cached_user_session(peer_advisor_user_id)
        return tolerant_jsonify({'message': f'Peer Advisor UID {uid} deleted'}), 200
    else:
        return app.login_manager.unauthorized()


@app.route('/api/peer_advising/restore_peer_advisor/<peer_advising_department_id>/<peer_advisor_user_id>')
@peer_advisor_manager_required
def restore_peer_advisor(peer_advising_department_id, peer_advisor_user_id):
    peer_advisor_user_id = int(peer_advisor_user_id)
    if current_user.is_admin or is_authorized_peer_advisor_manager(
        include_deleted_peer_advisor_memberships=True,
        peer_advising_department_id=peer_advising_department_id,
        peer_advisor_manager_user_id=current_user.get_id(),
        peer_advisor_user_id=peer_advisor_user_id,
    ):
        user = AuthorizedUser.find_by_id(peer_advisor_user_id, include_deleted=True)
        if not user:
            raise ResourceNotFoundError('User not found.')
        # Restoring must not undo a block or an elevation that someone else put on the account.
        if _is_protected_account(user):
            raise ForbiddenRequestError('Sorry, this account cannot be restored as a peer advisor.')
        PeerAdvisingDepartmentMember.restore_membership(
            authorized_user_id=peer_advisor_user_id,
            peer_advising_department_id=peer_advising_department_id,
        )
        AuthorizedUser.create_or_restore(
            created_by=current_user.get_id(),
            uid=user.uid,
        )
        UserSession.flush_cached_user_session(peer_advisor_user_id)
        return tolerant_jsonify({})
    else:
        return app.login_manager.unauthorized()


def _has_peer_advising_membership_outside(user_id, peer_advising_department_id):
    # Memberships other than a peer advisor role in the given department, such as a manager role or another department.
    memberships = PeerAdvisingDepartmentMember.find_peer_advising_memberships_by_user_id(authorized_user_id=user_id)
    return any(
        str(m['peer_advising_department_id']) != str(peer_advising_department_id) or m['role_type'] != 'peer_advisor'
        for m in memberships
    )


def _is_protected_account(user):
    # Accounts that peer advisor managers have no authority over: admins, blocked users, and anyone holding a university
    # department role or a degree progress permission.
    return bool(user.is_admin or user.is_blocked or user.degree_progress_permission or user.department_memberships)
