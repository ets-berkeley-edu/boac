"""
Copyright ©2026. The Regents of the University of California (Regents). All Rights Reserved.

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

import pytest
import simplejson as json

from boac import db
from boac.models.authorized_user import AuthorizedUser
from boac.models.comment import Comment
from boac.models.comment_parent import CommentParent
from boac.models.note import Note
from boac.models.peer_advising_department_member import PeerAdvisingDepartmentMember
from boac.models.user_tag import UserTag
from tests.util import override_config

admin_uid = '2040'
coe_advisor_uid = '1133399'
l_s_advisor_uid = '242881'
# An appointment and an eForm in the fake data loch (fixtures/loch/loch.sql), both for student 11667051.
loch_appointment_id = '11667051-00010'
loch_eform_id = 'eform-10096'
loch_student_sid = '11667051'
peer_advisor_uid = '1563405'
peer_advisor_manager_uid = '3535'
# The per-type unread counts for a user with nothing unread.
NO_UNREAD = {'appointment': 0, 'eForm': 0, 'note': 0}

INVALID_FILTER_QUERIES = ('?readState=foo', '?readState=', '?messageTypes=foo', '?messageTypes=', '?messageTypes=note,foo')


@pytest.fixture
def note(app):
    return _create_note(author_uid=l_s_advisor_uid, author_dept_codes=['QCADV'])


@pytest.fixture
def comment(app):
    return _create_comment(parent_type='appointment', parent_id=loch_appointment_id)


def _create_comment(parent_type, parent_id):
    parent = CommentParent.find_or_create(parent_type=parent_type, parent_id=parent_id)
    return Comment.create(
        comment_parent_id=parent.id,
        author_uid=l_s_advisor_uid,
        author_name='Test Author',
        author_role='Advisor',
        author_dept_codes=['QCADV'],
        body='A comment that tags another advisor.',
    )


def _create_note_comment(parent_note, author_uid=l_s_advisor_uid, body='A comment on the note.'):
    return Note.create(
        author_uid=author_uid,
        author_name='Test Author',
        author_role='Advisor',
        author_dept_codes=['QCADV'],
        body=body,
        sid=parent_note.sid,
        subject=parent_note.subject,
        parent_note_id=parent_note.id,
        peer_advising_department_id=parent_note.peer_advising_department_id,
    )


def _create_note(author_uid, author_dept_codes, peer_advising_department_id=None):
    return Note.create(
        author_uid=author_uid,
        author_name='Test Author',
        author_role='Advisor',
        author_dept_codes=author_dept_codes,
        body='A note that tags an advisor.',
        sid='11667051',
        subject='Tagging test',
        peer_advising_department_id=peer_advising_department_id,
    )


def _peer_advising_department_id(uid):
    memberships = PeerAdvisingDepartmentMember.find_peer_advising_memberships_by_user_id(authorized_user_id=_user_id(uid))
    return memberships[0]['peer_advising_department_id']


def _user_id(uid):
    return AuthorizedUser.get_id_per_uid(uid)


def _archive(user_tag):
    UserTag.update_flags([user_tag.id], user_tag.user_id, archived_by_user=True)


def _tag_ids(groups):
    # Each list item is one note, appointment or eForm, with the user's tags on it newest first.
    return [[t['id'] for t in group['userTags']] for group in groups]


def _create_note_tags(count, archived=False):
    user_id = _user_id(coe_advisor_uid)
    tags = []
    for _ in range(count):
        note = _create_note(author_uid=l_s_advisor_uid, author_dept_codes=['QCADV'])
        tag = UserTag.create(user_id=user_id, object_id=note.id, object_type='note')
        if archived:
            _archive(tag)
        tags.append(tag)
    return list(reversed(tags))


def _create_tags_of_each_type(archived=False):
    # The note is tagged in one of its comments, which still makes the message a note.
    user_id = _user_id(coe_advisor_uid)
    note_comment = _create_note_comment(_create_note(author_uid=l_s_advisor_uid, author_dept_codes=['QCADV']))
    appointment_comment = _create_comment(parent_type='appointment', parent_id=loch_appointment_id)
    eform_comment = _create_comment(parent_type='late_drop_eform', parent_id=loch_eform_id)
    tags = {
        'note': UserTag.create(user_id=user_id, object_id=note_comment.id, object_type='note'),
        'appointment': UserTag.create(user_id=user_id, object_id=appointment_comment.id, object_type='comment'),
        'eForm': UserTag.create(user_id=user_id, object_id=eform_comment.id, object_type='comment'),
    }
    if archived:
        for tag in tags.values():
            _archive(tag)
    return tags


def _mark_read(*user_tags):
    UserTag.update_flags([t.id for t in user_tags], user_tags[0].user_id, read_by_user=True)


@pytest.mark.usefixtures('db_session')
class TestListUserTags:
    """List user tags API."""

    @classmethod
    def _api_list_user_tags(cls, client, query='', expected_status_code=200):
        response = client.get(f'/api/user_tag/list{query}')
        assert response.status_code == expected_status_code
        return response.json

    def test_not_authenticated(self, client):
        """Denies anonymous access."""
        self._api_list_user_tags(client, expected_status_code=401)

    def test_peer_advisor_no_user_tags(self, client, fake_auth):
        """Allows a peer advisor, and returns an empty list when nobody has tagged them."""
        fake_auth.login(peer_advisor_uid)
        assert self._api_list_user_tags(client) == {'notifications': [], 'pageSize': 10, 'totalCount': 0, 'myUnreadMessageCountByType': NO_UNREAD}

    def test_peer_advisor(self, client, fake_auth, note):
        """Returns a peer advisor's tags on their department's peer notes, and nobody else's tags."""
        peer_note = _create_note(
            author_uid=peer_advisor_manager_uid,
            author_dept_codes=['ZCEEE'],
            peer_advising_department_id=_peer_advising_department_id(peer_advisor_uid),
        )
        user_tag = UserTag.create(user_id=_user_id(peer_advisor_uid), object_id=peer_note.id, object_type='note')
        UserTag.create(user_id=_user_id(coe_advisor_uid), object_id=note.id, object_type='note')
        fake_auth.login(peer_advisor_uid)
        notifications = self._api_list_user_tags(client)['notifications']
        assert _tag_ids(notifications) == [[user_tag.id]]
        assert notifications[0]['object']['id'] == peer_note.id
        assert notifications[0]['object']['peerAdvisingDepartmentId'] == peer_note.peer_advising_department_id

    def test_no_user_tags(self, client, fake_auth):
        """Returns an empty list when nobody has tagged the current user."""
        fake_auth.login(coe_advisor_uid)
        assert self._api_list_user_tags(client) == {'notifications': [], 'pageSize': 10, 'totalCount': 0, 'myUnreadMessageCountByType': NO_UNREAD}

    def test_list_user_tags(self, client, fake_auth, note, comment):
        """Returns one item per note, appointment or eForm the current user is tagged in, newest first."""
        user_id = _user_id(coe_advisor_uid)
        note_tag = UserTag.create(user_id=user_id, object_id=note.id, object_type='note')
        comment_tag = UserTag.create(user_id=user_id, object_id=comment.id, object_type='comment')
        fake_auth.login(coe_advisor_uid)
        notifications = self._api_list_user_tags(client)['notifications']
        # Both tags are created in one transaction and share a created_at, so the id tiebreaker sets the order.
        assert _tag_ids(notifications) == [[comment_tag.id], [note_tag.id]]
        # A tag in an appointment comment carries the appointment, with the tagged comment among its comments.
        assert notifications[0]['object']['id'] == loch_appointment_id
        assert notifications[0]['object']['type'] == 'appointment'
        tagged_comment = next(c for c in notifications[0]['object']['comments'] if c['id'] == comment.id)
        assert tagged_comment['author']['uid'] == l_s_advisor_uid
        assert tagged_comment['author']['name'] == 'Test Author'
        assert tagged_comment['body'] == 'A comment that tags another advisor.'
        assert notifications[0]['userTags'] == [comment_tag.to_api_json()]
        assert notifications[0]['createdAt'] == comment_tag.to_api_json()['createdAt']
        assert notifications[0]['readByUser'] is False
        assert notifications[0]['archivedByUser'] is False
        assert notifications[1]['object']['id'] == note.id
        assert notifications[1]['object']['type'] == 'note'
        assert notifications[1]['object']['author']['uid'] == l_s_advisor_uid
        assert notifications[1]['object']['author']['name'] == 'Test Author'
        assert notifications[1]['object']['body'] == 'A note that tags an advisor.'
        assert notifications[1]['object']['comments'] == []
        assert notifications[1]['object']['taggedUsers'] == {}
        assert notifications[1]['userTags'] == [note_tag.to_api_json()]
        assert notifications[1]['readByUser'] is False
        assert notifications[1]['archivedByUser'] is False

    def test_only_my_user_tags(self, client, fake_auth, note):
        """Leaves out tags that belong to other users."""
        UserTag.create(user_id=_user_id(admin_uid), object_id=note.id, object_type='note')
        own_tag = UserTag.create(user_id=_user_id(coe_advisor_uid), object_id=note.id, object_type='note')
        fake_auth.login(coe_advisor_uid)
        assert _tag_ids(self._api_list_user_tags(client)['notifications']) == [[own_tag.id]]

    def test_deleted_user_tags_excluded(self, client, fake_auth, note, comment):
        """Leaves out tags removed from a note or comment."""
        user_id = _user_id(coe_advisor_uid)
        UserTag.create(user_id=user_id, object_id=note.id, object_type='note')
        comment_tag = UserTag.create(user_id=user_id, object_id=comment.id, object_type='comment')
        UserTag.delete(user_id=user_id, object_id=note.id, object_type='note')
        fake_auth.login(coe_advisor_uid)
        assert _tag_ids(self._api_list_user_tags(client)['notifications']) == [[comment_tag.id]]

    def test_archived_user_tags_excluded(self, client, fake_auth, note, comment):
        """Leaves out records whose tags the user has archived."""
        user_id = _user_id(coe_advisor_uid)
        archived_tag = UserTag.create(user_id=user_id, object_id=note.id, object_type='note')
        unarchived_tag = UserTag.create(user_id=user_id, object_id=comment.id, object_type='comment')
        _archive(archived_tag)
        fake_auth.login(coe_advisor_uid)
        notifications = self._api_list_user_tags(client)['notifications']
        assert _tag_ids(notifications) == [[unarchived_tag.id]]
        assert notifications[0]['archivedByUser'] is False

    def test_user_tags_themself(self, client, fake_auth):
        """Lists a tag that a user put on their own note."""
        own_note = _create_note(author_uid=coe_advisor_uid, author_dept_codes=['COENG'])
        user_tag = UserTag.create(user_id=_user_id(coe_advisor_uid), object_id=own_note.id, object_type='note')
        fake_auth.login(coe_advisor_uid)
        notifications = self._api_list_user_tags(client)['notifications']
        assert _tag_ids(notifications) == [[user_tag.id]]
        assert notifications[0]['object']['id'] == own_note.id

    def test_user_tagged_by_another_user(self, client, fake_auth, note):
        """Lists the tag for the tagged user, but not for the author who wrote the tag."""
        user_tag = UserTag.create(user_id=_user_id(coe_advisor_uid), object_id=note.id, object_type='note')
        fake_auth.login(coe_advisor_uid)
        notifications = self._api_list_user_tags(client)['notifications']
        assert _tag_ids(notifications) == [[user_tag.id]]
        assert notifications[0]['userTags'][0]['userId'] == _user_id(coe_advisor_uid)
        fake_auth.login(l_s_advisor_uid)
        assert self._api_list_user_tags(client) == {'notifications': [], 'pageSize': 10, 'totalCount': 0, 'myUnreadMessageCountByType': NO_UNREAD}

    def test_note_with_comments(self, client, fake_auth, note):
        """A tag in a note carries the note with its comments."""
        note_comment = _create_note_comment(note)
        user_tag = UserTag.create(user_id=_user_id(coe_advisor_uid), object_id=note.id, object_type='note')
        fake_auth.login(coe_advisor_uid)
        notification = self._api_list_user_tags(client)['notifications'][0]
        assert _tag_ids([notification]) == [[user_tag.id]]
        assert notification['object']['id'] == note.id
        assert [c['id'] for c in notification['object']['comments']] == [note_comment.id]

    def test_note_comment(self, client, fake_auth, note):
        """A tag in a note comment carries the whole parent note, with all of its comments."""
        first_comment = _create_note_comment(note, body='First comment.')
        second_comment = _create_note_comment(note, body='Second comment, which tags an advisor.')
        UserTag.create(user_id=_user_id(coe_advisor_uid), object_id=second_comment.id, object_type='note')
        fake_auth.login(coe_advisor_uid)
        notification = self._api_list_user_tags(client)['notifications'][0]
        # The tag's objectId still names the tagged comment.
        assert notification['userTags'][0]['objectId'] == second_comment.id
        assert notification['object']['id'] == note.id
        assert [c['id'] for c in notification['object']['comments']] == [first_comment.id, second_comment.id]

    def test_note_and_its_comments_are_one_item(self, client, fake_auth, note):
        """Tags in a note and in its comments come back as one item for the note."""
        user_id = _user_id(coe_advisor_uid)
        first_comment = _create_note_comment(note, body='First comment.')
        second_comment = _create_note_comment(note, body='Second comment.')
        note_tag = UserTag.create(user_id=user_id, object_id=note.id, object_type='note')
        first_tag = UserTag.create(user_id=user_id, object_id=first_comment.id, object_type='note')
        second_tag = UserTag.create(user_id=user_id, object_id=second_comment.id, object_type='note')
        fake_auth.login(coe_advisor_uid)
        api_json = self._api_list_user_tags(client)
        assert _tag_ids(api_json['notifications']) == [[second_tag.id, first_tag.id, note_tag.id]]
        assert api_json['notifications'][0]['object']['id'] == note.id
        assert api_json['totalCount'] == 1

    def test_appointment_comments_are_one_item(self, client, fake_auth, comment):
        """Tags in several comments on one appointment come back as one item for the appointment."""
        user_id = _user_id(coe_advisor_uid)
        other_comment = _create_comment(parent_type='appointment', parent_id=loch_appointment_id)
        first_tag = UserTag.create(user_id=user_id, object_id=comment.id, object_type='comment')
        second_tag = UserTag.create(user_id=user_id, object_id=other_comment.id, object_type='comment')
        fake_auth.login(coe_advisor_uid)
        api_json = self._api_list_user_tags(client)
        assert _tag_ids(api_json['notifications']) == [[second_tag.id, first_tag.id]]
        assert api_json['notifications'][0]['object']['id'] == loch_appointment_id
        assert api_json['totalCount'] == 1

    def test_item_read_only_when_every_tag_read(self, client, fake_auth, note):
        """An item is read only once every tag in it is read."""
        user_id = _user_id(coe_advisor_uid)
        note_tag = UserTag.create(user_id=user_id, object_id=note.id, object_type='note')
        UserTag.create(user_id=user_id, object_id=_create_note_comment(note).id, object_type='note')
        UserTag.update_flags([note_tag.id], user_id, read_by_user=True)
        fake_auth.login(coe_advisor_uid)
        notification = self._api_list_user_tags(client)['notifications'][0]
        assert notification['readByUser'] is False
        assert [t['readByUser'] for t in notification['userTags']] == [False, True]

    def test_new_tag_brings_archived_item_back(self, client, fake_auth, note):
        """A new tag on an archived note moves the note back from the archive to the list."""
        user_id = _user_id(coe_advisor_uid)
        _archive(UserTag.create(user_id=user_id, object_id=note.id, object_type='note'))
        UserTag.create(user_id=user_id, object_id=_create_note_comment(note).id, object_type='note')
        fake_auth.login(coe_advisor_uid)
        notifications = self._api_list_user_tags(client)['notifications']
        assert [n['object']['id'] for n in notifications] == [note.id]
        assert notifications[0]['archivedByUser'] is False
        assert TestArchivedUserTags._api_archived_user_tags(client)['archived'] == []

    def test_appointment_with_comments(self, client, fake_auth, comment):
        """A tag in an appointment comment carries the appointment, with all of its comments."""
        other_comment = _create_comment(parent_type='appointment', parent_id=loch_appointment_id)
        UserTag.create(user_id=_user_id(coe_advisor_uid), object_id=comment.id, object_type='comment')
        fake_auth.login(coe_advisor_uid)
        notification = self._api_list_user_tags(client)['notifications'][0]
        assert notification['userTags'][0]['objectId'] == comment.id
        assert notification['object']['id'] == loch_appointment_id
        assert notification['object']['type'] == 'appointment'
        assert {c['id'] for c in notification['object']['comments']} == {comment.id, other_comment.id}
        assert notification['object']['student']['sid'] == loch_student_sid

    def test_eform_with_comments(self, client, fake_auth):
        """A tag in an eForm comment carries the eForm, with all of its comments."""
        eform_comment = _create_comment(parent_type='late_drop_eform', parent_id=loch_eform_id)
        UserTag.create(user_id=_user_id(coe_advisor_uid), object_id=eform_comment.id, object_type='comment')
        fake_auth.login(coe_advisor_uid)
        notification = self._api_list_user_tags(client)['notifications'][0]
        assert notification['userTags'][0]['objectId'] == eform_comment.id
        assert notification['object']['id'] == loch_eform_id
        assert notification['object']['type'] == 'eForm'
        assert notification['object']['parentType'] == 'late_drop_eform'
        assert [c['id'] for c in notification['object']['comments']] == [eform_comment.id]
        assert notification['object']['student']['sid'] == loch_student_sid

    def test_unread_count_by_type(self, client, fake_auth, note, comment):
        """Counts unread items of each type across all pages, leaving out read and archived items."""
        user_id = _user_id(coe_advisor_uid)
        UserTag.create(user_id=user_id, object_id=note.id, object_type='note')
        UserTag.create(user_id=user_id, object_id=comment.id, object_type='comment')
        eform_comment = _create_comment(parent_type='late_drop_eform', parent_id=loch_eform_id)
        UserTag.create(user_id=user_id, object_id=eform_comment.id, object_type='comment')
        read_note = _create_note(author_uid=l_s_advisor_uid, author_dept_codes=['QCADV'])
        read_tag = UserTag.create(user_id=user_id, object_id=read_note.id, object_type='note')
        read_tag.read_by_user = True
        archived_note = _create_note(author_uid=l_s_advisor_uid, author_dept_codes=['QCADV'])
        _archive(UserTag.create(user_id=user_id, object_id=archived_note.id, object_type='note'))
        db.session.flush()
        fake_auth.login(coe_advisor_uid)
        # A page of one item still counts every unread item.
        api_json = self._api_list_user_tags(client, '?limit=1')
        assert api_json['myUnreadMessageCountByType'] == {'appointment': 1, 'eForm': 1, 'note': 1}
        # The list's own filters don't change the counts. The page needs every type to label any filter choice.
        api_json = self._api_list_user_tags(client, '?messageTypes=note&readState=read')
        assert api_json['totalCount'] == 1
        assert api_json['myUnreadMessageCountByType'] == {'appointment': 1, 'eForm': 1, 'note': 1}

    def test_object_not_found(self, client, fake_auth):
        """Returns a null object when the appointment a comment is on isn't in the data loch."""
        orphan_comment = _create_comment(parent_type='appointment', parent_id='user-tag-api-test-missing-appointment')
        UserTag.create(user_id=_user_id(coe_advisor_uid), object_id=orphan_comment.id, object_type='comment')
        fake_auth.login(coe_advisor_uid)
        notification = self._api_list_user_tags(client)['notifications'][0]
        assert notification['userTags'][0]['objectId'] == orphan_comment.id
        assert notification['object'] is None

    def test_default_page_size(self, client, fake_auth):
        """Returns the first 10 items by default, with the total across all pages."""
        tags = _create_note_tags(11)
        fake_auth.login(coe_advisor_uid)
        api_json = self._api_list_user_tags(client)
        assert _tag_ids(api_json['notifications']) == [[t.id] for t in tags[:10]]
        assert api_json['pageSize'] == 10
        assert api_json['totalCount'] == 11

    def test_pages(self, client, fake_auth):
        """Successive pages cover every item once, in order."""
        tags = _create_note_tags(5)
        fake_auth.login(coe_advisor_uid)
        pages = [self._api_list_user_tags(client, f'?offset={offset}&limit=2') for offset in (0, 2, 4)]
        assert [_tag_ids(page['notifications']) for page in pages] == [
            [[tags[0].id], [tags[1].id]],
            [[tags[2].id], [tags[3].id]],
            [[tags[4].id]],
        ]
        assert all(page['pageSize'] == 2 for page in pages)
        assert all(page['totalCount'] == 5 for page in pages)
        assert self._api_list_user_tags(client, '?offset=6&limit=2') == {
            'notifications': [],
            'pageSize': 2,
            'totalCount': 5,
            'myUnreadMessageCountByType': {**NO_UNREAD, 'note': 5},
        }

    def test_invalid_page_params(self, client, fake_auth):
        """Rejects a limit or offset that isn't an integer, a negative offset, and a limit outside 1 to 100."""
        fake_auth.login(coe_advisor_uid)
        for query in ('?limit=foo', '?offset=foo', '?offset=-1', '?limit=0', '?limit=101'):
            self._api_list_user_tags(client, query, expected_status_code=400)
        # The largest page size allowed comes back as the page size.
        assert self._api_list_user_tags(client, '?limit=100')['pageSize'] == 100

    def test_unread_filter_finds_older_messages(self, client, fake_auth):
        """Finds an unread message that is older than a full page of read ones, and counts only unread messages."""
        tags = _create_note_tags(12)
        _mark_read(*tags[:10])
        fake_auth.login(coe_advisor_uid)
        api_json = self._api_list_user_tags(client, '?readState=unread')
        assert _tag_ids(api_json['notifications']) == [[tags[10].id], [tags[11].id]]
        assert api_json['totalCount'] == 2
        # The filtered total agrees with the "N New" count in the page header.
        assert api_json['totalCount'] == client.get('/api/profile/my').json['myUnreadMessageCount']

    def test_read_filter(self, client, fake_auth):
        """Returns only read messages."""
        tags = _create_note_tags(3)
        _mark_read(tags[2])
        fake_auth.login(coe_advisor_uid)
        api_json = self._api_list_user_tags(client, '?readState=read')
        assert _tag_ids(api_json['notifications']) == [[tags[2].id]]
        assert api_json['totalCount'] == 1

    def test_partly_read_message_is_unread(self, client, fake_auth, note):
        """A message with one unread tag left matches the unread filter, with all of its tags, and not the read filter."""
        user_id = _user_id(coe_advisor_uid)
        note_tag = UserTag.create(user_id=user_id, object_id=note.id, object_type='note')
        comment_tag = UserTag.create(user_id=user_id, object_id=_create_note_comment(note).id, object_type='note')
        _mark_read(note_tag)
        fake_auth.login(coe_advisor_uid)
        assert _tag_ids(self._api_list_user_tags(client, '?readState=unread')['notifications']) == [[comment_tag.id, note_tag.id]]
        assert self._api_list_user_tags(client, '?readState=read') == {
            'notifications': [],
            'pageSize': 10,
            'totalCount': 0,
            'myUnreadMessageCountByType': {**NO_UNREAD, 'note': 1},
        }

    @pytest.mark.parametrize('message_types', [['note'], ['appointment'], ['eForm'], ['eForm', 'note']])
    def test_message_type_filter(self, client, fake_auth, message_types):
        """Returns only messages of the requested types."""
        tags = _create_tags_of_each_type()
        fake_auth.login(coe_advisor_uid)
        api_json = self._api_list_user_tags(client, f'?messageTypes={",".join(message_types)}')
        assert _tag_ids(api_json['notifications']) == [[tags[message_type].id] for message_type in message_types]
        assert [n['object']['type'] for n in api_json['notifications']] == message_types
        assert api_json['totalCount'] == len(message_types)

    def test_read_state_and_message_type_filters_together(self, client, fake_auth):
        """Returns only messages that match both filters."""
        tags = _create_tags_of_each_type()
        _mark_read(tags['note'])
        fake_auth.login(coe_advisor_uid)
        api_json = self._api_list_user_tags(client, '?readState=unread&messageTypes=note,appointment')
        assert _tag_ids(api_json['notifications']) == [[tags['appointment'].id]]
        assert api_json['totalCount'] == 1

    def test_filtered_pages(self, client, fake_auth):
        """Pages cover every matching message once, with the offset counted in matching messages."""
        tags = _create_note_tags(6)
        # Every other message is read, so each page has to skip some.
        _mark_read(*tags[::2])
        fake_auth.login(coe_advisor_uid)
        pages = [self._api_list_user_tags(client, f'?readState=unread&offset={offset}&limit=2') for offset in (0, 2)]
        assert [_tag_ids(page['notifications']) for page in pages] == [[[tags[1].id], [tags[3].id]], [[tags[5].id]]]
        assert all(page['totalCount'] == 3 for page in pages)

    def test_invalid_filters(self, client, fake_auth):
        """Rejects a read state or message type that isn't on the allow-list."""
        fake_auth.login(coe_advisor_uid)
        for query in INVALID_FILTER_QUERIES:
            self._api_list_user_tags(client, query, expected_status_code=400)

    def test_admin(self, client, fake_auth, note):
        """Admin users can list their own tags."""
        user_tag = UserTag.create(user_id=_user_id(admin_uid), object_id=note.id, object_type='note')
        fake_auth.login(admin_uid)
        assert _tag_ids(self._api_list_user_tags(client)['notifications']) == [[user_tag.id]]


