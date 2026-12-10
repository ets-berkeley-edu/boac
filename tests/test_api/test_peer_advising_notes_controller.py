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
from io import BytesIO

from boac import std_commit
from boac.models.authorized_user import AuthorizedUser
from boac.models.note import Note
from boac.models.note_read import NoteRead
from boac.models.peer_advising_department import PeerAdvisingDepartment
from boac.models.peer_advising_department_member import PeerAdvisingDepartmentMember
from tests.util import mock_advising_note_s3_bucket, override_config

admin_uid = '2040'
asc_advisor_uid = '6446'
ce3_advisor_uid = '2525'
ce3_navcal_peer_advisor_uid = '1133400'
ce3_navcal_peer_advisor_2_uid = '188444'
ce3_navcal_peer_advisor_manager_uid = '2525'
ce3_navcal_peer_advisor_manager_2_uid = '82541132'
coe_advisor_no_advising_data_uid = '1022796'
coe_mech_peer_advisor_uid = '1913062'
coe_student = {
    'sid': '9000000000',
    'uid': '300847',
}
qcadv_advisor_uid = '53791'

class TestCreatePeerAdvisingNote:

    @classmethod
    def setup_class(cls):
        # Get Peer Advising department ID
        cls.ce3_navcal_peer_advisor_user = AuthorizedUser.find_by_uid(ce3_navcal_peer_advisor_uid)
        user_id = cls.ce3_navcal_peer_advisor_user.id
        memberships = PeerAdvisingDepartmentMember.find_peer_advising_memberships_by_user_id(user_id)
        cls.ce3_navcal_peer_advising_department_id = memberships[0]['peer_advising_department_id']

    def test_not_authorized(self, client, fake_auth):
        """Returns 401 if not authorized."""
        for uid in (None, ce3_navcal_peer_advisor_manager_uid, qcadv_advisor_uid):
            fake_auth.login(uid)
            assert _api_create_peer_advising_note(
                body='Yes, you are not authorized.',
                client=client,
                expected_status_code=401,
                peer_advising_department_id=self.ce3_navcal_peer_advising_department_id,
                sid=coe_student['sid'],
            )

    def test_peer_advisor_manager_attach_to_peer_advisor_note(self, app, client, fake_auth):
        navcal_department = PeerAdvisingDepartment.get_department_by_name('NAVCAL')
        fake_auth.login(ce3_navcal_peer_advisor_manager_uid)
        with mock_advising_note_s3_bucket(app):
            base_dir = app.config['BASE_DIR']
            attachment = f'{base_dir}/fixtures/mock_advising_note_attachment_1.txt'
            with open(attachment, 'r') as file:
                note = Note.create(
                    attachments=[
                        {
                            'name': attachment.rsplit('/', 1)[-1],
                            'byte_stream': file.read(),
                        },
                    ],
                    author_uid=ce3_navcal_peer_advisor_uid,
                    author_name='CE3 Peer Advisor',
                    author_role='Peer Advisor',
                    author_dept_codes=['ZCEEE'],
                    body='Rock \'n Roll rang sweet as victory, under neon signs',
                    peer_advising_department_id=navcal_department.id,
                    sid='11667051',
                    subject='',
                )
                std_commit(allow_test_environment=True)
                _api_note_attachments_upload(
                    app=app,
                    attachments=[f'{base_dir}/fixtures/mock_advising_note_attachment_1.txt'],
                    client=client,
                    note_id=note.id,
                )

    def test_attachment_permissions(self, app, client, fake_auth):
        """A PAM can't add attachments to another PAM's note, and a peer advisor can't add them to a note by someone else."""
        navcal_department = PeerAdvisingDepartment.get_department_by_name('NAVCAL')
        attachment = f"{app.config['BASE_DIR']}/fixtures/mock_advising_note_attachment_1.txt"
        notes_by_author_uid = {}
        for author_uid in (ce3_navcal_peer_advisor_2_uid, ce3_navcal_peer_advisor_manager_2_uid):
            notes_by_author_uid[author_uid] = Note.create(
                author_uid=author_uid,
                author_name='Ines Calloway',
                author_role='Peer Advisor',
                author_dept_codes=[],
                body='Reviewed the course plan together.',
                peer_advising_department_id=navcal_department.id,
                sid='11667051',
                subject='Course plan',
            )
        std_commit(allow_test_environment=True)

        # One PAM may not add attachments to another PAM's note.
        fake_auth.login(ce3_navcal_peer_advisor_manager_uid)
        _api_note_attachments_upload(
            app=app,
            attachments=[attachment],
            client=client,
            expected_status_code=403,
            note_id=notes_by_author_uid[ce3_navcal_peer_advisor_manager_2_uid].id,
        )
        # A peer advisor may not add attachments to another peer advisor's note, nor to a PAM's.
        fake_auth.login(ce3_navcal_peer_advisor_uid)
        for note in notes_by_author_uid.values():
            _api_note_attachments_upload(
                app=app,
                attachments=[attachment],
                client=client,
                expected_status_code=403,
                note_id=note.id,
            )
        # A missing note is not found.
        _api_note_attachments_upload(
            app=app,
            attachments=[attachment],
            client=client,
            expected_status_code=404,
            note_id=999999999,
        )

    def test_invalid_peer_advising_department_id(self, client, fake_auth):
        coe_mech_peer_advisor = AuthorizedUser.find_by_uid(coe_mech_peer_advisor_uid)
        user_id = coe_mech_peer_advisor.id
        memberships = PeerAdvisingDepartmentMember.find_peer_advising_memberships_by_user_id(user_id)
        # CoE peer advising dept
        coe_mech_peer_advising_department_id = memberships[0]['peer_advising_department_id']
        # Log in as CE3 peer_advisor
        fake_auth.login(ce3_navcal_peer_advisor_uid)
        _api_create_peer_advising_note(
            body='Yes, you are not authorized.',
            client=client,
            expected_status_code=403,
            peer_advising_department_id=coe_mech_peer_advising_department_id,
            sid=coe_student['sid'],
        )

    def test_authorized(self, app, client, fake_auth):
        """Create a note."""
        fake_auth.login(ce3_navcal_peer_advisor_uid)
        topics = ['Enrollment: Waitlist, Swaps, etc.', 'Program Planning, Semester or Longer Term']
        note = _api_create_peer_advising_note(
            body='CE3 NAVCAL note created by Peer Advisor',
            client=client,
            peer_advising_department_id=self.ce3_navcal_peer_advising_department_id,
            sid=coe_student['sid'],
            topics=topics,
        )
        note_id = note['id']
        base_dir = app.config['BASE_DIR']
        note = _api_note_attachments_upload(
            app=app,
            attachments=[
                f'{base_dir}/fixtures/mock_advising_note_attachment_1.txt',
                f'{base_dir}/fixtures/mock_advising_note_attachment_2.txt',
            ],
            client=client,
            note_id=note_id,
        )
        assert note_id
        assert note['author']['uid'] == ce3_navcal_peer_advisor_uid
        assert note['author']['departments'] == [{'deptCode': 'ZCEEE', 'deptName': 'Centers for Educational Equity and Excellence'}]
        assert note['peerAdvisingDepartmentId'] == self.ce3_navcal_peer_advising_department_id
        assert note['read'] is True
        # Verify that topics containing commas do not confuse server-side parsing.
        assert set(note['topics']) == set(topics)
        assert len(note.get('attachments')) == 2

    def test_create_with_attachments(self, app, client, fake_auth):
        """A peer advisor creates a note, then uploads its attachments in a second call, as the frontend does."""
        fake_auth.login(ce3_navcal_peer_advisor_uid)
        note = _api_create_peer_advising_note(
            body='Shared a study plan and a list of tutoring hours.',
            client=client,
            peer_advising_department_id=self.ce3_navcal_peer_advising_department_id,
            sid=coe_student['sid'],
            subject='Study plan',
        )
        note_id = note['id']
        assert not note.get('attachments')
        api_json = _api_note_attachments_upload(
            app=app,
            attachments=_mock_attachment_paths(app),
            client=client,
            note_id=note_id,
        )
        assert api_json['id'] == note_id
        assert sorted(a['filename'] for a in api_json['attachments']) == _mock_attachment_filenames()
        # The attachments are saved with the note, not just echoed back in the response.
        std_commit(allow_test_environment=True)
        assert len(Note.find_by_id(note_id).attachments) == 2

    def test_create_with_disallowed_attachment(self, app, client, fake_auth):
        """Rejects an attachment whose file type isn't allowed and leaves the new note without attachments."""
        fake_auth.login(ce3_navcal_peer_advisor_uid)
        note = _api_create_peer_advising_note(
            body='Tried to attach an archive.',
            client=client,
            peer_advising_department_id=self.ce3_navcal_peer_advising_department_id,
            sid=coe_student['sid'],
            subject='Archive',
        )
        api_json = _api_note_attachments_upload(
            app=app,
            attachments=[(BytesIO(b'PK'), 'archive.zip')],
            client=client,
            expected_status_code=400,
            note_id=note['id'],
        )
        assert '.zip file attachment not allowed' in api_json['message']
        assert not Note.find_by_id(note['id']).attachments


