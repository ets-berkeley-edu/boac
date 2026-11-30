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

import pytest

from boac import db, std_commit
from boac.lib.berkeley import is_peer_advisor, is_peer_advisor_manager
from boac.lib.util import utc_now
from boac.models.authorized_user import AuthorizedUser
from boac.models.peer_advising_department import PeerAdvisingDepartment
from boac.models.peer_advising_department_member import PeerAdvisingDepartmentMember

coe_mech_peer_advisor_manager_uid = '1133399'
coe_student = {'sid': '9000000000', 'uid': '300847'}
ce3_eop_peer_advisor_manager_uid = '3535'
ce3_navcal_peer_advisor_manager_uid = '2525'
ce3_navcal_peer_advisor_uid = '1133400'
qcadv_advisor_uid = '53791'
student_uid = '61889'
admin_uid = '177473'
coe_director_uid = '9933311'


class TestGetBasicStudent:

    @classmethod
    def _api_get_basic_student(
            cls,
            client,
            sid,
            expected_status_code=200,
    ):
        response = client.get(f'/api/peer_advising/student/{sid}')
        assert response.status_code == expected_status_code
        return response.json

    def test_unauthorized(self, client, fake_auth):
        """Rejects all users except Peer Advisors and Admins."""
        for uid in (None, qcadv_advisor_uid):
            if uid:
                fake_auth.login(uid)
            self._api_get_basic_student(
                client,
                expected_status_code=401,
                sid=coe_student['sid'],
            )

    def test_authorized(self, client, fake_auth):
        """Peer Advisor can fetch very limited student data."""
        fake_auth.login(ce3_navcal_peer_advisor_uid)
        sid = coe_student['sid']
        api_json = self._api_get_basic_student(client=client, sid=sid)
        assert api_json['firstName']
        assert api_json['lastName']
        assert api_json['sid'] == sid
        assert api_json['uid']


class TestCreatePeerAdvisor:

    @classmethod
    def _api_create_peer_advisor(
            cls,
            client,
            peer_advising_department_id,
            uid,
            expected_status_code=200,
    ):
        data = {
            'peerAdvisingDepartmentId': peer_advising_department_id,
            'uid': uid,
        }
        response = client.post(
            '/api/peer_advising/create_peer_advisor',
            content_type='application/json',
            data=json.dumps(data),
        )
        assert response.status_code == expected_status_code
        return response.json

    def test_unauthorized(self, client, fake_auth):
        """Unauthorized to create Peer Advisor."""
        peer_advising_department = PeerAdvisingDepartment.get_department_by_name('Mechanical Engineering')
        assert peer_advising_department
        for uid in (None, qcadv_advisor_uid, ce3_navcal_peer_advisor_uid, ce3_navcal_peer_advisor_manager_uid):
            if uid:
                fake_auth.login(uid)
            self._api_create_peer_advisor(
                client,
                expected_status_code=401,
                peer_advising_department_id=peer_advising_department.id,
                uid=student_uid,
            )

    def test_authorized(self, client, fake_auth):
        """Peer Advisor Managers can create Peer Advisors, if peer_advising_department_id matches."""
        # Get student
        user_with_student_uid = AuthorizedUser.find_by_uid(student_uid)
        assert not user_with_student_uid
        # Get Peer Advising department
        peer_advising_department = PeerAdvisingDepartment.get_department_by_name('Mechanical Engineering')
        assert peer_advising_department
        # Log in PAM of CoE Mech Eng
        peer_advisor_manager = fake_auth.login(coe_mech_peer_advisor_manager_uid)
        assert is_peer_advisor_manager(peer_advisor_manager)
        peer_advisor = self._api_create_peer_advisor(
            client,
            peer_advising_department_id=peer_advising_department.id,
            uid=student_uid,
        )
        assert is_peer_advisor(peer_advisor)

    def test_cannot_add_existing_non_peer_accounts(self, client, fake_auth):
        """A manager can't convert an admin or a department director into a peer advisor."""
        peer_advising_department = PeerAdvisingDepartment.get_department_by_name('Mechanical Engineering')
        fake_auth.login(coe_mech_peer_advisor_manager_uid)
        director = AuthorizedUser.find_by_uid(coe_director_uid)
        assert director.degree_progress_permission
        for uid in (admin_uid, coe_director_uid, qcadv_advisor_uid):
            self._api_create_peer_advisor(
                client,
                expected_status_code=403,
                peer_advising_department_id=peer_advising_department.id,
                uid=uid,
            )
        # The director's account is untouched.
        director = AuthorizedUser.find_by_uid(coe_director_uid)
        assert director.degree_progress_permission == 'read_write'
        assert not PeerAdvisingDepartmentMember.is_user_in_peer_advising_department(director.id, peer_advising_department.id)

    def test_cannot_add_peer_advisor_of_another_department(self, client, fake_auth):
        """A manager can't take over a peer advisor who belongs to a different department."""
        peer_advising_department = PeerAdvisingDepartment.get_department_by_name('Mechanical Engineering')
        fake_auth.login(coe_mech_peer_advisor_manager_uid)
        self._api_create_peer_advisor(
            client,
            expected_status_code=403,
            peer_advising_department_id=peer_advising_department.id,
            uid=ce3_navcal_peer_advisor_uid,
        )

    def test_cannot_add_blocked_user(self, client, fake_auth):
        """A blocked user yields a clean refusal, not a server error."""
        user = AuthorizedUser.find_by_uid(qcadv_advisor_uid)
        user.is_blocked = True
        std_commit(allow_test_environment=True)
        peer_advising_department = PeerAdvisingDepartment.get_department_by_name('Mechanical Engineering')
        fake_auth.login(coe_mech_peer_advisor_manager_uid)
        self._api_create_peer_advisor(
            client,
            expected_status_code=403,
            peer_advising_department_id=peer_advising_department.id,
            uid=qcadv_advisor_uid,
        )


