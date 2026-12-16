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
import html
from datetime import datetime

import pytest
from flask import current_app as app

from bea.config.bea_test_config import BEATestConfig
from bea.models.department import Department
from bea.models.notes_and_appts.note import Note
from bea.models.notes_and_appts.note_comment import NoteComment
from bea.models.notes_and_appts.note_template import NoteTemplate
from bea.models.notes_and_appts.topic import PeerTopics, Topic
from bea.test_utils import boa_utils, utils
from bea.test_utils.nessie_timeline_utils import wait_for_cdc_upsert

# Test users L&S - they will own the notes
test_ls = BEATestConfig()
test_ls.peer_advising(dept=Department.L_AND_S)
pam_in_ls = test_ls.advisor
peer_dept_ls = test_ls.get_peer_dept(pam_in_ls)
peer_dept_ls_id = boa_utils.get_peer_dept_id(peer_dept_ls)
peer_1_in_ls = test_ls.get_peer_advisor(test_ls.test_students[0])
peer_2_in_ls = test_ls.get_peer_advisor(test_ls.test_students[1])

# Test users CoE - they will not own the notes
test_coe = BEATestConfig()
test_coe.peer_advising(dept=Department.COE)
pam_in_coe = test_coe.advisor
peer_dept_coe = test_coe.get_peer_dept(pam_in_coe)
peer_dept_coe_id = boa_utils.get_peer_dept_id(peer_dept_coe)
peer_in_coe = test_coe.get_peer_advisor(test_ls.test_students[3])

# Test notes - created by L&S
pre_existing_peer_note_ids = boa_utils.get_peer_dept_note_ids(peer_dept_ls_id)
note_1_by_ls_peer = Note({'advisor': peer_1_in_ls})
note_2_by_ls_peer = Note({'advisor': peer_1_in_ls})
note_3_by_ls_peer = Note({'advisor': peer_1_in_ls})
# Tags the second L&S peer advisor, for TestPeerUserTags
peer_tag_note = Note({'advisor': peer_1_in_ls})
student_1_for_ls_peer_note = test_ls.test_students[4]
student_2_for_ls_peer_note = test_ls.test_students[5]
# Test comments - one by each peer advisor manager, on a note by an L&S peer advisor
pam_in_ls_comment = NoteComment()
pam_in_coe_comment = NoteComment()

student_schedule_tcs = [tc for tc in test_ls.test_cases if tc.course and tc.student == student_1_for_ls_peer_note]

test_ls.attachments.sort(key=lambda a: a.file_size, reverse=True)
too_big_attachments = list(filter(lambda a: a.file_size > 20000000, test_ls.attachments))
valid_attachments = list(filter(lambda a: a.file_size < 20000000, test_ls.attachments))

peer_template_in_ls = NoteTemplate({
    'body': (f'LS body {test_ls.test_id} ' * 10).strip(),
    'is_peer_advising': True,
    'title': f'LS Template {test_ls.test_id}',
    'topics': [Topic(PeerTopics.DEGREE_REQTS.value)],
})
peer_template_in_coe = NoteTemplate({
    'body': (f'CoE body {test_coe.test_id} ' * 10).strip(),
    'is_peer_advising': True,
    'title': f'CoE Template {test_coe.test_id}',
    'topics': [],
})

app.logger.info(f'L&S Peer Advising Manager is UID {pam_in_ls.uid}')
app.logger.info(f'L&S Peer Advisor 1 is UID {peer_1_in_ls.uid}')
app.logger.info(f'L&S Peer Advisor 2 is UID {peer_2_in_ls.uid}')
app.logger.info(f'CoE Peer Advising Manager is UID {pam_in_coe.uid}')
app.logger.info(f'CoE Peer Advisor is UID {peer_in_coe.uid}')


@pytest.mark.usefixtures('page_objects')
class TestSetup:

    def test_blow_away_residual_test_peers(self):
        existing_peers = boa_utils.get_peer_advisors()
        student_uids = [s.uid for s in test_ls.students]
        to_delete = [p for p in existing_peers if p.uid in student_uids]
        boa_utils.soft_delete_users(to_delete)
        boa_utils.soft_delete_peer_memberships(to_delete)

    def test_create_pams(self):
        self.homepage.load_page()
        self.homepage.dev_auth()
        self.pax_manifest_page.load_page_and_find_user(pam_in_ls)
        self.pax_manifest_page.edit_user(pam_in_ls)

        self.pax_manifest_page.search_for_advisor(pam_in_coe)
        self.pax_manifest_page.wait_for_advisor_list()
        self.pax_manifest_page.edit_user(pam_in_coe)

    def test_create_peers_and_templates(self):
        self.homepage.switch_user(pam_in_ls)
        self.homepage.click_pam_link()
        self.pam_page.add_peer(peer_1_in_ls)
        self.pam_page.add_peer(peer_2_in_ls)
        self.pam_page.click_note_templates_tab()
        self.pam_page.create_peer_template(peer_template_in_ls)

        self.homepage.switch_user(pam_in_coe)
        self.homepage.click_pam_link()
        self.pam_page.add_peer(peer_in_coe)
        self.pam_page.click_note_templates_tab()
        self.pam_page.create_peer_template(peer_template_in_coe)