class TestGetPeerAdvisingNotesAuthoredBy:

    @classmethod
    def _api_notes_authored_by(
            cls,
            client,
            peer_advising_department_id,
            uid,
            expected_status_code=200,
            timeframe=None,
    ):
        data = {
            'timeframe': timeframe,
            'peerAdvisingDepartmentId': peer_advising_department_id,
            'uid': uid,
        }
        response = client.post(
            '/api/peer_advising/notes/authored_by',
            content_type='application/json',
            data=json.dumps(data),
        )
        assert response.status_code == expected_status_code
        return response.json

    def test_unauthorized(self, client, fake_auth):
        """Returns 401 if not authenticated."""
        for uid in [None, coe_advisor_no_advising_data_uid, coe_student['uid']]:
            if uid:
                fake_auth.login(uid)
            self._api_notes_authored_by(
                client=client,
                expected_status_code=401,
                peer_advising_department_id=1,
                uid=uid,
            )

    def test_authorized(self, client, fake_auth):
        """Advisor can view notes created by another Advisor or Peer Advisor user."""
        fake_auth.login(ce3_navcal_peer_advisor_manager_uid)
        peer_advisor = AuthorizedUser.find_by_uid(ce3_navcal_peer_advisor_uid)
        peer_advising_department_id = PeerAdvisingDepartmentMember.get_peer_advising_department_membership(
            role_type='peer_advisor',
            user_id=peer_advisor.id,
        ).peer_advising_department_id
        note = Note.create(
            author_uid=peer_advisor.uid,
            peer_advising_department_id=peer_advising_department_id,
            author_name='CE3 Peer Advisor',
            author_role='Peer Advisor',
            author_dept_codes=['ZCEEE'],
            body='He spattered me with tomatoes, Hummus, chick peas',
            sid=coe_student['sid'],
            subject='',
        )
        api_json = self._api_notes_authored_by(
            client=client,
            peer_advising_department_id=peer_advising_department_id,
            uid=peer_advisor.uid,
        )
        assert len(api_json)
        assert next((n for n in api_json if n['id'] == note.id), None)
        api_json = self._api_notes_authored_by(
            client=client,
            peer_advising_department_id=peer_advising_department_id,
            timeframe={
                'year': 1999,
                'month': 12,
            },
            uid=peer_advisor.uid,
        )
        assert not len(api_json)

    def test_author_flag(self, client, fake_auth):
        """Notes say whether the author is a peer advisor in the department, so the frontend can tell whether a PAM may edit them."""
        fake_auth.login(ce3_navcal_peer_advisor_manager_uid)
        navcal_department_id = PeerAdvisingDepartment.get_department_by_name('NAVCAL').id
        for author_uid in (ce3_navcal_peer_advisor_uid, ce3_navcal_peer_advisor_manager_uid):
            Note.create(
                author_uid=author_uid,
                peer_advising_department_id=navcal_department_id,
                author_name='Wren Talbot',
                author_role='Peer Advisor',
                author_dept_codes=[],
                body='Talked through a plan for next term.',
                sid=coe_student['sid'],
                subject='Planning',
            )
        # A peer advisor's note can be edited by the department's PAM.
        api_json = self._api_notes_authored_by(
            client=client,
            peer_advising_department_id=navcal_department_id,
            uid=ce3_navcal_peer_advisor_uid,
        )
        assert len(api_json)
        for note in api_json:
            assert note['author']['isPeerAdvisorInDepartment'] is True
            assert note['peerAdvisingDepartmentId'] == navcal_department_id
        # A PAM's note can't be edited by another PAM.
        api_json = self._api_notes_authored_by(
            client=client,
            peer_advising_department_id=navcal_department_id,
            uid=ce3_navcal_peer_advisor_manager_uid,
        )
        assert len(api_json)
        for note in api_json:
            assert note['author']['isPeerAdvisorInDepartment'] is False


