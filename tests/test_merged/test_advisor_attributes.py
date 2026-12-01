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

from boac.merged.advisor_attributes import add_advisor_attributes


class TestAddAdvisorAttributes:
    """Advisor attributes filled in from the data loch."""

    def test_fills_missing_details_by_uid(self):
        """Fills in role, department and email, keyed on UID."""
        author = {'uid': '1133397', 'sid': None, 'name': None, 'role': None, 'departments': [], 'email': None}
        add_advisor_attributes([author])
        assert author['name'] == 'Robert Johnson'
        assert author['role'] == 'Undergraduate Academic Advisor'
        assert author['departments'] == [{'deptCode': 'HOGSP', 'deptName': 'German Spanish & Portuguese'}]

    def test_matches_on_sid_when_uid_is_missing(self):
        """Falls back to SID, and fills in the UID."""
        author = {'uid': None, 'sid': '600500400', 'name': None, 'role': None, 'departments': []}
        add_advisor_attributes([author])
        assert author['uid'] == '1133397'
        assert author['role'] == 'Undergraduate Academic Advisor'

    def test_appointments_call_the_role_title(self):
        """Fills the key named by role_key."""
        advisor = {'uid': '1133397', 'sid': '600500400', 'name': 'Bob', 'title': None, 'departments': []}
        add_advisor_attributes([advisor], role_key='title')
        assert advisor['title'] == 'Undergraduate Academic Advisor'
        assert 'role' not in advisor

    def test_keeps_values_already_present(self):
        """Never overwrites a value BOA or Nessie already supplied."""
        author = {
            'uid': '1133397',
            'name': 'Bobby J',
            'role': 'Blues Legend',
            'departments': [{'deptCode': 'UWASC', 'deptName': 'Athletic Study Center'}],
            'email': 'bobby@example.com',
        }
        add_advisor_attributes([author])
        assert author['name'] == 'Bobby J'
        assert author['role'] == 'Blues Legend'
        assert [d['deptCode'] for d in author['departments']] == ['UWASC']
        assert author['email'] == 'bobby@example.com'

    def test_unknown_advisors_are_left_alone(self):
        """Leaves an advisor the loch has never heard of untouched, with no lookup elsewhere."""
        author = {'uid': '9999999', 'sid': '999999999', 'name': None, 'role': None, 'departments': []}
        add_advisor_attributes([author])
        assert author == {'uid': '9999999', 'sid': '999999999', 'name': None, 'role': None, 'departments': []}

    def test_ignores_missing_authors(self):
        """Tolerates None entries and advisors with neither UID nor SID."""
        add_advisor_attributes([None, {'name': None, 'role': None, 'departments': []}])