@pytest.mark.usefixtures('db_session')
class TestPeerAdvisingUsersByStatus:

    def test_disabled_peer_advisor_is_listed_as_deleted(self):
        """A disabled (but not soft-deleted) peer advisor appears in the deleted list, not the active list."""
        peer_advisor = AuthorizedUser.find_by_uid(ce3_navcal_peer_advisor_uid)
        membership = PeerAdvisingDepartmentMember.find_peer_advising_memberships_by_user_ids([peer_advisor.id])[peer_advisor.id][0]
        kwargs = {'peer_advising_department_id': membership['peer_advising_department_id'], 'role_type': 'peer_advisor'}
        assert peer_advisor.id in [u.id for u in AuthorizedUser.get_peer_advising_users(**kwargs)]
        peer_advisor.disabled_at = peer_advisor.created_at
        db.session.add(peer_advisor)
        std_commit(allow_test_environment=True)
        try:
            assert peer_advisor.id not in [u.id for u in AuthorizedUser.get_peer_advising_users(**kwargs)]
            assert peer_advisor.id in [u.id for u in AuthorizedUser.get_peer_advising_users(**kwargs, status='deleted')]
        finally:
            peer_advisor.disabled_at = None
            db.session.add(peer_advisor)
            std_commit(allow_test_environment=True)


class TestGetPeerAdvisingDepartment:

    @classmethod
    def _api_get_peer_advising_department(
            cls,
            client,
            peer_advising_department_id,
            role_type,
            expected_status_code=200,
            include_note_counts=False,
    ):
        url = f'/api/peer_advising/department/{peer_advising_department_id}/{role_type}'
        if include_note_counts:
            url += '?includeNoteCounts=true'
        response = client.get(url)
        assert response.status_code == expected_status_code
        return response.json

    def test_not_authenticated(self, client):
        """Returns 401 if not authenticated."""
        self._api_get_peer_advising_department(
            client,
            expected_status_code=401,
            peer_advising_department_id=1,
            role_type='peer_advisor',
        )

    def test_unauthorized(self, client, fake_auth):
        """Returns 401 if user is neither admin nor Peer Advising Manager."""
        fake_auth.login(qcadv_advisor_uid)
        self._api_get_peer_advising_department(
            client,
            expected_status_code=401,
            peer_advising_department_id=1,
            role_type='peer_advisor',
        )

    def test_authorized(self, client, fake_auth):
        """Delivers peer_advising_department data to authorized user."""
        user_profile = fake_auth.login(coe_mech_peer_advisor_manager_uid)
        departments = user_profile['departments']
        assert len(departments) == 1
        peer_advisor_manager = next((m for m in departments[0]['memberships'] if m['role'] == 'peer_advisor_manager'), None)
        assert peer_advisor_manager
        api_json = self._api_get_peer_advising_department(
            client=client,
            include_note_counts=True,
            peer_advising_department_id=peer_advisor_manager['peerAdvisingDepartmentId'],
            role_type='peer_advisor',
        )
        assert api_json['name']
        department_members = api_json['peerAdvisingDepartmentMembers']
        assert len(department_members)
        for member in department_members:
            assert member['noteCount'] > -1