@pytest.mark.usefixtures('db_session')
class TestArchivedUserTags:
    """Archived user tags API."""

    @classmethod
    def _api_archived_user_tags(cls, client, query='', expected_status_code=200):
        response = client.get(f'/api/user_tag/archived{query}')
        assert response.status_code == expected_status_code
        return response.json

    def test_not_authenticated(self, client):
        """Denies anonymous access."""
        self._api_archived_user_tags(client, expected_status_code=401)

    def test_peer_advisor_no_archived_user_tags(self, client, fake_auth):
        """Allows a peer advisor, and returns an empty list when they have archived no tags."""
        fake_auth.login(peer_advisor_uid)
        assert self._api_archived_user_tags(client) == {'archived': [], 'pageSize': 10, 'totalCount': 0}

    def test_peer_advisor(self, client, fake_auth, note):
        """Returns a peer advisor's archived tags on their department's peer notes, and nobody else's tags."""
        peer_department_id = _peer_advising_department_id(peer_advisor_uid)
        archived_note = _create_note(peer_advisor_manager_uid, ['ZCEEE'], peer_advising_department_id=peer_department_id)
        unarchived_note = _create_note(peer_advisor_manager_uid, ['ZCEEE'], peer_advising_department_id=peer_department_id)
        user_id = _user_id(peer_advisor_uid)
        archived_tag = UserTag.create(user_id=user_id, object_id=archived_note.id, object_type='note')
        UserTag.create(user_id=user_id, object_id=unarchived_note.id, object_type='note')
        _archive(archived_tag)
        _archive(UserTag.create(user_id=_user_id(coe_advisor_uid), object_id=note.id, object_type='note'))
        fake_auth.login(peer_advisor_uid)
        assert _tag_ids(self._api_archived_user_tags(client)['archived']) == [[archived_tag.id]]

    def test_no_archived_user_tags(self, client, fake_auth, note):
        """Returns an empty list when the current user has archived no tags."""
        UserTag.create(user_id=_user_id(coe_advisor_uid), object_id=note.id, object_type='note')
        fake_auth.login(coe_advisor_uid)
        assert self._api_archived_user_tags(client) == {'archived': [], 'pageSize': 10, 'totalCount': 0}

    def test_archived_user_tags(self, client, fake_auth, note, comment):
        """Returns only the current user's archived items, newest first."""
        user_id = _user_id(coe_advisor_uid)
        own_note = _create_note(author_uid=coe_advisor_uid, author_dept_codes=['COENG'])
        note_tag = UserTag.create(user_id=user_id, object_id=note.id, object_type='note')
        comment_tag = UserTag.create(user_id=user_id, object_id=comment.id, object_type='comment')
        unarchived_tag = UserTag.create(user_id=user_id, object_id=own_note.id, object_type='note')
        _archive(note_tag)
        _archive(comment_tag)
        fake_auth.login(coe_advisor_uid)
        archived = self._api_archived_user_tags(client)['archived']
        # All three tags share a created_at within the test transaction, so the id tiebreaker sets the order.
        assert _tag_ids(archived) == [[comment_tag.id], [note_tag.id]]
        assert unarchived_tag.id not in [t['id'] for group in archived for t in group['userTags']]
        assert archived[0]['userTags'] == [comment_tag.to_api_json()]
        assert archived[0]['object']['id'] == loch_appointment_id
        assert archived[0]['object']['type'] == 'appointment'
        assert comment.id in [c['id'] for c in archived[0]['object']['comments']]
        assert archived[1]['object']['id'] == note.id
        assert archived[1]['object']['type'] == 'note'
        assert all(t['archivedByUser'] is True for t in archived)

    def test_only_my_archived_user_tags(self, client, fake_auth, note):
        """Leaves out archived tags that belong to other users."""
        _archive(UserTag.create(user_id=_user_id(admin_uid), object_id=note.id, object_type='note'))
        own_tag = UserTag.create(user_id=_user_id(coe_advisor_uid), object_id=note.id, object_type='note')
        _archive(own_tag)
        fake_auth.login(coe_advisor_uid)
        assert _tag_ids(self._api_archived_user_tags(client)['archived']) == [[own_tag.id]]

    def test_deleted_archived_user_tags_excluded(self, client, fake_auth, note, comment):
        """Leaves out an archived tag that was later removed from its note or comment."""
        user_id = _user_id(coe_advisor_uid)
        _archive(UserTag.create(user_id=user_id, object_id=note.id, object_type='note'))
        comment_tag = UserTag.create(user_id=user_id, object_id=comment.id, object_type='comment')
        _archive(comment_tag)
        UserTag.delete(user_id=user_id, object_id=note.id, object_type='note')
        fake_auth.login(coe_advisor_uid)
        assert _tag_ids(self._api_archived_user_tags(client)['archived']) == [[comment_tag.id]]

    def test_archived_and_list_do_not_overlap(self, client, fake_auth, note, comment):
        """Each item shows up in exactly one of the list and archived responses."""
        user_id = _user_id(coe_advisor_uid)
        archived_tag = UserTag.create(user_id=user_id, object_id=note.id, object_type='note')
        unarchived_tag = UserTag.create(user_id=user_id, object_id=comment.id, object_type='comment')
        _archive(archived_tag)
        fake_auth.login(coe_advisor_uid)
        assert _tag_ids(self._api_archived_user_tags(client)['archived']) == [[archived_tag.id]]
        assert _tag_ids(TestListUserTags._api_list_user_tags(client)['notifications']) == [[unarchived_tag.id]]

    def test_partly_archived_item_stays_in_list(self, client, fake_auth, note):
        """An item goes to the archive only when all of its tags are archived."""
        user_id = _user_id(coe_advisor_uid)
        note_tag = UserTag.create(user_id=user_id, object_id=note.id, object_type='note')
        comment_tag = UserTag.create(user_id=user_id, object_id=_create_note_comment(note).id, object_type='note')
        _archive(note_tag)
        fake_auth.login(coe_advisor_uid)
        assert self._api_archived_user_tags(client)['archived'] == []
        assert _tag_ids(TestListUserTags._api_list_user_tags(client)['notifications']) == [[comment_tag.id, note_tag.id]]

    def test_pages(self, client, fake_auth):
        """Pages through archived items the same way as the list, and counts only archived items."""
        archived_tags = _create_note_tags(3, archived=True)
        _create_note_tags(1)
        fake_auth.login(coe_advisor_uid)
        first = self._api_archived_user_tags(client, '?limit=2')
        second = self._api_archived_user_tags(client, '?offset=2&limit=2')
        assert _tag_ids(first['archived'] + second['archived']) == [[t.id] for t in archived_tags]
        assert first['pageSize'] == second['pageSize'] == 2
        assert first['totalCount'] == second['totalCount'] == 3
        assert TestListUserTags._api_list_user_tags(client)['totalCount'] == 1

    def test_invalid_page_params(self, client, fake_auth):
        """Rejects a limit or offset that isn't an integer, a negative offset, and a limit outside 1 to 100."""
        fake_auth.login(coe_advisor_uid)
        for query in ('?limit=foo', '?offset=foo', '?offset=-1', '?limit=0', '?limit=101'):
            self._api_archived_user_tags(client, query, expected_status_code=400)
        assert self._api_archived_user_tags(client, '?limit=100')['pageSize'] == 100

    def test_message_type_filter(self, client, fake_auth):
        """Returns only archived messages of the requested types, and counts only those."""
        _create_tags_of_each_type()
        fake_auth.login(coe_advisor_uid)
        assert self._api_archived_user_tags(client, '?messageTypes=note') == {'archived': [], 'pageSize': 10, 'totalCount': 0}
        archived_tags = _create_note_tags(3, archived=True)
        api_json = self._api_archived_user_tags(client, '?messageTypes=note&limit=2')
        assert _tag_ids(api_json['archived']) == [[t.id] for t in archived_tags[:2]]
        assert api_json['totalCount'] == 3
        assert self._api_archived_user_tags(client, '?messageTypes=appointment,eForm')['totalCount'] == 0

    def test_read_state_filter(self, client, fake_auth):
        """Filters archived messages by read state too."""
        tags = _create_tags_of_each_type(archived=True)
        _mark_read(tags['note'])
        fake_auth.login(coe_advisor_uid)
        assert _tag_ids(self._api_archived_user_tags(client, '?readState=read')['archived']) == [[tags['note'].id]]
        assert self._api_archived_user_tags(client, '?readState=unread')['totalCount'] == 2

    def test_invalid_filters(self, client, fake_auth):
        """Rejects a read state or message type that isn't on the allow-list."""
        fake_auth.login(coe_advisor_uid)
        for query in INVALID_FILTER_QUERIES:
            self._api_archived_user_tags(client, query, expected_status_code=400)

    def test_admin(self, client, fake_auth, note):
        """Admin users can list their own archived tags."""
        user_tag = UserTag.create(user_id=_user_id(admin_uid), object_id=note.id, object_type='note')
        _archive(user_tag)
        fake_auth.login(admin_uid)
        assert _tag_ids(self._api_archived_user_tags(client)['archived']) == [[user_tag.id]]