@pytest.mark.usefixtures('page_objects')
class TestNoteStudentLookup:

    def test_peer_advisor_page(self):
        self.homepage.switch_user(peer_1_in_ls, 'Peer Advising')
        self.peer_page.when_visible(self.peer_page.PEER_NEW_NOTE_BTN, utils.get_short_timeout())

    def test_visible_peer_dept_notes(self):
        utils.assert_equivalence(self.peer_page.visible_peer_note_ids(), pre_existing_peer_note_ids[:50])

    def test_show_more_peer_notes(self):
        if len(pre_existing_peer_note_ids) > 50:
            self.peer_page.show_more_peer_notes()
            assert len(self.peer_page.visible_peer_note_ids()) > 50

    def test_search_student_by_name(self):
        self.peer_page.click_new_peer_note_button()
        self.peer_page.search_peer_note_student_by_name(student_2_for_ls_peer_note)

    def test_search_student_by_sid(self):
        self.peer_page.search_peer_note_student_by_sid(student_2_for_ls_peer_note)

    def test_search_student_by_email(self):
        self.peer_page.search_peer_note_student_by_email(student_2_for_ls_peer_note)

    def test_add_and_remove_student(self):
        self.peer_page.add_student_to_peer_note(student_2_for_ls_peer_note)
        self.peer_page.remove_student_from_peer_note(student_2_for_ls_peer_note)

    def test_show_student_schedule(self):
        self.peer_page.add_student_to_peer_note(student_1_for_ls_peer_note)
        self.peer_page.expand_student_schedule()


@pytest.mark.usefixtures('page_objects')
@pytest.mark.parametrize(argnames='tc',
                         argvalues=student_schedule_tcs,
                         ids=[tc.test_case_id for tc in student_schedule_tcs],
                         scope='class')
class TestExpandedStudentSchedule:

    def test_course_code(self, tc):
        term_name = tc.student.enrollment_data.term_name(tc.term)
        idx = tc.student.enrollment_data.course_idx(tc.term, tc.course)
        course_code = tc.student.enrollment_data.course_code(tc.course)
        visible_course_code = self.peer_page.course_code(term_name, idx)
        utils.assert_actual_includes_expected(visible_course_code, course_code)

    def test_course_units(self, tc):
        term_name = tc.student.enrollment_data.term_name(tc.term)
        idx = tc.student.enrollment_data.course_idx(tc.term, tc.course)
        course_units = utils.formatted_units(tc.student.enrollment_data.course_units(tc.course))
        visible_course_units = self.peer_page.course_units(term_name, idx)
        utils.assert_equivalence(visible_course_units, course_units)


@pytest.mark.usefixtures('page_objects')
class TestNoteCreation:

    def test_hide_student_schedule(self):
        self.peer_page.collapse_student_schedule()

    def test_note_body_or_topic_required(self):
        assert not self.peer_page.is_save_note_button_enabled()
        note_1_by_ls_peer.body = 'This is my body'
        self.peer_page.enter_note_body(note_1_by_ls_peer)
        assert self.peer_page.is_save_note_button_enabled()
        note_1_by_ls_peer.body = ''
        self.peer_page.enter_note_body(note_1_by_ls_peer)
        note_1_by_ls_peer.topics = [Topic(PeerTopics.LATE_CHANGE.value), Topic(PeerTopics.INCOMPLETES.value)]
        self.peer_page.add_topics(note_1_by_ls_peer)
        assert self.peer_page.is_save_note_button_enabled()

    def test_note_add_attachments(self):
        self.peer_page.add_attachments_to_peer_note(note_1_by_ls_peer, valid_attachments[0:2])

    def test_note_remove_attachments(self):
        self.peer_page.remove_attachments_from_new_note(note_1_by_ls_peer, valid_attachments[0:2])

    def test_cancel_new_note(self):
        self.peer_page.click_cancel_new_note()
        self.peer_page.cancel_delete_or_discard()
        self.peer_page.click_cancel_new_note()
        self.peer_page.confirm_delete_or_discard()
        self.peer_page.when_not_present(self.peer_page.PEER_NOTE_STUDENT_INPUT, 2)

    def test_create_note_max_attachments(self):
        self.peer_page.click_new_peer_note_button()
        self.peer_page.enter_peer_note_attachments(test_ls.attachments)
        self.peer_page.when_visible(self.peer_page.NOTE_ATTACHMENT_COUNT_MSG, utils.get_short_timeout())

    def test_create_note_attachment_too_big(self):
        self.peer_page.click_cancel_new_note()
        self.peer_page.click_new_peer_note_button()
        self.peer_page.enter_peer_note_attachments([too_big_attachments[0]])
        self.peer_page.when_visible(self.peer_page.NOTE_ATTACHMENT_SIZE_MSG, utils.get_short_timeout())

    def test_create_note(self):
        note_1_by_ls_peer.body = (f'Test Note 1 {test_ls.test_id} ' * 20).strip()
        note_1_by_ls_peer.contact_type = 'Phone'
        note_1_by_ls_peer.student = student_1_for_ls_peer_note
        note_1_by_ls_peer.topics = [Topic(PeerTopics.LATE_CHANGE.value), Topic(PeerTopics.INCOMPLETES.value)]
        self.peer_page.click_cancel_new_note()
        self.peer_page.click_new_peer_note_button()
        self.peer_page.create_peer_note(note_1_by_ls_peer, valid_attachments[0:3])

    def test_note_template_options(self):
        self.peer_page.click_new_peer_note_button()
        self.peer_page.add_student_to_peer_note(student_1_for_ls_peer_note)
        self.peer_page.click_peer_templates_button()
        visible_opts = self.peer_page.template_options()
        assert peer_template_in_ls.title in visible_opts
        assert peer_template_in_coe.title not in visible_opts

    def test_create_note_from_template(self):
        self.peer_page.click_peer_templates_button()
        note_2_by_ls_peer.student = student_1_for_ls_peer_note
        self.peer_page.select_and_apply_peer_template(peer_template_in_ls, note_2_by_ls_peer)
        self.peer_page.save_and_wait_for_peer_note(note_2_by_ls_peer)

    def test_create_another_note(self):
        note_3_by_ls_peer.body = (f'Test Note 3 {test_ls.test_id} ' * 20).strip()
        note_3_by_ls_peer.contact_type = 'Phone'
        note_3_by_ls_peer.student = student_1_for_ls_peer_note
        note_3_by_ls_peer.topics = [Topic(PeerTopics.DBL_MAJOR.value)]
        self.peer_page.click_new_peer_note_button()
        self.peer_page.create_peer_note(note_3_by_ls_peer, valid_attachments[:2])


