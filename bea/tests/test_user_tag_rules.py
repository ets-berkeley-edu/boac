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

from bea.config.bea_test_config import BEATestConfig
from bea.models.department import Department
from bea.models.notes_and_appts.comment import Comment
from bea.models.notes_and_appts.note import Note
from bea.models.notes_and_appts.note_batch import NoteBatch
from bea.models.notes_and_appts.note_comment import NoteComment
from bea.models.notes_and_appts.note_template import NoteTemplate
from bea.test_utils import boa_utils, nessie_timeline_utils, utils

# A made-up number. Template editors have no tag picker, so "@" plus digits is how a tag would get into a template.
RAW_TAG_TEXT = ' @1234567'


def _wait_for_saved_body(note, text):
    # Returns the stored note once its body holds `text`. A draft save returns before the row is guaranteed visible here.
    for _ in range(utils.get_short_timeout()):
        saved = boa_utils.get_notes_by_ids([note.record_id])[0]
        if text in (saved.body or ''):
            return saved
        time.sleep(1)
    raise AssertionError(f'Note {note.record_id} body never contained the expected text')


def _discard_new_note(page):
    # Discarding a note that has text asks for confirmation; an empty one closes right away.
    page.click_cancel_new_note()
    time.sleep(1)
    if page.is_present(page.CONFIRM_DELETE_OR_DISCARD):
        page.confirm_delete_or_discard()


