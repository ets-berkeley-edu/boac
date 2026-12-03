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
from datetime import date, datetime
from io import BytesIO
from urllib.parse import quote

import pytest
from flask_login import logout_user

from boac import std_commit
from boac.lib.util import localize_datetime, utc_now
from boac.models.authorized_user import AuthorizedUser
from boac.models.cohort_filter import CohortFilter
from boac.models.curated_group import CuratedGroup
from boac.models.note import Note
from boac.models.note_attachment import NoteAttachment
from boac.models.note_read import NoteRead
from boac.models.peer_advising_department import PeerAdvisingDepartment
from boac.models.peer_advising_department_member import PeerAdvisingDepartmentMember
from tests.test_api.api_test_utils import all_cohorts_owned_by
from tests.util import mock_advising_note_s3_bucket, mock_eop_note_attachment, mock_sis_note_attachment

asc_advisor_uid = '6446'
ce3_advisor_uid = '2525'
ce3_navcal_peer_advisor_manager_uid = '2525'
ce3_navcal_peer_advisor_manager_2_uid = '82541132'
ce3_navcal_peer_advisor_uid = '1133400'
coe_advisor_uid = '1133399'
coe_advisor_no_advising_data_uid = '1022796'
eop_peer_advisor_manager_uid = '3535'
l_s_director_uid = '53791'
l_s_major_advisor_uid = '242881'
l_s_director_no_advising_data_uid = '1022796'
admin_uid = '2040'

coe_student = {
    'sid': '9000000000',
    'uid': '300847',
}


@pytest.fixture
def mock_coe_advising_note():
    return Note.create(
        author_uid=coe_advisor_uid,
        author_name='Balloon Man',
        author_role='Spherical',
        author_dept_codes=['COENG'],
        body='He spattered me with tomatoes, Hummus, chick peas',
        sid=coe_student['sid'],
        subject='I was walking up Sixth Avenue',
    )


@pytest.fixture
def mock_asc_advising_note(app, db):
    return Note.create(
        author_uid='1133399',
        author_name='Roberta Joan Anderson',
        author_role='Advisor',
        author_dept_codes=['COENG'],
        body="""
            She could see the valley barbecues from her window sill.
            See the blue pools in the squinting sun. Hear the hissing of summer lawns
        """,
        sid='3456789012',
        subject='The hissing of summer lawns',
        topics=['darkness', 'no color no contrast'],
    )


@pytest.fixture
def mock_private_advising_note(app):
    with mock_advising_note_s3_bucket(app):
        base_dir = app.config['BASE_DIR']
        path_to_file = f'{base_dir}/fixtures/mock_advising_note_attachment_1.txt'
        with open(path_to_file, 'r') as file:
            return Note.create(
                attachments=[{'name': path_to_file.rsplit('/', 1)[-1], 'byte_stream': file.read()}],
                author_uid=ce3_advisor_uid,
                author_name='Kate Pierson',
                author_role='Advisor',
                author_dept_codes=['ZCEEE'],
                body='Underground like a wild potato.',
                is_private=True,
                sid=coe_student['sid'],
                subject='You\'re living in your own Private Idaho.',
            )


class TestGetDraftNotes:

    @classmethod
    def _api_draft_notes(cls, client, expected_status_code=200):
        response = client.get('/api/notes/my_drafts')
        assert response.status_code == expected_status_code
        return response.json

    def test_not_authenticated(self, client, mock_coe_advising_note):  # noqa: ARG002
        """Returns 401 if not authenticated."""
        self._api_draft_notes(client=client, expected_status_code=401)

    def test_user_without_advising_data_access(self, client, fake_auth, mock_coe_advising_note):  # noqa: ARG002
        """Denies access to a user who cannot access notes and appointments."""
        fake_auth.login(coe_advisor_no_advising_data_uid)
        self._api_draft_notes(client=client, expected_status_code=401)

    def test_get_note_by_id(self, client, fake_auth):
        """Get advising note by ID returns normalized JSON."""
        uid = coe_advisor_uid
        fake_auth.login(uid)
        draft_notes = [_api_create_draft_note(client=client) for index in (1, 2, 3)]
        api_json = self._api_draft_notes(client=client)
        assert len(api_json) == 3
        # Expect reverse chronological order.
        assert api_json[0]['id'] == draft_notes[2]['id']
        assert api_json[1]['id'] == draft_notes[1]['id']
        assert api_json[2]['id'] == draft_notes[0]['id']

    def test_restrictions_on_draft_note(self, client, fake_auth, mock_note_draft):
        expectations = {
            admin_uid: 200,
            asc_advisor_uid: 404,
            mock_note_draft.author_uid: 200,
        }
        for uid in expectations:
            fake_auth.login(uid)
            expectation = expectations[uid]
            _api_note_by_id(
                client=client,
                expected_status_code=expectation,
                failure_message=f"UID {uid} should {'NOT' if expectation else ''} have access to draft note.'",
                note_id=mock_note_draft.id,
            )
            logout_user()


class TestGetNote:

    def test_not_authenticated(self, client, mock_coe_advising_note):
        """Returns 401 if not authenticated."""
        _api_note_by_id(client=client, note_id=mock_coe_advising_note.id, expected_status_code=401)

    def test_user_without_advising_data_access(self, client, fake_auth, mock_coe_advising_note):
        """Denies access to a user who cannot access notes and appointments."""
        fake_auth.login(coe_advisor_no_advising_data_uid)
        _api_note_by_id(client=client, note_id=mock_coe_advising_note.id, expected_status_code=401)

    def test_limited_access_to_private_note(self, client, fake_auth, mock_private_advising_note):
        fake_auth.login(coe_advisor_uid)
        api_json = _api_note_by_id(client=client, note_id=mock_private_advising_note.id)
        assert 'Private Idaho' in api_json['subject']
        assert api_json['author']
        assert api_json['body'] is None

    def test_full_access_to_private_note(self, client, fake_auth, mock_private_advising_note):
        fake_auth.login(ce3_advisor_uid)
        api_json = _api_note_by_id(client=client, note_id=mock_private_advising_note.id)
        assert 'Private Idaho' in api_json['subject']
        assert 'potato' in api_json['body']

    def test_peer_advising_note_author_flag(self, client, fake_auth, mock_navcal_peer_advising_note_with_comments):
        """Peer advising notes and comments say whether the author is a peer advisor in the note's department."""
        fake_auth.login(ce3_navcal_peer_advisor_manager_uid)
        api_json = _api_note_by_id(client=client, note_id=mock_navcal_peer_advising_note_with_comments.id)
        assert api_json['author']['isPeerAdvisorInDepartment'] is True
        flags_by_author_uid = {c['author']['uid']: c['author'].get('isPeerAdvisorInDepartment') for c in api_json['comments']}
        # Peer advisors in NAVCAL
        assert flags_by_author_uid[ce3_navcal_peer_advisor_uid] is True
        # The NAVCAL manager, and a manager whose comment belongs to another peer department
        assert flags_by_author_uid[ce3_navcal_peer_advisor_manager_uid] is False
        assert flags_by_author_uid[coe_advisor_uid] is False
        # A comment outside peer advising carries no flag.
        assert flags_by_author_uid[l_s_major_advisor_uid] is None

    def test_get_note_by_id(self, client, fake_auth, mock_coe_advising_note):
        """Returns note in JSON compatible with BOA front-end."""
        fake_auth.login(admin_uid)
        note = _api_note_by_id(client=client, note_id=mock_coe_advising_note.id)
        assert note
        assert 'id' in note
        assert note['type'] == 'note'
        assert note['body'] == note['body']
        assert note['read'] is False
        # Mark as read and re-test
        NoteRead.find_or_create(AuthorizedUser.get_id_per_uid(admin_uid), [note['id']])
        assert _api_note_by_id(client=client, note_id=mock_coe_advising_note.id)['read'] is True

    def test_restrictions_on_draft_note(self, client, fake_auth, mock_note_draft):
        expectations = {
            admin_uid: 200,
            asc_advisor_uid: 404,
            mock_note_draft.author_uid: 200,
        }
        for uid in expectations:
            fake_auth.login(uid)
            expectation = expectations[uid]
            _api_note_by_id(
                client=client,
                expected_status_code=expectation,
                failure_message=f"UID {uid} should {'NOT' if expectation else ''} have access to draft note.'",
                note_id=mock_note_draft.id,
            )
            logout_user()