@pytest.mark.usefixtures('page_objects')
class TestPeerNoteEdit:

    def test_edit_note_body_or_topic_required(self):
        old_body = note_3_by_ls_peer.body
        new_body = ''
        note_3_by_ls_peer.body = new_body
        self.peer_page.expand_peer_note(note_3_by_ls_peer)
        self.peer_page.click_peer_note_edit_button(note_3_by_ls_peer)
        self.peer_page.enter_note_body(note_3_by_ls_peer)
        assert self.peer_page.is_peer_note_edit_save_btn_enabled()
        self.peer_page.remove_topics(note_3_by_ls_peer, note_3_by_ls_peer.topics)
        assert not self.peer_page.is_peer_note_edit_save_btn_enabled()
        note_3_by_ls_peer.body = old_body
        self.peer_page.enter_note_body(note_3_by_ls_peer)
        assert self.peer_page.is_peer_note_edit_save_btn_enabled()

    def test_edit_note(self):
        note_3_by_ls_peer.body = f'Peer advisor edit {note_3_by_ls_peer.body}'
        note_3_by_ls_peer.contact_type = 'Phone'
        topics_to_add = [Topic(PeerTopics.DBL_MAJOR.value), Topic(PeerTopics.REDUCED_LOAD.value)]
        self.peer_page.enter_note_body(note_3_by_ls_peer)
        self.peer_page.add_topics(note_3_by_ls_peer, topics_to_add)
        self.peer_page.select_contact_type(note_3_by_ls_peer)
        self.peer_page.save_peer_note_edit(note_3_by_ls_peer)
        wait_for_cdc_upsert(note_3_by_ls_peer.record_id, 'update')

    def test_edit_note_attachments(self):
        attachments_to_add = valid_attachments[4:5]
        self.peer_page.add_attachments_to_existing_note(note_3_by_ls_peer, attachments_to_add)

    def test_no_deleting(self):
        assert not self.peer_page.is_present(self.peer_page.peer_note_delete_button(note_3_by_ls_peer))


@pytest.mark.usefixtures('page_objects')
class TestListView:

    def test_collapsed_note_student(self):
        self.peer_page.reload_page()
        self.peer_page.wait_for_peer_note(note_3_by_ls_peer)
        utils.assert_equivalence(self.peer_page.peer_note_student(note_3_by_ls_peer), note_3_by_ls_peer.student.full_name)

    def test_collapsed_note_body(self):
        utils.assert_actual_includes_expected(self.peer_page.peer_note_body_collapsed(note_3_by_ls_peer), note_3_by_ls_peer.body)

    def test_collapsed_note_date(self):
        utils.assert_equivalence(self.peer_page.peer_note_date_collapsed(note_3_by_ls_peer),
                                 self.peer_page.peer_note_date_format(note_3_by_ls_peer))

    def test_expand_note(self):
        self.peer_page.expand_peer_note(note_3_by_ls_peer)

    def test_expanded_note_author(self):
        visible = self.peer_page.expanded_note_advisor(note_3_by_ls_peer)
        utils.assert_actual_includes_expected(visible, peer_1_in_ls.first_name)
        utils.assert_actual_includes_expected(visible, peer_1_in_ls.last_name)

    def test_expanded_note_topics(self):
        expected = [t.name.upper() for t in note_3_by_ls_peer.topics]
        expected.sort()
        utils.assert_equivalence(self.peer_page.expanded_note_topics(note_3_by_ls_peer), expected)

    def test_expanded_note_contact_type(self):
        utils.assert_equivalence(self.peer_page.expanded_note_contact_type(note_3_by_ls_peer), note_3_by_ls_peer.contact_type)

    def test_expanded_note_attachments(self):
        attachment_files = [a.file_name for a in note_3_by_ls_peer.attachments]
        attachment_files.sort()
        visible_attachments = self.peer_page.expanded_note_attachments(note_3_by_ls_peer)
        visible_attachments.sort()
        utils.assert_equivalence(visible_attachments, attachment_files)

    def test_expanded_note_no_deleting(self):
        assert not self.peer_page.is_present(self.peer_page.peer_note_delete_button(note_3_by_ls_peer))

    def test_download_attachments(self):
        for attach in note_3_by_ls_peer.attachments:
            self.peer_page.download_attachment(note_3_by_ls_peer, attach)

    def test_collapse_note(self):
        self.peer_page.collapse_peer_note(note_3_by_ls_peer)

    def test_search_note_student(self):
        self.peer_page.enter_simple_search_and_click_button(note_3_by_ls_peer.student.last_name)
        self.peer_search_page.assert_note_results_present()
        self.peer_page.wait_for_peer_note(note_1_by_ls_peer)
        self.peer_page.wait_for_peer_note(note_2_by_ls_peer)
        self.peer_page.wait_for_peer_note(note_3_by_ls_peer)

    def test_search_note_student_no_result(self):
        string = note_1_by_ls_peer.student.full_name[::-1]
        self.peer_page.enter_simple_search_and_click_button(string)
        self.peer_search_page.assert_note_results_not_present()

    def test_search_note_body(self):
        self.peer_page.enter_simple_search_and_click_button(test_ls.test_id)
        self.peer_search_page.assert_note_results_present()
        self.peer_page.wait_for_peer_note(note_1_by_ls_peer)
        self.peer_page.wait_for_peer_note(note_2_by_ls_peer)
        self.peer_page.wait_for_peer_note(note_3_by_ls_peer)

    def test_foreign_pa_cannot_see_note(self):
        self.peer_page.log_out()
        self.homepage.dev_auth(peer_in_coe, 'Peer Advising')
        self.peer_page.when_visible(self.peer_page.PEER_NEW_NOTE_BTN, utils.get_short_timeout())
        assert not self.peer_page.is_present(self.peer_page.peer_note_row(note_1_by_ls_peer))
        assert not self.peer_page.is_present(self.peer_page.peer_note_row(note_2_by_ls_peer))
        assert not self.peer_page.is_present(self.peer_page.peer_note_row(note_3_by_ls_peer))

    def test_foreign_pa_cannot_search_note(self):
        self.peer_page.enter_simple_search_and_click_button(test_ls.test_id)
        self.peer_search_page.assert_note_results_not_present()

    def test_domestic_pa_can_see_note(self):
        self.peer_page.log_out()
        self.homepage.dev_auth(peer_2_in_ls, 'Peer Advising')
        self.peer_page.when_visible(self.peer_page.PEER_NEW_NOTE_BTN, utils.get_short_timeout())
        self.peer_page.wait_for_peer_note(note_1_by_ls_peer)
        self.peer_page.wait_for_peer_note(note_2_by_ls_peer)
        self.peer_page.wait_for_peer_note(note_3_by_ls_peer)

    def test_domestic_pa_can_search_note(self):
        self.peer_page.enter_simple_search_and_click_button(test_ls.test_id)
        self.peer_search_page.assert_note_results_present()
        self.peer_page.wait_for_peer_note(note_1_by_ls_peer)
        self.peer_page.wait_for_peer_note(note_2_by_ls_peer)
        self.peer_page.wait_for_peer_note(note_3_by_ls_peer)

    def test_domestic_pa_cannot_edit_note(self):
        self.peer_page.expand_peer_note(note_3_by_ls_peer)
        assert not self.peer_page.is_present(self.peer_page.peer_note_edit_button(note_3_by_ls_peer))

    def test_domestic_pa_cannot_delete_note(self):
        assert not self.peer_page.is_present(self.peer_page.peer_note_delete_button(note_3_by_ls_peer))