class TestGetPeerAdvisingNotes:

    @classmethod
    def setup_class(cls):
        # Get Peer Advising department ID
        cls.ce3_navcal_peer_advisor_user = AuthorizedUser.find_by_uid(ce3_navcal_peer_advisor_uid)
        user_id = cls.ce3_navcal_peer_advisor_user.id
        memberships = PeerAdvisingDepartmentMember.find_peer_advising_memberships_by_user_id(user_id)
        cls.ce3_navcal_peer_advising_department_id = memberships[0]['peer_advising_department_id']

    def test_unauthorized(self, client, fake_auth):
        """Returns 401 unless user is a Peer Advisor."""
        peer_advisor_uid = coe_mech_peer_advisor_uid
        for uid in [None, qcadv_advisor_uid, ce3_navcal_peer_advisor_manager_uid]:
            if uid:
                fake_auth.login(uid)
            _api_get_notes_for_peer_advisor(
                client,
                expected_status_code=401,
                uid=peer_advisor_uid,
            )

    def test_authorized(self, client, fake_auth):
        """Delivers notes per peer_advising_department of Peer Advisor."""
        uid = ce3_navcal_peer_advisor_uid
        fake_auth.login(uid)
        # Create a note...
        note = _api_create_peer_advising_note(
            body='CE3 NAVCAL note created by Peer Advisor',
            client=client,
            peer_advising_department_id=self.ce3_navcal_peer_advising_department_id,
            sid=coe_student['sid'],
        )
        assert note['id']
        assert note['author']['uid'] == ce3_navcal_peer_advisor_uid
        assert note['peerAdvisingDepartmentId'] == self.ce3_navcal_peer_advising_department_id
        # Fetch that note, without student.
        api_json = _api_get_notes_for_peer_advisor(client, uid=uid)
        notes = api_json['notes']
        assert len(notes) > 0
        assert len(notes) == api_json['totalNoteCount']
        note = next((n for n in notes if n['id'] == note['id']), None)
        assert note
        assert 'student' not in note
        # Fetch that note, with student.
        api_json = _api_get_notes_for_peer_advisor(client, include_students=True, uid=uid)
        student = next((student for student in api_json['notes'] if student['sid'] == coe_student['sid']), None)
        assert student
        # Verify with BOA Admin
        fake_auth.login(admin_uid)
        _api_get_notes_for_peer_advisor(client, uid=uid)

    def test_note_access_by_department(self, client, fake_auth, mock_navcal_peer_advising_note_with_comments, mock_eop_peer_advising_note):  # noqa: ARG002
        """Peer advisor can only see notes and note comments authored by users in their department."""
        note_id = mock_navcal_peer_advising_note_with_comments.id
        fake_auth.login(ce3_navcal_peer_advisor_uid)
        api_json = _api_get_notes_for_peer_advisor(client, uid=ce3_navcal_peer_advisor_uid)
        notes = api_json['notes']
        assert len(notes) > 0
        assert len(notes) == api_json['totalNoteCount']
        assert not next((n for n in notes if n['peerAdvisingDepartmentId'] != self.ce3_navcal_peer_advising_department_id), None)
        note = next((n for n in notes if n['id'] == note_id), None)
        assert note
        assert note['peerAdvisingDepartmentId'] == self.ce3_navcal_peer_advising_department_id
        assert len(note['comments'])
        for comment in note['comments']:
            assert comment['peerAdvisingDepartmentId'] == self.ce3_navcal_peer_advising_department_id


class TestGetPeerAdvisingTopics:

    @classmethod
    def _api_get_peer_advising_topics(cls, client, expected_status_code=200):
        response = client.get('/api/peer_advising/note_topics')
        assert response.status_code == expected_status_code
        return response.json

    def test_not_authenticated(self, client):
        """Returns 401 if not authenticated."""
        self._api_get_peer_advising_topics(client, expected_status_code=401)

    def test_unauthorized(self, client, fake_auth):
        """Returns 401 if user is neither admin nor Peer Advising Manager."""
        fake_auth.login(qcadv_advisor_uid)
        self._api_get_peer_advising_topics(client, expected_status_code=401)

    def test_authorized(self, client, fake_auth):
        """Delivers peer_advising_department data to authorized user."""
        fake_auth.login(ce3_navcal_peer_advisor_uid)
        api_json = self._api_get_peer_advising_topics(client)
        assert len(api_json)
        assert 'Probation' in [topic['topic'] for topic in api_json]