class TestCreateNote:

    def test_not_authenticated(self, client):
        """Returns 401 if not authenticated."""
        assert _api_update_note(
            client=client,
            expected_status_code=401,
            note_id=1,
            sids=[coe_student['sid']],
            subject='Authorization is overrated.',
        )

    def test_admin_user_is_not_authorized(self, client, fake_auth, mock_note_draft):
        """Returns 404 if user is an admin."""
        fake_auth.login(admin_uid)
        assert _api_update_note(
            client=client,
            expected_status_code=404,
            note_id=mock_note_draft.id,
            sids=[coe_student['sid']],
            subject=mock_note_draft.subject,
        )

    def test_unauthorized_private_note(self, client, fake_auth, mock_note_draft):
        """Non-CE3 advisor cannot create a private note."""
        fake_auth.login(mock_note_draft.author_uid)
        assert 'ZCEEE' not in mock_note_draft.author_dept_codes
        _api_update_note(
            client=client,
            expected_status_code=403,
            is_private=True,
            note_id=mock_note_draft.id,
            sids=[coe_student['sid']],
            subject=mock_note_draft.subject,
        )

    def test_user_without_advising_data_access(self, client, fake_auth):
        """Denies access to a user who cannot access notes and appointments."""
        fake_auth.login(coe_advisor_no_advising_data_uid)
        assert _api_create_draft_note(
            client=client,
            expected_status_code=401,
        )

    def test_create_note(self, client, fake_auth, mock_note_draft):
        """Create a note."""
        fake_auth.login(mock_note_draft.author_uid)
        subject = 'Vicar in a Tutu'
        new_note = _api_update_note(
            body='A scanty bit of a thing with a decorative ring',
            client=client,
            note_id=mock_note_draft.id,
            sids=[coe_student['sid']],
            subject=subject,
        )
        note_id = new_note.get('id')
        assert new_note['read'] is True
        assert isinstance(note_id, int)
        assert note_id > 0
        assert new_note['author']['uid'] == mock_note_draft.author_uid
        assert 'name' in new_note['author']
        assert new_note['author']['role']
        assert len(new_note['author']['departments'])
        assert new_note['updatedAt'] is None
        # Get notes per SID and compare
        notes = _get_student_notifications(client, coe_student['uid'])['note']
        match = next((n for n in notes if n['id'] == note_id), None)
        assert match
        assert match['subject'] == subject

    def test_create_private_note(self, client, fake_auth):
        """CE3 advisor can create a private note."""
        fake_auth.login(ce3_advisor_uid)
        draft_note = _api_create_draft_note(client=client)
        topics = ['Topic for notes, 2', 'Topic for notes, 6']
        note = _api_update_note(
            body='Somebody went under a dock and there they saw a rock.',
            client=client,
            is_private=True,
            note_id=draft_note['id'],
            sids=[coe_student['sid']],
            subject='Rock Lobster',
            topics=topics,
        )
        assert note['isPrivate'] is True
        assert 'rock' in note['body']
        assert set(note['topics']) == set(topics)

    def test_create_note_prefers_ldap_dept_affiliation_and_title(self, client, fake_auth):
        fake_auth.login(l_s_major_advisor_uid)
        draft_note = _api_create_draft_note(client=client)
        new_note = _api_update_note(
            body='Keats and Yeats are on your side',
            client=client,
            note_id=draft_note['id'],
            sids=[coe_student['sid']],
            subject='A dreaded sunny day',
        )
        assert new_note['author']['departments'][0]['deptName'] == 'Department of English'
        assert new_note['author']['role'] == 'Harmless Drudge'

    def test_updated_date_is_none_when_note_create(self, client, fake_auth):
        """Create a note and expect none updated_at."""
        fake_auth.login(coe_advisor_uid)
        draft_note = _api_create_draft_note(client=client, sid=coe_student['sid'])
        assert draft_note['createdAt'] is not None
        assert draft_note['updatedAt'] is None

    def test_create_note_with_topics(self, client, fake_auth):
        """Create a note with topics."""
        fake_auth.login(coe_advisor_uid)
        draft_note = _api_create_draft_note(client=client)
        note = _api_update_note(
            body='Facilitate value-added initiatives',
            client=client,
            note_id=draft_note['id'],
            sids=[coe_student['sid']],
            subject='Incubate transparent web services',
            topics=['Shadrach', 'Meshach', 'Abednego'],
        )
        assert len(note.get('topics')) == 3
        for topic in ('Shadrach', 'Meshach', 'Abednego'):
            assert topic in note.get('topics')
        assert note['createdAt'] is not None
        assert note['updatedAt'] is None

    def test_create_note_with_raw_url_in_body(self, client, fake_auth):
        """Create a note with topics."""
        fake_auth.login(coe_advisor_uid)
        draft_note = _api_create_draft_note(client=client)
        note = _api_update_note(
            body='Get an online degree at send.money.edu university',
            client=client,
            note_id=draft_note['id'],
            sids=[coe_student['sid']],
            subject='Get rich quick',
        )
        expected_body = 'Get an online degree at <a href="http://send.money.edu" target="_blank">send.money.edu</a> university'
        assert note.get('body') == expected_body

    def test_create_note_with_attachments(self, app, client, fake_auth, mock_note_template):
        """Create a note, with two attachments."""
        fake_auth.login(coe_advisor_uid)
        _give_template_to_user(mock_note_template, coe_advisor_uid)
        draft_note = _api_create_draft_note(client=client)
        base_dir = app.config['BASE_DIR']

        note_id = draft_note['id']
        _api_update_note(
            body='I come correct',
            client=client,
            note_id=note_id,
            sids=[coe_student['sid']],
            subject='I come with attachments',
            template_attachment_ids=list(map(lambda a: a.id, mock_note_template.attachments)),
        )
        note = _api_note_attachments_upload(
            app=app,
            attachments=[
                f'{base_dir}/fixtures/mock_advising_note_attachment_1.txt',
                f'{base_dir}/fixtures/mock_advising_note_attachment_2.txt',
            ],
            client=client,
            note_id=note_id,
        )
        template_attachment_count = len(mock_note_template.attachments)
        assert template_attachment_count
        expected_attachment_count = template_attachment_count + 2
        assert len(note.get('attachments')) == expected_attachment_count

    def test_create_note_with_contact_type(self, client, fake_auth):
        fake_auth.login(coe_advisor_uid)
        draft_note = _api_create_draft_note(client=client)
        note = _api_update_note(
            client=client,
            contact_type='In-person same day',
            note_id=draft_note['id'],
            sids=[coe_student['sid']],
            subject='Career Opportunities',
        )
        assert note['contactType'] == 'In-person same day'

    def test_invalid_contact_type(self, client, fake_auth):
        fake_auth.login(coe_advisor_uid)
        draft_note = _api_create_draft_note(client=client)
        _api_update_note(
            client=client,
            contact_type='Bope',
            expected_status_code=400,
            note_id=draft_note['id'],
            sids=[coe_student['sid']],
            subject='Career Opportunities',
        )

    def test_create_note_with_set_date(self, client, fake_auth):
        fake_auth.login(coe_advisor_uid)
        draft_note = _api_create_draft_note(client=client)
        note = _api_update_note(
            body='Career opportunities, the ones that never knock',
            client=client,
            note_id=draft_note['id'],
            set_date='2021-12-25',
            sids=[coe_student['sid']],
            subject='Career Opportunities',
        )
        assert note['setDate'] == '2021-12-25'

    def test_invalid_set_date(self, client, fake_auth):
        fake_auth.login(coe_advisor_uid)
        draft_note = _api_create_draft_note(client=client)
        _api_update_note(
            body='Every job they offer you is to keep you out the dock',
            client=client,
            expected_status_code=400,
            note_id=draft_note['id'],
            set_date='Bope',
            sids=[coe_student['sid']],
            subject='Career Opportunities',
        )


