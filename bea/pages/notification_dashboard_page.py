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

    # Each list item is a note, appointment or eForm the user is tagged in, so items are found by that record.

    def message_key(self, item):
        # A Note, Appointment or TimelineEForm, as BOA names its list item: e.g. 'note-123'.
        return f'{self.item_type(item)}-{item.record_id}'

    def message_loc(self, item, suffix):
        return By.ID, f'{self.message_key(item)}-{suffix}'

    def visible_message_keys(self):
        # Wait out the list's loading bar before reading it.
        time.sleep(1)
        return [el.get_dom_attribute('id').removesuffix('-select-btn') for el in self.elements(self.MESSAGE_SELECT_BUTTON)]

    def is_message_present(self, item):
        return self.is_present(self.message_loc(item, 'select-btn'))

    def wait_for_message_gone(self, item):
        self.when_not_present(self.message_loc(item, 'select-btn'), utils.get_short_timeout())

    def visible_message_author(self, item):
        return self.element(self.message_loc(item, 'author')).text.strip()

    def visible_message_student(self, item):
        return self.element(self.message_loc(item, 'student')).text.strip()

    def visible_message_subject(self, item):
        return self.element(self.message_loc(item, 'subject')).text.strip()

    def visible_message_body(self, item):
        return self.element(self.message_loc(item, 'body')).text.strip()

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

    def click_message(self, item):
        app.logger.info(f'Opening the message for {self.message_key(item)}')
        self.wait_for_element_and_click(self.message_loc(item, 'select-btn'))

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

    def choose_message_action(self, item, title):
        app.logger.info(f'Choosing "{title}" for {self.message_key(item)}')
        self.wait_for_element_and_click(self.message_loc(item, 'context-menu-btn'))
        self.wait_for_element_and_click(self.open_menu_option_loc(title))

    def mark_read(self, item):
        self.choose_message_action(item, 'Mark Read')

    def mark_unread(self, item):
        self.choose_message_action(item, 'Mark Unread')

    def archive(self, item):
        self.choose_message_action(item, 'Archive')
        self.wait_for_message_gone(item)

    def unarchive(self, item):
        self.choose_message_action(item, 'Unarchive')
        self.wait_for_message_gone(item)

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
    def tags_for_db(user, object_ids, archived=False):
        # The user's tags in BOA's database on the given notes or comments, newest first.
        object_ids = [str(i) for i in object_ids]
        return [t for t in boa_utils.get_user_tags(user, archived=archived) if t.object_id in object_ids]
