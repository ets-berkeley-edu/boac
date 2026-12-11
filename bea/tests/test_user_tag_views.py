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

import pytest
from flask import current_app as app

from bea.config.bea_test_config import BEATestConfig
from bea.models.notes_and_appts.note import Note
from bea.test_utils import boa_utils, nessie_timeline_utils, utils


@pytest.mark.usefixtures('page_objects')
class TestUserTagViews:
    """A tagged person shows as @Name, never as a UID, wherever a note is read: timeline search, search and the notes zip.

    Peer advising views, search and the peer notes CSV are covered by TestPeerUserTags in test_peer_advising.py.
    """

    test = BEATestConfig()
    test.user_tag_rules()
    writer = test.advisor
    random.shuffle(test.students)
    student = test.students[0]

    tagged_config = BEATestConfig()
    tagged_config.user_role_l_and_s(test)
    tagged = tagged_config.advisor

    app.logger.info(f'Writer UID {writer.uid}, tagged user UID {tagged.uid}')

    note = Note({'advisor': writer})
    # Unique to this run, so the advanced search finds this note and no other.
    phrase = f'Tag views body {test.test_id}'

    def _reset_adv_note_search(self):
        self.homepage.reopen_and_reset_adv_search()
        self.homepage.exclude_students()
        self.homepage.exclude_classes()

    def test_setup(self):
        # Logging each user in caches the CalNet name the picker matches on. The writer stays logged in afterward.
        for user in [self.tagged, self.writer]:
            self.homepage.load_page()
            self.homepage.dev_auth(user)
            boa_utils.set_user_calnet_name(user)
            boa_utils.delete_user_tags(user)
            if user is self.tagged:
                self.homepage.log_out()
        assert self.writer.uid != self.tagged.uid

    def test_publish_tagged_note(self):
        self.note.subject = f'Tag views subject {utils.get_test_identifier()}'
        self.note.body = self.phrase
        self.student_page.load_page(self.student)
        self.student_page.create_note_with_user_tag(self.note, self.tagged, self.student)
        rows = boa_utils.get_user_tag_rows(self.tagged, self.note.record_id)
        assert len(rows) == 1
        assert rows[0].deleted_date is None

    # STUDENT TIMELINE SEARCH

    def test_timeline_search_by_name(self):
        # The timeline's search index holds the body with names in place of tags.
        self.student_page.load_page(self.student)
        self.student_page.show_notes()
        self.student_page.search_within_timeline_notes(self.tagged.full_name)
        assert self.note.record_id in self.student_page.visible_collapsed_note_ids()

    def test_timeline_search_by_uid(self):
        # Other notes may hold the same digits, so only this note's absence is checked.
        self.student_page.search_within_timeline_notes(self.tagged.uid)
        assert self.note.record_id not in self.student_page.visible_collapsed_note_ids()
        self.student_page.clear_timeline_notes_search()

    # ADVANCED SEARCH

    def test_adv_search_by_phrase(self):
        # Search reads the loch's copy of the body, which has its tags removed, so the snippet shows neither UID nor name.
        nessie_timeline_utils.wait_for_cdc_upsert(self.note.record_id, 'create')
        self._reset_adv_note_search()
        self.homepage.enter_adv_search_and_hit_enter(self.phrase)
        self.search_results_page.assert_note_result_present(self.note)
        snippet = self.search_results_page.note_result_snippet(self.note)
        assert self.tagged.uid not in (snippet or '')

    def test_adv_search_by_uid(self):
        self._reset_adv_note_search()
        self.homepage.enter_adv_search_and_hit_enter(self.tagged.uid)
        assert self.note.record_id not in self.search_results_page.note_search_result_ids()

    # NOTES ZIP

    def test_notes_zip_shows_name(self):
        # Only directors and admins can download the notes zip.
        self.homepage.switch_user()
        self.student_page.load_page(self.student)
        self.student_page.show_notes()
        self.student_page.download_notes(self.student)
        rows = [r for r in self.student_page.notes_export_csv_rows(self.student) if r['subject'] == self.note.subject]
        assert len(rows) == 1
        assert f'@{self.tagged.full_name}' in rows[0]['body']
        assert f'@{self.tagged.uid}' not in rows[0]['body']

    def test_delete_note(self):
        # Only an admin can delete a published note. Switch and reload here so cleanup still runs, and leaves no tagged
        # note behind on QA, when an earlier test failed before reaching the admin.
        self.homepage.switch_user()
        self.student_page.load_page(self.student)
        self.student_page.show_notes()
        self.student_page.expand_item(self.note)
        self.student_page.delete_note(self.note)
        rows = boa_utils.get_user_tag_rows(self.tagged, self.note.record_id)
        assert rows
        assert all(t.deleted_date for t in rows)