class TestBatchNoteCreation:

    sids = [
        '960759268', '856024035', '370048698', '709706581', '518777297', '912902626', '466030628', '695508833',
        '729680066', '534614253', '329221239', '882981218', '734373851', '968319871', '824231751', '904338427',
        '849739234', '310798157', '301806363', '352212185', '3456789012', '5678901234', '11667051', '8901234567',
        '3456789012', '11667051',
    ]

    def test_user_without_advising_data_access(self, client, fake_auth):
        """Denies access to a user who cannot access notes and appointments."""
        fake_auth.login(coe_advisor_no_advising_data_uid)
        _api_create_draft_note(client=client, expected_status_code=401)

    def test_batch_note_creation_with_sids(self, app, client, fake_auth, mock_note_template):
        """Batch note creation with list of SIDs."""
        fake_auth.login(coe_advisor_uid)
        base_dir = app.config['BASE_DIR']
        advisor = AuthorizedUser.find_by_uid(coe_advisor_uid)
        subject = f'Elevate Me Later {datetime.now().timestamp()}'

        # Curated group
        curated_group_ids, sids_in_curated_groups = _get_curated_groups_ids_and_sids(advisor)
        # We need at least one curated_group SID that is NOT in the list o' sids above.
        sid_expected_in_curated_group = '7890123456'
        assert sid_expected_in_curated_group in sids_in_curated_groups
        assert sid_expected_in_curated_group not in self.sids
        # Cohort
        cohort_ids, sids_in_cohorts = _get_cohorts_ids_and_sids(advisor)
        # We need at least one cohort SID that is NOT in the list o' sids above.
        expected_sid_in_cohort = '7890123456'
        assert expected_sid_in_cohort not in self.sids
        assert expected_sid_in_cohort in sids_in_cohorts

        _give_template_to_user(mock_note_template, coe_advisor_uid)
        # List above has duplicates - verify that it is de-duped.
        distinct_sids = set(self.sids + sids_in_curated_groups + sids_in_cohorts)
        topics = ['Slanted', 'Enchanted']
        draft_note = _api_create_draft_note(client=client)
        note_id = draft_note['id']
        _api_note_attachments_upload(
            app=app,
            attachments=[
                f'{base_dir}/fixtures/mock_advising_note_attachment_1.txt',
                f'{base_dir}/fixtures/mock_advising_note_attachment_2.txt',
            ],
            client=client,
            note_id=note_id,
        )
        _api_update_note(
            body='Well you greet the tokens and stamps, beneath the fake oil burnin\' lamps',
            client=client,
            cohort_ids=cohort_ids,
            contact_type='Admin',
            curated_group_ids=curated_group_ids,
            note_id=note_id,
            set_date='2022-01-01',
            sids=self.sids,
            subject=subject,
            template_attachment_ids=list(map(lambda a: a.id, mock_note_template.attachments)),
            topics=topics,
        )
        notes = Note.query.filter(Note.subject == subject).all()
        assert len(notes) == len(distinct_sids)
        matching_notes_read = NoteRead.get_notes_read_by_user(viewer_id=advisor.id, note_ids=[str(n.id) for n in notes])
        assert len(notes) == len(matching_notes_read)

        template_attachment_count = len(mock_note_template.attachments)
        assert template_attachment_count
        expected_attachment_count = template_attachment_count + 2

        for sid in distinct_sids:
            note = next((n for n in notes if n.sid == sid), None)
            assert note
            assert note.subject == subject
            assert note.author_uid == advisor.uid
            assert len(note.topics) == 2
            topics = [t.topic for t in note.topics]
            assert 'Slanted' in topics
            assert 'Enchanted' in topics
            assert len(note.attachments) == expected_attachment_count
            assert note.contact_type == 'Admin'
            assert note.set_date == date(2022, 1, 1)


class TestAddNoteComment:

    def test_unauthorized_note_comment(self, client, fake_auth, mock_advising_note):
        """Unauthorized user cannot comment on a note."""
        for uid in [None, coe_advisor_no_advising_data_uid, l_s_director_no_advising_data_uid, ce3_navcal_peer_advisor_uid]:
            if uid:
                fake_auth.login(uid)
            self._api_add_note_comment(
                body='Hack the body!',
                client=client,
                parent_note_id=mock_advising_note.id,
                expected_status_code=401,
            )

    def test_admin_note_comment(self, client, fake_auth, mock_advising_note):
        """Admin user cannot comment on a note."""
        fake_auth.login(admin_uid)
        self._api_add_note_comment(
            body='With great power comes great responsibility.',
            client=client,
            parent_note_id=mock_advising_note.id,
            expected_status_code=401,
        )

    def test_advisor_nonexistent_note_comment(self, client, fake_auth):
        """Advisor with note access cannot comment on a nonexistent note."""
        fake_auth.login(l_s_major_advisor_uid)
        self._api_add_note_comment(
            body='An orphan comment',
            client=client,
            parent_note_id=9999,
            expected_status_code=404,
        )

    def test_advisor_note_comment(self, client, fake_auth, mock_advising_note):
        """Advisor with note access can comment on a note, marking it unread for other users."""
        # Other user reads the note
        fake_auth.login(asc_advisor_uid)
        _api_mark_note_read(client, mock_advising_note.id)

        # This user comments on the note
        fake_auth.login(l_s_major_advisor_uid)
        body = 'A very interesting comment!'
        api_json = self._api_add_note_comment(
            body=body,
            client=client,
            parent_note_id=mock_advising_note.id,
        )
        assert api_json['body'].strip().replace(' ', '') == body.strip().replace(' ', '')
        assert api_json['parentNoteId'] == mock_advising_note.id
        assert api_json['peerAdvisingDepartmentId'] is None
        assert api_json['sid'] == mock_advising_note.sid
        # Comment marked read by its author
        comment_author_id = AuthorizedUser.get_id_per_uid(api_json['author']['uid'])
        notes_read = NoteRead.get_notes_read_by_user(viewer_id=comment_author_id, note_ids=[api_json['id']])
        assert len(notes_read) == 1

        # Note and comment marked unread for other user
        asc_advisor_id = AuthorizedUser.get_id_per_uid(asc_advisor_uid)
        notes_read = NoteRead.get_notes_read_by_user(viewer_id=asc_advisor_id, note_ids=[mock_advising_note.id, api_json['id']])
        assert len(notes_read) == 0

        # Note and comment marked unread for note author
        note_author_id = AuthorizedUser.get_id_per_uid(mock_advising_note.author_uid)
        notes_read = NoteRead.get_notes_read_by_user(viewer_id=note_author_id, note_ids=[mock_advising_note.id, api_json['id']])
        assert len(notes_read) == 0

    def test_advisor_peer_advising_note_comment(self, client, fake_auth, mock_navcal_peer_advising_note):
        """Advisor with note access can comment on a Peer Advising note, marking it unread for other users."""
        # Other user reads the note
        fake_auth.login(l_s_major_advisor_uid)
        _api_mark_note_read(client, mock_navcal_peer_advising_note.id)

        fake_auth.login(asc_advisor_uid)
        body = 'Comment on a NAVCAL peer advising note from an ASC advisor'
        api_json = self._api_add_note_comment(
            body=body,
            client=client,
            parent_note_id=mock_navcal_peer_advising_note.id,
        )
        assert api_json['body'].strip().replace(' ', '') == body.strip().replace(' ', '')
        assert api_json['parentNoteId'] == mock_navcal_peer_advising_note.id
        assert api_json['peerAdvisingDepartmentId'] is None
        assert api_json['sid'] == mock_navcal_peer_advising_note.sid
        # Comment marked read by its author
        comment_author_id = AuthorizedUser.get_id_per_uid(api_json['author']['uid'])
        notes_read = NoteRead.get_notes_read_by_user(viewer_id=comment_author_id, note_ids=[api_json['id']])
        assert len(notes_read) == 1

        # Note and comment marked unread for other user
        l_s_advisor_id = AuthorizedUser.get_id_per_uid(l_s_major_advisor_uid)
        notes_read = NoteRead.get_notes_read_by_user(viewer_id=l_s_advisor_id, note_ids=[mock_navcal_peer_advising_note.id, api_json['id']])
        assert len(notes_read) == 0

        # Note and comment marked unread for note author
        note_author_id = AuthorizedUser.get_id_per_uid(mock_navcal_peer_advising_note.author_uid)
        notes_read = NoteRead.get_notes_read_by_user(viewer_id=note_author_id, note_ids=[mock_navcal_peer_advising_note.id, api_json['id']])
        assert len(notes_read) == 0

    def test_pam_peer_advising_note_comment(self, client, fake_auth, mock_navcal_peer_advising_note):
        """Peer Advising Manager can comment on a Peer Advising note from the same department."""
        body = 'Comment on a NAVCAL peer advising note from a NAVCAL peer advising manager'
        navcal_department = PeerAdvisingDepartment.get_department_by_name('NAVCAL')
        fake_auth.login(ce3_navcal_peer_advisor_manager_uid)
        api_json = self._api_add_note_comment(
            body=body,
            client=client,
            parent_note_id=mock_navcal_peer_advising_note.id,
        )
        assert api_json['body'].strip().replace(' ', '') == body.strip().replace(' ', '')
        assert api_json['parentNoteId'] == mock_navcal_peer_advising_note.id
        assert api_json['peerAdvisingDepartmentId'] == navcal_department.id
        assert api_json['sid'] == mock_navcal_peer_advising_note.sid

    def test_pam_cross_dept_peer_advising_note_comment(self, client, fake_auth, mock_navcal_peer_advising_note):
        """Peer Advising Manager can comment on a Peer Advising note from a different department."""
        body = 'Comment on a Mechanical Engineering peer advising note from an EOP peer advising manager'
        eop_department = PeerAdvisingDepartment.get_department_by_name('Educational Opportunity Program')
        fake_auth.login(eop_peer_advisor_manager_uid)
        api_json = self._api_add_note_comment(
            body=body,
            client=client,
            parent_note_id=mock_navcal_peer_advising_note.id,
        )
        assert api_json['body'].strip().replace(' ', '') == body.strip().replace(' ', '')
        assert api_json['parentNoteId'] == mock_navcal_peer_advising_note.id
        assert api_json['peerAdvisingDepartmentId'] == eop_department.id
        assert api_json['sid'] == mock_navcal_peer_advising_note.sid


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
            'attachments': attachments,
        }
        response = client.post(
            '/api/note/add_comment',
            buffered=True,
            content_type='multipart/form-data',
            data=data,
        )
        assert response.status_code == expected_status_code
        return response.json