@pytest.mark.usefixtures('page_objects')
class TestUserTagRules:
    """Tag sync on save, the invalid-tag warning and its rules, how the picker reads typed text, and the template block.

    The writer is a CE3 advisor who can make notes private. The tagged user is an L&S advisor, who can read ordinary
    notes but not private ones. The Messages page is covered by test_user_tag.py.
    """

    test = BEATestConfig()
    test.user_tag_rules()
    writer = test.advisor
    random.shuffle(test.students)
    student = test.students[0]
    second_student = test.students[1]

    tagged_config = BEATestConfig()
    tagged_config.user_role_l_and_s(test)
    tagged = tagged_config.advisor

    # Like test_user_tag, use a Calendly or YCBM appointment rather than a legacy SIS one. QA may have none.
    appt_student = None
    appt = None
    for _student in test.test_students:
        _appts = nessie_timeline_utils.get_ycbm_appts(_student) + nessie_timeline_utils.get_calendly_appts(_student)
        if _appts:
            appt_student = _student
            appt = _appts[0]
            break

    app.logger.info(f'Writer UID {writer.uid}, tagged user UID {tagged.uid}')

    # Each group works on its own notes, so a failure in one group doesn't leave the next with a half-edited note.
    sync_note = Note({'advisor': writer})
    sync_comment = NoteComment()
    # Left in place when the note is deleted, to prove a note delete also removes its comments' tags.
    kept_comment = NoteComment()
    draft_note = Note({'advisor': writer, 'is_draft': True})
    appt_comment = Comment({'parent': appt, 'parent_type': 'appointment'})
    batch_note = NoteBatch({'advisor': writer, 'students': []})
    private_note = Note({'advisor': writer})
    # Spelled out because a list comprehension in a class body can't see class names like `writer`.
    picker_notes = [
        Note({'advisor': test.advisor}),
        Note({'advisor': test.advisor}),
        Note({'advisor': test.advisor}),
        Note({'advisor': test.advisor}),
        Note({'advisor': test.advisor}),
    ]
    template_note = Note({'advisor': writer})
    template = NoteTemplate({})

    @property
    def body_loc(self):
        # The editor being worked in is the only CKEditor on the page, so the first one matches it.
        return self.student_page.NOTE_BODY_TEXT_AREA

    def _switch_to_admin(self):
        # Only admins can delete comments and published notes, so deletes run as admin.
        self.homepage.switch_user()

    def _switch_to_writer(self):
        self.homepage.switch_user(self.writer)

    @property
    def first_and_last(self):
        parts = self.tagged.full_name.split()
        return parts[0], parts[-1]

    # SETUP

    def test_setup(self):
        # Logging each user in caches the CalNet name the picker matches on. The writer stays logged in afterward.
        for user in [self.tagged, self.writer]:
            self.homepage.load_page()
            self.homepage.dev_auth(user)
            boa_utils.set_user_calnet_name(user)
            boa_utils.delete_user_tags(user)
            if user is self.tagged:
                self.homepage.log_out()
        # Drafts left by an earlier run would collide with this run's draft.
        self.homepage.click_draft_notes()
        self.draft_notes_page.delete_all_drafts()
        assert self.writer.uid != self.tagged.uid
        # The private-note rule only applies when the tagged user isn't a CE3 advisor.
        assert Department.ZCEEE not in (self.tagged.depts or [])

    # TAG SYNC ON SAVE

    def test_publish_creates_tag(self):
        self.sync_note.subject = f'Tag sync subject {utils.get_test_identifier()}'
        self.sync_note.body = f'Tag sync body {self.test.test_id}'
        self.student_page.load_page(self.student)
        self.student_page.create_note_with_user_tag(self.sync_note, self.tagged, self.student)
        rows = boa_utils.get_user_tag_rows(self.tagged, self.sync_note.record_id)
        assert len(rows) == 1
        assert rows[0].deleted_date is None

    def test_remove_tag_on_edit(self):
        page = self.student_page
        page.expand_item(self.sync_note)
        page.click_edit_note_button(self.sync_note)
        page.replace_editor_text(self.body_loc, self.sync_note.body)
        page.save_note_edit(self.sync_note)
        rows = boa_utils.get_user_tag_rows(self.tagged, self.sync_note.record_id)
        assert len(rows) == 1
        assert rows[0].deleted_date is not None

    def test_re_add_tag_on_edit(self):
        # A tag added back gets a new row; the removed one stays deleted.
        page = self.student_page
        page.expand_item(self.sync_note)
        page.click_edit_note_button(self.sync_note)
        page.enter_user_tag(self.body_loc, self.tagged)
        page.save_note_edit(self.sync_note)
        rows = boa_utils.get_user_tag_rows(self.tagged, self.sync_note.record_id)
        assert len(rows) == 2
        assert rows[0].deleted_date is None
        assert rows[1].deleted_date is not None
        assert rows[0].id != rows[1].id

    def test_delete_comment_soft_deletes_tag(self):
        page = self.student_page
        page.expand_item(self.sync_note)
        for comment, label in [(self.sync_comment, 'deleted'), (self.kept_comment, 'kept')]:
            comment.body = f'Tag sync {label} comment {self.test.test_id}'
            page.add_comment_with_user_tag(self.sync_note, comment, self.tagged)
            # The stored body ends with the tag, so match on the text typed before it.
            saved = next(c for c in boa_utils.get_note_comments(self.sync_note) if c.body.startswith(comment.body))
            comment.comment_id = saved.comment_id
            rows = boa_utils.get_user_tag_rows(self.tagged, comment.comment_id)
            assert len(rows) == 1
            assert rows[0].deleted_date is None
        self._switch_to_admin()
        page.load_page(self.student)
        page.show_notes()
        page.expand_item(self.sync_note)
        page.delete_comment(self.sync_note, self.sync_comment)
        assert all(t.deleted_date for t in boa_utils.get_user_tag_rows(self.tagged, self.sync_comment.comment_id))
        assert all(t.deleted_date is None for t in boa_utils.get_user_tag_rows(self.tagged, self.kept_comment.comment_id))

    def test_delete_note_soft_deletes_tags(self):
        # Still the admin from the comment delete.
        self.student_page.delete_note(self.sync_note)
        rows = boa_utils.get_user_tag_rows(self.tagged, self.sync_note.record_id)
        assert len(rows) == 2
        assert all(t.deleted_date for t in rows)
        assert all(t.deleted_date for t in boa_utils.get_user_tag_rows(self.tagged, self.kept_comment.comment_id))

    def test_deleted_note_leaves_messages(self):
        page = self.notification_dashboard_page
        self.homepage.switch_user(self.tagged)
        page.load_page()
        assert page.message_key(self.sync_note) not in page.visible_message_keys()
        self._switch_to_writer()

    def test_draft_records_no_tag(self):
        # Draft saves skip the tag check and sync, so a tagged draft records nothing until it's published.
        page = self.student_page
        self.draft_note.subject = f'Tag draft subject {utils.get_test_identifier()}'
        self.draft_note.body = f'Tag draft body {self.test.test_id}'
        page.load_page(self.student)
        page.click_create_new_note()
        page.enter_new_note_subject(self.draft_note)
        page.wait_for_draft_note(self.draft_note)
        page.enter_note_body(self.draft_note)
        page.enter_user_tag(self.body_loc, self.tagged)
        page.click_save_as_draft()
        # Check the tag really is in the saved draft, so "no rows" can't pass just because the tag never got typed.
        saved = _wait_for_saved_body(self.draft_note, f'@{self.tagged.uid}')
        assert saved.is_draft
        assert boa_utils.get_user_tag_rows(self.tagged, self.draft_note.record_id) == []

    def test_publish_draft_creates_tag(self):
        page = self.student_page
        page.load_page(self.student)
        page.show_notes()
        page.expand_item(self.draft_note)
        page.click_edit_note_button(self.draft_note)
        page.save_note_edit(self.draft_note)
        self.draft_note.is_draft = False
        rows = boa_utils.get_user_tag_rows(self.tagged, self.draft_note.record_id)
        assert len(rows) == 1
        assert rows[0].deleted_date is None

    def test_appt_comment_delete_soft_deletes_tag(self):
        if self.appt is None:
            pytest.skip('No YCBM or Calendly appointment among test students')
        page = self.student_page
        page.load_page(self.appt_student)
        page.show_appts()
        page.expand_item(self.appt)
        self.appt_comment.body = f'Tag sync appointment comment {self.test.test_id}'
        page.add_appt_comment_with_user_tag(self.appt, self.appt_comment, self.tagged)
        comment = next(c for c in boa_utils.get_appt_comments(self.appt) if c.body.startswith(self.appt_comment.body))
        self.appt_comment.comment_id = comment.comment_id
        rows = boa_utils.get_user_tag_rows(self.tagged, self.appt_comment.comment_id, 'comment')
        assert len(rows) == 1
        assert rows[0].deleted_date is None
        self._switch_to_admin()
        page.load_page(self.appt_student)
        page.show_appts()
        page.expand_item(self.appt)
        page.delete_appt_comment(self.appt, self.appt_comment)
        assert all(t.deleted_date for t in boa_utils.get_user_tag_rows(self.tagged, self.appt_comment.comment_id, 'comment'))
        self._switch_to_writer()

    # INVALID-TAG WARNING AND RULES

    @property
    def batch_reason(self):
        # Matches INVALID_USER_TAG_REASONS in src/lib/user-tags.ts, after the person's name.
        return f"{self.tagged.full_name} can't be tagged in a note sent to more than one student"

    @property
    def private_reason(self):
        return f"{self.tagged.full_name} can't read private notes"

    def test_batch_warning(self):
        # The picker suggests no one once a note has two students, so tag first and then add the second student.
        page = self.homepage
        self.batch_note.subject = f'Tag batch subject {utils.get_test_identifier()}'
        self.batch_note.body = f'Tag batch body {self.test.test_id}'
        page.load_page()
        page.click_create_note_batch()
        page.add_students_to_batch(self.batch_note, [self.student])
        page.enter_new_note_subject(self.batch_note)
        page.enter_note_body(self.batch_note)
        page.enter_user_tag(self.body_loc, self.tagged)
        page.add_students_to_batch(self.batch_note, [self.second_student])
        assert page.wait_for_user_tag_warning(1) == [self.batch_reason]
        assert page.is_textbox_aria_invalid(self.body_loc)
        assert page.user_tag_warning_id(self.body_loc)
        assert not page.is_save_note_button_enabled()

    def test_batch_warning_clears(self):
        page = self.homepage
        page.remove_students_from_batch(self.batch_note, [self.second_student])
        assert page.wait_for_user_tag_warning(0) == []
        assert not page.is_textbox_aria_invalid(self.body_loc)
        assert page.is_save_note_button_enabled()
        _discard_new_note(page)

    def test_private_warning(self):
        page = self.student_page
        self.private_note.subject = f'Tag private subject {utils.get_test_identifier()}'
        self.private_note.body = f'Tag private body {self.test.test_id}'
        page.load_page(self.student)
        page.create_note_with_user_tag(self.private_note, self.tagged, self.student)
        page.expand_item(self.private_note)
        page.click_edit_note_button(self.private_note)
        page.wait_for_element_and_click(page.PRIVATE_RADIO)
        assert page.wait_for_user_tag_warning(1) == [self.private_reason]
        assert not page.is_save_note_edit_enabled()

    def test_private_warning_clears_when_public(self):
        page = self.student_page
        page.wait_for_element_and_click(page.UNIVERSAL_RADIO)
        assert page.wait_for_user_tag_warning(0) == []
        assert page.is_save_note_edit_enabled()

    def test_private_save_after_removing_tag(self):
        page = self.student_page
        page.wait_for_element_and_click(page.PRIVATE_RADIO)
        page.wait_for_user_tag_warning(1)
        page.replace_editor_text(self.body_loc, self.private_note.body)
        assert page.wait_for_user_tag_warning(0) == []
        page.save_note_edit(self.private_note)
        self.private_note.is_private = True
        rows = boa_utils.get_user_tag_rows(self.tagged, self.private_note.record_id)
        assert len(rows) == 1
        assert rows[0].deleted_date is not None

    def test_self_not_suggested(self):
        # The picker leaves out anyone the save would reject, so the writer never sees their own name.
        # Reload first: if a private-note test failed mid-edit, New Note would be disabled.
        page = self.student_page
        page.load_page(self.student)
        page.click_create_new_note()
        page.wait_for_note_body_editor()
        page.type_user_tag_text(self.body_loc, f' @{self.writer.full_name}')
        # Other people whose names contain the same words may be listed; the writer must not be.
        message = page.user_tag_dropdown_message()
        assert message in [None, f"No one you can tag matches '{self.writer.full_name}'."]
        assert not page.is_present(page.user_tag_option_loc(self.writer))
        _discard_new_note(page)

    # PICKER PARSING

    def _start_picker_note(self, note, label):
        page = self.student_page
        note.subject = f'Tag picker {label} {utils.get_test_identifier()}'
        note.body = f'Tag picker {label} body {self.test.test_id}'
        page.load_page(self.student)
        page.click_create_new_note()
        page.enter_new_note_subject(note)
        page.enter_note_body(note)

    def test_reverse_order_finds_user(self):
        # Typed words match the name in any order.
        page = self.student_page
        note = self.picker_notes[0]
        first, last = self.first_and_last
        self._start_picker_note(note, 'reverse')
        page.type_user_tag_text(self.body_loc, f' @{last} {first}')
        page.wait_for_element_and_click(page.user_tag_option_loc(self.tagged))
        page.click_save_new_note()
        page.set_new_note_id(note, self.student)
        rows = boa_utils.get_user_tag_rows(self.tagged, note.record_id)
        assert len(rows) == 1
        assert rows[0].deleted_date is None

    def test_space_after_at_is_not_a_tag(self):
        page = self.student_page
        note = self.picker_notes[1]
        first, _last = self.first_and_last
        self._start_picker_note(note, 'space')
        page.type_user_tag_text(self.body_loc, f' @ {first}')
        # The lookup would fire 250 ms after typing stops, so two seconds is ample time for a dropdown to appear.
        time.sleep(2)
        assert not page.is_user_tag_dropdown_open()
        page.click_save_new_note()
        page.set_new_note_id(note, self.student)
        assert boa_utils.get_user_tag_rows(self.tagged, note.record_id) == []

    def test_double_space_ends_tag(self):
        page = self.student_page
        note = self.picker_notes[2]
        first, last = self.first_and_last
        self._start_picker_note(note, 'double space')
        page.type_user_tag_text(self.body_loc, f' @{first}')
        page.when_present(page.USER_TAG_DROPDOWN, utils.get_short_timeout())
        page.type_user_tag_text(self.body_loc, f'  {last}')
        time.sleep(2)
        assert not page.is_user_tag_dropdown_open()
        page.click_save_new_note()
        page.set_new_note_id(note, self.student)
        assert boa_utils.get_user_tag_rows(self.tagged, note.record_id) == []

    def test_typed_uid_is_not_a_tag(self):
        # A UID typed without picking anyone is plain text, even though that person may be tagged here.
        page = self.student_page
        note = self.picker_notes[3]
        self._start_picker_note(note, 'typed UID')
        page.type_user_tag_text(self.body_loc, f' @{self.tagged.uid}')
        # Wait for the person to be offered, so this can't pass just because the lookup found no one.
        page.when_present(page.user_tag_option_loc(self.tagged), utils.get_short_timeout())
        page.type_user_tag_text(self.body_loc, ' is plain text')
        page.click_save_new_note()
        page.set_new_note_id(note, self.student)
        assert boa_utils.get_user_tag_rows(self.tagged, note.record_id) == []

    def test_picked_uid_is_a_tag(self):
        page = self.student_page
        note = self.picker_notes[4]
        self._start_picker_note(note, 'picked UID')
        page.type_user_tag_text(self.body_loc, f' @{self.tagged.uid}')
        page.wait_for_element_and_click(page.user_tag_option_loc(self.tagged))
        page.click_save_new_note()
        page.set_new_note_id(note, self.student)
        rows = boa_utils.get_user_tag_rows(self.tagged, note.record_id)
        assert len(rows) == 1
        assert rows[0].deleted_date is None

    # TEMPLATES

    def test_tagged_note_cannot_be_template(self):
        # A template copies the body as-is, so a note with a tag can't be saved as one.
        page = self.student_page
        self.template_note.subject = f'Tag template subject {utils.get_test_identifier()}'
        self.template_note.body = f'Tag template body {self.test.test_id}'
        page.load_page(self.student)
        page.click_create_new_note()
        page.enter_new_note_subject(self.template_note)
        page.enter_note_body(self.template_note)
        page.enter_user_tag(self.body_loc, self.tagged)
        page.when_present(page.TEMPLATE_USER_TAG_HINT, utils.get_short_timeout())
        assert not page.is_save_as_template_enabled()
        page.replace_editor_text(self.body_loc, self.template_note.body)
        page.when_not_present(page.TEMPLATE_USER_TAG_HINT, utils.get_short_timeout())
        assert page.is_save_as_template_enabled()

    def test_template_edit_blocks_raw_tag(self):
        page = self.student_page
        self.template.title = f'Tag rules {self.test.test_id}'
        page.create_template(self.template, self.template_note)
        page.wait_for_new_note_modal_not_present()
        page.click_create_new_note()
        page.click_edit_template(self.template)
        page.wait_for_note_body_editor()
        page.type_user_tag_text(self.body_loc, RAW_TAG_TEXT)
        page.when_present(page.TEMPLATE_USER_TAG_HINT, utils.get_short_timeout())
        assert not page.is_update_template_enabled()
        page.replace_editor_text(self.body_loc, self.template_note.body)
        page.when_not_present(page.TEMPLATE_USER_TAG_HINT, utils.get_short_timeout())
        assert page.is_update_template_enabled()
        _discard_new_note(page)
        page.wait_for_template_edit_not_present()
        # Clean up so a later run can reuse the title.
        page.click_create_new_note()
        page.delete_template(self.template)
        _discard_new_note(page)

    def test_peer_template_blocks_raw_tag(self):
        manager = boa_utils.get_active_peer_advisor_manager()
        if manager is None:
            pytest.skip('No active peer advising manager')
        page = self.pam_page
        self.homepage.switch_user(manager)
        self.homepage.click_pam_link()
        page.click_note_templates_tab()
        page.wait_for_element_and_click(page.CREATE_PEER_TEMPLATE_BTN)
        page.enter_peer_template_name(f'Tag rules {self.test.test_id}')
        page.wait_for_note_body_editor()
        page.type_user_tag_text(page.NOTE_BODY_TEXT_AREA, RAW_TAG_TEXT)
        page.when_present(page.PEER_TEMPLATE_USER_TAG_HINT, utils.get_short_timeout())
        assert not page.is_save_peer_template_enabled()
        page.click_cancel_peer_template()
        self.homepage.log_out()
