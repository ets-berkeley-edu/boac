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

import datetime
import random

import pytest
from flask import current_app as app

from bea.config.bea_test_base_configs import BEATestBaseConfigs
from bea.config.bea_test_case import BEATestCase
from bea.models.cohorts_and_groups.cohort_filter import CohortFilter
from bea.models.cohorts_and_groups.filtered_cohort import FilteredCohort
from bea.models.department import Department
from bea.models.notes_and_appts.timeline_record_source import TimelineRecordSource
from bea.models.term import Term
from bea.test_utils import boa_utils, nessie_timeline_utils, nessie_utils, utils


class BEATestConfig(BEATestBaseConfigs):

    def appt_mgmt(self):
        self.set_base_configs(opts={'include_inactive': True})
        self.set_test_students(count=app.config['MAX_NOTES_OR_APPTS_STUDENTS_COUNT'], opts={'appts': True})
        all_sids = nessie_utils.get_all_student_sids()
        calendly_sids = nessie_timeline_utils.get_sids_with_calendly_appts()
        ycbm_sids = nessie_timeline_utils.get_sids_with_ycbm_appts()
        non_legacy_sids = set(all_sids) & (set(calendly_sids) | set(ycbm_sids))
        self.test_students = [s for s in self.students if s.sid in non_legacy_sids]

    def appts_content(self):
        limit = app.config['MAX_NOTES_OR_APPTS_STUDENTS_COUNT']
        self.set_base_configs(opts={'include_inactive': True})
        self.set_test_students(count=limit, opts={'appts': True})

        # Generate test cases for parameterized tests
        for student in self.test_students:
            # Throw out junk SIS appts
            appts = [a for a in nessie_timeline_utils.get_sis_appts(student) if '504GatewayTimeout' not in a.detail]
            appts = appts[0:limit] if appts else []
            calendly_appts = nessie_timeline_utils.get_calendly_appts(student)[0:limit]
            appts.extend(calendly_appts)
            ycbm_appts = nessie_timeline_utils.get_ycbm_appts(student)[0:limit]
            appts.extend(ycbm_appts)
            for appt in appts:
                self.test_cases.append(BEATestCase(student=student, appt=appt))

    def class_pages(self):
        self.set_base_configs(opts={'include_inactive': True})
        self.set_test_students(count=app.config['MAX_CLASS_PAGE_STUDENTS_COUNT'], opts={'enrollments': True})

        # Generate test cases for parameterized tests
        nessie_utils.set_student_profiles(self.test_students)
        nessie_utils.set_student_term_enrollments(self.test_students)
        for student in self.test_students:
            for term_data in student.enrollment_data.enrollment_terms()[0:2]:
                term = Term({
                    'name': student.enrollment_data.term_name(term_data),
                    'sis_id': student.enrollment_data.term_id(term_data),
                })
                section_ids = []
                for course_data in student.enrollment_data.courses(term_data):
                    for section_data in student.enrollment_data.sections(course_data):
                        section_ids.append(student.enrollment_data.sis_section_data(section_data)['ccn'])
                if section_ids:
                    sections = nessie_utils.get_sections(term, section_ids, primary_only=True)
                    for section in sections:
                        self.test_cases.append(BEATestCase(student=student,
                                                           section=section))

    def curated_admits(self):
        self.set_dept(Department.ZCEEE)
        self.set_advisor()
        self.set_admits()
        if len(self.admits) < 4000:
            pytest.exit(f'Admit count of {len(self.admits)} is abnormally low, Bea cannot reliably execute tests')
        nessie_utils.get_admits_data(self.admits)
        self.set_search_cohorts(opts={'admits': True})

    def curated_groups(self):
        self.set_base_configs(opts={'include_inactive': True})
        self.set_default_cohort(opts={'include_inactive': True})
        self.set_test_students(count=50)
        self.get_test_student_enrollments(self.default_cohort.members)

    def degree_check(self, opts=None):
        self.set_base_configs(dept=Department.COE, opts=opts)
        self.set_read_only_advisor()
        data = {
            'majors': [{'major': app.config['TEST_DEFAULT_COHORT_MAJOR']}],
            'units': [{'unit': '90 - 119'}],
        }
        cohort_filter = CohortFilter(dept=self.dept, data=data)
        self.set_default_cohort(cohort_filter=cohort_filter, opts={'include_inactive': True})
        self.set_degree_templates()
        self.set_test_students(count=50, opts={'enrollments': True,
                                               'enrollment_term': utils.get_prev_term_sis_id(),
                                               'undergrad': True})

    def e_form_content(self):
        self.set_base_configs(opts={'include_inactive': True})
        self.set_test_students(count=app.config['MAX_NOTES_OR_APPTS_STUDENTS_COUNT'], opts={'e_forms': True})
        for student in self.test_students:
            e_forms = nessie_timeline_utils.get_e_form_notes(student)
            # Tests for a sample of e-form detail
            for e_form in e_forms[:app.config['MAX_NOTES_OR_APPTS_COUNT']]:
                self.test_cases.append(BEATestCase(student=student,
                                                   note=e_form,
                                                   test_case_id=f'UID {student.uid} {e_form.record_id}'))

    def e_form_mgmt(self):
        self.set_base_configs(opts={'include_inactive': True})
        self.set_test_students(count=app.config['MAX_NOTES_OR_APPTS_STUDENTS_COUNT'], opts={'e_forms': True})

    def filtered_admits(self):
        self.set_dept(Department.ZCEEE)
        self.set_advisor()
        self.set_admits()
        if len(self.admits) < 4000:
            pytest.exit(f'Admit count of {len(self.admits)} is abnormally low, Bea cannot reliably execute tests')
        self.set_search_cohorts(opts={'admits': True})

    def filtered_cohorts(self):
        self.set_base_configs(dept=Department.ADMIN, opts={'include_inactive': True})
        self.set_search_cohorts({'students': True})

        # Set a default cohort to exercise editing and removing filters
        if self.dept == Department.COE:
            colleges = [{'college': 'Undergrad Engineering'}]
        else:
            colleges = [{'college': 'Undergrad Letters & Science'}]
        coe_advisor = boa_utils.get_dept_advisors(Department.COE)[0]
        filters = {
            'colleges': colleges,
            'holds': True,
            'coe_advisors': [{'advisor': coe_advisor.uid}],
        }
        editing_test_search_criteria = CohortFilter(filters, self.dept)
        self.default_cohort = FilteredCohort({
            'name': f'Default cohort {self.test_id}',
            'search_criteria': editing_test_search_criteria,
        })

    def note_batch(self):
        self.set_note_attachments()
        self.set_base_configs()
        self.set_default_cohort()

    def note_content(self):
        self.set_base_configs(opts={'include_inactive': True})
        self.set_test_students(count=app.config['MAX_NOTES_OR_APPTS_STUDENTS_COUNT'],
                               opts={'notes': True, 'inactive': True})
        for student in self.test_students:
            all_notes, sample_notes = self.get_test_notes(student, app.config['MAX_NOTES_OR_APPTS_COUNT'])
            all_notes = [n for n in all_notes if not n.deleted_date]
            # Tests for the list view all a student's notes
            self.test_cases.append(BEATestCase(student=student,
                                               note=all_notes,
                                               test_case_id=f'UID {student.uid}'))
            # Tests for a representative sample of notes in more detail
            for note in sample_notes:
                source = note.source.value['schema']
                if note.subject and 'QA Test' in note.subject:
                    app.logger.info(f'Skipping note {note.record_id} because it is a testing artifact')
                elif app.config['TEST_NOTE_SOURCE_BOA_ONLY'] and note.source != TimelineRecordSource.BOA:
                    app.logger.info(f'Skipping note {note.record_id} because we only want BOA notes!')
                else:
                    self.test_cases.append(BEATestCase(student=student,
                                                       note=note,
                                                       test_case_id=f'UID {student.uid} {source} {note.record_id}'))

    def note_draft(self):
        self.set_base_configs(dept=Department.ZCEEE)
        self.set_default_cohort()
        self.set_note_attachments()
        self.set_test_students(count=100, opts={'notes': True})
        boa_notes_sids = boa_utils.get_sids_with_notes_of_src_boa()
        self.test_students = [s for s in self.test_students if s.sid in boa_notes_sids]

    def note_mgmt(self):
        self.set_note_attachments()
        self.set_base_configs()

    def note_template(self):
        self.set_base_configs()
        self.set_default_cohort()
        self.set_note_attachments()

    def peer_advising(self, dept=None):
        self.set_base_configs(dept=dept)
        self.set_peer_advising_manager()
        self.set_note_attachments()
        self.set_test_students(count=20, opts={'enrollments': True})
        nessie_utils.set_student_term_enrollments(self.test_students)
        for student in self.test_students:
            for term_data in student.enrollment_data.enrollment_terms():
                term_sis_id = student.enrollment_data.term_id(term_data)
                for course_data in student.enrollment_data.courses(term_data):
                    course_code = student.enrollment_data.course_code(course_data)
                    course_test_case_id = f'UID {student.uid} {term_sis_id} {course_code}'
                    self.test_cases.append(BEATestCase(student=student,
                                                       course=course_data,
                                                       term=term_data,
                                                       test_case_id=course_test_case_id))

    def search_admits(self):
        self.set_dept(dept=Department.ZCEEE)
        self.set_advisor()
        self.set_admits()
        self.set_test_admits(count=app.config['MAX_SEARCH_STUDENTS_COUNT'])

    def search_appts(self):
        self.set_base_configs(opts={'include_inactive': True})
        self.set_test_students(count=app.config['MAX_SEARCH_STUDENTS_COUNT'],
                               opts={'appts': True, 'inactive': True})

        count = app.config['MAX_NOTES_OR_APPTS_COUNT']
        now = utils.date_to_local_tz(datetime.datetime.now())
        all_appts = []
        for student in self.test_students:
            all_student_appts = (nessie_timeline_utils.get_sis_appts(student)
                                 + nessie_timeline_utils.get_searchable_calendly_and_ycbm_appts(student))
            for student_appt in all_student_appts:
                # Throw out junk SIS appts
                if '504GatewayTimeout' in (student_appt.detail or ''):
                    continue
                # A YCBM appointment's date is its start time, which can be in the future. The date range tests can't
                # search future dates, so leave those appointments out.
                if student_appt.created_date and student_appt.created_date > now:
                    app.logger.info(f'Skipping appointment {student_appt.record_id} because it has not happened yet')
                    continue
                all_appts.append(student_appt)

        test_cases = []
        for appt in all_appts:
            search_string = boa_utils.generate_appt_search_query(appt)
            if search_string:
                test_case_id = f"UID {appt.student.uid} {appt.source.value['name']} {search_string}"
                test_cases.append(BEATestCase(student=appt.student,
                                              appt=appt,
                                              search_string=search_string,
                                              test_case_id=test_case_id))

        # Take up to the configured count from each source, so that every searchable source is covered.
        for source in [TimelineRecordSource.SIS, TimelineRecordSource.CALENDLY, TimelineRecordSource.YCBM]:
            source_cases = [tc for tc in test_cases if tc.appt.source == source]
            if not source_cases:
                app.logger.info(f"No searchable {source.value['name']} appointments found for the test students")
            self.test_cases.extend(source_cases[:count])
        for tc in self.test_cases:
            app.logger.info(f"Test case: {tc.test_case_id}, '{tc.search_string}'")

    def search_e_forms(self):
        self.set_base_configs(opts={'include_inactive': True})
        count = app.config['MAX_SEARCH_STUDENTS_COUNT']
        # A fixed set of UIDs still wins; otherwise take students with each kind of eForm, since search covers all three.
        self.set_test_students(count=count)
        if not self.test_students:
            all_sids = nessie_utils.get_all_student_sids()
            test_sids = []
            for data_source, sids in nessie_timeline_utils.get_sids_with_searchable_e_forms().items():
                sids = list(set(sids) & set(all_sids))
                app.logger.info(f'There are {len(sids)} students with {data_source}')
                random.shuffle(sids)
                test_sids.extend(sids[:count])
            self.test_students = [st for st in self.students if st.sid in test_sids]

        test_cases = []
        for student in self.test_students:
            for e_form in nessie_timeline_utils.get_searchable_e_forms(student):
                search_string = boa_utils.generate_e_form_text_search_query(e_form)
                if search_string:
                    test_case_id = f'UID {student.uid} {e_form.data_source} {search_string}'
                    test_cases.append(BEATestCase(student=student,
                                                  e_form=e_form,
                                                  search_string=search_string,
                                                  test_case_id=test_case_id))

        # Take up to the configured count of each kind of eForm.
        per_kind = app.config['MAX_NOTES_OR_APPTS_COUNT']
        for data_source in sorted({tc.e_form.data_source for tc in test_cases}):
            self.test_cases.extend([tc for tc in test_cases if tc.e_form.data_source == data_source][:per_kind])
        for tc in self.test_cases:
            app.logger.info(f"Test case: {tc.test_case_id}, '{tc.search_string}'")

    def search_class(self):
        self.set_base_configs()
        self.set_test_students(count=app.config['MAX_SEARCH_STUDENTS_COUNT'], opts={'enrollments': True})
        self.get_test_student_enrollments()

    def search_notes(self):
        self.set_base_configs(dept=Department.ZCEEE, opts={'include_inactive': True})
        self.set_test_students(count=app.config['MAX_SEARCH_STUDENTS_COUNT'],
                               opts={'notes': True, 'inactive': True, 'private': False})

        all_notes = []
        count = app.config['MAX_NOTES_OR_APPTS_COUNT']
        for student in self.test_students:
            all_student_notes, _ = self.get_test_notes(student, count)
            for student_note in all_student_notes:
                if app.config['TEST_NOTE_SOURCE_BOA_ONLY'] and student_note.source != TimelineRecordSource.BOA:
                    app.logger.info(f'Skipping note {student_note.record_id} because we only want BOA notes!')
                elif (student_note.advisor and student_note.advisor.uid == 'None') or not student_note.advisor:
                    app.logger.info(f'Skipping note {student_note.record_id} because the advisor has no UID')
                else:
                    all_notes.append(student_note)

        test_cases = []
        for note in all_notes:
            search_string = boa_utils.generate_note_search_query(note)
            if search_string:
                test_case_id = f"UID {note.student.uid} {note.source.value['name']} {note.record_id}"
                test_cases.append(BEATestCase(student=note.student,
                                              note=note,
                                              search_string=search_string,
                                              test_case_id=test_case_id))

        sources = list(set(TimelineRecordSource) - {TimelineRecordSource.E_FORM, TimelineRecordSource.YCBM,
                                                    TimelineRecordSource.CALENDLY})
        for source in sources:
            source_notes = [tc for tc in test_cases if tc.note.source == source]
            self.test_cases.extend(source_notes[:count])
        for tc in self.test_cases:
            app.logger.info(f"Test case: {tc.test_case_id}, '{tc.search_string}'")

    def search_students(self):
        self.set_base_configs()
        self.set_test_students(count=app.config['MAX_SEARCH_STUDENTS_COUNT'])

    def sis_admit_data(self):
        self.set_dept(Department.ZCEEE)
        self.set_advisor()
        self.set_admits()
        self.set_test_admits(count=app.config['MAX_SIS_DATA_STUDENTS_COUNT'])
        nessie_utils.get_admits_data(self.test_admits)
        for admit in self.test_admits:
            self.test_cases.append(BEATestCase(student=admit,
                                               test_case_id=f'{admit.sid}'))

    def sis_student_data(self):
        self.set_base_configs(opts={'include_inactive': True})
        self.set_test_students(count=app.config['MAX_SIS_DATA_STUDENTS_COUNT'],
                               opts={
                                   'include_inactive': True,
                                   'incomplete_grades': True,
                                   'with_standing': True},
                               )
        # Generate test cases for parameterized tests
        nessie_utils.set_student_profiles(self.test_students)
        nessie_utils.set_student_academic_standings(self.test_students)
        nessie_utils.set_student_term_enrollments(self.test_students)

        for student in self.test_students:
            # Tests for student profile data
            self.test_cases.append(BEATestCase(student=student))

            for term_data in student.enrollment_data.enrollment_terms():
                term_sis_id = student.enrollment_data.term_id(term_data)
                term_test_case_id = f'UID {student.uid} {term_sis_id}'
                # Tests for student term data
                self.test_cases.append(BEATestCase(student=student,
                                                   term=term_data,
                                                   term_sis_id=term_sis_id,
                                                   test_case_id=term_test_case_id))

                for course_data in student.enrollment_data.courses(term_data):
                    course_code = student.enrollment_data.course_code(course_data)
                    course_test_case_id = f'UID {student.uid} {term_sis_id} {course_code}'
                    sections_data = student.enrollment_data.sections(course_data)
                    primary_section_id = utils.safe_key(student.enrollment_data.course_primary_section(course_data), 'ccn')
                    # Tests for student course data
                    self.test_cases.append(BEATestCase(student=student,
                                                       course=course_data,
                                                       section=sections_data,
                                                       section_id=primary_section_id,
                                                       term=term_data,
                                                       term_sis_id=term_sis_id,
                                                       test_case_id=course_test_case_id))

    def user_mgmt(self):
        self.set_base_configs(dept=Department.ADMIN)

    def user_role_admin(self):
        self.set_base_configs(dept=Department.ADMIN)

    def user_role_advisor(self):
        self.set_note_attachments()
        self.set_students()

    def user_role_asc(self, test_config):
        self.set_dept(dept=Department.ASC)
        self.set_advisor()
        self.set_students(students=test_config.students)

    def user_role_ce3(self, test_config):
        self.set_dept(dept=Department.ZCEEE)
        self.set_advisor()
        self.set_students(students=test_config.students)

    def user_role_coe(self, test_config):
        self.set_dept(dept=Department.COE)
        self.set_advisor()
        self.set_students(students=test_config.students)

    def user_role_director(self):
        users = boa_utils.get_authorized_users()
        self.advisor = boa_utils.get_director(users)
        self.set_students()
        self.set_test_students(count=1, opts={'notes': True, 'inactive': True})

    def user_role_l_and_s(self, test_config):
        self.set_dept(dept=Department.L_AND_S)
        self.set_advisor()
        self.set_students(students=test_config.students)

    def user_role_notes_only(self):
        self.set_dept(dept=Department.NOTES_ONLY)
        self.set_students(opts={'include_inactive': True})
        self.set_default_cohort()
        self.set_test_students(count=1, opts={'notes': True})
        nessie_utils.set_student_term_enrollments(self.test_students)

    def user_tagging(self):
        self.set_base_configs(opts={'include_inactive': True})
        self.set_test_students(count=app.config['MAX_NOTES_OR_APPTS_STUDENTS_COUNT'], opts={'appts': True, 'e_forms': True})

    def user_tag_rules(self):
        # The writer is a CE3 advisor, so their notes can be made private and trip the private-note tag rule.
        self.set_base_configs(dept=Department.ZCEEE, opts={'include_inactive': True})
        self.set_test_students(count=app.config['MAX_NOTES_OR_APPTS_STUDENTS_COUNT'], opts={'appts': True})