@pytest.mark.usefixtures('page_objects')
class TestPAMListView:

    def test_pam_dashboard_list_view(self):
        self.peer_page.log_out()
        self.homepage.dev_auth(pam_in_ls)
        self.homepage.click_pam_link()
        self.pam_page.click_peer_notes(peer_1_in_ls)

    def test_collapsed_note_student(self):
        assert self.pam_page.is_present(self.pam_page.peer_manager_note_student_link(note_1_by_ls_peer))
        assert self.pam_page.is_present(self.pam_page.peer_manager_note_student_link(note_2_by_ls_peer))
        assert self.pam_page.is_present(self.pam_page.peer_manager_note_student_link(note_3_by_ls_peer))

    def test_collapsed_note_body(self):
        utils.assert_actual_includes_expected(self.pam_page.peer_note_body_collapsed(note_1_by_ls_peer), note_1_by_ls_peer.body)

    def test_collapsed_note_date(self):
        utils.assert_equivalence(self.pam_page.peer_manager_note_date(note_1_by_ls_peer),
                                 self.pam_page.peer_note_date_format(note_1_by_ls_peer))

    def test_expand_note(self):
        self.pam_page.expand_peer_note(note_1_by_ls_peer)

    def test_expanded_note_author(self):
        visible = self.pam_page.expanded_note_advisor(note_1_by_ls_peer)
        utils.assert_actual_includes_expected(visible, peer_1_in_ls.first_name)
        utils.assert_actual_includes_expected(visible, peer_1_in_ls.last_name)

    def test_expanded_note_topics(self):
        expected = [t.name.upper() for t in note_1_by_ls_peer.topics]
        expected.sort()
        utils.assert_equivalence(self.pam_page.expanded_note_topics(note_1_by_ls_peer), expected)

    def test_expanded_note_contact_type(self):
        utils.assert_equivalence(self.pam_page.expanded_note_contact_type(note_1_by_ls_peer),
                                 note_1_by_ls_peer.contact_type)

    def test_expanded_note_attachments(self):
        attachment_files = [a.file_name for a in note_1_by_ls_peer.attachments]
        attachment_files.sort()
        visible_attachments = self.peer_page.expanded_note_attachments(note_1_by_ls_peer)
        visible_attachments.sort()
        utils.assert_equivalence(visible_attachments, attachment_files)

    def test_collapse_note(self):
        self.pam_page.collapse_peer_note(note_1_by_ls_peer)


@pytest.mark.usefixtures('page_objects')
class TestPAMNoteSearch:

    def test_search_note(self):
        self.homepage.reopen_and_reset_adv_search()
        self.homepage.exclude_students()
        self.homepage.exclude_classes()
        self.search_results_page.enter_adv_search_and_hit_enter(test_ls.test_id)
        self.search_results_page.assert_note_result_present(note_1_by_ls_peer)

    def test_search_note_dept(self):
        self.homepage.reopen_and_reset_adv_search()
        self.homepage.select_notes_posted_by_your_dept()
        self.search_results_page.enter_adv_search_and_hit_enter(test_ls.test_id)
        self.search_results_page.assert_note_result_present(note_1_by_ls_peer)


