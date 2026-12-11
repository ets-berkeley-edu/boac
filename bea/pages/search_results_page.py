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
import time

from flask import current_app as app
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as ec
from selenium.webdriver.support.wait import WebDriverWait as Wait

from bea.pages.list_view_admit_pages import ListViewAdmitPages
from bea.test_utils import utils


class SearchResultsPage(ListViewAdmitPages):

    RESULTS_LOADED_MSG = By.XPATH, '//h1[text()="Search Results"]'
    NO_RESULTS_MSG = By.XPATH, '//div[contains(text(), "No results found for")]'
    EDIT_SEARCH_BUTTON = By.ID, 'edit-search-btn'

    def wait_for_no_results(self):
        self.when_present(self.NO_RESULTS_MSG, utils.get_short_timeout())

    def click_edit_search(self):
        self.wait_for_element_and_click(self.EDIT_SEARCH_BUTTON)

    @staticmethod
    def expected_note_or_appt_date_format(date_time):
        return date_time.strftime('%b %-d, %Y')

    # ADMIT SEARCH

    ADMIT_RESULTS_BUTTON = By.ID, 'search-results-tab-admits'
    ADMIT_RESULTS_COUNT = By.ID, 'search-results-count-admits'

    def are_admits_in_results(self):
        self.wait_for_spinner()
        return self.is_present(self.ADMIT_RESULTS_BUTTON)

    def click_admit_results_tab(self):
        self.wait_for_page_and_click(self.ADMIT_RESULTS_BUTTON)

    def admit_search_results_count(self):
        self.wait_for_spinner()
        return self.element(self.ADMIT_RESULTS_COUNT).text

    @staticmethod
    def admit_link_loc(admit):
        return By.ID, f'link-to-admit-{admit.sid}'

    def is_admit_in_search_result(self, admit):
        self.wait_for_page_and_click(self.ADMIT_RESULTS_BUTTON)
        time.sleep(1)
        count = self.admit_search_results_count()
        if count == '50+':
            app.logger.info(f'Skipping test with UID {admit.sid} because there are too many results')
        else:
            self.when_present(self.admit_link_loc(admit), utils.get_short_timeout())
        return True

    def click_admit_result(self, admit):
        self.wait_for_element_and_click(self.ADMIT_RESULTS_BUTTON)
        self.wait_for_element_and_click(self.admit_link_loc(admit))
        self.wait_for_spinner()

    # STUDENT SEARCH

    STUDENT_RESULTS_BUTTON = By.ID, 'search-results-tab-students'
    STUDENT_RESULTS_COUNT = By.ID, 'search-results-count-students'

    def are_students_in_results(self):
        self.wait_for_spinner()
        return self.is_present(self.STUDENT_RESULTS_BUTTON)

    def student_search_results_count(self):
        self.wait_for_spinner()
        return self.element(self.STUDENT_RESULTS_COUNT).text

    @staticmethod
    def student_link_loc(student):
        return By.ID, f'link-to-student-{student.uid}'

    def is_student_in_search_result(self, student):
        self.wait_for_spinner()
        self.wait_for_element_and_click(self.STUDENT_RESULTS_BUTTON)
        time.sleep(1)
        count = self.student_search_results_count()
        if count == '50+':
            app.logger.info(f'Skipping test with UID {student.uid} because there are too many results')
        else:
            self.when_present(self.student_link_loc(student), utils.get_short_timeout())
        return True

    def click_student_result(self, student):
        self.wait_for_element_and_click(self.STUDENT_RESULTS_BUTTON)
        self.wait_for_element_and_click(self.student_link_loc(student))
        self.wait_for_spinner()

    # CLASS SEARCH

    CLASS_RESULTS_BUTTON = By.ID, 'search-results-tab-courses'
    CLASS_RESULTS_COUNT = By.ID, 'search-results-count-courses'
    CLASS_ROW = By.XPATH, '//*[contains(@id, "course-results-page-h")]/../following-sibling::table/tr'
    PARTIAL_RESULTS_MSG = By.XPATH, '//div[text()=" Showing the first 50 classes. "]'

    def are_classes_in_results(self):
        self.wait_for_spinner()
        return self.is_present(self.CLASS_RESULTS_BUTTON)

    def class_search_results_count(self):
        self.wait_for_spinner()
        return self.element(self.CLASS_RESULTS_COUNT).text

    @staticmethod
    def class_link(course_code, section_number):
        return By.XPATH, f'//a[contains(.,"{course_code}")][contains(.,"{section_number}")]'

    def is_class_in_search_result(self, course_code, section_number):
        count = self.class_search_results_count()
        if count == '50+':
            app.logger.info(f'Skipping test with class {course_code} because there are too many results')
        else:
            self.wait_for_element_and_click(self.CLASS_RESULTS_BUTTON)
            time.sleep(1)
            self.when_present(self.class_link(course_code, section_number), utils.get_short_timeout())
        return True

    def click_class_result(self, course_code, section_number):
        self.wait_for_element_and_click(self.CLASS_RESULTS_BUTTON)
        self.wait_for_element_and_click(self.class_link(course_code, section_number))
        self.wait_for_spinner()

    # NOTES

    NOTE_RESULTS_BUTTON = By.ID, 'search-results-tab-notes'
    NOTE_RESULTS_COUNT = By.ID, 'search-results-count-notes'
    NOTE_SEARCH_RESULT = By.XPATH, '//div[@class="advising-note-search-result"]//a'

    def are_notes_in_results(self):
        self.wait_for_spinner()
        return self.is_present(self.NOTE_RESULTS_BUTTON)

    def note_results_count(self):
        return self.element(self.NOTE_RESULTS_COUNT).text

    def wait_for_note_search_result_rows(self):
        self.wait_for_spinner()
        Wait(self.driver, utils.get_short_timeout()).until(ec.presence_of_all_elements_located(self.NOTE_SEARCH_RESULT))

    @staticmethod
    def note_link(note):
        return By.XPATH, f'//a[contains(@href, "note-{note.record_id}")]'

    def wait_for_note_search_result_count(self):
        self.wait_for_spinner(timeout=utils.get_medium_timeout())
        time.sleep(1)
        assert self.is_present(self.RESULTS_LOADED_MSG)
        time.sleep(1)
        if self.is_present(self.NO_RESULTS_MSG):
            app.logger.info(self.element(self.NO_RESULTS_MSG).text)
            count = '0'
        else:
            count = self.note_results_count()
        app.logger.info(f'Note search results count is {count}')
        return count

    def is_note_in_search_result(self, note):
        return True if self.is_present(self.note_link(note)) else False

    def assert_note_result_present(self, note):
        count = self.wait_for_note_search_result_count()
        if count == '20+':
            app.logger.info(f'Skipping test with note {note.record_id} because there are too many results')
        else:
            if count != '0':
                self.wait_for_element_and_click(self.NOTE_RESULTS_BUTTON)
                time.sleep(1)
            assert self.is_note_in_search_result(note)

    @staticmethod
    def note_comment_search_result_loc(comment):
        return By.ID, f'advising-note-search-result-{comment.comment_id}'

    def assert_note_comment_result_present(self, comment):
        count = self.wait_for_note_search_result_count()
        if count == '20+':
            app.logger.info(f'Skipping test with comment {comment.comment_id} because there are too many results')
        else:
            if count != '0':
                self.wait_for_element_and_click(self.NOTE_RESULTS_BUTTON)
                time.sleep(1)
            assert self.is_present(self.note_comment_search_result_loc(comment))

    def assert_note_result_not_present(self, note):
        count = self.wait_for_note_search_result_count()
        if count == '20+':
            app.logger.info(f'Skipping test with note {note.record_id} because there are too many results')
        else:
            if count != '0':
                self.wait_for_element_and_click(self.NOTE_RESULTS_BUTTON)
            assert not self.is_note_in_search_result(note)

    def note_result_student_name(self, note):
        self.when_present(self.note_link(note), utils.get_short_timeout())
        time.sleep(utils.get_click_sleep())
        return self.el_text_if_exists(self.note_link(note))

    def note_result_sid(self, student, note):
        sid_loc = By.XPATH, f'//div[@id="advising-note-search-result-{note.record_id}"]/h3'
        if self.is_present(sid_loc):
            return self.element(sid_loc).text.replace(student.full_name, '').strip()[1:-1]
        else:
            return None

    def note_result_date(self, note):
        date_loc = By.ID, f'advising-note-last-modified-{note.record_id}'
        return self.el_text_if_exists(date_loc)

    def note_result_snippet(self, note):
        # The matched text shown under a note result, built from the loch's copy of the body.
        return self.el_text_if_exists((By.ID, f'advising-note-search-result-snippet-{note.record_id}'))

    # Each result is a div with an h3 header; the snippet, advisor and date elements share the id prefix but have no h3.
    NOTE_SEARCH_RESULT_ROW = By.XPATH, '//div[starts-with(@id, "advising-note-search-result-")][h3]'

    def note_search_result_ids(self):
        count = self.wait_for_note_search_result_count()
        if count == '0':
            return []
        self.wait_for_element_and_click(self.NOTE_RESULTS_BUTTON)
        Wait(self.driver, utils.get_short_timeout()).until(ec.presence_of_all_elements_located(self.NOTE_SEARCH_RESULT_ROW))
        time.sleep(1)
        ids = [el.get_attribute('id').replace('advising-note-search-result-', '') for el in self.elements(self.NOTE_SEARCH_RESULT_ROW)]
        app.logger.info(f'Note search result IDs in display order: {ids}')
        return ids

    # APPOINTMENTS

    APPT_RESULTS_BUTTON = By.ID, 'search-results-tab-appointments'
    APPT_RESULTS_COUNT = By.ID, 'search-results-count-appointments'
    APPT_SEARCH_RESULT = By.XPATH, '//div[contains(@id, "appointment-search-result-")]//a'

    def are_appts_in_results(self):
        self.wait_for_spinner()
        return self.is_present(self.APPT_RESULTS_BUTTON)

    def appt_results_count(self):
        self.wait_for_spinner()
        return self.element(self.APPT_RESULTS_COUNT).text

    @staticmethod
    def appt_link(appt):
        return By.XPATH, f'//a[contains(@href, "appointment-{appt.record_id}")]'

    def wait_for_appt_search_result_count(self):
        self.wait_for_spinner(timeout=utils.get_medium_timeout())
        if self.is_present(self.NO_RESULTS_MSG):
            count = '0'
        else:
            count = self.appt_results_count()
        app.logger.info(f'Appointment search results count is {count}')
        return count

    def is_appt_in_search_result(self, appt):
        return True if self.is_present(self.appt_link(appt)) else False

    def assert_appt_result_present(self, appt):
        count = self.wait_for_appt_search_result_count()
        if count == '20+':
            app.logger.info(f'Skipping test with appointment {appt.record_id} because there are too many results')
        else:
            if count != '0':
                self.wait_for_element_and_click(self.APPT_RESULTS_BUTTON)
            assert self.is_appt_in_search_result(appt)

    def assert_appt_result_not_present(self, appt):
        count = self.wait_for_appt_search_result_count()
        if count == '20+':
            app.logger.info(f'Skipping test with appointment {appt.record_id} because there are too many results')
        else:
            if count != '0':
                self.wait_for_element_and_click(self.APPT_RESULTS_BUTTON)
            assert not self.is_appt_in_search_result(appt)

    def appt_result_student_name(self, appt):
        self.when_present(self.appt_link(appt), utils.get_short_timeout())
        time.sleep(utils.get_click_sleep())
        return self.el_text_if_exists(self.appt_link(appt))

    def appt_result_sid(self, student, appt):
        sid_loc = By.XPATH, f'//div[@id="appointment-search-result-{appt.record_id}"]/h3'
        if self.is_present(sid_loc):
            return self.element(sid_loc).text.replace(student.full_name, '').strip()[1:-1]
        else:
            return None

    def appt_result_date(self, appt):
        return self.el_text_if_exists((By.ID, f'appointment-created-at-date-{appt.record_id}'))

    @staticmethod
    def comment_result_loc(comment):
        return By.ID, f'comment-search-result-{comment.comment_id}'

    def assert_appt_comment_result_present(self, comment):
        count = self.wait_for_appt_search_result_count()
        if count == '20+':
            app.logger.info(f'Skipping test with comment {comment.comment_id} because there are too many results')
        else:
            if count != '0':
                self.wait_for_element_and_click(self.APPT_RESULTS_BUTTON)
            assert self.is_present(self.comment_result_loc(comment))

    # Appointments and comments on appointments share one ranked list. Matching on the result class leaves out the
    # snippet and date elements inside each result, whose ids share the same prefix.
    APPT_OR_COMMENT_SEARCH_RESULT_ROW = (
        By.XPATH,
        '//div[starts-with(@id, "appointment-search-result-") or starts-with(@id, "comment-search-result-")]'
        '[contains(concat(" ", normalize-space(@class), " "), " advising-note-search-result ")]',
    )

    def appt_search_result_ids(self):
        count = self.wait_for_appt_search_result_count()
        if count == '0':
            return []
        self.wait_for_element_and_click(self.APPT_RESULTS_BUTTON)
        Wait(self.driver, utils.get_short_timeout()).until(
            ec.presence_of_all_elements_located(self.APPT_OR_COMMENT_SEARCH_RESULT_ROW),
        )
        time.sleep(1)
        # Each result is returned as ('appointment', record_id) or ('comment', comment_id), in display order. Hidden
        # elements are skipped, because eForm comment results in another tab use the same comment id prefix.
        ids = []
        for el in self.elements(self.APPT_OR_COMMENT_SEARCH_RESULT_ROW):
            if el.is_displayed():
                kind, _, record_id = el.get_attribute('id').partition('-search-result-')
                ids.append((kind, record_id))
        app.logger.info(f'Appointment search result IDs in display order: {ids}')
        return ids

    # EFORMS

    EFORM_RESULTS_BUTTON = By.ID, 'search-results-tab-eForms'
    EFORM_RESULTS_COUNT = By.ID, 'search-results-count-eForms'

    def eform_results_count(self):
        self.wait_for_spinner()
        return self.element(self.EFORM_RESULTS_COUNT).text

    def wait_for_eform_search_result_count(self):
        self.wait_for_spinner(timeout=utils.get_medium_timeout())
        if self.is_present(self.NO_RESULTS_MSG):
            count = '0'
        else:
            count = self.eform_results_count()
        app.logger.info(f'eForm search results count is {count}')
        return count

    @staticmethod
    def eform_result_loc(e_form):
        return By.ID, f'eform-search-result-{e_form.record_id}'

    def is_eform_in_search_result(self, e_form):
        return True if self.is_present(self.eform_result_loc(e_form)) else False

    def assert_eform_result_present(self, e_form):
        count = self.wait_for_eform_search_result_count()
        if count == '20+':
            app.logger.info(f'Skipping test with eForm {e_form.record_id} because there are too many results')
        else:
            if count != '0':
                self.wait_for_element_and_click(self.EFORM_RESULTS_BUTTON)
            assert self.is_eform_in_search_result(e_form)

    def assert_eform_result_not_present(self, e_form):
        count = self.wait_for_eform_search_result_count()
        if count == '20+':
            app.logger.info(f'Skipping test with eForm {e_form.record_id} because there are too many results')
        else:
            if count != '0':
                self.wait_for_element_and_click(self.EFORM_RESULTS_BUTTON)
            assert not self.is_eform_in_search_result(e_form)

    def eform_result_student_name(self, e_form):
        name_loc = By.XPATH, f'//div[@id="eform-search-result-{e_form.record_id}"]/h3/a'
        self.when_present(name_loc, utils.get_short_timeout())
        time.sleep(utils.get_click_sleep())
        return self.el_text_if_exists(name_loc)

    def eform_result_sid(self, student, e_form):
        sid_loc = By.XPATH, f'//div[@id="eform-search-result-{e_form.record_id}"]/h3'
        if self.is_present(sid_loc):
            return self.element(sid_loc).text.replace(student.full_name, '').strip()[1:-1]
        else:
            return None

    def eform_result_date(self, e_form):
        return self.el_text_if_exists((By.ID, f'eform-created-at-date-{e_form.record_id}'))

    def assert_eform_comment_result_present(self, comment):
        count = self.wait_for_eform_search_result_count()
        if count == '20+':
            app.logger.info(f'Skipping test with comment {comment.comment_id} because there are too many results')
        else:
            if count != '0':
                self.wait_for_element_and_click(self.EFORM_RESULTS_BUTTON)
            assert self.is_present(self.comment_result_loc(comment))

    # eForms and comments on eForms share one ranked list. Matching on the result class leaves out the snippet and date
    # elements inside each result, whose ids share the same prefix.
    EFORM_OR_COMMENT_SEARCH_RESULT_ROW = (
        By.XPATH,
        '//div[starts-with(@id, "eform-search-result-") or starts-with(@id, "comment-search-result-")]'
        '[contains(concat(" ", normalize-space(@class), " "), " advising-note-search-result ")]',
    )

    def eform_search_result_ids(self):
        count = self.wait_for_eform_search_result_count()
        if count == '0':
            return []
        self.wait_for_element_and_click(self.EFORM_RESULTS_BUTTON)
        Wait(self.driver, utils.get_short_timeout()).until(
            ec.presence_of_all_elements_located(self.EFORM_OR_COMMENT_SEARCH_RESULT_ROW),
        )
        time.sleep(1)
        # Each result is returned as ('eform', record_id) or ('comment', comment_id), in display order. Hidden elements
        # are skipped, because appointment comment results in another tab use the same comment id prefix.
        ids = []
        for el in self.elements(self.EFORM_OR_COMMENT_SEARCH_RESULT_ROW):
            if el.is_displayed():
                kind, _, record_id = el.get_attribute('id').partition('-search-result-')
                ids.append((kind, record_id))
        app.logger.info(f'eForm search result IDs in display order: {ids}')
        return ids

    # GROUPS

    @staticmethod
    def student_checkbox_loc(student):
        return By.XPATH, f'//input[@id="student-{student.sid}-curated-group-checkbox"]/..'

    def select_students_to_add(self, students):
        app.logger.info(f'Selecting SIDs to add to group: {list(map(lambda st: st.sid, students))}')
        for s in students:
            self.wait_for_element_and_click(self.student_checkbox_loc(s))

    def select_and_add_students_to_grp(self, students, group):
        self.select_students_to_add(students)
        self.click_add_to_group_from_list_view_header_button(group)
        self.add_members_to_grp(students, group)

    def select_and_add_students_to_new_grp(self, students, group):
        self.select_students_to_add(students)
        self.click_add_to_group_from_list_view_header_button(group)
        self.add_members_to_new_grp(students, group)

    def select_and_add_all_students_to_grp(self, all_students, group):
        Wait(self.driver, utils.get_short_timeout()).until(
            ec.presence_of_all_elements_located(self.ADD_INDIVIDUAL_TO_GROUP_CBX),
        )
        self.wait_for_element_and_click(self.ADD_ALL_TO_GROUP_CBX)
        els = self.elements(self.ADD_INDIVIDUAL_TO_GROUP_CBX)
        app.logger.info(f'There are {len(els)} individual checkboxes')
        visible_sids = list(map(lambda el: el.get_dom_attribute('id').split('-')[1], els))
        students = list(filter(lambda s: s.sid in visible_sids, all_students))
        self.click_add_to_group_from_list_view_header_button(group)
        self.add_members_to_grp(students, group)
