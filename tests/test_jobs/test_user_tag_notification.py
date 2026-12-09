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

import logging
from unittest import mock

import boto3
import pytest
from botocore.exceptions import ClientError
from moto.ses import ses_backends

from boac.jobs import user_tag_notification
from boac.jobs.user_tag_notification import compose_notification, run_user_tag_notifications, send_pending_user_tag_notifications
from boac.models.authorized_user import AuthorizedUser
from boac.models.comment import Comment
from boac.models.comment_parent import CommentParent
from boac.models.note import Note
from boac.models.user_tag import UserTag
from tests.util import override_config

author_uid = '1133399'
recipient_uid = '242881'
other_recipient_uid = '177473'
recipient_feed = {'uid': recipient_uid, 'firstName': 'Ada', 'email': 'ada.recipient@example.edu'}


@pytest.fixture
def ses_outbox(app):
    """Verify the sender with moto's SES and hand back the list of messages it has accepted. Test mode is off, as in production."""
    boto3.client('ses', region_name=app.config['AWS_REGION']).verify_email_identity(EmailAddress=app.config['EMAIL_SENDER_ADDRESS'])
    sent_messages = ses_backends['123456789012'][app.config['AWS_REGION']].sent_messages
    sent_messages.clear()
    with override_config(app, 'EMAIL_TEST_MODE', False):
        yield sent_messages
    sent_messages.clear()


@pytest.fixture
def note(app):
    return Note.create(
        author_uid=author_uid,
        author_name='Pat Author',
        author_role='Advisor',
        author_dept_codes=['COENG', 'QCADV'],
        body='A note that tags a colleague.',
        sid='11667051',
        subject='Tagging test',
    )


def _tag(uid, note):
    return UserTag.create(user_id=AuthorizedUser.get_id_per_uid(uid), object_id=note.id, object_type='note')


@pytest.fixture
def calnet_feed():
    with mock.patch.object(user_tag_notification, 'get_calnet_user_for_uid', return_value=recipient_feed) as patched:
        yield patched


class TestComposeNotification:
    """The text of a notification."""

    def test_subject_and_body(self):
        message = compose_notification('Ada', 'Pat Author', 'Advisor', ['COENG'])
        assert message['subject'] == 'New BOA message from Pat Author.'
        assert message['text_body'] == (
            'Hello, Ada.\n\n'
            'Pat Author (Advisor, College of Engineering) has mentioned you in a Berkeley Online Advising (BOA) note. '
            'To read the note, visit https://boa.berkeley.edu for details.\n\n'
            'This message was sent by BOA. Problem? Question? Suggestion? Email boahelp@berkeley.edu.\n'
        )

    def test_html_footer_is_small_grey_and_italic(self):
        html = compose_notification('Ada', 'Pat Author', 'Advisor', ['COENG'])['html_body']
        assert '<p>Hello, Ada.</p>' in html
        assert 'font-size: 12px' in html
        assert 'font-style: italic' in html
        assert 'color: #666666' in html
        assert '<a href="https://boa.berkeley.edu">https://boa.berkeley.edu</a>' in html

    def test_lists_every_department_by_name(self):
        text = compose_notification('Ada', 'Pat Author', 'Advisor', ['COENG', 'QCADV'])['text_body']
        assert '(Advisor, College of Engineering, L&S College Advising)' in text

    def test_unknown_department_code_is_shown_as_is(self):
        text = compose_notification('Ada', 'Pat Author', 'Advisor', ['NOSUCHCODE'])['text_body']
        assert '(Advisor, NOSUCHCODE)' in text

    def test_no_departments(self):
        text = compose_notification('Ada', 'Pat Author', 'Advisor', [])['text_body']
        assert 'Pat Author (Advisor) has mentioned you' in text

    def test_missing_first_name(self):
        assert compose_notification(None, 'Pat Author', 'Advisor', [])['text_body'].startswith('Hello.\n')

    def test_names_are_escaped_in_html_and_kept_to_one_line_in_the_subject(self):
        message = compose_notification('<b>Ada</b>', 'Pat <script>alert(1)</script>\nAuthor', 'Advisor', [])
        assert '<script>' not in message['html_body']
        assert '&lt;script&gt;' in message['html_body']
        assert '<b>' not in message['html_body']
        assert message['subject'] == 'New BOA message from Pat <script>alert(1)</script> Author.'