@pytest.mark.usefixtures('page_objects')
class TestPAMNoteEditOnStudentPage:

    def test_timeline_note(self):
        self.search_results_page.click_pam_link()
        self.pam_page.click_peer_notes(peer_1_in_ls)
        self.pam_page.click_peer_manager_note_student_link(note_1_by_ls_peer)
        self.student_page.verify_note(note_1_by_ls_peer, pam_in_ls)

    def test_edit_note_body_not_required(self):
        old_body = note_1_by_ls_peer.body
        new_body = ''
        note_1_by_ls_peer.body = new_body
        self.student_page.click_edit_note_button(note_1_by_ls_peer)
        self.student_page.enter_note_body(note_1_by_ls_peer)
        note_1_by_ls_peer.body = old_body
        assert self.student_page.element(self.student_page.EDIT_NOTE_SAVE_BUTTON).is_enabled()

    def test_edit_note_body(self):
        note_1_by_ls_peer.body = f'EDITED {note_1_by_ls_peer.body}'
        self.student_page.enter_note_body(note_1_by_ls_peer)

    def test_edit_note_contact_type(self):
        note_1_by_ls_peer.contact_type = 'Phone'
        self.student_page.select_contact_type(note_1_by_ls_peer)

    def test_edit_note_topics(self):
        topics_to_add = [Topic(PeerTopics.DBL_MAJOR.value), Topic(PeerTopics.REDUCED_LOAD.value)]
        self.student_page.remove_topics(note_1_by_ls_peer, note_1_by_ls_peer.topics)
        self.student_page.add_topics(note_1_by_ls_peer, topics_to_add)
        self.student_page.click_save_note_edit()
        self.student_page.when_not_present(self.student_page.EDIT_NOTE_SAVE_BUTTON, utils.get_short_timeout())

    def test_edit_note_attachments(self):
        attachments_to_add = valid_attachments[4:5]
        self.student_page.remove_attachments_from_existing_note(note_1_by_ls_peer, note_1_by_ls_peer.attachments)
        self.student_page.add_attachments_to_existing_note(note_1_by_ls_peer, attachments_to_add)

    def test_verify_edits(self):
        note_1_by_ls_peer.updated_date = datetime.now()
        self.student_page.collapse_item(note_1_by_ls_peer)
        self.student_page.verify_note(note_1_by_ls_peer, pam_in_ls)

    def test_no_foreign_pam_edits(self):
        self.homepage.switch_user(pam_in_coe)
        self.student_page.load_page(student_1_for_ls_peer_note)
        self.student_page.show_notes()
        self.student_page.expand_item(note_1_by_ls_peer)
        assert not self.student_page.is_present(self.student_page.edit_note_button_loc(note_1_by_ls_peer))


@pytest.mark.usefixtures('page_objects')
class TestPAMNoteEditOnListView:

    def test_list_view_note(self):
        self.homepage.switch_user(pam_in_ls)
        self.student_page.click_pam_link()
        self.pam_page.click_peer_notes(peer_1_in_ls)
        self.pam_page.expand_peer_note(note_3_by_ls_peer)
        self.pam_page.click_peer_note_edit_button(note_3_by_ls_peer)

    def test_edit_note_body_not_required(self):
        old_body = note_3_by_ls_peer.body
        new_body = ''
        note_3_by_ls_peer.body = new_body
        self.pam_page.enter_note_body(note_3_by_ls_peer)
        note_3_by_ls_peer.body = old_body
        assert self.pam_page.is_peer_note_edit_save_btn_enabled()

    def test_edit_list_view_note(self):
        note_3_by_ls_peer.body = f'PAM edit {note_3_by_ls_peer.body}'
        note_3_by_ls_peer.contact_type = 'Email'
        topics_to_remove = note_3_by_ls_peer.topics
        topics_to_add = [Topic(PeerTopics.INCOMPLETES.value)]
        self.pam_page.enter_note_body(note_3_by_ls_peer)
        self.pam_page.remove_topics(note_3_by_ls_peer, topics_to_remove)
        self.pam_page.add_topics(note_3_by_ls_peer, topics_to_add)
        self.pam_page.select_contact_type(note_3_by_ls_peer)
        self.pam_page.save_peer_note_edit(note_3_by_ls_peer)

    def test_edit_note_add_remove_attachments(self):
        attachments = [note_3_by_ls_peer.attachments[0]]
        self.pam_page.remove_attachments_from_existing_note(note_3_by_ls_peer, attachments)
        self.pam_page.add_attachments_to_existing_note(note_3_by_ls_peer, attachments)