class TestPeerAdvisorAddNoteComment:

    @classmethod
    def setup_class(cls):
        peer_advisor_user_id = AuthorizedUser.get_id_per_uid(ce3_navcal_peer_advisor_uid)
        memberships = PeerAdvisingDepartmentMember.find_peer_advising_memberships_by_user_id(peer_advisor_user_id)
        cls.ce3_navcal_peer_advising_department_id = memberships[0]['peer_advising_department_id']


    def test_unauthorized_peer_advising_note_comment(self, client, fake_auth, mock_navcal_peer_advising_note):
        """Unauthorized user cannot comment on Peer Advising note."""
        for uid in [None, coe_advisor_no_advising_data_uid, qcadv_advisor_uid]:
            if uid:
                fake_auth.login(uid)
            self._api_add_note_comment(
                body='Hack the body!',
                client=client,
                parent_note_id=mock_navcal_peer_advising_note.id,
                expected_status_code=401,
            )

    def test_admin_peer_advising_note_comment(self, client, fake_auth, mock_navcal_peer_advising_note):
        """Admin user cannot comment on Peer Advising note."""
        fake_auth.login(admin_uid)
        self._api_add_note_comment(
            body='With great power comes great responsibility.',
            client=client,
            parent_note_id=mock_navcal_peer_advising_note.id,
            expected_status_code=404,
        )

    def test_foreign_dept_peer_advisor_note_comment(self, client, fake_auth, mock_navcal_peer_advising_note):
        """Peer advisor cannot comment on a Peer Advising note from another department."""
        fake_auth.login(coe_mech_peer_advisor_uid)
        self._api_add_note_comment(
            body='A comment that has no business being here',
            client=client,
            parent_note_id=mock_navcal_peer_advising_note.id,
            expected_status_code=404,
        )

    def test_nonexistent_peer_advising_note_comment(self, client, fake_auth):
        """Peer advisor cannot comment on a nonexistent Peer Advising note."""
        fake_auth.login(ce3_navcal_peer_advisor_uid)
        self._api_add_note_comment(
            body='An orphan comment',
            client=client,
            parent_note_id=9999,
            expected_status_code=404,
        )

    def test_peer_advisor_note_comment(self, client, fake_auth, mock_navcal_peer_advising_note):
        """Peer advisor can comment on a Peer Advising note within their department."""
        # Peer Advising Manager reads a peer advisor's note
        fake_auth.login(ce3_navcal_peer_advisor_manager_uid)
        _api_mark_note_read(client, mock_navcal_peer_advising_note.id)

        # Another Peer Advisor comments on the note
        body = 'A very interesting comment!'
        fake_auth.login(ce3_navcal_peer_advisor_uid)
        api_json = self._api_add_note_comment(
            body=body,
            client=client,
            parent_note_id=mock_navcal_peer_advising_note.id,
        )
        assert api_json['body'].strip().replace(' ', '') == body.strip().replace(' ', '')
        assert api_json['parentNoteId'] == mock_navcal_peer_advising_note.id
        assert api_json['peerAdvisingDepartmentId'] == self.ce3_navcal_peer_advising_department_id
        assert api_json['sid'] == mock_navcal_peer_advising_note.sid
        # Comment marked read by its author
        comment_author_id = AuthorizedUser.get_id_per_uid(api_json['author']['uid'])
        notes_read = NoteRead.get_notes_read_by_user(viewer_id=comment_author_id, note_ids=[api_json['id']])
        assert len(notes_read) == 1

        # Note and comment marked unread for Peer Advising Manager
        manager_id = AuthorizedUser.get_id_per_uid(ce3_navcal_peer_advisor_manager_uid)
        notes_read = NoteRead.get_notes_read_by_user(
            viewer_id=manager_id,
            note_ids=[mock_navcal_peer_advising_note.id, api_json['id']],
        )
        assert len(notes_read) == 0

        # Note and comment marked unread for note author
        note_author_id = AuthorizedUser.get_id_per_uid(mock_navcal_peer_advising_note.author_uid)
        notes_read = NoteRead.get_notes_read_by_user(viewer_id=note_author_id, note_ids=[mock_navcal_peer_advising_note.id, api_json['id']])
        assert len(notes_read) == 0

    def test_peer_advisor_note_comment_with_attachments(self, app, client, fake_auth, mock_navcal_peer_advising_note):
        """Peer advisor can attach files to a new comment on a note in their department."""
        fake_auth.login(ce3_navcal_peer_advisor_uid)
        with mock_advising_note_s3_bucket(app):
            api_json = self._api_add_note_comment(
                attachments=_mock_attachment_paths(app),
                body='Attached the forms we went over.',
                client=client,
                parent_note_id=mock_navcal_peer_advising_note.id,
            )
        assert api_json['parentNoteId'] == mock_navcal_peer_advising_note.id
        assert sorted(a['filename'] for a in api_json['attachments']) == _mock_attachment_filenames()
        # The attachments belong to the comment, not to its parent note.
        std_commit(allow_test_environment=True)
        assert len(Note.find_by_id(api_json['id']).attachments) == 2
        assert not Note.find_by_id(mock_navcal_peer_advising_note.id).attachments

    def test_note_comment_with_disallowed_attachment(self, app, client, fake_auth, mock_navcal_peer_advising_note):
        """Rejects a new comment whose attachment has a file type that isn't allowed."""
        fake_auth.login(ce3_navcal_peer_advisor_uid)
        with mock_advising_note_s3_bucket(app):
            api_json = self._api_add_note_comment(
                attachments=[(BytesIO(b'PK'), 'archive.zip')],
                body='A comment with an archive.',
                client=client,
                expected_status_code=400,
                parent_note_id=mock_navcal_peer_advising_note.id,
            )
        assert '.zip file attachment not allowed' in api_json['message']


    @classmethod
    def _api_add_note_comment(
            cls,
            body,
            client,
            parent_note_id,
            attachments=None,
            expected_status_code=200,
    ):
        data = {
            'parentNoteId': parent_note_id,
            'body': body,
            **_attachment_form_data(attachments or []),
        }
        response = client.post(
            '/api/peer_advising/note/add_comment',
            buffered=True,
            content_type='multipart/form-data',
            data=data,
        )
        assert response.status_code == expected_status_code
        return response.json


