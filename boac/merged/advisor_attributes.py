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

from boac.externals import data_loch
from boac.lib.berkeley import BERKELEY_DEPT_CODE_TO_NAME
from boac.lib.util import join_if_present

"""Fill in advisor details on legacy notes and appointments from the data loch."""


def add_advisor_attributes(advisors, role_key='role'):
    """Fill in missing name, role, department and email on advisor summaries, in place, from one data loch query.

    The loch's advisor attributes are the only source. Advisors it doesn't know are left as they are. Values
    already present, such as those BOA stored on its own notes, are never overwritten. Notes call the role
    'role' and appointments call it 'title', hence role_key.
    """
    advisors = [a for a in advisors if a and (a.get('uid') or a.get('sid'))]
    incomplete = [a for a in advisors if not (a.get('name') and a.get(role_key) and a.get('departments'))]
    if not incomplete:
        return
    rows = data_loch.get_advisor_attributes(
        uids={a['uid'] for a in incomplete if a.get('uid')},
        sids={a['sid'] for a in incomplete if a.get('sid')},
    )
    rows_by_uid = {row['uid']: row for row in rows if row['uid']}
    rows_by_sid = {row['sid']: row for row in rows if row['sid']}
    for advisor in incomplete:
        row = rows_by_uid.get(advisor.get('uid')) or rows_by_sid.get(advisor.get('sid'))
        if not row:
            continue
        dept_code = row['dept_code']
        advisor['uid'] = advisor.get('uid') or row['uid']
        advisor['name'] = advisor.get('name') or join_if_present(' ', [row['first_name'], row['last_name']]) or None
        advisor[role_key] = advisor.get(role_key) or row['title']
        advisor['email'] = advisor.get('email') or row['email']
        if dept_code and not advisor.get('departments'):
            advisor['departments'] = [{'deptCode': dept_code, 'deptName': BERKELEY_DEPT_CODE_TO_NAME.get(dept_code, dept_code)}]