@pytest.mark.usefixtures('page_objects')
class TestPAMCommentEdit:
    # Each manager comments on the same peer advisor's note, and neither can edit the other's comment.

    def test_ls_pam_adds_comment(self):
        self.homepage.switch_user(pam_in_ls)
        self.student_page.load_page(student_1_for_ls_peer_note)
        self.student_page.show_notes()
        self.student_page.expand_item(note_2_by_ls_peer)
        pam_in_ls_comment.body = f'L&S PAM comment {utils.get_test_identifier()}'
        self.student_page.add_comment(note_2_by_ls_peer, pam_in_ls_comment)
        comments = boa_utils.get_note_comments(note_2_by_ls_peer)
        pam_in_ls_comment.comment_id = next(c.comment_id for c in comments if html.unescape(c.body) == pam_in_ls_comment.body)

    def test_ls_pam_can_edit_own_comment(self):
        assert self.student_page.is_present(self.student_page.comment_edit_button_loc(note_2_by_ls_peer, pam_in_ls_comment))

    def test_coe_pam_adds_comment(self):
        self.homepage.switch_user(pam_in_coe)
        self.student_page.load_page(student_1_for_ls_peer_note)
        self.student_page.show_notes()
        self.student_page.expand_item(note_2_by_ls_peer)
        pam_in_coe_comment.body = f'CoE PAM comment {utils.get_test_identifier()}'
        self.student_page.add_comment(note_2_by_ls_peer, pam_in_coe_comment)
        comments = boa_utils.get_note_comments(note_2_by_ls_peer)
        pam_in_coe_comment.comment_id = next(c.comment_id for c in comments if html.unescape(c.body) == pam_in_coe_comment.body)
        assert self.student_page.is_present(self.student_page.comment_edit_button_loc(note_2_by_ls_peer, pam_in_coe_comment))

    def test_coe_pam_cannot_edit_ls_pam_comment(self):
        self.student_page.when_present(self.student_page.comment_body_loc(note_2_by_ls_peer, pam_in_ls_comment),
                                       utils.get_short_timeout())
        assert not self.student_page.is_present(self.student_page.comment_edit_button_loc(note_2_by_ls_peer, pam_in_ls_comment))

    def test_ls_pam_cannot_edit_coe_pam_comment(self):
        self.homepage.switch_user(pam_in_ls)
        self.student_page.load_page(student_1_for_ls_peer_note)
        self.student_page.show_notes()
        self.student_page.expand_item(note_2_by_ls_peer)
        self.student_page.when_present(self.student_page.comment_body_loc(note_2_by_ls_peer, pam_in_coe_comment),
                                       utils.get_short_timeout())
        assert not self.student_page.is_present(self.student_page.comment_edit_button_loc(note_2_by_ls_peer, pam_in_coe_comment))


@pytest.mark.usefixtures('page_objects')
class TestPeerNoteDeletion:

    def test_no_foreign_pam_deletes(self):
        self.homepage.switch_user(pam_in_coe)
        self.student_page.load_page(student_1_for_ls_peer_note)
        self.student_page.show_notes()
        self.student_page.expand_item(note_1_by_ls_peer)
        assert not self.student_page.is_present(self.student_page.delete_note_button_loc(note_1_by_ls_peer))

    def test_student_page_deletion(self):
        self.homepage.switch_user(pam_in_ls)
        self.student_page.load_page(student_1_for_ls_peer_note)
        self.student_page.show_notes()
        self.student_page.expand_item(note_1_by_ls_peer)
        self.student_page.delete_note(note_1_by_ls_peer)
        self.student_page.when_not_present(self.student_page.collapsed_item_loc(note_1_by_ls_peer), utils.get_short_timeout())

    def test_pam_page_deletion(self):
        self.student_page.click_pam_link()
        self.pam_page.click_peer_notes(peer_1_in_ls)
        self.pam_page.expand_peer_note(note_3_by_ls_peer)
        self.pam_page.delete_peer_note(note_3_by_ls_peer)

    def test_deleted_notes_removed_from_pam_dashboard(self):
        assert not self.pam_page.is_present(self.pam_page.peer_note_row(note_1_by_ls_peer))
        assert self.pam_page.is_present(self.pam_page.peer_note_row(note_2_by_ls_peer))
        assert not self.pam_page.is_present(self.pam_page.peer_note_row(note_3_by_ls_peer))

    def test_deleted_notes_removed_from_peer_page(self):
        self.homepage.switch_user(peer_1_in_ls, 'Peer Advising')
        self.peer_page.when_visible(self.peer_page.PEER_NEW_NOTE_BTN, utils.get_short_timeout())
        assert not self.peer_page.is_present(self.peer_page.peer_note_row(note_1_by_ls_peer))
        assert self.peer_page.is_present(self.peer_page.peer_note_row(note_2_by_ls_peer))
        assert not self.peer_page.is_present(self.peer_page.peer_note_row(note_3_by_ls_peer))