class TestPeerAdvisorEditNoteComment:

    @classmethod
    def setup_class(cls):
        peer_advisor_user_id = AuthorizedUser.get_id_per_uid(ce3_navcal_peer_advisor_uid)
        memberships = PeerAdvisingDepartmentMember.find_peer_advising_memberships_by_user_id(peer_advisor_user_id)
        cls.ce3_navcal_peer_advising_department_id = memberships[0]['peer_advising_department_id']


    def test_unauthorized_peer_advising_note_comment(self, client, fake_auth, mock_navcal_peer_advising_note_with_comments):
        """Unauthorized user cannot edit a Peer Advising note comment."""
        comments = Note.get_note_comments_by_parent_ids([mock_navcal_peer_advising_note_with_comments.id])
        for uid in [None, coe_advisor_no_advising_data_uid, qcadv_advisor_uid]:
            if uid:
                fake_auth.login(uid)
            for comment in comments:
                self._api_edit_note_comment(
                    comment_id=comment.id,
                    body='Hack the body!',
                    client=client,
                    parent_note_id=mock_navcal_peer_advising_note_with_comments.id,
                    expected_status_code=401,
                )

    def test_admin_peer_advising_note_comment(self, client, fake_auth, mock_navcal_peer_advising_note_with_comments):
        """Admin user cannot edit a Peer Advising note comment."""
        comments = Note.get_note_comments_by_parent_ids([mock_navcal_peer_advising_note_with_comments.id])
        fake_auth.login(admin_uid)
        for comment in comments:
            self._api_edit_note_comment(
                comment_id=comment.id,
                body='With great power comes great responsibility.',
                client=client,
                parent_note_id=mock_navcal_peer_advising_note_with_comments.id,
                expected_status_code=404,
            )

    def test_nonexistent_peer_advising_note_comment(self, client, fake_auth, mock_navcal_peer_advising_note_with_comments):
        """Peer advisor cannot edit a nonexistent Peer Advising note comment."""
        fake_auth.login(ce3_navcal_peer_advisor_uid)
        self._api_edit_note_comment(
            comment_id=666,
            body='An orphan comment',
            client=client,
            parent_note_id=mock_navcal_peer_advising_note_with_comments.id,
            expected_status_code=404,
        )

    def test_other_advisor_peer_advising_note_comment(self, client, fake_auth, mock_navcal_peer_advising_note_with_comments):
        """Peer advisor cannot edit another advisor's comment."""
        comments = Note.get_note_comments_by_parent_ids([mock_navcal_peer_advising_note_with_comments.id])
        fake_auth.login(ce3_navcal_peer_advisor_2_uid)
        for comment in comments:
            if comment.author_uid != ce3_navcal_peer_advisor_2_uid:
              self._api_edit_note_comment(
                  comment_id=comment.id,
                  body='A comment that has no business being here',
                  client=client,
                  parent_note_id=mock_navcal_peer_advising_note_with_comments.id,
                  expected_status_code=404,
              )

    def test_authorized_peer_advisor_note_comment(self, client, fake_auth, mock_navcal_peer_advising_note_with_comments):
        """Peer advisor can edit their own Peer Advising note comment."""
        # Peer Advising Manager reads the note, marking the comment read as well
        fake_auth.login(ce3_navcal_peer_advisor_manager_uid)
        _api_mark_note_read(client, mock_navcal_peer_advising_note_with_comments.id)

        # Comment author edits the comment
        body = 'A very interesting comment!'
        comments = Note.get_note_comments_by_parent_ids([mock_navcal_peer_advising_note_with_comments.id])
        fake_auth.login(ce3_navcal_peer_advisor_uid)
        comment = next((c for c in comments if c.author_uid == ce3_navcal_peer_advisor_uid), None)
        api_json = self._api_edit_note_comment(
            comment_id=comment.id,
            body=body,
            client=client,
            parent_note_id=mock_navcal_peer_advising_note_with_comments.id,
        )
        assert api_json['body'].strip().replace(' ', '') == body.strip().replace(' ', '')
        assert api_json['peerAdvisingDepartmentId'] == self.ce3_navcal_peer_advising_department_id
        assert api_json['sid'] == mock_navcal_peer_advising_note_with_comments.sid
        assert api_json['updatedAt']
        assert api_json['createdAt'] != api_json['updatedAt']

        # Comment marked read by its author
        comment_author_id = AuthorizedUser.get_id_per_uid(api_json['author']['uid'])
        notes_read = NoteRead.get_notes_read_by_user(viewer_id=comment_author_id, note_ids=[api_json['id']])
        assert len(notes_read) == 1

        # Note and comment marked unread for Peer Advising Manager
        manager_id = AuthorizedUser.get_id_per_uid(ce3_navcal_peer_advisor_manager_uid)
        notes_read = NoteRead.get_notes_read_by_user(
            viewer_id=manager_id,
            note_ids=[mock_navcal_peer_advising_note_with_comments.id, api_json['id']],
        )
        assert len(notes_read) == 0

        # Note and comment marked unread for note author
        note_author_id = AuthorizedUser.get_id_per_uid(mock_navcal_peer_advising_note_with_comments.author_uid)
        notes_read = NoteRead.get_notes_read_by_user(
            viewer_id=note_author_id,
            note_ids=[mock_navcal_peer_advising_note_with_comments.id, api_json['id']],
        )
        assert len(notes_read) == 0

    def test_edit_comment_add_attachments(self, app, client, fake_auth, mock_navcal_peer_advising_note_with_comments):
        """Comment author can add attachments when editing, and later edits keep the ones already there."""
        comment = self._get_comment_by_author(mock_navcal_peer_advising_note_with_comments.id, ce3_navcal_peer_advisor_uid)
        assert not comment.attachments
        attachment_1, attachment_2 = _mock_attachment_paths(app)
        fake_auth.login(ce3_navcal_peer_advisor_uid)
        with mock_advising_note_s3_bucket(app):
            api_json = self._api_edit_note_comment(
                attachments=[attachment_1],
                body='Adding the first form.',
                client=client,
                comment_id=comment.id,
                parent_note_id=mock_navcal_peer_advising_note_with_comments.id,
            )
            assert [a['filename'] for a in api_json['attachments']] == ['mock_advising_note_attachment_1.txt']
            api_json = self._api_edit_note_comment(
                attachments=[attachment_2],
                body='Adding the second form.',
                client=client,
                comment_id=comment.id,
                parent_note_id=mock_navcal_peer_advising_note_with_comments.id,
            )
        assert sorted(a['filename'] for a in api_json['attachments']) == _mock_attachment_filenames()
        std_commit(allow_test_environment=True)
        assert len(Note.find_by_id(comment.id).attachments) == 2

    def test_edit_comment_replace_attachment(self, app, client, fake_auth, mock_navcal_peer_advising_note_with_comments):
        """Comment author can remove one attachment and add another in the same edit."""
        comment = self._get_comment_by_author(mock_navcal_peer_advising_note_with_comments.id, ce3_navcal_peer_advisor_uid)
        fake_auth.login(ce3_navcal_peer_advisor_uid)
        with mock_advising_note_s3_bucket(app):
            api_json = self._api_edit_note_comment(
                attachments=_mock_attachment_paths(app),
                body='Two forms attached.',
                client=client,
                comment_id=comment.id,
                parent_note_id=mock_navcal_peer_advising_note_with_comments.id,
            )
            removed_id, kept_id = [a['id'] for a in api_json['attachments']]
            api_json = self._api_edit_note_comment(
                attachments=[(BytesIO(b'Revised hours.'), 'revised_hours.txt')],
                body='Swapped in the revised hours.',
                client=client,
                comment_id=comment.id,
                delete_attachment_ids=[removed_id],
                parent_note_id=mock_navcal_peer_advising_note_with_comments.id,
            )
        attachment_ids = [a['id'] for a in api_json['attachments']]
        assert removed_id not in attachment_ids
        assert kept_id in attachment_ids
        assert 'revised_hours.txt' in [a['filename'] for a in api_json['attachments']]
        assert len(attachment_ids) == 2

    def test_edit_other_advisor_comment_attachments(self, app, client, fake_auth, mock_navcal_peer_advising_note_with_comments):
        """Peer advisor cannot add attachments to another advisor's comment."""
        comment = self._get_comment_by_author(mock_navcal_peer_advising_note_with_comments.id, ce3_navcal_peer_advisor_uid)
        fake_auth.login(ce3_navcal_peer_advisor_2_uid)
        with mock_advising_note_s3_bucket(app):
            self._api_edit_note_comment(
                attachments=_mock_attachment_paths(app),
                body='Not my comment to change.',
                client=client,
                comment_id=comment.id,
                expected_status_code=404,
                parent_note_id=mock_navcal_peer_advising_note_with_comments.id,
            )
        assert not Note.find_by_id(comment.id).attachments

    @classmethod
    def _get_comment_by_author(cls, parent_note_id, author_uid):
        comments = Note.get_note_comments_by_parent_ids([parent_note_id])
        return next(c for c in comments if c.author_uid == author_uid)

    @classmethod
    def _api_edit_note_comment(
            cls,
            comment_id,
            body,
            client,
            parent_note_id,
            attachments=None,
            delete_attachment_ids=None,
            expected_status_code=200,
    ):
        data = {
            'id': comment_id,
            'parentNoteId': parent_note_id,
            'body': body,
            **_attachment_form_data(attachments or []),
        }
        # The frontend sends the IDs of attachments to remove as one comma-separated value.
        if delete_attachment_ids:
            data['deleteAttachmentIds'] = ','.join(str(id_) for id_ in delete_attachment_ids)
        response = client.post(
            '/api/peer_advising/note/edit_comment',
            buffered=True,
            content_type='multipart/form-data',
            data=data,
        )
        assert response.status_code == expected_status_code
        return response.json