class TestDeleteAndRestore:

    @classmethod
    def setup_class(cls):
        cls.ce3_navcal_peer_advisor_user_id = AuthorizedUser.get_id_per_uid(ce3_navcal_peer_advisor_uid)
        # Get Peer Advising department ID
        memberships = PeerAdvisingDepartmentMember.find_peer_advising_memberships_by_user_id(cls.ce3_navcal_peer_advisor_user_id)
        cls.ce3_navcal_peer_advising_dept_id = memberships[0]['peer_advising_department_id']
        cls.coe_mech_peer_advising_dept_id = PeerAdvisingDepartment.get_department_by_name('Mechanical Engineering').id

    @classmethod
    def _api_delete_peer_advisor(cls, client, peer_advising_department_id, user_id, expected_status_code=200):
        response = client.delete(f'/api/peer_advising/delete_peer_advisor/{peer_advising_department_id}/{user_id}')
        assert response.status_code == expected_status_code
        return response.json

    @classmethod
    def _api_restore_peer_advisor(cls, client, peer_advising_department_id, user_id, expected_status_code=200):
        response = client.get(f'/api/peer_advising/restore_peer_advisor/{peer_advising_department_id}/{user_id}')
        assert response.status_code == expected_status_code
        return response.json

    def test_not_authenticated(self, client):
        """Returns 401 if not authenticated."""
        self._api_delete_peer_advisor(
            client,
            expected_status_code=401,
            peer_advising_department_id=self.ce3_navcal_peer_advising_dept_id,
            user_id=self.ce3_navcal_peer_advisor_user_id,
        )
        self._api_restore_peer_advisor(
            client,
            expected_status_code=401,
            peer_advising_department_id=self.ce3_navcal_peer_advising_dept_id,
            user_id=self.ce3_navcal_peer_advisor_user_id,
        )

    def test_unauthorized(self, client, fake_auth):
        """COENG Peer Advisor Mgr cannot delete CE3 Peer Advisor."""
        fake_auth.login(coe_mech_peer_advisor_manager_uid)
        self._api_delete_peer_advisor(
            client,
            expected_status_code=401,
            peer_advising_department_id=self.ce3_navcal_peer_advising_dept_id,
            user_id=self.ce3_navcal_peer_advisor_user_id,
        )
        self._api_restore_peer_advisor(
            client,
            expected_status_code=401,
            peer_advising_department_id=self.ce3_navcal_peer_advising_dept_id,
            user_id=self.ce3_navcal_peer_advisor_user_id,
        )

    def test_authorized(self, client, fake_auth):
        """CE3 Peer Advisor Manager is authorized to delete CE3 Peer Advisor."""
        fake_auth.login(ce3_navcal_peer_advisor_manager_uid)
        peer_advisor_user_id = self.ce3_navcal_peer_advisor_user_id
        self._api_delete_peer_advisor(
            client,
            peer_advising_department_id=self.ce3_navcal_peer_advising_dept_id,
            user_id=peer_advisor_user_id,
        )
        assert not PeerAdvisingDepartmentMember.find_peer_advising_memberships_by_user_id(
            authorized_user_id=peer_advisor_user_id,
        )
        self._api_restore_peer_advisor(
            client,
            peer_advising_department_id=self.ce3_navcal_peer_advising_dept_id,
            user_id=peer_advisor_user_id,
        )
        peer_advising_memberships = PeerAdvisingDepartmentMember.find_peer_advising_memberships_by_user_id(
            authorized_user_id=peer_advisor_user_id,
        )
        assert len(peer_advising_memberships) == 1
        membership = peer_advising_memberships[0]
        assert membership['authorized_user_id'] == peer_advisor_user_id
        assert membership['peer_advising_department_id'] == self.ce3_navcal_peer_advising_dept_id

    def test_manager_cannot_delete_admin(self, client, fake_auth):
        """A manager can't remove an admin account, even one that holds a peer advising membership."""
        admin_user_id = AuthorizedUser.get_id_per_uid(admin_uid)
        PeerAdvisingDepartmentMember.create_or_update_membership(
            authorized_user_id=admin_user_id,
            peer_advising_department_id=self.coe_mech_peer_advising_dept_id,
            role_type='peer_advisor',
        )
        fake_auth.login(coe_mech_peer_advisor_manager_uid)
        self._api_delete_peer_advisor(
            client,
            peer_advising_department_id=self.coe_mech_peer_advising_dept_id,
            user_id=admin_user_id,
        )
        # Only the membership is removed. The account survives.
        assert AuthorizedUser.find_by_uid(admin_uid)
        assert not PeerAdvisingDepartmentMember.is_user_in_peer_advising_department(admin_user_id, self.coe_mech_peer_advising_dept_id)

    def test_delete_keeps_account_with_other_peer_membership(self, client, fake_auth):
        """A user who is a peer advisor elsewhere keeps their account when removed from one department."""
        user_id = self.ce3_navcal_peer_advisor_user_id
        PeerAdvisingDepartmentMember.create_or_update_membership(
            authorized_user_id=user_id,
            peer_advising_department_id=self.coe_mech_peer_advising_dept_id,
            role_type='peer_advisor',
        )
        fake_auth.login(coe_mech_peer_advisor_manager_uid)
        self._api_delete_peer_advisor(
            client,
            peer_advising_department_id=self.coe_mech_peer_advising_dept_id,
            user_id=user_id,
        )
        assert AuthorizedUser.find_by_uid(ce3_navcal_peer_advisor_uid)
        remaining = PeerAdvisingDepartmentMember.find_peer_advising_memberships_by_user_id(user_id)
        assert [m['peer_advising_department_id'] for m in remaining] == [self.ce3_navcal_peer_advising_dept_id]

    def test_delete_soft_deletes_account_with_no_other_roles(self, client, fake_auth):
        """A user whose only role was peer advisor loses the account too."""
        fake_auth.login(ce3_navcal_peer_advisor_manager_uid)
        self._api_delete_peer_advisor(
            client,
            peer_advising_department_id=self.ce3_navcal_peer_advising_dept_id,
            user_id=self.ce3_navcal_peer_advisor_user_id,
        )
        assert AuthorizedUser.find_by_uid(ce3_navcal_peer_advisor_uid) is None

    def test_restore_does_not_clear_block(self, client, fake_auth):
        """A block set by an admin survives a manager's restore request."""
        user_id = self.ce3_navcal_peer_advisor_user_id
        user = AuthorizedUser.find_by_id(user_id)
        PeerAdvisingDepartmentMember.delete_membership(
            authorized_user_id=user_id,
            peer_advising_department_id=self.ce3_navcal_peer_advising_dept_id,
        )
        user.is_blocked = True
        user.deleted_at = utc_now()
        std_commit(allow_test_environment=True)
        fake_auth.login(ce3_navcal_peer_advisor_manager_uid)
        self._api_restore_peer_advisor(
            client,
            expected_status_code=403,
            peer_advising_department_id=self.ce3_navcal_peer_advising_dept_id,
            user_id=user_id,
        )
        blocked_user = AuthorizedUser.find_by_uid(ce3_navcal_peer_advisor_uid, ignore_deleted=False)
        assert blocked_user.is_blocked is True
        assert blocked_user.deleted_at is not None