class TestEditNoteComment:

    def test_unauthorized_note_comment(self, client, fake_auth, mock_advising_note_with_comments):
        """Unauthorized user cannot edit a note comment."""
        comments = Note.get_note_comments_by_parent_ids([mock_advising_note_with_comments.id])
        for uid in [None, coe_advisor_no_advising_data_uid, l_s_director_no_advising_data_uid, ce3_navcal_peer_advisor_uid]:
            if uid:
                fake_auth.login(uid)
            self._api_edit_note_comment(
                body='Hack the body!',
                client=client,
                comment_id=comments[0].id,
                parent_note_id=mock_advising_note_with_comments.id,
                expected_status_code=401,
            )

    def test_admin_note_comment(self, client, fake_auth, mock_advising_note_with_comments):
        """Admin user cannot edit a note comment."""
        comments = Note.get_note_comments_by_parent_ids([mock_advising_note_with_comments.id])
        fake_auth.login(admin_uid)
        self._api_edit_note_comment(
            body='With great power comes great responsibility.',
            client=client,
            comment_id=comments[0].id,
            parent_note_id=mock_advising_note_with_comments.id,
            expected_status_code=404,
        )

    def test_advisor_nonexistent_note_comment(self, client, fake_auth, mock_advising_note_with_comments):
        """Advisor with note access cannot edit nonexistent comment."""
        fake_auth.login(l_s_major_advisor_uid)
        self._api_edit_note_comment(
            body='An orphan comment',
            client=client,
            comment_id=9999,
            parent_note_id=mock_advising_note_with_comments.id,
            expected_status_code=404,
        )

    def test_advisor_note_comment(self, client, fake_auth, mock_advising_note_with_comments):
        """Advisor with note access can edit their own note comment, marking it unread for other users."""
        # Other user reads the note
        fake_auth.login(asc_advisor_uid)
        _api_mark_note_read(client, mock_advising_note_with_comments.id)

        # Comment author edits their comment
        fake_auth.login(ce3_advisor_uid)
        comments = Note.get_note_comments_by_parent_ids([mock_advising_note_with_comments.id])
        comment = next((c for c in comments if c.author_uid == ce3_advisor_uid), None)
        body = 'A very interesting edit to this comment!'
        api_json = self._api_edit_note_comment(
            body=body,
            client=client,
            comment_id=comment.id,
            parent_note_id=mock_advising_note_with_comments.id,
        )
        assert api_json['body'].strip().replace(' ', '') == body.strip().replace(' ', '')
        assert api_json['parentNoteId'] == mock_advising_note_with_comments.id
        assert api_json['peerAdvisingDepartmentId'] is None
        assert api_json['sid'] == mock_advising_note_with_comments.sid
        assert api_json['updatedAt']
        assert api_json['createdAt'] != api_json['updatedAt']
        # Comment marked read by its author
        comment_author_id = AuthorizedUser.get_id_per_uid(api_json['author']['uid'])
        notes_read = NoteRead.get_notes_read_by_user(viewer_id=comment_author_id, note_ids=[api_json['id']])
        assert len(notes_read) == 1

        # Note and comment marked unread for other user
        asc_advisor_id = AuthorizedUser.get_id_per_uid(asc_advisor_uid)
        notes_read = NoteRead.get_notes_read_by_user(viewer_id=asc_advisor_id, note_ids=[mock_advising_note_with_comments.id, api_json['id']])
        assert len(notes_read) == 0

        # Note and comment marked unread for note author
        note_author_id = AuthorizedUser.get_id_per_uid(mock_advising_note_with_comments.author_uid)
        notes_read = NoteRead.get_notes_read_by_user(viewer_id=note_author_id, note_ids=[mock_advising_note_with_comments.id, api_json['id']])
        assert len(notes_read) == 0

    def test_advisor_peer_advising_note_comment(self, client, fake_auth, mock_navcal_peer_advising_note_with_comments):
        """Advisor with note access can edit their own comment on a Peer Advising note, marking it unread for other users."""
        # Other user reads the note
        fake_auth.login(asc_advisor_uid)
        _api_mark_note_read(client, mock_navcal_peer_advising_note_with_comments.id)

        fake_auth.login(l_s_major_advisor_uid)
        comments = Note.get_note_comments_by_parent_ids([mock_navcal_peer_advising_note_with_comments.id])
        comment = next((c for c in comments if c.author_uid == l_s_major_advisor_uid), None)
        body = 'Edited comment on a NAVCAL peer advising note from an CE3 advisor'
        api_json = self._api_edit_note_comment(
            body=body,
            client=client,
            comment_id=comment.id,
            parent_note_id=mock_navcal_peer_advising_note_with_comments.id,
        )
        assert api_json['body'].strip().replace(' ', '') == body.strip().replace(' ', '')
        assert api_json['parentNoteId'] == mock_navcal_peer_advising_note_with_comments.id
        assert api_json['peerAdvisingDepartmentId'] is None
        assert api_json['sid'] == mock_navcal_peer_advising_note_with_comments.sid
        assert api_json['updatedAt']
        assert api_json['createdAt'] != api_json['updatedAt']
        # Comment marked read by its author
        comment_author_id = AuthorizedUser.get_id_per_uid(api_json['author']['uid'])
        notes_read = NoteRead.get_notes_read_by_user(viewer_id=comment_author_id, note_ids=[api_json['id']])
        assert len(notes_read) == 1

        # Note and comment marked unread for other user
        asc_advisor_id = AuthorizedUser.get_id_per_uid(asc_advisor_uid)
        notes_read = NoteRead.get_notes_read_by_user(
            viewer_id=asc_advisor_id,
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

    def test_pam_peer_advising_note_comment(self, client, fake_auth, mock_navcal_peer_advising_note_with_comments):
        """Peer Advising Manager can edit their own comment on a Peer Advising note from the same department."""
        navcal_department = PeerAdvisingDepartment.get_department_by_name('NAVCAL')

        fake_auth.login(ce3_navcal_peer_advisor_manager_uid)
        comments = Note.get_note_comments_by_parent_ids([mock_navcal_peer_advising_note_with_comments.id])
        comment = next((c for c in comments if c.author_uid == ce3_navcal_peer_advisor_manager_uid), None)
        body = 'Edited comment on a NAVCAL peer advising note from a NAVCAL peer advising manager'
        api_json = self._api_edit_note_comment(
            body=body,
            client=client,
            comment_id=comment.id,
            parent_note_id=mock_navcal_peer_advising_note_with_comments.id,
        )
        assert api_json['body'].strip().replace(' ', '') == body.strip().replace(' ', '')
        assert api_json['parentNoteId'] == mock_navcal_peer_advising_note_with_comments.id
        assert api_json['peerAdvisingDepartmentId'] == navcal_department.id
        assert api_json['sid'] == mock_navcal_peer_advising_note_with_comments.sid
        assert api_json['updatedAt']
        assert api_json['createdAt'] != api_json['updatedAt']

    def test_pam_cross_dept_peer_advising_note_comment(self, client, fake_auth, mock_navcal_peer_advising_note_with_comments):
        """Peer Advising Manager can edit their own comment on a Peer Advising note from a different department."""
        department = PeerAdvisingDepartment.get_department_by_name('Mechanical Engineering')

        fake_auth.login(coe_advisor_uid)
        comments = Note.get_note_comments_by_parent_ids([mock_navcal_peer_advising_note_with_comments.id])
        comment = next((c for c in comments if c.author_uid == coe_advisor_uid), None)
        body = 'Edited comment on a NAVCAL peer advising note from a Mechanical Engineering peer advising manager'
        api_json = self._api_edit_note_comment(
            body=body,
            client=client,
            comment_id=comment.id,
            parent_note_id=mock_navcal_peer_advising_note_with_comments.id,
        )
        assert api_json['body'].strip().replace(' ', '') == body.strip().replace(' ', '')
        assert api_json['parentNoteId'] == mock_navcal_peer_advising_note_with_comments.id
        assert api_json['peerAdvisingDepartmentId'] == department.id
        assert api_json['sid'] == mock_navcal_peer_advising_note_with_comments.sid
        assert api_json['updatedAt']
        assert api_json['createdAt'] != api_json['updatedAt']

    def test_pam_cannot_edit_other_pam_comment(self, client, fake_auth, mock_navcal_peer_advising_note_with_comments):
        """Peer Advising Manager cannot edit another Peer Advising Manager's comment, even in the same department."""
        fake_auth.login(ce3_navcal_peer_advisor_manager_2_uid)
        comments = Note.get_note_comments_by_parent_ids([mock_navcal_peer_advising_note_with_comments.id])
        comment = next((c for c in comments if c.author_uid == ce3_navcal_peer_advisor_manager_uid), None)
        self._api_edit_note_comment(
            body='An edit to a fellow manager\'s comment',
            client=client,
            comment_id=comment.id,
            parent_note_id=mock_navcal_peer_advising_note_with_comments.id,
            expected_status_code=404,
        )

    def test_pam_can_edit_peer_advisor_comment(self, client, fake_auth, mock_navcal_peer_advising_note_with_comments):
        """Any Peer Advising Manager in the department can edit a peer advisor's comment."""
        fake_auth.login(ce3_navcal_peer_advisor_manager_2_uid)
        comments = Note.get_note_comments_by_parent_ids([mock_navcal_peer_advising_note_with_comments.id])
        comment = next((c for c in comments if c.author_uid == ce3_navcal_peer_advisor_uid), None)
        body = 'Edited comment on a peer advisor\'s comment by a second NAVCAL peer advising manager'
        api_json = self._api_edit_note_comment(
            body=body,
            client=client,
            comment_id=comment.id,
            parent_note_id=mock_navcal_peer_advising_note_with_comments.id,
        )
        assert api_json['body'].strip().replace(' ', '') == body.strip().replace(' ', '')
        assert api_json['author']['uid'] == ce3_navcal_peer_advisor_uid


    @classmethod
    def _api_edit_note_comment(
            cls,
            body,
            client,
            comment_id,
            parent_note_id,
            attachments=None,
            expected_status_code=200,
    ):
        data = {
            'id': comment_id,
            'parentNoteId': parent_note_id,
            'body': body,
            'attachments': attachments,
        }
        response = client.post(
            '/api/note/edit_comment',
            buffered=True,
            content_type='multipart/form-data',
            data=data,
        )
        assert response.status_code == expected_status_code
        return response.json


class TestNoteAttachments:

    def test_user_without_advising_data_access(self, app, client, fake_auth):
        """Denies access to a user who cannot access notes and appointments."""
        fake_auth.login(coe_advisor_no_advising_data_uid)
        delete_response = client.delete('/api/notes/1/attachment/1')
        assert delete_response.status_code == 401
        # Verify that access is denied.
        base_dir = app.config['BASE_DIR']
        _api_note_attachments_upload(
            app=app,
            attachments=[f'{base_dir}/fixtures/mock_advising_note_attachment_1.txt'],
            client=client,
            expected_status_code=401,
            note_id=1,
        )

    def test_remove_attachment(self, app, client, fake_auth):
        """Remove an attachment from an existing note."""
        fake_auth.login(coe_advisor_uid)
        base_dir = app.config['BASE_DIR']
        draft_note = _api_create_draft_note(client=client)
        note_id = draft_note['id']
        assert draft_note['updatedAt'] is None
        _api_update_note(
            body='I come correct',
            client=client,
            note_id=note_id,
            sids=[coe_student['sid']],
            subject='I come with attachments',
        )
        note = _api_note_attachments_upload(
            app=app,
            attachments=[
                f'{base_dir}/fixtures/mock_advising_note_attachment_1.txt',
                f'{base_dir}/fixtures/mock_advising_note_attachment_2.txt',
            ],
            client=client,
            note_id=note_id,
        )
        id_to_delete = note['attachments'][0]['id']
        id_to_keep = note['attachments'][1]['id']

        delete_response = client.delete(f'/api/notes/{note_id}/attachment/{id_to_delete}')
        assert delete_response.status_code == 200
        assert len(delete_response.json['attachments']) == 1
        assert delete_response.json['attachments'][0]['id'] == id_to_keep

        notes = _get_student_notifications(client, coe_student['uid'])['note']
        match = next((n for n in notes if n['id'] == note_id), None)
        assert len(match.get('attachments')) == 1
        assert match['attachments'][0]['id'] == id_to_keep

    def test_add_attachment(self, app, client, fake_auth):
        """Add an attachment to an existing note."""
        fake_auth.login(coe_advisor_uid)
        base_dir = app.config['BASE_DIR']
        draft_note = _api_create_draft_note(client=client)
        note_id = draft_note['id']
        note = _api_update_note(
            body='I travel light',
            client=client,
            note_id=note_id,
            sids=[coe_student['sid']],
            subject='No attachments yet',
        )
        assert note['updatedAt'] is None
        note = _api_note_attachments_upload(
            app=app,
            attachments=[f'{base_dir}/fixtures/mock_advising_note_attachment_1.txt'],
            client=client,
            note_id=note_id,
        )
        assert len(note['attachments']) == 1
        assert note['attachments'][0]['filename'] == 'mock_advising_note_attachment_1.txt'
        assert note['updatedAt'] is not None

    def test_add_attachments(self, app, client, fake_auth):
        """Add multiple attachments to an existing note."""
        fake_auth.login(coe_advisor_uid)
        base_dir = app.config['BASE_DIR']
        draft_note = _api_create_draft_note(client=client)
        note_id = draft_note['id']
        note = _api_update_note(
            body='I travel light',
            client=client,
            note_id=note_id,
            sids=[coe_student['sid']],
            subject='No attachments yet',
        )
        assert note['updatedAt'] is None
        note = _api_note_attachments_upload(
            app=app,
            attachments=[
                f'{base_dir}/fixtures/mock_advising_note_attachment_1.txt',
                f'{base_dir}/fixtures/mock_advising_note_attachment_2.txt',
            ],
            client=client,
            note_id=note_id,
        )
        assert len(note['attachments']) == 2
        assert note['attachments'][0]['filename'] == 'mock_advising_note_attachment_1.txt'
        assert note['attachments'][1]['filename'] == 'mock_advising_note_attachment_2.txt'
        assert note['updatedAt'] is not None

    def test_add_attachment_disallowed_file_type(self, app, client, fake_auth):
        """Rejects an attachment with a file type not on the allowed list."""
        fake_auth.login(coe_advisor_uid)
        draft_note = _api_create_draft_note(client=client)
        note_id = draft_note['id']
        with mock_advising_note_s3_bucket(app):
            response = client.post(
                f'/api/notes/{note_id}/attachments',
                buffered=True,
                content_type='multipart/form-data',
                data={'attachment[0]': (BytesIO(b'PK'), 'selecting_undergrad_minors.zip')},
            )
        assert response.status_code == 400
        assert '.zip file attachment not allowed' in response.json['message']
        assert not Note.find_by_id(note_id).attachments

    def test_add_attachment_disallowed_file_type_in_batch(self, app, client, fake_auth):
        """Rejects the whole upload if any one attachment has a disallowed file type."""
        fake_auth.login(coe_advisor_uid)
        base_dir = app.config['BASE_DIR']
        draft_note = _api_create_draft_note(client=client)
        note_id = draft_note['id']
        with mock_advising_note_s3_bucket(app):
            response = client.post(
                f'/api/notes/{note_id}/attachments',
                buffered=True,
                content_type='multipart/form-data',
                data={
                    'attachment[0]': open(f'{base_dir}/fixtures/mock_advising_note_attachment_1.txt', 'rb'),
                    'attachment[1]': (BytesIO(b'MZ'), 'installer.exe'),
                },
            )
        assert response.status_code == 400
        assert not Note.find_by_id(note_id).attachments

    def test_add_attachment_without_extension(self, app, client, fake_auth):
        """Rejects an attachment with no file extension."""
        fake_auth.login(coe_advisor_uid)
        draft_note = _api_create_draft_note(client=client)
        note_id = draft_note['id']
        with mock_advising_note_s3_bucket(app):
            response = client.post(
                f'/api/notes/{note_id}/attachments',
                buffered=True,
                content_type='multipart/form-data',
                data={'attachment[0]': (BytesIO(b'hello'), 'README')},
            )
        assert response.status_code == 400

    def test_add_attachment_uppercase_extension(self, app, client, fake_auth):
        """File type check ignores case."""
        fake_auth.login(coe_advisor_uid)
        draft_note = _api_create_draft_note(client=client)
        note_id = draft_note['id']
        with mock_advising_note_s3_bucket(app):
            response = client.post(
                f'/api/notes/{note_id}/attachments',
                buffered=True,
                content_type='multipart/form-data',
                data={'attachment[0]': (BytesIO(b'%PDF-1.4'), 'HELPFUL_DOCUMENT_01.PDF')},
            )
        assert response.status_code == 200
        assert response.json['attachments'][0]['filename'] == 'HELPFUL_DOCUMENT_01.PDF'


class TestMarkNoteRead:

    def test_mark_read_not_authenticated(self, client):
        """Returns 401 if not authenticated."""
        _api_mark_note_read(client, '11667051-00001', expected_status_code=401)

    def test_user_without_advising_data_access(self, client, fake_auth):
        """Denies access to a user who cannot access notes and appointments."""
        fake_auth.login(coe_advisor_no_advising_data_uid)
        _api_mark_note_read(client, '11667051-00001', expected_status_code=401)

    def test_mark_external_note_read(self, client, fake_auth):
        """Marks legacy notes and eForms as read."""
        fake_auth.login(coe_advisor_uid)
        all_notes_unread = _get_student_notifications(client, 61889)['note']
        assert len(all_notes_unread)
        for note in all_notes_unread:
            assert note['read'] is False

        # SIS notes
        _api_mark_note_read(client, '11667051-00001')
        _api_mark_note_read(client, '11667051-00003')
        # ASC note
        _api_mark_note_read(client, '11667051-139379')
        # Data Science note
        _api_mark_note_read(client, '11667051-20190801112456')
        # E&I note
        _api_mark_note_read(client, '11667051-151620')
        # SIS eForm
        _api_mark_note_read(client, 'eform-10096')

        notifications = _get_student_notifications(client, 61889)
        all_notes_after_read = notifications['note']
        assert len(all_notes_after_read) == 10
        assert all_notes_after_read[0]['id'] == '11667051-00001'
        assert all_notes_after_read[0]['read'] is True
        assert all_notes_after_read[1]['id'] == '11667051-00002'
        assert all_notes_after_read[1]['read'] is False
        assert all_notes_after_read[2]['id'] == '11667051-00003'
        assert all_notes_after_read[2]['read'] is True
        assert all_notes_after_read[3]['id'] == '11667051-00004'
        assert all_notes_after_read[3]['read'] is False
        assert all_notes_after_read[4]['id'] == '11667051-139362'
        assert all_notes_after_read[4]['read'] is False
        assert all_notes_after_read[5]['id'] == '11667051-139379'
        assert all_notes_after_read[5]['read'] is True
        assert all_notes_after_read[6]['id'] == '11667051-20181003051208'
        assert all_notes_after_read[6]['read'] is False
        assert all_notes_after_read[7]['id'] == '11667051-20190801112456'
        assert all_notes_after_read[7]['read'] is True
        assert all_notes_after_read[8]['id'] == '11667051-151620'
        assert all_notes_after_read[8]['read'] is True

        all_eforms_after_read = notifications['eForm']
        assert len(all_eforms_after_read) == 3
        assert all_eforms_after_read[0]['id'] == 'eform-101'
        assert all_eforms_after_read[0]['read'] is False
        assert all_eforms_after_read[1]['id'] == 'eform-10099'
        assert all_eforms_after_read[1]['read'] is False
        assert all_eforms_after_read[2]['id'] == 'eform-10096'
        assert all_eforms_after_read[2]['read'] is True

    def test_mark_boa_note_with_coments_read(self, client, fake_auth, mock_advising_note_with_comments):
        """Marks a BOA note read, as well as each of its comments."""
        fake_auth.login(coe_advisor_uid)
        notes_unread = _get_student_notifications(client, coe_student['uid'])['note']
        assert len(notes_unread)
        for note in notes_unread:
            assert note['read'] is False
            if note['id'] == mock_advising_note_with_comments:
              for comment in note.get['comments']:
                  assert comment['read'] is False

        _api_mark_note_read(client, mock_advising_note_with_comments.id)

        notes = _get_student_notifications(client, coe_student['uid'])['note']
        assert len(notes)
        for note in notes:
            if note['id'] == mock_advising_note_with_comments:
              assert note['read'] is True
              for comment in note.get['comments']:
                  assert comment['read'] is True
            else:
                assert note['read'] is False


class TestUpdateNotes:

    @classmethod
    def _api_note_update(
            cls,
            app,
            body,
            client,
            note_id,
            subject,
            expected_status_code=200,
            contact_type=None,
            is_private=False,
            set_date=None,
            topics=None,
    ):
        with mock_advising_note_s3_bucket(app):
            data = {
                'id': note_id,
                'body': body,
                'isPrivate': is_private,
                'subject': subject,
                'topics': topics,
            }
            if contact_type:
                data['contactType'] = contact_type
            if set_date:
                data['setDate'] = set_date
            response = client.post(
                '/api/notes/update',
                buffered=True,
                content_type='multipart/form-data',
                data=data,
            )
            assert response.status_code == expected_status_code
            return response.json

    def test_note_update_not_authenticated(self, app, client, mock_advising_note):
        """Returns 401 if not authenticated."""
        self._api_note_update(
            app=app,
            body='Hack the body!',
            client=client,
            expected_status_code=401,
            note_id=mock_advising_note.id,
            subject='Hack the subject!',
        )

    def test_unauthorized_note_privacy_change(self, app, client, fake_auth, mock_advising_note):
        """Returns 404 if unauthorized to edit note privacy."""
        fake_auth.login(mock_advising_note.author_uid)
        self._api_note_update(
            app=app,
            body=mock_advising_note.body,
            client=client,
            expected_status_code=403,
            is_private=not mock_advising_note.is_private,
            note_id=mock_advising_note.id,
            subject=mock_advising_note.subject,
        )

    def test_user_without_advising_data_access(self, app, client, fake_auth, mock_coe_advising_note):
        """Denies access to a user who cannot access notes and appointments."""
        fake_auth.login(coe_advisor_no_advising_data_uid)
        assert self._api_note_update(
            app=app,
            body='',
            client=client,
            expected_status_code=401,
            note_id=mock_coe_advising_note.id,
            subject='Change the subject',
        )

    def test_unauthorized_update_note(self, app, client, fake_auth, mock_coe_advising_note):
        """Deny user's attempt to edit someone else's note."""
        original_subject = mock_coe_advising_note.subject
        fake_auth.login(asc_advisor_uid)
        assert self._api_note_update(
            app=app,
            body='Hack someone else\'s body!',
            client=client,
            expected_status_code=404,
            note_id=mock_coe_advising_note.id,
            subject='Hack someone else\'s subject!',
        )
        assert Note.find_by_id(note_id=mock_coe_advising_note.id).subject == original_subject

    def test_update_note_with_raw_url_in_body(self, app, client, fake_auth, mock_coe_advising_note):
        """Updates subject and body of note."""
        # Note is marked read by ASC advisor
        asc_advisor = AuthorizedUser.find_by_uid(asc_advisor_uid)
        NoteRead.find_or_create(viewer_id=asc_advisor.id, note_ids=[str(mock_coe_advising_note.id)])

        # COE advisor updates the note
        fake_auth.login(mock_coe_advising_note.author_uid)
        expected_subject = 'There must have been a plague of them'
        body = '<p>They were <a href="http://www.guzzle.com">www.guzzle.com</a> at <b>https://marsh.mallows.com</b> and <a href="http://www.foxnews.com">FOX news</a></p>'  # noqa: E501
        expected_body = '<p>They were <a href="http://www.guzzle.com">www.guzzle.com</a> at <b><a href="https://marsh.mallows.com" target="_blank">https://marsh.mallows.com</a></b> and <a href="http://www.foxnews.com">FOX news</a></p>'  # noqa: E501
        updated_note_response = self._api_note_update(
            app=app,
            body=body,
            client=client,
            note_id=mock_coe_advising_note.id,
            subject=expected_subject,
        )
        assert updated_note_response['read'] is True
        updated_note = Note.find_by_id(note_id=mock_coe_advising_note.id)
        assert updated_note.subject == expected_subject
        assert updated_note.body == expected_body

        # Note marked unread by ASC advisor
        note_read = NoteRead.get_notes_read_by_user(viewer_id=asc_advisor.id, note_ids=[str(mock_coe_advising_note.id)])
        assert len(note_read) == 0

    def test_update_note_topics(self, app, client, fake_auth, mock_asc_advising_note):
        """Update note topics."""
        # Note is marked read by EOP peer advisor manager
        eop_pam = AuthorizedUser.find_by_uid(eop_peer_advisor_manager_uid)
        NoteRead.find_or_create(viewer_id=eop_pam.id, note_ids=[str(mock_asc_advising_note.id)])

        # ASC advisor updates the note
        fake_auth.login(mock_asc_advising_note.author_uid)
        expected_topics = ['Blinking lights', ' and other revelations']
        api_json = self._api_note_update(
            app=app,
            body=mock_asc_advising_note.body,
            client=client,
            note_id=mock_asc_advising_note.id,
            subject=mock_asc_advising_note.subject,
            topics=expected_topics,
        )
        assert api_json['read'] is True
        assert len(api_json['topics']) == 2
        assert 'Blinking lights' in api_json['topics']
        assert ' and other revelations' in api_json['topics']

        # Note marked unread by EOP peer advisor manager
        note_read = NoteRead.get_notes_read_by_user(viewer_id=eop_pam.id, note_ids=[str(mock_asc_advising_note.id)])
        assert len(note_read) == 0

    def test_remove_note_topics(self, app, client, fake_auth, mock_asc_advising_note):
        """Delete note topics."""
        # Note is marked read by EOP peer advisor manager
        eop_pam = AuthorizedUser.find_by_uid(eop_peer_advisor_manager_uid)
        NoteRead.find_or_create(viewer_id=eop_pam.id, note_ids=[str(mock_asc_advising_note.id)])

        # ASC advisor updates the note
        fake_auth.login(mock_asc_advising_note.author_uid)
        original_topics = mock_asc_advising_note.topics
        assert len(original_topics)
        api_json = self._api_note_update(
            app=app,
            body=mock_asc_advising_note.body,
            client=client,
            note_id=mock_asc_advising_note.id,
            subject=mock_asc_advising_note.subject,
            topics=[],
        )
        assert not api_json['topics']
        # Put those topics back
        api_json = self._api_note_update(
            app=app,
            body=mock_asc_advising_note.body,
            client=client,
            note_id=mock_asc_advising_note.id,
            subject=mock_asc_advising_note.subject,
            topics=[t.topic for t in original_topics],
        )
        assert set(api_json['topics']) == set([t.topic for t in original_topics])

        # Note marked unread by EOP peer advisor manager
        note_read = NoteRead.get_notes_read_by_user(viewer_id=eop_pam.id, note_ids=[str(mock_asc_advising_note.id)])
        assert len(note_read) == 0

    def test_update_note_contact_type(self, app, client, fake_auth, mock_asc_advising_note):
        """Update note contact type."""
        # Note is marked read by CE3 advisor
        ce3_advisor = AuthorizedUser.find_by_uid(ce3_advisor_uid)
        NoteRead.find_or_create(viewer_id=ce3_advisor.id, note_ids=[str(mock_asc_advising_note.id)])

        # ASC advisor updates the note
        fake_auth.login(mock_asc_advising_note.author_uid)
        api_json = self._api_note_update(
            app=app,
            body=mock_asc_advising_note.body,
            client=client,
            note_id=mock_asc_advising_note.id,
            subject=mock_asc_advising_note.subject,
            contact_type='Online same day',
        )
        assert api_json['read'] is True
        assert api_json['contactType'] == 'Online same day'

        # Note marked unread by CE3 advisor
        note_read = NoteRead.get_notes_read_by_user(viewer_id=ce3_advisor.id, note_ids=[str(mock_asc_advising_note.id)])
        assert len(note_read) == 0

    def test_update_note_set_date(self, app, client, fake_auth, mock_asc_advising_note):
        """Update note set date."""
        # Note is marked read by L&S major advisor
        l_s_major_advisor = AuthorizedUser.find_by_uid(l_s_major_advisor_uid)
        NoteRead.find_or_create(viewer_id=l_s_major_advisor.id, note_ids=[str(mock_asc_advising_note.id)])

        # ASC advisor updates the note
        fake_auth.login(mock_asc_advising_note.author_uid)
        api_json = self._api_note_update(
            app=app,
            body=mock_asc_advising_note.body,
            client=client,
            note_id=mock_asc_advising_note.id,
            subject=mock_asc_advising_note.subject,
            set_date='2021-10-31',
        )
        assert api_json['read'] is True
        assert api_json['setDate'] == '2021-10-31'

        # Note marked unread by L&S major advisor
        note_read = NoteRead.get_notes_read_by_user(viewer_id=l_s_major_advisor.id, note_ids=[str(mock_asc_advising_note.id)])
        assert len(note_read) == 0

    def test_peer_advisor_manager(self, app, client, fake_auth):
        """Peer Advisor Manager can update a Peer Advisor's note."""
        # Set up the test by creating a note authored by CE3 Peer Advisor.
        peer_advisor_author_uid = ce3_navcal_peer_advisor_uid
        peer_advisor = AuthorizedUser.find_by_uid(peer_advisor_author_uid)
        # Determine the peer_advising_department_id
        memberships = PeerAdvisingDepartmentMember.find_peer_advising_memberships_by_user_id(authorized_user_id=peer_advisor.id)
        peer_advising_department_id = memberships[0]['peer_advising_department_id']
        assert peer_advising_department_id
        # Create the note
        note = Note.create(
            author_uid=peer_advisor_author_uid,
            author_name='Peer',
            author_role='Advisor',
            author_dept_codes=[],
            sid=coe_student['sid'],
            subject='Subject',
            body='Body',
            peer_advising_department_id=peer_advising_department_id,
        )

        # Note is marked read by COE advisor
        coe_advisor = AuthorizedUser.find_by_uid(coe_advisor_uid)
        NoteRead.find_or_create(viewer_id=coe_advisor.id, note_ids=[str(note.id)])

        # Log in the CE3 Peer Advisor Manager and verify matching peer_advising_department_id.
        user_logged_in = fake_auth.login(ce3_navcal_peer_advisor_manager_uid)
        membership = next((m for m in user_logged_in['departments'][0]['memberships'] if 'peerAdvisingDepartmentId' in m), None)
        assert membership
        assert peer_advising_department_id == membership['peerAdvisingDepartmentId']
        # API call to update note.
        api_json = self._api_note_update(
            app=app,
            body='Updated body',
            client=client,
            note_id=note.id,
            subject='Updated subject',
            contact_type='Online same day',
        )
        assert api_json['body'] == 'Updated body'
        assert api_json['subject'] == 'Updated subject'
        assert api_json['contactType'] == 'Online same day'

        # Note marked unread by COE advisor
        note_read = NoteRead.get_notes_read_by_user(viewer_id=coe_advisor.id, note_ids=[str(note.id)])
        assert len(note_read) == 0


class TestApplyTemplate:

    @classmethod
    def _api_apply_template(
            cls,
            client,
            note_id,
            template_id,
            expected_status_code=200,
    ):
        data = {
            'noteId': note_id,
            'templateId': template_id,
        }
        response = client.post(
            '/api/note/apply_template',
            content_type='application/json',
            data=json.dumps(data),
        )
        assert response.status_code == expected_status_code
        return response.json

    def test_not_authenticated(self, client):
        """Returns 401 if not authenticated."""
        self._api_apply_template(
            client=client,
            expected_status_code=401,
            note_id=1,
            template_id=1,
        )

    def test_unauthorized(self, client, fake_auth, mock_coe_advising_note):
        """Deny user's attempt to edit someone else's note."""
        fake_auth.login(asc_advisor_uid)
        assert self._api_apply_template(
            client=client,
            expected_status_code=404,
            note_id=mock_coe_advising_note.id,
            template_id=1,
        )

    def test_apply_template(self, client, fake_auth, mock_note_template):
        """Update note set date."""
        advisor = AuthorizedUser.find_by_id(mock_note_template.creator_id)
        fake_auth.login(advisor.uid)
        draft_note = _api_create_draft_note(client)
        assert len(draft_note['attachments']) == 0
        # Apply the template
        api_json = self._api_apply_template(
            client=client,
            note_id=draft_note['id'],
            template_id=mock_note_template.id,
        )
        assert api_json['id'] == draft_note['id']
        assert api_json['isDraft'] is True
        assert api_json['subject'] == mock_note_template.subject
        assert api_json['body'] == mock_note_template.body
        # Assert non-zero attachments
        attachment_count = len(mock_note_template.attachments)
        assert attachment_count > 0
        assert len(api_json['attachments']) == attachment_count


class TestDeleteNote:
    """Delete note API."""

    def test_not_authenticated(self, client):
        """You must log in to delete a note."""
        response = client.delete('/api/notes/delete/123')
        assert response.status_code == 401

    def test_user_without_advising_data_access(self, client, fake_auth, mock_coe_advising_note):
        """Denies access to a user who cannot access notes and appointments."""
        fake_auth.login(coe_advisor_no_advising_data_uid)
        response = client.delete(f'/api/notes/delete/{mock_coe_advising_note.id}')
        assert response.status_code == 401
        assert Note.find_by_id(mock_coe_advising_note.id)

    def test_unauthorized(self, client, fake_auth, mock_coe_advising_note):
        """Advisor cannot delete the note of another."""
        fake_auth.login('6446')
        response = client.delete(f'/api/notes/delete/{mock_coe_advising_note.id}')
        assert response.status_code == 403
        assert Note.find_by_id(mock_coe_advising_note.id)

    def test_advisor_cannot_delete(self, client, fake_auth, mock_coe_advising_note):
        """Advisor cannot delete her own note."""
        fake_auth.login(mock_coe_advising_note.author_uid)
        response = client.delete(f'/api/notes/delete/{mock_coe_advising_note.id}')
        assert response.status_code == 403
        assert Note.find_by_id(mock_coe_advising_note.id)

    def test_admin_delete(self, client, fake_auth, mock_coe_advising_note):
        """Admin can delete another user's note."""
        fake_auth.login(admin_uid)
        notes = Note.get_notes_by_sid(sid=mock_coe_advising_note.sid)
        note_id = mock_coe_advising_note.id
        response = client.delete(f'/api/notes/delete/{note_id}')
        assert response.status_code == 200
        assert not Note.find_by_id(note_id)
        assert len(notes) - len(Note.get_notes_by_sid(sid=mock_coe_advising_note.sid)) == 1
        assert not Note.update(
            is_draft=False,
            note_id=note_id,
            sid=mock_coe_advising_note.sid,
            subject='Deleted note cannot be updated',
        )

    def test_delete_note_with_topics(self, client, fake_auth):
        """Delete a note with topics."""
        fake_auth.login(coe_advisor_uid)
        draft_note = _api_create_draft_note(client=client)
        note = _api_update_note(
            body='Conveniently repurpose enterprise-wide action items',
            client=client,
            note_id=draft_note['id'],
            sids=[coe_student['sid']],
            subject='Recontextualize open-source supply-chains',
            topics=['strategic interfaces'],
        )
        # Log in as Admin and delete the note
        fake_auth.login(admin_uid)
        note_id = note.get('id')
        response = client.delete(f'/api/notes/delete/{note_id}')
        assert response.status_code == 200

    def test_delete_note_with_attachments(self, app, client, fake_auth):
        """Delete a note with two attachments."""
        fake_auth.login(coe_advisor_uid)
        base_dir = app.config['BASE_DIR']
        draft_note = _api_create_draft_note(client=client)
        note_id = draft_note['id']
        note = _api_update_note(
            body='Then my little dog Lassie, she sailed off to the moon',
            client=client,
            note_id=note_id,
            sids=[coe_student['sid']],
            subject='My little dog Lassie packed her bags and went out on to the porch',
        )
        note = _api_note_attachments_upload(
            app=app,
            attachments=[
                f'{base_dir}/fixtures/mock_advising_note_attachment_1.txt',
                f'{base_dir}/fixtures/mock_advising_note_attachment_2.txt',
            ],
            client=client,
            note_id=note_id,
        )
        attachment_ids = [a['id'] for a in note.get('attachments')]
        assert len(attachment_ids) == 2
        assert NoteAttachment.find_by_id(attachment_ids[0])
        assert NoteAttachment.find_by_id(attachment_ids[1])

        # Log in as Admin and delete the note
        fake_auth.login(admin_uid)
        note_id = note['id']
        response = client.delete(f'/api/notes/delete/{note_id}')
        assert response.status_code == 200
        assert not NoteAttachment.find_by_id(attachment_ids[0])
        assert not NoteAttachment.find_by_id(attachment_ids[1])


class TestStreamNoteAttachments:

    def test_not_authenticated(self, client):
        """Returns 401 if not authenticated."""
        assert client.get('/api/notes/attachment/9000000000_00002_1.pdf').status_code == 401

    def test_user_without_advising_data_access(self, app, client, fake_auth):
        """Denies access to a user who cannot access notes and appointments."""
        with mock_sis_note_attachment(app):
            fake_auth.login(coe_advisor_no_advising_data_uid)
            assert client.get('/api/notes/attachment/9000000000_00002_1.pdf').status_code == 401

    def test_unauthorized_request_for_private_note(self, client, mock_private_advising_note, fake_auth):
        """Denies access to a user who cannot access notes and appointments."""
        fake_auth.login(coe_advisor_uid)
        attachments = mock_private_advising_note.attachments
        assert attachments
        assert client.get(f'/api/notes/attachment/{attachments[0].id}').status_code == 404

    def test_authorized_request_for_private_note(self, client, mock_private_advising_note, fake_auth):
        """Denies access to a user who cannot access notes and appointments."""
        fake_auth.login(ce3_advisor_uid)
        attachments = mock_private_advising_note.attachments
        assert attachments
        assert client.get(f'/api/notes/attachment/{attachments[0].id}').status_code == 200

    def test_eop_note_sans_attachment(self, app, client, fake_auth):
        with mock_eop_note_attachment(app):
            fake_auth.login(ce3_advisor_uid)
            response = client.get('/api/notes/attachment/eop_advising_note_100')
            assert response.status_code == 404

    def test_stream_private_eop_note_attachment_unauthorized(self, app, client, fake_auth):
        with mock_eop_note_attachment(app):
            fake_auth.login(coe_advisor_uid)
            response = client.get('/api/notes/attachment/eop_advising_note_101')
            assert response.status_code == 404

    def test_stream_private_eop_note_attachment(self, app, client, fake_auth):
        with mock_eop_note_attachment(app):
            fake_auth.login(ce3_advisor_uid)
            response = client.get('/api/notes/attachment/eop_advising_note_101')
            assert response.status_code == 200
            assert response.headers['Content-Type'] == 'application/octet-stream'
            assert response.headers['Content-Disposition'] == f"attachment; filename*=UTF-8''{quote('i am attached.txt')}"
            assert response.data == b"A wizard's job is to vex chumps quickly in fog."

    def test_stream_sis_attachment(self, app, client, fake_auth):
        with mock_sis_note_attachment(app):
            fake_auth.login(coe_advisor_uid)
            response = client.get('/api/notes/attachment/9000000000_00002_1.pdf')
            assert response.status_code == 200
            assert response.headers['Content-Type'] == 'application/octet-stream'
            assert response.headers['Content-Disposition'] == "attachment; filename*=UTF-8''dog_eaten_homework.pdf"
            assert response.data == b'When in the course of human events, it becomes necessarf arf woof woof woof'

    def test_stream_attachment_reports_missing_files_not_found(self, app, client, fake_auth):
        with mock_sis_note_attachment(app):
            fake_auth.login(asc_advisor_uid)
            response = client.get('/api/notes/attachment/h0ax.lol')
            assert response.status_code == 404
            assert response.data == b'Sorry, attachment not available.'


class TestStreamNotesZip:

    def test_not_authenticated(self, client):
        """Returns 401 if not authenticated."""
        assert client.get('/api/notes/9000000000/download').status_code == 401

    def test_not_authorized(self, client, fake_auth):
        """Returns 401 if not admin or director."""
        fake_auth.login(coe_advisor_uid)
        assert client.get('/api/notes/9000000000/download').status_code == 401

    def test_director_without_advising_data_access(self, client, fake_auth):
        """Denies access to a director who cannot access notes and appointments."""
        fake_auth.login(l_s_director_no_advising_data_uid)
        assert client.get('/api/notes/9000000000/download').status_code == 401

    def test_not_found(self, client, fake_auth):
        """Returns 404 if SID not found."""
        fake_auth.login(admin_uid)
        assert client.get('/api/notes/9999999999/download').status_code == 404

    def _assert_zip_download(self, app, client):
        today = localize_datetime(utc_now()).strftime('%Y%m%d')
        with mock_sis_note_attachment(app):
            response = client.get('/api/notes/9000000000/download')
            assert response.status_code == 200
            assert response.headers['Content-Type'] == 'application/zip'
            assert response.headers['Content-Disposition'] == f'attachment; filename=advising_notes_wolfgang_pauli-o%27rourke_{today}.zip'
            assert response.data

    def test_authorizes_director(self, app, client, fake_auth):
        fake_auth.login(l_s_director_uid)
        self._assert_zip_download(app, client)

    def test_authorizes_admin(self, app, client, fake_auth):
        fake_auth.login(admin_uid)
        self._assert_zip_download(app, client)


def _get_student_notifications(client, uid):
    response = client.get(f'/api/student/by_uid/{uid}')
    assert response.status_code == 200
    return response.json['notifications']


def _api_create_draft_note(client, expected_status_code=200, sid=None):
    response = client.post(
        '/api/note/create_draft',
        content_type='application/json',
        data=json.dumps({'sid': sid}),
    )
    assert response.status_code == expected_status_code
    return response.json


def _give_template_to_user(note_template, uid):
    # A note can only draw on its author's own template attachments, so make the logged-in advisor the template's creator.
    note_template.creator_id = AuthorizedUser.get_id_per_uid(uid)
    std_commit(allow_test_environment=True)


def _api_update_note(
        client,
        note_id,
        subject,
        body=None,
        cohort_ids=None,
        curated_group_ids=None,
        expected_status_code=200,
        contact_type=None,
        is_private=False,
        set_date=None,
        sids=None,
        template_attachment_ids=(),
        topics=None,
):
    data = {
        'body': body,
        'cohortIds': cohort_ids or [],
        'curatedGroupIds': curated_group_ids or [],
        'id': note_id,
        'isBatchMode': sids and len(sids) > 1,
        'isPrivate': is_private,
        'sids': sids or [],
        'subject': subject,
        'templateAttachmentIds': template_attachment_ids or [],
        'topics': topics or [],
    }
    if contact_type:
        data['contactType'] = contact_type
    if set_date:
        data['setDate'] = set_date
    response = client.post(
        '/api/notes/update',
        buffered=True,
        content_type='multipart/form-data',
        data=data,
    )
    assert response.status_code == expected_status_code
    return response.json


def _get_curated_groups_ids_and_sids(advisor):
    sids = []
    curated_group_ids = []
    for curated_group in CuratedGroup.get_curated_groups(advisor.id):
        curated_group_ids.append(curated_group.id)
        sids = sids + CuratedGroup.get_all_sids(curated_group.id)
    return curated_group_ids, sids


def _get_cohorts_ids_and_sids(advisor):
    cohort_ids = [c['id'] for c in all_cohorts_owned_by(advisor.uid)]
    sids = []
    for cohort_id in cohort_ids:
        sids = sids + CohortFilter.get_sids(cohort_id)
    return cohort_ids, sids


def _api_note_by_id(client, note_id, expected_status_code=200, failure_message=None):
    response = client.get(f'/api/note/{note_id}')
    assert response.status_code == expected_status_code, failure_message
    return response.json


def _api_note_attachments_upload(
    app,
    attachments,
    client,
    note_id,
    expected_status_code=200,
):
    with mock_advising_note_s3_bucket(app):
        data = {}
        for index, path in enumerate(attachments):
            data[f'attachment[{index}]'] = open(path, 'rb')
        response = client.post(
            f'/api/notes/{note_id}/attachments',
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
