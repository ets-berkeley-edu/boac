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

import time

from flask import current_app as app
from selenium.webdriver.common.by import By
from selenium.webdriver.support.wait import WebDriverWait as Wait

from bea.pages.student_page_advising_note import StudentPageAdvisingNote
from bea.pages.student_page_appointment import StudentPageAppointment
from bea.pages.student_page_e_form import StudentPageEForm
from bea.test_utils import boa_utils, utils


class NotificationDashboardPage(StudentPageAdvisingNote, StudentPageAppointment, StudentPageEForm):
    """The /messages page, where users see the notes and comments that tag them."""

    PAGE_HEADING = By.XPATH, '//h1[text()="Messages"]'
    FILTER_MENU_BUTTON = By.ID, 'message-filters-menu-btn'
    TOGGLE_SHOW_ARCHIVE_BUTTON = By.ID, 'toggle-archive-btn'
    UNREAD_COUNT = By.ID, 'notifications-unread-count'
    ARCHIVED_COUNT = By.ID, 'notifications-archived-count'
    NO_MATCHING_MESSAGES = By.ID, 'no-messages-match-filters'
    SHOW_MORE_BUTTON = By.ID, 'show-more-btn'
    MESSAGE_SELECT_BUTTON = By.XPATH, '//button[contains(@id, "-select-btn")]'
    DETAIL_HEADING = By.ID, 'detail-header'
    DETAIL_STUDENT_LINK = By.ID, 'link-to-timeline-message'

    def load_page(self):
        app.logger.info('Loading the Notification Dashboard page')
        self.navigate_to(f'{boa_utils.get_boa_base_url()}/messages')
        self.when_present(self.PAGE_HEADING, utils.get_long_timeout())

    # List

    @staticmethod
    def message_loc(user_tag, suffix):
        return By.ID, f'{user_tag.object_type}-{user_tag.id}-{suffix}'

    def visible_message_ids(self):
        # Wait out the list's loading bar before reading it.
        time.sleep(1)
        return [int(el.get_dom_attribute('id').split('-')[1]) for el in self.elements(self.MESSAGE_SELECT_BUTTON)]

    def is_message_present(self, user_tag):
        return self.is_present(self.message_loc(user_tag, 'select-btn'))

    def wait_for_message_gone(self, user_tag):
        self.when_not_present(self.message_loc(user_tag, 'select-btn'), utils.get_short_timeout())

    def visible_message_author(self, user_tag):
        return self.element(self.message_loc(user_tag, 'tag-created-by')).text.strip()

    def visible_message_student(self, user_tag):
        return self.element(self.message_loc(user_tag, 'student')).text.strip()

    def visible_message_subject(self, user_tag):
        return self.element(self.message_loc(user_tag, 'subject')).text.strip()

    def visible_message_body(self, user_tag):
        return self.element(self.message_loc(user_tag, 'body')).text.strip()

    def visible_unread_count(self):
        # Reads "3 New".
        self.when_present(self.UNREAD_COUNT, utils.get_short_timeout())
        return int(self.element(self.UNREAD_COUNT).text.split()[0])

    def wait_for_unread_count(self, count):
        # Read and unread changes save in the background, so the count catches up a moment after the click.
        Wait(self.driver, utils.get_short_timeout()).until(lambda _: self.visible_unread_count() == count)

    def visible_archived_count(self):
        # Reads "3 Msgs." or "1 Msg.".
        self.when_present(self.ARCHIVED_COUNT, utils.get_short_timeout())
        return int(self.element(self.ARCHIVED_COUNT).text.split()[0])

    def click_message(self, user_tag):
        app.logger.info(f'Opening the message for user tag {user_tag.id}')
        self.wait_for_element_and_click(self.message_loc(user_tag, 'select-btn'))

    def click_show_more(self):
        app.logger.info('Clicking Show More')
        self.wait_for_element_and_click(self.SHOW_MORE_BUTTON)

    def click_toggle_archive(self):
        app.logger.info('Clicking the Show/Hide Archive button')
        self.wait_for_element_and_click(self.TOGGLE_SHOW_ARCHIVE_BUTTON)

    # Context menu

    @staticmethod
    def open_menu_option_loc(title):
        return By.XPATH, f'//div[contains(@class, "v-overlay--active")]//div[contains(@class, "v-list-item-title")][normalize-space(.)="{title}"]'

    def choose_message_action(self, user_tag, title):
        app.logger.info(f'Choosing "{title}" for user tag {user_tag.id}')
        self.wait_for_element_and_click(self.message_loc(user_tag, 'context-menu-btn'))
        self.wait_for_element_and_click(self.open_menu_option_loc(title))

    def mark_read(self, user_tag):
        self.choose_message_action(user_tag, 'Mark Read')

    def mark_unread(self, user_tag):
        self.choose_message_action(user_tag, 'Mark Unread')

    def archive(self, user_tag):
        self.choose_message_action(user_tag, 'Archive')
        self.wait_for_message_gone(user_tag)

    def unarchive(self, user_tag):
        self.choose_message_action(user_tag, 'Unarchive')
        self.wait_for_message_gone(user_tag)

    # Filters

    def select_filter(self, title):
        # Picks one option in the Filter menu, e.g. "Unread" or "Notes", then closes the menu.
        app.logger.info(f'Selecting message filter "{title}"')
        self.wait_for_element_and_click(self.FILTER_MENU_BUTTON)
        self.wait_for_element_and_click(self.open_menu_option_loc(title))
        self.hit_escape()

    # Detail panel

    def visible_detail_heading(self):
        self.when_present(self.DETAIL_HEADING, utils.get_short_timeout())
        return self.element(self.DETAIL_HEADING).text.strip()

    def click_detail_student_link(self):
        app.logger.info('Clicking the student link in the message detail')
        self.wait_for_element_and_click(self.DETAIL_STUDENT_LINK)

    # Expected values

    @staticmethod
    def expected_subject(user_tag, notes, comment_notes):
        # The subject the list shows for a tag. notes are the tagged notes; comment_notes maps the id of each tagged note
        # comment to the note it is on, since a tag in a note comment is listed under its parent note's subject.
        if user_tag.object_id in comment_notes:
            return comment_notes[user_tag.object_id].subject
        return next(n for n in notes if n.record_id == user_tag.object_id).subject

    @staticmethod
    def expected_body_start(user_tag, notes, comments):
        # The list previews the text that holds the tag. The tag itself comes last, so check what's typed before it.
        comment = next((c for c in comments if c.comment_id == user_tag.object_id), None)
        if comment:
            return comment.body
        return next(n for n in notes if n.record_id == user_tag.object_id).body

    @staticmethod
    def tag_for(user_tags, record_id):
        # The tag of the note or comment with that id.
        return next(t for t in user_tags if t.object_id == record_id)

    @staticmethod
    def tag_for_db(user, user_tag):
        # The tag's current state in BOA's database. Archived tags aren't in the inbox, so look in both lists.
        user_tags = boa_utils.get_user_tags(user) + boa_utils.get_user_tags(user, archived=True)
        return next(t for t in user_tags if t.id == user_tag.id)
