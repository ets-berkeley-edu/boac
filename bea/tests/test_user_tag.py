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

import random
import time

import pytest
from flask import current_app as app
from selenium.webdriver.common.by import By

from bea.config.bea_test_config import BEATestConfig
from bea.models.notes_and_appts.comment import Comment
from bea.models.notes_and_appts.note import Note
from bea.models.notes_and_appts.note_comment import NoteComment
from bea.test_utils import boa_utils, nessie_timeline_utils, utils


@pytest.mark.usefixtures('page_objects')
class TestUserTag:

    test = BEATestConfig()
    test.user_tagging()

    other_advisor = boa_utils.get_advising_data_advisor(test.dept, test.advisor)
    random.shuffle(test.students)
    student = test.students[0]

    app.logger.info(f'Advisor UID {test.advisor.uid}, other advisor UID {other_advisor.uid}, student UID {student.uid}')

    # The other advisor tags the test advisor in two notes and in a comment on a third note.
    note_1 = Note({'advisor': other_advisor})
    note_2 = Note({'advisor': other_advisor})
    note_3 = Note({'advisor': other_advisor})
    comment_1 = NoteComment()

    # The test advisor tags the other advisor in a comment on an appointment and in a comment on an eForm. Like
    # test_appt_mgmt, use a Calendly or YCBM appointment rather than a legacy SIS one.
    random.shuffle(test.test_students)
    appt_student = None
    appt = None
    for _student in test.test_students:
        _appts = nessie_timeline_utils.get_ycbm_appts(_student) + nessie_timeline_utils.get_calendly_appts(_student)
        if _appts:
            appt_student = _student
            appt = _appts[0]
            break
    e_form_student = None
    e_form = None
    for _student in test.test_students:
        _e_forms = nessie_timeline_utils.get_e_form_notes(_student)
        if _e_forms:
            e_form_student = _student
            e_form = _e_forms[0]
            break
    app.logger.info(f'Appointment student UID {appt_student.uid}, eForm student UID {e_form_student.uid}')

    appt_comment = Comment({'parent': appt, 'parent_type': 'appointment'})
    e_form_comment = Comment({'parent': e_form})

    # The test advisor's tags, newest first, as the Messages page lists them. Set once the tags exist.
    tags = []
    # The other advisor's tags.
    other_advisor_tags = []

    # SETUP

    def test_setup(self):
        # Logging the test advisor in caches their CalNet name, which the other advisor types to tag them.
        self.homepage.load_page()
        self.homepage.dev_auth(self.test.advisor)
        boa_utils.set_user_calnet_name(self.test.advisor)
        boa_utils.delete_user_tags(self.test.advisor)
        boa_utils.delete_user_tags(self.other_advisor)
        self.homepage.log_out()

    def test_no_messages(self):
        self.homepage.dev_auth(self.test.advisor)
        assert self.homepage.header_unread_messages_count() == 0
        self.notification_dashboard_page.load_page()
        assert self.notification_dashboard_page.visible_message_ids() == []
        assert self.notification_dashboard_page.visible_detail_heading() == 'No messages'
        self.notification_dashboard_page.log_out()

    # TAGGING

    def test_tag_in_note(self):
        self.homepage.dev_auth(self.other_advisor)
        self.student_page.load_page(self.student)
        for index, note in enumerate([self.note_1, self.note_2]):
            note.subject = f'User tag note {index + 1} subject {utils.get_test_identifier()}'
            note.body = f'User tag note {index + 1} body {self.test.test_id}'
            self.student_page.create_note_with_user_tag(note, self.test.advisor)
            self.student_page.expand_item(note)
            note_body_loc = By.ID, f'note-{note.record_id}-message-open'
            assert self.student_page.visible_user_tags(note_body_loc, self.test.advisor) == [f'@{self.test.advisor.full_name}']
        record_ids = [t.object_id for t in boa_utils.get_user_tags(self.test.advisor)]
        assert self.note_1.record_id in record_ids
        assert self.note_2.record_id in record_ids

    def test_tag_in_note_comment(self):
        self.note_3.subject = f'User tag note 3 subject {utils.get_test_identifier()}'
        self.student_page.create_note(self.note_3, [], [])
        self.student_page.expand_item(self.note_3)
        self.comment_1.body = f'User tag comment 1 body {self.test.test_id}'
        self.student_page.add_comment_with_user_tag(self.note_3, self.comment_1, self.test.advisor)
        self.comment_1.comment_id = boa_utils.get_note_comments(self.note_3)[0].comment_id
        comment_body_loc = self.student_page.comment_body_loc(self.note_3, self.comment_1)
        assert self.student_page.visible_user_tags(comment_body_loc, self.test.advisor) == [f'@{self.test.advisor.full_name}']
        TestUserTag.tags = boa_utils.get_user_tags(self.test.advisor)
        # A note comment is itself a note, so its tag has object type 'note'.
        assert [t.object_type for t in self.tags] == ['note', 'note', 'note']
        assert [t.object_id for t in self.tags] == [self.comment_1.comment_id, self.note_2.record_id, self.note_1.record_id]
        self.student_page.log_out()

    # INBOX

    def test_header_unread_count(self):
        self.homepage.dev_auth(self.test.advisor)
        assert self.homepage.header_unread_messages_count() == 3

    def test_messages_link(self):
        self.homepage.click_messages_link()
        self.notification_dashboard_page.when_present(self.notification_dashboard_page.PAGE_HEADING, utils.get_medium_timeout())

    def test_inbox_order(self):
        assert self.notification_dashboard_page.visible_message_ids() == [t.id for t in self.tags]
        assert self.notification_dashboard_page.visible_unread_count() == 3

    def test_inbox_message_content(self):
        boa_utils.get_advisor_names(self.other_advisor)
        page = self.notification_dashboard_page
        tagged_notes = [self.note_1, self.note_2]
        for tag in self.tags:
            app.logger.info(f'Checking the message for user tag {tag.id}')
            expected_subject = page.expected_subject(tag, tagged_notes, {self.comment_1.comment_id: self.note_3})
            expected_body_start = page.expected_body_start(tag, tagged_notes, [self.comment_1])
            utils.assert_matching_advisor_name(page.visible_message_author(tag), self.other_advisor)
            assert self.student.sid in page.visible_message_student(tag)
            assert page.visible_message_subject(tag) == expected_subject
            assert page.visible_message_body(tag).startswith(expected_body_start)

    # READ AND UNREAD

    def test_open_message_marks_read(self):
        tag = self.notification_dashboard_page.tag_for(self.tags, self.note_1.record_id)
        self.notification_dashboard_page.click_message(tag)
        assert self.notification_dashboard_page.visible_detail_heading() == self.note_1.subject
        self.notification_dashboard_page.wait_for_unread_count(2)
        assert self.notification_dashboard_page.tag_for_db(self.test.advisor, tag).is_read

    def test_header_count_follows_reads(self):
        assert self.notification_dashboard_page.header_unread_messages_count() == 2

    def test_mark_unread(self):
        tag = self.notification_dashboard_page.tag_for(self.tags, self.note_1.record_id)
        self.notification_dashboard_page.mark_unread(tag)
        self.notification_dashboard_page.wait_for_unread_count(3)
        assert not self.notification_dashboard_page.tag_for_db(self.test.advisor, tag).is_read

    def test_mark_read(self):
        tag = self.notification_dashboard_page.tag_for(self.tags, self.note_2.record_id)
        self.notification_dashboard_page.mark_read(tag)
        self.notification_dashboard_page.wait_for_unread_count(2)
        assert self.notification_dashboard_page.tag_for_db(self.test.advisor, tag).is_read

    # FILTERS

    def test_filter_unread(self):
        self.notification_dashboard_page.select_filter('Unread')
        expected = [t.id for t in boa_utils.get_user_tags(self.test.advisor) if not t.is_read]
        assert self.notification_dashboard_page.visible_message_ids() == expected

    def test_filter_read(self):
        self.notification_dashboard_page.select_filter('Read')
        tag = self.notification_dashboard_page.tag_for(self.tags, self.note_2.record_id)
        assert self.notification_dashboard_page.visible_message_ids() == [tag.id]

    def test_filter_show_all(self):
        self.notification_dashboard_page.select_filter('Show All')
        assert self.notification_dashboard_page.visible_message_ids() == [t.id for t in self.tags]

    # ARCHIVE

    def test_archive(self):
        tag = self.notification_dashboard_page.tag_for(self.tags, self.note_2.record_id)
        self.notification_dashboard_page.archive(tag)
        assert tag.id not in self.notification_dashboard_page.visible_message_ids()
        assert [t.id for t in boa_utils.get_user_tags(self.test.advisor, archived=True)] == [tag.id]

    def test_archive_list(self):
        self.notification_dashboard_page.click_toggle_archive()
        tag = self.notification_dashboard_page.tag_for(self.tags, self.note_2.record_id)
        assert self.notification_dashboard_page.visible_message_ids() == [tag.id]
        assert self.notification_dashboard_page.visible_archived_count() == 1

    def test_unarchive(self):
        tag = self.notification_dashboard_page.tag_for(self.tags, self.note_2.record_id)
        self.notification_dashboard_page.unarchive(tag)
        assert self.notification_dashboard_page.visible_message_ids() == []
        assert boa_utils.get_user_tags(self.test.advisor, archived=True) == []

    def test_unarchived_back_in_inbox(self):
        self.notification_dashboard_page.click_toggle_archive()
        assert self.notification_dashboard_page.visible_message_ids() == [t.id for t in self.tags]

    # DETAIL

    def test_student_link_goes_to_tagged_comment(self):
        tag = self.notification_dashboard_page.tag_for(self.tags, self.comment_1.comment_id)
        self.notification_dashboard_page.click_message(tag)
        assert self.notification_dashboard_page.visible_detail_heading() == self.note_3.subject
        self.notification_dashboard_page.click_detail_student_link()
        self.student_page.wait_for_spinner(utils.get_medium_timeout())
        assert f'/student/{self.student.uid}' in self.driver.current_url
        assert self.driver.current_url.endswith(f'#timeline-note-{self.note_3.record_id}_comment-{self.comment_1.comment_id}')

    # TAGGING IN APPOINTMENT AND EFORM COMMENTS

    def test_tag_in_appt_comment(self):
        # The other advisor has logged in by now, so BOA has cached the CalNet name the test advisor types.
        boa_utils.set_user_calnet_name(self.other_advisor)
        self.student_page.load_page(self.appt_student)
        self.student_page.show_appts()
        self.student_page.expand_item(self.appt)
        self.appt_comment.body = f'User tag appointment comment body {self.test.test_id}'
        self.student_page.add_appt_comment_with_user_tag(self.appt, self.appt_comment, self.other_advisor)
        # The stored body ends with the tag, so match on the text typed before it.
        comment = next(c for c in boa_utils.get_appt_comments(self.appt) if c.body.startswith(self.appt_comment.body))
        self.appt_comment.comment_id = comment.comment_id
        comment_body_loc = self.student_page.appt_comment_body_loc(self.appt, self.appt_comment)
        assert self.student_page.visible_user_tags(comment_body_loc, self.other_advisor) == [f'@{self.other_advisor.full_name}']
        tags = boa_utils.get_user_tags(self.other_advisor)
        assert [(t.object_type, t.object_id) for t in tags] == [('comment', self.appt_comment.comment_id)]

    def test_tag_in_e_form_comment(self):
        self.student_page.load_page(self.e_form_student)
        self.student_page.show_e_forms()
        self.student_page.expand_item(self.e_form)
        self.e_form_comment.body = f'User tag eForm comment body {self.test.test_id}'
        self.student_page.add_e_form_comment_with_user_tag(self.e_form, self.e_form_comment, self.other_advisor)
        comment = next(c for c in boa_utils.get_e_form_comments(self.e_form) if c.body.startswith(self.e_form_comment.body))
        self.e_form_comment.comment_id = comment.comment_id
        self.e_form_comment.parent_type = comment.parent_type
        comment_body_loc = self.student_page.e_form_comment_body_loc(self.e_form, self.e_form_comment)
        assert self.student_page.visible_user_tags(comment_body_loc, self.other_advisor) == [f'@{self.other_advisor.full_name}']
        TestUserTag.other_advisor_tags = boa_utils.get_user_tags(self.other_advisor)
        assert [(t.object_type, t.object_id) for t in self.other_advisor_tags] == [
            ('comment', self.e_form_comment.comment_id),
            ('comment', self.appt_comment.comment_id),
        ]
        self.student_page.log_out()

    def test_other_advisor_inbox(self):
        self.homepage.dev_auth(self.other_advisor)
        assert self.homepage.header_unread_messages_count() == 2
        self.notification_dashboard_page.load_page()
        assert self.notification_dashboard_page.visible_message_ids() == [t.id for t in self.other_advisor_tags]

    def test_other_advisor_message_content(self):
        page = self.notification_dashboard_page
        for tag, comment, student in [
            (page.tag_for(self.other_advisor_tags, self.appt_comment.comment_id), self.appt_comment, self.appt_student),
            (page.tag_for(self.other_advisor_tags, self.e_form_comment.comment_id), self.e_form_comment, self.e_form_student),
        ]:
            app.logger.info(f'Checking the message for user tag {tag.id}')
            utils.assert_matching_advisor_name(page.visible_message_author(tag), self.test.advisor)
            assert student.sid in page.visible_message_student(tag)
            assert page.visible_message_body(tag).startswith(comment.body)

    def test_filter_appointments(self):
        tag = self.notification_dashboard_page.tag_for(self.other_advisor_tags, self.appt_comment.comment_id)
        self.notification_dashboard_page.select_filter('Appointments')
        assert self.notification_dashboard_page.visible_message_ids() == [tag.id]
        # Choosing a filter again toggles it off.
        self.notification_dashboard_page.select_filter('Appointments')

    def test_filter_e_forms(self):
        tag = self.notification_dashboard_page.tag_for(self.other_advisor_tags, self.e_form_comment.comment_id)
        self.notification_dashboard_page.select_filter('EForms')
        assert self.notification_dashboard_page.visible_message_ids() == [tag.id]
        self.notification_dashboard_page.select_filter('Show All')

    def test_appt_comment_student_link(self):
        tag = self.notification_dashboard_page.tag_for(self.other_advisor_tags, self.appt_comment.comment_id)
        self.notification_dashboard_page.click_message(tag)
        self.notification_dashboard_page.click_detail_student_link()
        self.student_page.wait_for_spinner(utils.get_medium_timeout())
        assert f'/student/{self.appt_student.uid}' in self.driver.current_url
        assert self.driver.current_url.endswith(f'#timeline-appointment-{self.appt.record_id}_comment-{self.appt_comment.comment_id}')

    def test_e_form_comment_student_link(self):
        tag = self.notification_dashboard_page.tag_for(self.other_advisor_tags, self.e_form_comment.comment_id)
        self.notification_dashboard_page.load_page()
        self.notification_dashboard_page.click_message(tag)
        self.notification_dashboard_page.click_detail_student_link()
        self.student_page.wait_for_spinner(utils.get_medium_timeout())
        assert f'/student/{self.e_form_student.uid}' in self.driver.current_url
        assert self.driver.current_url.endswith(f'#timeline-eForm-{self.e_form.record_id}_comment-{self.e_form_comment.comment_id}')

    # COMMENTS ON THE MESSAGES PAGE

    # Comments added and edited from the detail panel, by the other advisor on their appointment and eForm messages and
    # by the test advisor on a note message.
    messages_appt_comment = Comment({'parent': appt, 'parent_type': 'appointment'})
    messages_e_form_comment = Comment({'parent': e_form})
    messages_note_comment = NoteComment()

    def test_add_appt_comment(self):
        page = self.notification_dashboard_page
        page.load_page()
        page.click_message(page.tag_for(self.other_advisor_tags, self.appt_comment.comment_id))
        self.messages_appt_comment.body = f'Messages page appointment comment {utils.get_test_identifier()}'
        page.add_appt_comment(self.appt, self.messages_appt_comment)
        matching = [c for c in boa_utils.get_appt_comments(self.appt) if c.body == self.messages_appt_comment.body]
        assert len(matching) == 1
        self.messages_appt_comment.comment_id = matching[0].comment_id
        time.sleep(1)
        assert page.appt_comment_body_text(self.appt, self.messages_appt_comment) == self.messages_appt_comment.body
        # The new comment tags no one, so the other advisor's messages stay the same.
        assert page.visible_message_ids() == [t.id for t in self.other_advisor_tags]

    def test_edit_appt_comment(self):
        page = self.notification_dashboard_page
        self.messages_appt_comment.body = f'{self.messages_appt_comment.body} - EDITED'
        page.click_edit_appt_comment_button(self.appt, self.messages_appt_comment)
        page.wait_for_textbox_and_send_keys(
            page.appt_edit_comment_text_area_loc(self.appt, self.messages_appt_comment),
            self.messages_appt_comment.body,
        )
        page.save_edit_appt_comment(self.appt, self.messages_appt_comment)
        time.sleep(1)
        assert page.appt_comment_body_text(self.appt, self.messages_appt_comment) == self.messages_appt_comment.body
        saved = [c for c in boa_utils.get_appt_comments(self.appt) if c.comment_id == self.messages_appt_comment.comment_id]
        assert saved[0].body == self.messages_appt_comment.body

    def test_add_e_form_comment(self):
        page = self.notification_dashboard_page
        page.click_message(page.tag_for(self.other_advisor_tags, self.e_form_comment.comment_id))
        self.messages_e_form_comment.body = f'Messages page eForm comment {utils.get_test_identifier()}'
        page.add_e_form_comment(self.e_form, self.messages_e_form_comment)
        matching = [c for c in boa_utils.get_e_form_comments(self.e_form) if c.body == self.messages_e_form_comment.body]
        assert len(matching) == 1
        self.messages_e_form_comment.comment_id = matching[0].comment_id
        self.messages_e_form_comment.parent_type = matching[0].parent_type
        time.sleep(1)
        assert page.e_form_comment_body_text(self.e_form, self.messages_e_form_comment) == self.messages_e_form_comment.body

    def test_edit_e_form_comment(self):
        page = self.notification_dashboard_page
        self.messages_e_form_comment.body = f'{self.messages_e_form_comment.body} - EDITED'
        page.click_edit_e_form_comment_button(self.e_form, self.messages_e_form_comment)
        page.wait_for_textbox_and_send_keys(
            page.e_form_edit_comment_text_area_loc(self.e_form, self.messages_e_form_comment),
            self.messages_e_form_comment.body,
        )
        page.save_edit_e_form_comment(self.e_form, self.messages_e_form_comment)
        time.sleep(1)
        assert page.e_form_comment_body_text(self.e_form, self.messages_e_form_comment) == self.messages_e_form_comment.body
        saved = [c for c in boa_utils.get_e_form_comments(self.e_form) if c.comment_id == self.messages_e_form_comment.comment_id]
        assert saved[0].body == self.messages_e_form_comment.body
        page.log_out()

    def test_add_note_comment(self):
        page = self.notification_dashboard_page
        self.homepage.dev_auth(self.test.advisor)
        page.load_page()
        page.click_message(page.tag_for(self.tags, self.note_1.record_id))
        self.messages_note_comment.body = f'Messages page note comment {utils.get_test_identifier()}'
        page.add_comment(self.note_1, self.messages_note_comment)
        matching = [c for c in boa_utils.get_note_comments(self.note_1) if c.body == self.messages_note_comment.body]
        assert len(matching) == 1
        self.messages_note_comment.comment_id = matching[0].comment_id
        time.sleep(1)
        assert page.comment_body_text(self.note_1, self.messages_note_comment) == self.messages_note_comment.body
        # A note comment is a note, but an untagged one doesn't become a message.
        assert page.visible_message_ids() == [t.id for t in self.tags]

    def test_edit_note_comment(self):
        page = self.notification_dashboard_page
        self.messages_note_comment.body = f'{self.messages_note_comment.body} - EDITED'
        page.click_edit_comment_button(self.note_1, self.messages_note_comment)
        page.wait_for_textbox_and_send_keys(
            page.edit_comment_text_area_loc(self.note_1, self.messages_note_comment),
            self.messages_note_comment.body,
        )
        page.save_edit_comment(self.note_1, self.messages_note_comment)
        time.sleep(1)
        assert page.comment_body_text(self.note_1, self.messages_note_comment) == self.messages_note_comment.body
        saved = [c for c in boa_utils.get_note_comments(self.note_1) if c.comment_id == self.messages_note_comment.comment_id]
        assert saved[0].body == self.messages_note_comment.body