@pytest.mark.usefixtures('db_session', 'calnet_feed', 'ses_outbox')
class TestSendPendingNotifications:
    """The job that sends them."""

    def test_sends_one_email_and_marks_the_tag_sent(self, note, ses_outbox):
        user_tag = _tag(recipient_uid, note)
        assert user_tag.email_notification_sent is False
        assert send_pending_user_tag_notifications() == {'sent': 1, 'skipped': 0, 'failed': 0}
        assert len(ses_outbox) == 1
        sent = ses_outbox[0]
        assert sent.source == 'BOA <do.not.reply@boa.berkeley.edu>'
        assert sent.destinations['ToAddresses'] == ['ada.recipient@example.edu']
        assert sent.subject == 'New BOA message from Pat Author.'
        assert user_tag.email_notification_sent is True

    def test_does_not_send_twice(self, note, ses_outbox):
        _tag(recipient_uid, note)
        send_pending_user_tag_notifications()
        assert send_pending_user_tag_notifications() == {'sent': 0, 'skipped': 0, 'failed': 0}
        assert len(ses_outbox) == 1

    def test_sends_to_each_person_tagged(self, note, ses_outbox):
        _tag(recipient_uid, note)
        _tag(other_recipient_uid, note)
        assert send_pending_user_tag_notifications()['sent'] == 2
        assert len(ses_outbox) == 2

    def test_skips_a_tag_that_was_removed(self, note, ses_outbox):
        _tag(recipient_uid, note)
        UserTag.delete(AuthorizedUser.get_id_per_uid(recipient_uid), note.id, 'note')
        assert send_pending_user_tag_notifications() == {'sent': 0, 'skipped': 0, 'failed': 0}
        assert ses_outbox == []

    def test_skips_a_deleted_note(self, note, ses_outbox):
        user_tag = _tag(recipient_uid, note)
        Note.query.filter_by(id=note.id).update({'deleted_at': user_tag.created_at})
        assert send_pending_user_tag_notifications() == {'sent': 0, 'skipped': 1, 'failed': 0}
        assert ses_outbox == []
        assert user_tag.email_notification_sent is False

    def test_notifies_a_disabled_recipient(self, note, ses_outbox):
        # A disabled (but not deleted) user is still told they were tagged.
        user_tag = _tag(recipient_uid, note)
        recipient = AuthorizedUser.find_by_uid(recipient_uid)
        recipient.disabled_at = user_tag.created_at
        assert send_pending_user_tag_notifications() == {'sent': 1, 'skipped': 0, 'failed': 0}
        assert len(ses_outbox) == 1

    def test_skips_a_recipient_without_an_email_address(self, note, ses_outbox):
        user_tag = _tag(recipient_uid, note)
        feed = {'uid': recipient_uid, 'firstName': 'Ada', 'email': None, 'campusEmail': None}
        with mock.patch.object(user_tag_notification, 'get_calnet_user_for_uid', return_value=feed):
            assert send_pending_user_tag_notifications() == {'sent': 0, 'skipped': 1, 'failed': 0}
        assert ses_outbox == []
        assert user_tag.email_notification_sent is False

    def test_uses_campus_email_when_there_is_no_other(self, note, ses_outbox):
        _tag(recipient_uid, note)
        feed = {'uid': recipient_uid, 'firstName': 'Ada', 'email': None, 'campusEmail': 'ada@berkeley.edu'}
        with mock.patch.object(user_tag_notification, 'get_calnet_user_for_uid', return_value=feed):
            send_pending_user_tag_notifications()
        assert ses_outbox[0].destinations['ToAddresses'] == ['ada@berkeley.edu']

    def test_a_failed_send_leaves_the_tag_unsent_and_does_not_stop_the_rest(self, note):
        failing = _tag(recipient_uid, note)
        passing = _tag(other_recipient_uid, note)
        error = ClientError({'Error': {'Code': 'Throttling', 'Message': 'Slow down'}}, 'SendEmail')
        real_send = user_tag_notification.ses.send_email
        calls = []

        def send_email(**kwargs):
            calls.append(kwargs)
            if len(calls) == 1:
                raise error
            return real_send(**kwargs)

        with mock.patch.object(user_tag_notification.ses, 'send_email', side_effect=send_email):
            assert send_pending_user_tag_notifications() == {'sent': 1, 'skipped': 0, 'failed': 1}
        assert failing.email_notification_sent is False
        assert passing.email_notification_sent is True
        # The failed one is picked up again on the next run.
        assert send_pending_user_tag_notifications() == {'sent': 1, 'skipped': 0, 'failed': 0}
        assert failing.email_notification_sent is True


class TestEmailConfigDefaults:
    """Out of the box, BOA sends no email."""

    def test_default_config_is_test_mode_without_a_test_address(self, app):
        assert app.config['EMAIL_TEST_MODE'] is True
        assert app.config['EMAIL_TEST_RECIPIENT_ADDRESS'] is None