class TestPeerAdvisingNoteAttachments:

    @classmethod
    def setup_class(cls):
        author_uid = ce3_navcal_peer_advisor_uid
        peer_advisor_user_id = AuthorizedUser.get_id_per_uid(author_uid)
        memberships = PeerAdvisingDepartmentMember.find_peer_advising_memberships_by_user_id(peer_advisor_user_id)
        cls.ce3_navcal_peer_advising_department_id = memberships[0]['peer_advising_department_id']

    def test_remove_attachment(self, app, client, fake_auth):
        """Remove an attachment from an existing Peer Advising note."""
        fake_auth.login(ce3_navcal_peer_advisor_uid)
        note = _api_create_peer_advising_note(
            body='CE3 NAVCAL note created by Peer Advisor',
            client=client,
            peer_advising_department_id=self.ce3_navcal_peer_advising_department_id,
            sid=coe_student['sid'],
        )
        note_id = note['id']
        base_dir = app.config['BASE_DIR']
        note = _api_note_attachments_upload(
            app=app,
            attachments=[
                f'{base_dir}/fixtures/mock_advising_note_attachment_1.txt',
                f'{base_dir}/fixtures/mock_advising_note_attachment_2.txt',
            ],
            client=client,
            note_id=note_id,
        )
        attachment_ids = [note['attachments'][0]['id'], note['attachments'][1]['id']]
        # Both PAM and Peer Advisors can delete attachments of this note.
        for uid in (ce3_navcal_peer_advisor_uid, ce3_navcal_peer_advisor_manager_uid):
            fake_auth.login(uid)
            # Delete attachment
            attachment_id_to_delete = attachment_ids.pop()
            delete_response = client.delete(f'/api/peer_advising/note/{note_id}/attachment/{attachment_id_to_delete}')
            assert delete_response.status_code == 200
            std_commit(allow_test_environment=True)
            # Verify
            note = Note.find_by_id(note_id)
            attachment = next((a for a in note.attachments if a.id == attachment_id_to_delete), None)
            assert attachment is None