@pytest.mark.usefixtures('page_objects')
class TestPeerAdvisingReports:

    def test_peer_dept_note_ct(self):
        self.homepage.switch_user(pam_in_ls)
        self.homepage.click_pam_link()
        self.pam_page.click_reporting_tab()
        expected_note_ct = len(boa_utils.get_peer_dept_note_ids(peer_dept_ls_id))
        visible_note_ct = self.pam_page.peer_dept_ttl_note_ct()
        utils.assert_equivalence(visible_note_ct, expected_note_ct)

    def test_peer_advisor_note_author_ct(self):
        expected_note_ct = utils.number_with_thousands_separator(boa_utils.get_peer_dept_author_ct(peer_dept_ls_id))
        visible_note_ct = self.pam_page.peer_note_author_ct()
        utils.assert_equivalence(visible_note_ct, expected_note_ct)

    def test_peer_advisor_note_ct_current_month(self):
        expected_note_ct = len(boa_utils.get_peer_note_ids(peer_1_in_ls, peer_dept_ls_id, datetime.today()))
        visible_note_ct = self.pam_page.peer_notes_by_author_by_month_ct(peer_1_in_ls, datetime.today())
        utils.assert_equivalence(visible_note_ct, expected_note_ct)

    def test_peer_advisor_note_list_current_month(self):
        self.pam_page.show_peer_notes_by_author_by_month_of_date(peer_1_in_ls, datetime.today())
        visible_notes = self.pam_page.visible_peer_note_ids()
        assert note_1_by_ls_peer.record_id not in visible_notes
        assert note_2_by_ls_peer.record_id in visible_notes

    def test_collapsed_note_body(self):
        utils.assert_actual_includes_expected(self.pam_page.peer_note_body_collapsed(note_2_by_ls_peer), note_2_by_ls_peer.body)

    def test_collapsed_note_date(self):
        utils.assert_equivalence(self.pam_page.peer_manager_note_date(note_2_by_ls_peer),
                                 self.pam_page.peer_note_date_format(note_2_by_ls_peer))

    def test_expand_note(self):
        self.pam_page.expand_peer_note(note_2_by_ls_peer)

    def test_expanded_note_author(self):
        visible = self.pam_page.expanded_note_advisor(note_2_by_ls_peer)
        utils.assert_actual_includes_expected(visible, peer_1_in_ls.first_name)
        utils.assert_actual_includes_expected(visible, peer_1_in_ls.last_name)

    def test_expanded_note_topics(self):
        expected = [t.name.upper() for t in note_2_by_ls_peer.topics]
        expected.sort()
        utils.assert_equivalence(self.pam_page.expanded_note_topics(note_2_by_ls_peer), expected)

    def test_expanded_note_contact_type(self):
        utils.assert_equivalence(self.pam_page.expanded_note_contact_type(note_2_by_ls_peer),
                                 note_2_by_ls_peer.contact_type)

    def test_expanded_note_attachments(self):
        attachment_files = [a.file_name for a in note_2_by_ls_peer.attachments]
        attachment_files.sort()
        visible_attachments = self.peer_page.expanded_note_attachments(note_2_by_ls_peer)
        visible_attachments.sort()
        utils.assert_equivalence(visible_attachments, attachment_files)

    def test_collapse_note(self):
        self.pam_page.collapse_peer_note(note_2_by_ls_peer)

    def test_peer_notes_csv(self):
        expected_note_ct = len(boa_utils.get_peer_dept_note_ids(peer_dept_ls_id))
        file = self.pam_page.download_peer_note_csv()
        actual_note_ct = len(list(file))
        utils.assert_equivalence(actual_note_ct, expected_note_ct)