@pytest.mark.usefixtures('db_session')
class TestUpdateUserTags:

    @classmethod
    def _api_update_user_tags(cls, client, params, expected_status_code=200):
        response = client.patch(
            '/api/user_tags',
            data=json.dumps(params),
            content_type='application/json',
        )
        assert response.status_code == expected_status_code
        return response.json

    @classmethod
    def _create_tag(cls, uid, note):
        return UserTag.create(user_id=_user_id(uid), object_id=note.id, object_type='note')

    def test_not_authenticated(self, client, note):
        """Denies anonymous access."""
        user_tag = self._create_tag(coe_advisor_uid, note)
        self._api_update_user_tags(client, {'ids': [user_tag.id], 'readByUser': True}, expected_status_code=401)

    def test_invalid_ids(self, client, fake_auth):
        """Rejects ids that are missing, empty, not a list, or not all integers."""
        fake_auth.login(coe_advisor_uid)
        for ids in (None, [], 'foo', [1, 'foo'], [True], 1):
            params = {'readByUser': True} if ids is None else {'ids': ids, 'readByUser': True}
            self._api_update_user_tags(client, params, expected_status_code=400)

    def test_invalid_body(self, client, fake_auth, note):
        """Rejects a body with no flag, a non-boolean flag, or any other field."""
        user_tag = self._create_tag(coe_advisor_uid, note)
        fake_auth.login(coe_advisor_uid)
        for params in (
            {},
            {'readByUser': 'true'},
            {'readByUser': None},
            {'archivedByUser': 1},
            {'readByUser': True, 'archivedByUser': 'false'},
            {'readByUser': True, 'foo': 1},
        ):
            self._api_update_user_tags(client, {'ids': [user_tag.id], **params}, expected_status_code=400)
        assert db.session.get(UserTag, user_tag.id).read_by_user is False

    def test_not_found(self, client, fake_auth):
        """Returns 404 when none of the ids is a tag."""
        fake_auth.login(coe_advisor_uid)
        self._api_update_user_tags(client, {'ids': [999999999], 'readByUser': True}, expected_status_code=404)

    def test_other_users_tag(self, client, fake_auth, note):
        """Returns 404 for another user's tag and leaves it unchanged."""
        user_tag = self._create_tag(admin_uid, note)
        fake_auth.login(coe_advisor_uid)
        self._api_update_user_tags(client, {'ids': [user_tag.id], 'readByUser': True}, expected_status_code=404)
        assert db.session.get(UserTag, user_tag.id).read_by_user is False

    def test_skips_other_users_tag(self, client, fake_auth, note):
        """Updates the user's own tags and leaves another user's tag in the same request unchanged."""
        own_tag = self._create_tag(coe_advisor_uid, note)
        other_tag = self._create_tag(admin_uid, note)
        fake_auth.login(coe_advisor_uid)
        api_json = self._api_update_user_tags(client, {'ids': [own_tag.id, other_tag.id], 'archivedByUser': True})
        assert [t['id'] for t in api_json['userTags']] == [own_tag.id]
        assert db.session.get(UserTag, other_tag.id).archived_by_user is False

    def test_deleted_tag(self, client, fake_auth, note):
        """Returns 404 for a tag removed from its note."""
        user_tag = self._create_tag(coe_advisor_uid, note)
        UserTag.delete(user_id=_user_id(coe_advisor_uid), object_id=note.id, object_type='note')
        fake_auth.login(coe_advisor_uid)
        self._api_update_user_tags(client, {'ids': [user_tag.id], 'readByUser': True}, expected_status_code=404)

    def test_mark_item_read_and_unread(self, client, fake_auth, note):
        """Sets readByUser on every tag of an item, which the list and the unread count in the profile follow."""
        user_id = _user_id(coe_advisor_uid)
        tags = [
            self._create_tag(coe_advisor_uid, note),
            UserTag.create(user_id=user_id, object_id=_create_note_comment(note).id, object_type='note'),
        ]
        ids = [t.id for t in tags]
        fake_auth.login(coe_advisor_uid)
        api_json = self._api_update_user_tags(client, {'ids': ids, 'readByUser': True})
        assert sorted(t['id'] for t in api_json['userTags']) == sorted(ids)
        assert all(t['readByUser'] is True for t in api_json['userTags'])
        assert api_json['myUnreadMessageCount'] == 0
        assert TestListUserTags._api_list_user_tags(client)['notifications'][0]['readByUser'] is True
        assert client.get('/api/profile/my').json['myUnreadMessageCount'] == 0

        api_json = self._api_update_user_tags(client, {'ids': ids, 'readByUser': False})
        assert all(t['readByUser'] is False for t in api_json['userTags'])
        # Two unread tags on one note count as one unread message.
        assert api_json['myUnreadMessageCount'] == 1
        assert TestListUserTags._api_list_user_tags(client)['notifications'][0]['readByUser'] is False
        assert client.get('/api/profile/my').json['myUnreadMessageCount'] == 1

    def test_unread_count_covers_all_my_items(self, client, fake_auth, note):
        """The returned count is all of the user's unread items, not just this one, and leaves out other users' tags."""
        user_tag = self._create_tag(coe_advisor_uid, note)
        other_note = _create_note(author_uid=l_s_advisor_uid, author_dept_codes=['QCADV'])
        self._create_tag(coe_advisor_uid, other_note)
        self._create_tag(admin_uid, note)
        fake_auth.login(coe_advisor_uid)
        assert self._api_update_user_tags(client, {'ids': [user_tag.id], 'readByUser': True})['myUnreadMessageCount'] == 1
        assert self._api_update_user_tags(client, {'ids': [user_tag.id], 'readByUser': False})['myUnreadMessageCount'] == 2

    def test_unread_count_by_type(self, client, fake_auth, note, comment):
        """Returns the unread count of each type, so the inbox's New label can follow its filters."""
        note_tag = self._create_tag(coe_advisor_uid, note)
        UserTag.create(user_id=_user_id(coe_advisor_uid), object_id=comment.id, object_type='comment')
        fake_auth.login(coe_advisor_uid)
        api_json = self._api_update_user_tags(client, {'ids': [note_tag.id], 'readByUser': True})
        assert api_json['myUnreadMessageCountByType'] == {**NO_UNREAD, 'appointment': 1}
        api_json = self._api_update_user_tags(client, {'ids': [note_tag.id], 'readByUser': False})
        assert api_json['myUnreadMessageCountByType'] == {**NO_UNREAD, 'appointment': 1, 'note': 1}

    def test_archive_and_unarchive(self, client, fake_auth, note):
        """Moves an item between the list and the archived list, and keeps archived items out of the unread count."""
        user_id = _user_id(coe_advisor_uid)
        tags = [
            self._create_tag(coe_advisor_uid, note),
            UserTag.create(user_id=user_id, object_id=_create_note_comment(note).id, object_type='note'),
        ]
        ids = [t.id for t in tags]
        fake_auth.login(coe_advisor_uid)
        api_json = self._api_update_user_tags(client, {'ids': ids, 'archivedByUser': True})
        assert all(t['archivedByUser'] is True and t['readByUser'] is False for t in api_json['userTags'])
        assert api_json['myUnreadMessageCount'] == 0
        assert TestListUserTags._api_list_user_tags(client)['notifications'] == []
        assert [n['object']['id'] for n in TestArchivedUserTags._api_archived_user_tags(client)['archived']] == [note.id]

        api_json = self._api_update_user_tags(client, {'ids': ids, 'archivedByUser': False})
        assert all(t['archivedByUser'] is False for t in api_json['userTags'])
        assert api_json['myUnreadMessageCount'] == 1
        assert [n['object']['id'] for n in TestListUserTags._api_list_user_tags(client)['notifications']] == [note.id]
        assert TestArchivedUserTags._api_archived_user_tags(client)['archived'] == []

    def test_read_and_archive_together(self, client, fake_auth, note):
        """Sets both flags in one request."""
        user_tag = self._create_tag(coe_advisor_uid, note)
        fake_auth.login(coe_advisor_uid)
        [updated] = self._api_update_user_tags(client, {'ids': [user_tag.id], 'archivedByUser': True, 'readByUser': True})['userTags']
        assert updated['archivedByUser'] is True
        assert updated['readByUser'] is True

    def test_archive_other_users_tag(self, client, fake_auth, note):
        """Returns 404 for another user's tag and leaves it unarchived."""
        user_tag = self._create_tag(admin_uid, note)
        fake_auth.login(coe_advisor_uid)
        self._api_update_user_tags(client, {'ids': [user_tag.id], 'archivedByUser': True}, expected_status_code=404)
        assert db.session.get(UserTag, user_tag.id).archived_by_user is False

    def test_mark_read_twice(self, client, fake_auth, note):
        """Marking an already-read tag read again succeeds and changes nothing."""
        user_tag = self._create_tag(coe_advisor_uid, note)
        fake_auth.login(coe_advisor_uid)
        self._api_update_user_tags(client, {'ids': [user_tag.id], 'readByUser': True})
        assert self._api_update_user_tags(client, {'ids': [user_tag.id], 'readByUser': True})['userTags'][0]['readByUser'] is True

    def test_peer_advisor(self, client, fake_auth):
        """A peer advisor can mark their own tag read and unread."""
        peer_note = _create_note(
            author_uid=peer_advisor_manager_uid,
            author_dept_codes=['ZCEEE'],
            peer_advising_department_id=_peer_advising_department_id(peer_advisor_uid),
        )
        user_tag = self._create_tag(peer_advisor_uid, peer_note)
        fake_auth.login(peer_advisor_uid)
        assert self._api_update_user_tags(client, {'ids': [user_tag.id], 'readByUser': True})['userTags'][0]['readByUser'] is True
        assert self._api_update_user_tags(client, {'ids': [user_tag.id], 'readByUser': False})['userTags'][0]['readByUser'] is False

    def test_csrf_token_required(self, app, client, fake_auth, note):
        """PATCH routes are under CSRF protection."""
        user_tag = self._create_tag(coe_advisor_uid, note)
        fake_auth.login(coe_advisor_uid)
        params = json.dumps({'ids': [user_tag.id], 'readByUser': True})
        with override_config(app, 'WTF_CSRF_ENABLED', True):
            response = client.patch('/api/user_tags', data=params, content_type='application/json')
            assert response.status_code == 400
            assert response.json['error_class'] == 'CSRFError'
            csrf_token = client.get('/api/config').json['csrfToken']
            response = client.patch(
                '/api/user_tags',
                data=params,
                content_type='application/json',
                headers={'X-CSRFToken': csrf_token},
            )
            assert response.status_code == 200