class TestGetStudentEnrollments:

    @classmethod
    def _api_get_student_enrollments(cls, client, sid, expected_status_code=200):
        response = client.get(f'/api/peer_advising/{sid}/enrollments')
        assert response.status_code == expected_status_code
        return response.json

    def test_unauthorized(self, client, fake_auth):
        """Only Peer Advisors can reach this API."""
        for uid in [None, qcadv_advisor_uid]:
            if uid:
                fake_auth.login(uid)
            self._api_get_student_enrollments(
                client,
                expected_status_code=401,
                sid='11667051',
            )

    def test_authorized(self, client, fake_auth):
        """Peer Advisors get minimal access to student enrollment data."""
        fake_auth.login(coe_mech_peer_advisor_uid)
        api_json = self._api_get_student_enrollments(client, sid='11667051')
        # Verify term info
        assert len(api_json)
        previous_academic_calendar = None
        for academic_year_label, enrollments_by_term_id in api_json.items():
            if previous_academic_calendar:
                assert academic_year_label < previous_academic_calendar
            previous_academic_calendar = academic_year_label
            assert len(enrollments_by_term_id) == 3
            previous_term_id = None
            for term_id, enrollments in enrollments_by_term_id.items():
                if previous_term_id:
                    assert int(term_id) > int(previous_term_id)
                # Verify limited enrollment data
                previous_display_name = None
                for enrollment in enrollments:
                    assert set(enrollment.keys()) == {'displayName', 'sections', 'title', 'units'}
                    display_name = enrollment['displayName']
                    if previous_display_name:
                        assert display_name > previous_display_name
                    sections = enrollment['sections']
                    assert len(sections)
                    assert set(sections[0]) == {'component', 'enrollmentStatus', 'isUncompletedPerGrade', 'primary', 'sectionId', 'sectionNumber'}
                    previous_display_name = display_name
                previous_term_id = term_id


class TestUpdatePeerAdvisingNotes:

    @classmethod
    def setup_class(cls):
        author_uid = ce3_navcal_peer_advisor_uid
        peer_advisor_user_id = AuthorizedUser.get_id_per_uid(author_uid)
        memberships = PeerAdvisingDepartmentMember.find_peer_advising_memberships_by_user_id(peer_advisor_user_id)
        cls.ce3_navcal_peer_advising_department_id = memberships[0]['peer_advising_department_id']
        cls.mock_ce3_navcal_peer_advising_note = None
        cls.student_sid_of_note = '11667051'
        # Create mock note
        note = Note.create(
            author_uid=author_uid,
            author_name='Davey Jones',
            author_role='peer_advisor',
            author_dept_codes=[],
            body="""
                I bought you a pair of shoes, a trumpet you can blow
                And a book of rules on what to say to people
                When they pick on you
                'Cause if you stay with us, you're gonna be pretty kooky, too.
            """,
            peer_advising_department_id=cls.ce3_navcal_peer_advising_department_id,
            sid=cls.student_sid_of_note,
            subject='Kooks',
            contact_type=None,
            topics=['collaborative synergies', 'vertical solutions'],
        )
        std_commit(allow_test_environment=True)
        cls.peer_advising_note_id = note.id

    @classmethod
    def _api_peer_advising_note_update(
            cls,
            body,
            client,
            note_id,
            subject,
            expected_status_code=200,
            contact_type=None,
            topics=None,
    ):
        data = {
            'id': note_id,
            'body': body,
            'subject': subject,
            'topics': topics or [],
        }
        # Multipart form data turns None into the string 'None', which the API rejects as a contact type, so only
        # send a contact type when the test sets one.
        if contact_type:
            data['contactType'] = contact_type
        response = client.post(
            '/api/peer_advising/note/update',
            buffered=True,
            content_type='multipart/form-data',
            data=data,
        )
        assert response.status_code == expected_status_code
        return response.json

    def test_unauthorized_peer_advising_note_update(self, client, fake_auth):
        """Unauthorized user cannot update Peer Advising note."""
        for uid in [None, coe_advisor_no_advising_data_uid, qcadv_advisor_uid]:
            if uid:
                fake_auth.login(uid)
            self._api_peer_advising_note_update(
                body='Hack the body!',
                client=client,
                expected_status_code=401,
                note_id=self.peer_advising_note_id,
                subject='Hack the subject!',
            )

    def test_authorized_peer_advising_note_update(self, client, fake_auth):
        """Update Peer Advising note topics."""
        body = """
            Don't pick fights with the bullies or the cads
            'Cause I'm not much cop at punching other people's dads
            And if the homework brings you down
            Then we'll throw it on the fire and take the car downtown
        """
        subject = 'Cause we believe in you'
        topics = ['One', 'two', 'three', 'four']
        fake_auth.login(ce3_navcal_peer_advisor_uid)
        api_json = self._api_peer_advising_note_update(
            body=body,
            client=client,
            contact_type='Email',
            note_id=self.peer_advising_note_id,
            subject=subject,
            topics=topics,
        )
        assert api_json['body'].strip().replace(' ', '') == body.strip().replace(' ', '')
        assert api_json['peerAdvisingDepartmentId'] == self.ce3_navcal_peer_advising_department_id
        assert api_json['subject'] == subject
        assert api_json['sid'] == self.student_sid_of_note
        for topic in topics:
            assert topic in api_json['topics']

    def test_remove_note_topics(self, client, fake_auth):
        """Delete note topics."""
        note = Note.find_by_id(self.peer_advising_note_id)
        assert len(note.topics) > 0
        fake_auth.login(ce3_navcal_peer_advisor_uid)
        api_json = self._api_peer_advising_note_update(
            body=note.body,
            client=client,
            contact_type='Email',
            note_id=note.id,
            subject=note.subject,
            topics=[],
        )
        assert len(api_json['topics']) == 0
        # Put those topics back
        fresh_topics = ['One', 'two', 'three', 'four']
        api_json = self._api_peer_advising_note_update(
            body=note.body,
            client=client,
            contact_type='Email',
            note_id=note.id,
            subject=note.subject,
            topics=fresh_topics,
        )
        assert set(api_json['topics']) == set(fresh_topics)

    def test_update_note_and_add_attachments(self, app, client, fake_auth):
        """After a note is updated, its author and the department's PAM can each add attachments, and later updates keep them."""
        attachment_1, attachment_2 = _mock_attachment_paths(app)
        fake_auth.login(ce3_navcal_peer_advisor_uid)
        self._api_peer_advising_note_update(
            body='Revised the plan and attached the worksheet.',
            client=client,
            note_id=self.peer_advising_note_id,
            subject='Revised plan',
        )
        api_json = _api_note_attachments_upload(
            app=app,
            attachments=[attachment_1],
            client=client,
            note_id=self.peer_advising_note_id,
        )
        assert [a['filename'] for a in api_json['attachments']] == ['mock_advising_note_attachment_1.txt']

        # A PAM may add attachments to a note by a peer advisor in their department.
        fake_auth.login(ce3_navcal_peer_advisor_manager_uid)
        api_json = _api_note_attachments_upload(
            app=app,
            attachments=[attachment_2],
            client=client,
            note_id=self.peer_advising_note_id,
        )
        assert sorted(a['filename'] for a in api_json['attachments']) == _mock_attachment_filenames()

        # The update endpoint doesn't take attachments, so saving the note again must leave them in place.
        fake_auth.login(ce3_navcal_peer_advisor_uid)
        api_json = self._api_peer_advising_note_update(
            body='One more revision.',
            client=client,
            note_id=self.peer_advising_note_id,
            subject='Revised plan',
        )
        assert sorted(a['filename'] for a in api_json['attachments']) == _mock_attachment_filenames()

    def test_add_attachments_over_limit(self, app, client, fake_auth):
        """Rejects attachments that would push an existing note past the per-note limit."""
        fake_auth.login(ce3_navcal_peer_advisor_uid)
        note = _api_create_peer_advising_note(
            body='Two worksheets so far.',
            client=client,
            peer_advising_department_id=self.ce3_navcal_peer_advising_department_id,
            sid=self.student_sid_of_note,
            subject='Worksheets',
        )
        _api_note_attachments_upload(
            app=app,
            attachments=_mock_attachment_paths(app),
            client=client,
            note_id=note['id'],
        )
        # Lower the limit to the note's current count, so one more attachment is too many.
        with override_config(app, 'NOTES_ATTACHMENTS_MAX_PER_NOTE', 2):
            api_json = _api_note_attachments_upload(
                app=app,
                attachments=[(BytesIO(b'One worksheet too many.'), 'worksheet_3.txt')],
                client=client,
                expected_status_code=400,
                note_id=note['id'],
            )
        assert 'No more than 2 attachments' in api_json['message']
        std_commit(allow_test_environment=True)
        assert len(Note.find_by_id(note['id']).attachments) == 2

    def test_pam_updates_note_of_disabled_peer_advisor(self, client, fake_auth):
        """A PAM can still edit a peer advisor's note after the peer advisor is disabled."""
        # Disabling a peer advisor whose only role is peer advising ends the membership and deletes the BOA account.
        peer_advisor_user_id = AuthorizedUser.get_id_per_uid(ce3_navcal_peer_advisor_uid)
        PeerAdvisingDepartmentMember.delete_membership(
            authorized_user_id=peer_advisor_user_id,
            peer_advising_department_id=self.ce3_navcal_peer_advising_department_id,
        )
        AuthorizedUser.delete(ce3_navcal_peer_advisor_uid)
        assert AuthorizedUser.get_id_per_uid(ce3_navcal_peer_advisor_uid) is None

        fake_auth.login(ce3_navcal_peer_advisor_manager_uid)
        subject = 'Follow-up after the advisor left'
        api_json = self._api_peer_advising_note_update(
            body='Checked in on the plan from last week.',
            client=client,
            note_id=self.peer_advising_note_id,
            subject=subject,
        )
        assert api_json['subject'] == subject
        assert api_json['author']['isPeerAdvisorInDepartment'] is True