@pytest.mark.usefixtures('page_objects')
class TestPeerUserTags:
    """A peer advisor tags someone in their peer department, and the name shows as @Name, never as a UID.

    The tagged person is the second L&S peer advisor. Runs only as part of this file, after TestSetup creates the peers.
    """

    # The run's id comes first: a peer note has no subject, so its id is looked up by the body's first 20 characters.
    body_phrase = f'{test_ls.test_id} peer tag body'
    tag_row_id = None

    @property
    def body_loc(self):
        # The editor being worked in is the only CKEditor on the page, so the first one matches it.
        return self.peer_page.NOTE_BODY_TEXT_AREA

    @property
    def tag_text(self):
        return f'@{peer_2_in_ls.full_name}'

    def test_peer_tag_setup(self):
        # Earlier classes logged both users in, so their CalNet names are cached for the picker.
        boa_utils.set_user_calnet_name(peer_2_in_ls)
        boa_utils.set_user_calnet_name(pam_in_coe)
        boa_utils.delete_user_tags(peer_2_in_ls)

    def test_rule_6_outside_dept_not_suggested(self):
        # The CoE manager can read advising data, so the peer department rule is the only one that keeps them off the list.
        assert boa_utils.can_access_advising_data(pam_in_coe)
        assert boa_utils.is_advisor_or_director(pam_in_coe)
        assert not boa_utils.is_active_peer_dept_member(pam_in_coe, peer_dept_ls_id)
        self.homepage.switch_user(peer_1_in_ls, 'Peer Advising')
        self.peer_page.when_visible(self.peer_page.PEER_NEW_NOTE_BTN, utils.get_short_timeout())
        self.peer_page.click_new_peer_note_button()
        self.peer_page.wait_for_note_body_editor()
        self.peer_page.type_user_tag_text(self.body_loc, f' @{pam_in_coe.full_name}')
        # Other people whose names contain the same words may be listed; the CoE manager must not be.
        message = self.peer_page.user_tag_dropdown_message()
        assert message in [None, f"No one you can tag matches '{pam_in_coe.full_name}'."]
        assert not self.peer_page.is_present(self.peer_page.user_tag_option_loc(pam_in_coe))

    def test_same_dept_peer_suggested(self):
        # The positive control: someone in the writer's own peer department is offered.
        self.peer_page.replace_editor_text(self.body_loc, '')
        self.peer_page.type_user_tag_text(self.body_loc, f' @{peer_2_in_ls.full_name}')
        self.peer_page.when_present(self.peer_page.user_tag_option_loc(peer_2_in_ls), utils.get_short_timeout())
        self.peer_page.replace_editor_text(self.body_loc, '')

    def test_create_tagged_peer_note(self):
        # Continues in the new-note modal the picker tests left open.
        peer_tag_note.student = student_1_for_ls_peer_note
        peer_tag_note.body = self.body_phrase
        peer_tag_note.contact_type = 'Phone'
        peer_tag_note.topics = [Topic(PeerTopics.DBL_MAJOR.value)]
        self.peer_page.add_student_to_peer_note(peer_tag_note.student)
        self.peer_page.enter_note_body(peer_tag_note)
        self.peer_page.enter_user_tag(self.body_loc, peer_2_in_ls)
        self.peer_page.add_topics(peer_tag_note)
        self.peer_page.select_contact_type(peer_tag_note)
        self.peer_page.save_and_wait_for_peer_note(peer_tag_note)
        rows = boa_utils.get_user_tag_rows(peer_2_in_ls, peer_tag_note.record_id)
        assert len(rows) == 1
        assert rows[0].deleted_date is None
        assert rows[0].object_type == 'note'
        # Kept for the manager re-save, which must leave this same row in place.
        TestPeerUserTags.tag_row_id = rows[0].id

    def test_peer_table_collapsed_shows_name(self):
        visible = self.peer_page.peer_note_body_collapsed(peer_tag_note)
        utils.assert_actual_includes_expected(visible, self.tag_text)
        assert peer_2_in_ls.uid not in visible

    def test_peer_table_expanded_shows_name(self):
        self.peer_page.expand_peer_note(peer_tag_note)
        visible = self.peer_page.peer_note_body(peer_tag_note)
        utils.assert_actual_includes_expected(visible, self.tag_text)
        assert peer_2_in_ls.uid not in visible

    def test_peer_search_shows_name(self):
        # Peer note search reads the data loch, so wait for the new note to reach it.
        wait_for_cdc_upsert(peer_tag_note.record_id, 'create')
        self.peer_page.enter_simple_search_and_click_button(self.body_phrase)
        self.peer_search_page.assert_note_results_present()
        self.peer_page.wait_for_peer_note(peer_tag_note)
        visible = self.peer_page.peer_note_body_collapsed(peer_tag_note)
        utils.assert_actual_includes_expected(visible, self.tag_text)
        assert peer_2_in_ls.uid not in visible

    def test_timeline_collapsed_shows_name(self):
        # A peer note has no subject, so its collapsed timeline row summarizes the body.
        self.homepage.switch_user(pam_in_ls)
        self.student_page.load_page(student_1_for_ls_peer_note)
        self.student_page.show_notes()
        visible = self.student_page.collapsed_note_subject(peer_tag_note)
        utils.assert_actual_includes_expected(visible, self.tag_text)
        assert peer_2_in_ls.uid not in visible

    def test_manager_resave_keeps_tag(self):
        # Another person's save must not drop the tag or replace its row.
        self.student_page.expand_item(peer_tag_note)
        self.student_page.click_edit_note_button(peer_tag_note)
        self.student_page.type_chars(self.student_page.NOTE_BODY_TEXT_AREA, ' edited')
        assert self.student_page.is_save_note_edit_enabled()
        self.student_page.click_save_note_edit()
        self.student_page.when_not_present(self.student_page.EDIT_NOTE_SAVE_BUTTON, utils.get_short_timeout())
        rows = boa_utils.get_user_tag_rows(peer_2_in_ls, peer_tag_note.record_id)
        assert len(rows) == 1
        assert rows[0].id == self.tag_row_id
        assert rows[0].deleted_date is None

    def test_peer_csv_shows_name(self):
        self.student_page.click_pam_link()
        self.pam_page.click_reporting_tab()
        rows = [r for r in self.pam_page.download_peer_note_csv() if self.body_phrase in (r['body'] or '')]
        assert len(rows) == 1
        assert self.tag_text in rows[0]['body']
        assert f'@{peer_2_in_ls.uid}' not in rows[0]['body']

    def test_delete_tagged_peer_note(self):
        # The department's manager can delete its notes. Starting from the PAM link works whatever page a failure left.
        self.homepage.switch_user(pam_in_ls)
        self.homepage.click_pam_link()
        self.pam_page.click_peer_notes(peer_1_in_ls)
        self.pam_page.expand_peer_note(peer_tag_note)
        self.pam_page.delete_peer_note(peer_tag_note)
        rows = boa_utils.get_user_tag_rows(peer_2_in_ls, peer_tag_note.record_id)
        assert rows
        assert all(t.deleted_date for t in rows)


@pytest.mark.usefixtures('page_objects')
class TestFDR:

    def test_fdr_ttl_peer_note_count(self):
        self.pam_page.hit_escape()
        self.homepage.switch_user()
        self.homepage.click_flight_data_recorder_link()
        self.flight_data_recorder_page.toggle_note_report_visibility()
        visible = self.flight_data_recorder_page.el_text_if_exists(self.flight_data_recorder_page.TTL_PEER_NOTES)
        expected = utils.number_with_thousands_separator(len(boa_utils.get_peer_dept_note_ids()))
        utils.assert_equivalence(visible, expected)

    def test_fdr_ttl_peer_note_authors(self):
        visible = self.flight_data_recorder_page.el_text_if_exists(self.flight_data_recorder_page.TTL_PEER_NOTE_AUTHORS)
        expected = utils.number_with_thousands_separator(boa_utils.get_peer_dept_author_ct())
        utils.assert_equivalence(visible, expected)

    def test_fdr_dept_peer_note_count(self):
        visible = self.flight_data_recorder_page.ttl_dept_peer_notes(test_ls.dept)
        expected = utils.number_with_thousands_separator(boa_utils.get_parent_dept_peer_note_ct(test_ls.dept))
        utils.assert_equivalence(visible, expected)

    def test_blow_away_templates(self):
        self.homepage.switch_user(pam_in_ls)
        self.homepage.click_pam_link()
        self.pam_page.click_note_templates_tab()
        self.pam_page.delete_peer_template(peer_template_in_ls)

        self.homepage.switch_user(pam_in_coe)
        self.homepage.click_pam_link()
        self.pam_page.click_note_templates_tab()
        self.pam_page.delete_peer_template(peer_template_in_coe)

    def test_blow_away_test_peers(self):
        boa_utils.soft_delete_users([peer_1_in_ls, peer_2_in_ls, peer_in_coe])
        boa_utils.soft_delete_peer_memberships([peer_1_in_ls, peer_2_in_ls, peer_in_coe])