@pytest.mark.usefixtures('db_session', 'calnet_feed', 'ses_outbox')
class TestEmailTestMode:
    """Where the email goes, by EMAIL_TEST_MODE and EMAIL_TEST_RECIPIENT_ADDRESS."""

    def test_test_mode_without_a_test_address_sends_nothing_but_marks_the_tag_sent(self, app, note, ses_outbox):
        user_tag = _tag(recipient_uid, note)
        with override_config(app, 'EMAIL_TEST_MODE', True):
            assert send_pending_user_tag_notifications() == {'sent': 1, 'skipped': 0, 'failed': 0}
        assert ses_outbox == []
        assert user_tag.email_notification_sent is True

    def test_test_mode_logs_the_recipient_and_the_test_address(self, app, note, ses_outbox, caplog):
        _tag(recipient_uid, note)
        with (
            override_config(app, 'EMAIL_TEST_MODE', True),
            override_config(app, 'EMAIL_TEST_RECIPIENT_ADDRESS', 'tester@example.edu'),
            caplog.at_level(logging.INFO),
        ):
            send_pending_user_tag_notifications()
        assert 'recipient_address=ada.recipient@example.edu, _test_recipient_address=tester@example.edu' in caplog.text
        assert len(ses_outbox) == 1

    def test_test_mode_without_a_test_address_still_logs_the_recipient(self, app, note, ses_outbox, caplog):
        _tag(recipient_uid, note)
        with override_config(app, 'EMAIL_TEST_MODE', True), caplog.at_level(logging.INFO):
            send_pending_user_tag_notifications()
        assert 'recipient_address=ada.recipient@example.edu, _test_recipient_address=None. Not sending.' in caplog.text
        assert ses_outbox == []

    def test_test_mode_with_a_test_address_redirects_every_email(self, app, note, ses_outbox):
        tags = [_tag(recipient_uid, note), _tag(other_recipient_uid, note)]
        with override_config(app, 'EMAIL_TEST_MODE', True), override_config(app, 'EMAIL_TEST_RECIPIENT_ADDRESS', 'tester@example.edu'):
            assert send_pending_user_tag_notifications() == {'sent': 2, 'skipped': 0, 'failed': 0}
        assert [m.destinations['ToAddresses'] for m in ses_outbox] == [['tester@example.edu'], ['tester@example.edu']]
        assert all(t.email_notification_sent for t in tags)

    def test_test_mode_redirects_even_when_the_recipient_has_no_address(self, app, note, ses_outbox):
        _tag(recipient_uid, note)
        feed = {'uid': recipient_uid, 'firstName': 'Ada', 'email': None, 'campusEmail': None}
        with (
            mock.patch.object(user_tag_notification, 'get_calnet_user_for_uid', return_value=feed),
            override_config(app, 'EMAIL_TEST_MODE', True),
            override_config(app, 'EMAIL_TEST_RECIPIENT_ADDRESS', 'tester@example.edu'),
        ):
            assert send_pending_user_tag_notifications()['sent'] == 1
        assert ses_outbox[0].destinations['ToAddresses'] == ['tester@example.edu']

    @pytest.mark.parametrize('bad_address', ['', '   ', 'not an address', 'two@example.edu, three@example.edu', 'a@b'])
    def test_test_mode_with_an_invalid_test_address_sends_nothing(self, app, note, ses_outbox, bad_address):
        user_tag = _tag(recipient_uid, note)
        with override_config(app, 'EMAIL_TEST_MODE', True), override_config(app, 'EMAIL_TEST_RECIPIENT_ADDRESS', bad_address):
            assert send_pending_user_tag_notifications() == {'sent': 1, 'skipped': 0, 'failed': 0}
        assert ses_outbox == []
        assert user_tag.email_notification_sent is True

    def test_without_test_mode_the_real_recipient_gets_the_email(self, app, note, ses_outbox, caplog):
        _tag(recipient_uid, note)
        # A test address is ignored once test mode is off, and no address is logged.
        with (
            override_config(app, 'EMAIL_TEST_MODE', False),
            override_config(app, 'EMAIL_TEST_RECIPIENT_ADDRESS', 'tester@example.edu'),
            caplog.at_level(logging.INFO),
        ):
            send_pending_user_tag_notifications()
        assert ses_outbox[0].destinations['ToAddresses'] == ['ada.recipient@example.edu']
        assert 'ada.recipient@example.edu' not in caplog.text


@pytest.mark.usefixtures('db_session', 'calnet_feed', 'ses_outbox')
class TestRunUserTagNotifications:
    """The scheduled entry point."""

    def test_runs_the_job_in_test_mode_without_a_test_address(self, app, note, ses_outbox):
        user_tag = _tag(recipient_uid, note)
        with override_config(app, 'EMAIL_TEST_MODE', True):
            run_user_tag_notifications()
        assert ses_outbox == []
        assert user_tag.email_notification_sent is True

    def test_sends_when_test_mode_is_off(self, note, ses_outbox):
        user_tag = _tag(recipient_uid, note)
        run_user_tag_notifications()
        assert len(ses_outbox) == 1
        assert user_tag.email_notification_sent is True


@pytest.mark.usefixtures('db_session', 'calnet_feed', 'ses_outbox')
class TestCommentTagNotification:
    """A tag in an appointment or eForm comment is announced as a note, like any other."""

    def test_says_note_for_a_comment(self, ses_outbox):
        parent = CommentParent.find_or_create(parent_type='appointment', parent_id='user-tag-notification-appointment')
        comment = Comment.create(
            comment_parent_id=parent.id,
            author_uid=author_uid,
            author_name='Pat Author',
            author_role='Advisor',
            author_dept_codes=['COENG'],
            body='A comment that tags a colleague.',
        )
        UserTag.create(user_id=AuthorizedUser.get_id_per_uid(recipient_uid), object_id=comment.id, object_type='comment')
        assert send_pending_user_tag_notifications()['sent'] == 1
        assert 'mentioned you in a Berkeley Online Advising (BOA) note. To read the note, visit' in str(ses_outbox[0].body)
        assert 'comment' not in str(ses_outbox[0].body)