def _api_create_peer_advising_note(
        client,
        body,
        peer_advising_department_id,
        sid,
        subject='',
        contact_type=None,
        expected_status_code=200,
        topics=(),
):
    data = {
        'body': body,
        'contactType': contact_type,
        'peerAdvisingDepartmentId': peer_advising_department_id,
        'sid': sid,
        'subject': subject,
        'topics': topics,
    }
    response = client.post(
        '/api/peer_advising/note/create',
        content_type='application/json',
        data=json.dumps(data),
    )
    assert response.status_code == expected_status_code
    return response.json


def _api_get_notes_for_peer_advisor(client, uid, include_students=False, expected_status_code=200):
    response = client.get(f'/api/peer_advisor/{uid}/notes?includeStudents={include_students}')
    assert response.status_code == expected_status_code
    return response.json


def _api_note_attachments_upload(
    app,
    attachments,
    client,
    note_id,
    expected_status_code=200,
):
    with mock_advising_note_s3_bucket(app):
        data = _attachment_form_data(attachments)
        response = client.post(
            f'/api/peer_advisor/note/{note_id}/attachments',
            buffered=True,
            content_type='multipart/form-data',
            data=data,
        )
        assert response.status_code == expected_status_code
        return response.json


def _api_mark_note_read(
    client,
    note_id,
    expected_status_code=201,
):
    response = client.post(f'/api/notes/{note_id}/mark_read')
    assert response.status_code == expected_status_code
    return response.json


def _attachment_form_data(attachments):
    """Name each attachment the way the frontend does (attachment[0], attachment[1], ...) for a multipart request.

    An item is either a file path or a ready-made (stream, filename) tuple, which lets a test send a file type that has
    no fixture. Files are read into memory so tests don't leave open handles behind.
    """
    data = {}
    for index, attachment in enumerate(attachments):
        if isinstance(attachment, tuple):
            data[f'attachment[{index}]'] = attachment
        else:
            with open(attachment, 'rb') as file:
                data[f'attachment[{index}]'] = (BytesIO(file.read()), attachment.rsplit('/', 1)[-1])
    return data


def _mock_attachment_filenames():
    return ['mock_advising_note_attachment_1.txt', 'mock_advising_note_attachment_2.txt']


def _mock_attachment_paths(app):
    base_dir = app.config['BASE_DIR']
    return [f'{base_dir}/fixtures/{filename}' for filename in _mock_attachment_filenames()]
