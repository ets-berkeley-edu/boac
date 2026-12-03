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
from datetime import UTC, datetime
from itertools import pairwise
from zoneinfo import ZoneInfo

import pytest

from boac import std_commit
from boac.models.authorized_user import AuthorizedUser
from boac.models.note import Note
from boac.models.note_topic import NoteTopic
from boac.models.peer_advising_department import PeerAdvisingDepartment
from boac.models.peer_advising_department_member import PeerAdvisingDepartmentMember

admin_uid = '2040'
ce3_advisor_uid = '5405613'
ce3_navcal_peer_advisor_manager_uid = '2525'
ce3_navcal_peer_advisor_uid = '1133400'
coe_mech_peer_advisor_manager_uid = '1133399'
coe_mech_peer_advisor_uid = '1913062'
l_s_advisor_uid = '188242'
l_s_director_uid = '53791'


class TestPeerAdvisingDownloadCSV:

    @classmethod
    def _api_peer_advising_csv_download(cls, client, peer_advising_department_id, uid, expected_status_code=200):
        response = client.post(f'/api/peer_advising/{peer_advising_department_id}/notes/csv')
        assert response.status_code == expected_status_code, f'Failed during user session of UID {uid}'
        return response

    def test_unauthorized(self, client, fake_auth):
        """Returns 401 if user is not a Peer Advisor Manager in the designated peer_advising_department."""
        peer_advisor = AuthorizedUser.find_by_uid(ce3_navcal_peer_advisor_uid)
        ce3_peer_advising_department_id = PeerAdvisingDepartmentMember.get_peer_advising_department_membership(
            role_type='peer_advisor',
            user_id=peer_advisor.id,
        ).peer_advising_department_id

        for uid in [None, ce3_advisor_uid, l_s_advisor_uid, coe_mech_peer_advisor_manager_uid]:
            if uid:
                profile = fake_auth.login(uid)
                assert not profile['isAdmin']
            self._api_peer_advising_csv_download(
                client,
                expected_status_code=401,
                peer_advising_department_id=ce3_peer_advising_department_id,
                uid=uid,
            )

    def test_authorized(self, client, fake_auth):
        """Peer Advising report is available only to authorized Peer Advising Managers."""
        def _get_peer_advising_department(role_type, uid):
            peer_advising_department_id = PeerAdvisingDepartmentMember.get_peer_advising_department_membership(
                role_type=role_type,
                user_id=AuthorizedUser.get_id_per_uid(uid),
            ).peer_advising_department_id
            return PeerAdvisingDepartment.get_department_by_id(peer_advising_department_id)

        # Look up Peer Advising department IDs
        ce3_peer_advising_department = _get_peer_advising_department(
            role_type='peer_advisor',
            uid=ce3_navcal_peer_advisor_uid,
        )
        ce3_peer_advising = {
            'dept_code': 'ZCEEE',
            'peer_advising_department_id': ce3_peer_advising_department.id,
            'peer_advisor_uid': ce3_navcal_peer_advisor_uid,
        }
        coe_peer_advising_department = _get_peer_advising_department(
            role_type='peer_advisor_manager',
            uid=coe_mech_peer_advisor_manager_uid,
        )
        coe_peer_advising = {
            'dept_code': 'COENG',
            'peer_advising_department_id': coe_peer_advising_department.id,
            'peer_advisor_uid': coe_mech_peer_advisor_uid,
        }
        # Create two dummy notes: One by CE3 peer advisor and another by CoE peer advisor.
        # We expect the CSV to contain only the former.
        notes = []
        topics = []
        for (index, peer_advising) in enumerate([ce3_peer_advising, coe_peer_advising]):
            # Verify that both the note with topics and the one without are found in the report.
            uid = peer_advising['peer_advisor_uid']
            note = Note.create(
                author_uid=uid,
                author_name=f'author_name {uid}',
                author_role=f'author_role {index}',
                author_dept_codes=[peer_advising['dept_code']],
                peer_advising_department_id=peer_advising['peer_advising_department_id'],
                sid='11667051',
                subject='',
                body=f"""
                    User {uid}'s note body has an apostrophe
                    and some line breaks.
                """,
            )
            if uid == ce3_navcal_peer_advisor_uid:
                for topic in ('Three Feet High', 'and', 'Rising'):
                    topics.append(NoteTopic.create(note=note, topic=topic, author_uid=ce3_navcal_peer_advisor_uid))
            notes.append(note)
        std_commit(allow_test_environment=True)
        # Log in as CE3 Peer Advisor Manager
        fake_auth.login(ce3_navcal_peer_advisor_manager_uid)
        response = self._api_peer_advising_csv_download(
            client,
            peer_advising_department_id=ce3_peer_advising_department.id,
            uid=ce3_navcal_peer_advisor_manager_uid,
        )
        assert 'csv' in response.content_type
        csv_rows = response.data.decode('UTF-8').split('\n')
        assert len(csv_rows) >= 3
        is_mock_ce3_note_present_in_csv = False
        for (index, row) in enumerate(csv_rows):
            if index == 0:
                assert 'author_name,author_uid,author_role' in row
            elif index == len(csv_rows) - 1:
                # Last line in CSV is empty
                assert row == ''
            else:
                if f'author_name {ce3_navcal_peer_advisor_uid}' in row:
                    is_mock_ce3_note_present_in_csv = True
                    assert 'Three Feet High' in row
                    assert f'author_name {ce3_navcal_peer_advisor_uid}' in row
                    assert f"User {ce3_navcal_peer_advisor_uid}'s note body has an apostrophe and some line breaks" in row
                assert ce3_peer_advising_department.name in row
        assert is_mock_ce3_note_present_in_csv


class TestPeerAdvisingNotesReport:

    @classmethod
    def _api_notes_report(cls, client, peer_advising_department_id, expected_status_code=200):
        response = client.get(f'/api/peer_advising/{peer_advising_department_id}/report/notes')
        assert response.status_code == expected_status_code
        return response.json

    def test_not_authenticated(self, client):
        """Returns 401 if not authenticated."""
        self._api_notes_report(client, 1, expected_status_code=401)

    def test_unauthorized(self, client, fake_auth):
        """Returns 401 if user is neither admin nor peer_advisor_manager."""
        for uid in [None, l_s_advisor_uid, l_s_director_uid]:
            if uid:
                fake_auth.login(uid)
            self._api_notes_report(client, 1, expected_status_code=401)

    def test_authorized(self, client, fake_auth):
        """Admin user can access L&S report."""
        uid = ce3_navcal_peer_advisor_manager_uid
        user_id = AuthorizedUser.get_id_per_uid(uid)
        fake_auth.login(uid)
        memberships = PeerAdvisingDepartmentMember.find_peer_advising_memberships_by_user_id(authorized_user_id=user_id)
        peer_advising_department_id = memberships[0]['peer_advising_department_id']
        api_json = self._api_notes_report(client, peer_advising_department_id)
        assert api_json['distinctPeerAdvisorAuthors'] >= 0
        assert 'noteTemplates' in api_json
        assert api_json['peerAdvisingDepartment']['name'] == 'NAVCAL'
        assert api_json['totalPeerAdvisingNoteCount'] >= 0


pacific = ZoneInfo('America/Los_Angeles')


@pytest.fixture
def activity_notes():
    """Create notes with a given created_at; soft-delete them all at teardown."""
    note_ids = []

    def _create(created_at, peer_advising_department_id, author_uid, **kwargs):
        note = Note.create(
            author_uid=author_uid,
            author_name=f'author_name {author_uid}',
            author_role='peer_advisor',
            author_dept_codes=[],
            peer_advising_department_id=peer_advising_department_id,
            sid='11667051',
            subject='Activity test',
            body='Activity test',
            **kwargs,
        )
        note.created_at = created_at
        std_commit(allow_test_environment=True)
        note_ids.append(note.id)
        return note

    yield _create
    for note_id in note_ids:
        Note.delete(note_id)
    std_commit(allow_test_environment=True)


def _department_id(uid, role_type):
    return PeerAdvisingDepartmentMember.get_peer_advising_department_membership(
        role_type=role_type,
        user_id=AuthorizedUser.get_id_per_uid(uid),
    ).peer_advising_department_id


class TestPeerAdvisingActivityReport:
    """Hourly note counts for one Sunday-to-Saturday week, bucketed in the app's local time zone."""

    @classmethod
    def _api_activity(cls, client, peer_advising_department_id, week_start=None, expected_status_code=200):
        query = f'?weekStart={week_start}' if week_start else ''
        response = client.get(f'/api/peer_advising/{peer_advising_department_id}/report/activity{query}')
        assert response.status_code == expected_status_code
        return response.json

    def test_not_authenticated(self, client):
        """Returns 401 if not authenticated."""
        self._api_activity(client, 1, week_start='2019-03-03', expected_status_code=401)

    def test_unauthorized(self, client, fake_auth):
        """Returns 401 unless user is admin or manager of the department."""
        ce3_id = _department_id(ce3_navcal_peer_advisor_manager_uid, 'peer_advisor_manager')
        for uid in [l_s_advisor_uid, l_s_director_uid, ce3_navcal_peer_advisor_uid, coe_mech_peer_advisor_manager_uid]:
            fake_auth.login(uid)
            self._api_activity(client, ce3_id, week_start='2019-03-03', expected_status_code=401)

    def test_authorized(self, client, fake_auth):
        """Manager of the department and admin can load the report."""
        ce3_id = _department_id(ce3_navcal_peer_advisor_manager_uid, 'peer_advisor_manager')
        for uid in [ce3_navcal_peer_advisor_manager_uid, admin_uid]:
            fake_auth.login(uid)
            api_json = self._api_activity(client, ce3_id, week_start='2019-03-03')
            assert api_json['weekStart'] == '2019-03-03'
            assert api_json['cells'] == []
            assert api_json['totalCount'] == 0

    def test_defaults_to_current_week(self, client, fake_auth):
        """Without weekStart, returns the Sunday of the current local week."""
        fake_auth.login(ce3_navcal_peer_advisor_manager_uid)
        ce3_id = _department_id(ce3_navcal_peer_advisor_manager_uid, 'peer_advisor_manager')
        week_start = datetime.fromisoformat(self._api_activity(client, ce3_id)['weekStart'])
        assert week_start.strftime('%a') == 'Sun'
        assert 0 <= (datetime.now(pacific).replace(tzinfo=None) - week_start).days < 7

    def test_invalid_week_start(self, client, fake_auth):
        """Returns 400 if weekStart is malformed or not a Sunday."""
        fake_auth.login(ce3_navcal_peer_advisor_manager_uid)
        ce3_id = _department_id(ce3_navcal_peer_advisor_manager_uid, 'peer_advisor_manager')
        for week_start in ['garbage', '2019-13-45', '2019-03-06']:
            self._api_activity(client, ce3_id, week_start=week_start, expected_status_code=400)

    def test_buckets_by_local_day_and_hour(self, client, fake_auth, activity_notes):
        """Counts per local day and hour, regardless of the UTC date or offset in force."""
        ce3_id = _department_id(ce3_navcal_peer_advisor_manager_uid, 'peer_advisor_manager')
        # Tuesday 3:05 and 3:55 PM PST: same bucket.
        activity_notes(datetime(2019, 3, 5, 15, 5, tzinfo=pacific), ce3_id, ce3_navcal_peer_advisor_uid)
        activity_notes(datetime(2019, 3, 5, 15, 55, tzinfo=pacific), ce3_id, ce3_navcal_peer_advisor_uid)
        # Thursday 11:30 PM PST is already Friday in UTC.
        activity_notes(datetime(2019, 3, 7, 23, 30, tzinfo=pacific), ce3_id, ce3_navcal_peer_advisor_uid)
        fake_auth.login(ce3_navcal_peer_advisor_manager_uid)
        api_json = self._api_activity(client, ce3_id, week_start='2019-03-03')
        assert api_json['totalCount'] == 3
        assert api_json['cells'] == [
            {'date': '2019-03-05', 'dayOfWeek': 2, 'hour': 15, 'count': 2},
            {'date': '2019-03-07', 'dayOfWeek': 4, 'hour': 23, 'count': 1},
        ]

    def test_daylight_saving_time(self, client, fake_auth, activity_notes):
        """Hour reflects the offset in force on that date (PDT began 2019-03-10)."""
        ce3_id = _department_id(ce3_navcal_peer_advisor_manager_uid, 'peer_advisor_manager')
        # 22:30 UTC is 3:30 PM PDT but would be 2:30 PM under a fixed PST offset.
        activity_notes(datetime(2019, 3, 12, 22, 30, tzinfo=UTC), ce3_id, ce3_navcal_peer_advisor_uid)
        fake_auth.login(ce3_navcal_peer_advisor_manager_uid)
        api_json = self._api_activity(client, ce3_id, week_start='2019-03-10')
        assert api_json['cells'] == [{'date': '2019-03-12', 'dayOfWeek': 2, 'hour': 15, 'count': 1}]

    def test_week_boundaries_are_sunday_to_saturday_local(self, client, fake_auth, activity_notes):
        """Saturday 11:45 PM belongs to the earlier week; Sunday 12:15 AM to the next."""
        ce3_id = _department_id(ce3_navcal_peer_advisor_manager_uid, 'peer_advisor_manager')
        activity_notes(datetime(2019, 3, 9, 23, 45, tzinfo=pacific), ce3_id, ce3_navcal_peer_advisor_uid)
        activity_notes(datetime(2019, 3, 10, 0, 15, tzinfo=pacific), ce3_id, ce3_navcal_peer_advisor_uid)
        fake_auth.login(ce3_navcal_peer_advisor_manager_uid)
        before = self._api_activity(client, ce3_id, week_start='2019-03-03')
        assert before['cells'] == [{'date': '2019-03-09', 'dayOfWeek': 6, 'hour': 23, 'count': 1}]
        after = self._api_activity(client, ce3_id, week_start='2019-03-10')
        assert after['cells'] == [{'date': '2019-03-10', 'dayOfWeek': 0, 'hour': 0, 'count': 1}]

    def test_counts_only_published_top_level_notes_of_department(self, client, fake_auth, activity_notes):
        """Excludes drafts, deleted notes, replies and notes of other peer advising departments."""
        ce3_id = _department_id(ce3_navcal_peer_advisor_manager_uid, 'peer_advisor_manager')
        coe_id = _department_id(coe_mech_peer_advisor_manager_uid, 'peer_advisor_manager')
        created_at = datetime(2019, 3, 5, 10, 15, tzinfo=pacific)
        counted = activity_notes(created_at, ce3_id, ce3_navcal_peer_advisor_uid)
        activity_notes(created_at, ce3_id, ce3_navcal_peer_advisor_uid, is_draft=True)
        activity_notes(created_at, ce3_id, ce3_navcal_peer_advisor_uid, parent_note_id=counted.id)
        deleted = activity_notes(created_at, ce3_id, ce3_navcal_peer_advisor_uid)
        Note.delete(deleted.id)
        std_commit(allow_test_environment=True)
        activity_notes(created_at, coe_id, coe_mech_peer_advisor_uid)
        fake_auth.login(ce3_navcal_peer_advisor_manager_uid)
        api_json = self._api_activity(client, ce3_id, week_start='2019-03-03')
        assert api_json['cells'] == [{'date': '2019-03-05', 'dayOfWeek': 2, 'hour': 10, 'count': 1}]
        assert api_json['totalCount'] == 1


class TestPeerAdvisingWeeklyActivityReport:
    """Weekly note totals for the year strip, plus scale hints that keep the grid stable across weeks."""

    @classmethod
    def _api_weekly(cls, client, peer_advising_department_id, start=None, end=None, expected_status_code=200):
        params = '&'.join(f'{k}={v}' for k, v in {'start': start, 'end': end}.items() if v)
        response = client.get(f'/api/peer_advising/{peer_advising_department_id}/report/activity/weekly?{params}')
        assert response.status_code == expected_status_code
        return response.json

    def test_not_authenticated(self, client):
        """Returns 401 if not authenticated."""
        self._api_weekly(client, 1, start='2019-03-03', end='2019-03-09', expected_status_code=401)

    def test_unauthorized(self, client, fake_auth):
        """Returns 401 unless user is admin or manager of the department."""
        ce3_id = _department_id(ce3_navcal_peer_advisor_manager_uid, 'peer_advisor_manager')
        for uid in [l_s_advisor_uid, l_s_director_uid, ce3_navcal_peer_advisor_uid, coe_mech_peer_advisor_manager_uid]:
            fake_auth.login(uid)
            self._api_weekly(client, ce3_id, start='2019-03-03', end='2019-03-09', expected_status_code=401)

    def test_defaults_to_last_52_weeks(self, client, fake_auth):
        """Without start and end, returns 52 consecutive Sundays ending with the current week."""
        fake_auth.login(admin_uid)
        ce3_id = _department_id(ce3_navcal_peer_advisor_manager_uid, 'peer_advisor_manager')
        weeks = self._api_weekly(client, ce3_id)['weeks']
        assert len(weeks) == 52
        starts = [datetime.fromisoformat(w['weekStart']) for w in weeks]
        assert all(s.strftime('%a') == 'Sun' for s in starts)
        assert all((b - a).days == 7 for a, b in pairwise(starts))
        assert 0 <= (datetime.now(pacific).replace(tzinfo=None) - starts[-1]).days < 7

    def test_invalid_range(self, client, fake_auth):
        """Returns 400 for malformed dates or when end precedes start."""
        fake_auth.login(ce3_navcal_peer_advisor_manager_uid)
        ce3_id = _department_id(ce3_navcal_peer_advisor_manager_uid, 'peer_advisor_manager')
        for start, end in [('garbage', '2019-03-09'), ('2019-03-03', '2019-13-45'), ('2019-03-09', '2019-03-03')]:
            self._api_weekly(client, ce3_id, start=start, end=end, expected_status_code=400)

    def test_empty_range(self, client, fake_auth):
        """Zero-filled weeks and no hour range when there are no notes."""
        fake_auth.login(ce3_navcal_peer_advisor_manager_uid)
        ce3_id = _department_id(ce3_navcal_peer_advisor_manager_uid, 'peer_advisor_manager')
        api_json = self._api_weekly(client, ce3_id, start='2019-03-03', end='2019-03-09')
        assert api_json['weeks'] == [{'weekStart': '2019-03-03', 'noteCount': 0}]
        assert api_json['maxHourlyCount'] == 0
        assert api_json['firstHour'] is None
        assert api_json['lastHour'] is None

    def test_weekly_totals_and_scale(self, client, fake_auth, activity_notes):
        """Whole weeks from the Sunday on or before start through the week containing end."""
        ce3_id = _department_id(ce3_navcal_peer_advisor_manager_uid, 'peer_advisor_manager')
        coe_id = _department_id(coe_mech_peer_advisor_manager_uid, 'peer_advisor_manager')
        activity_notes(datetime(2019, 3, 5, 15, 5, tzinfo=pacific), ce3_id, ce3_navcal_peer_advisor_uid)
        activity_notes(datetime(2019, 3, 5, 15, 55, tzinfo=pacific), ce3_id, ce3_navcal_peer_advisor_uid)
        activity_notes(datetime(2019, 3, 7, 23, 30, tzinfo=pacific), ce3_id, ce3_navcal_peer_advisor_uid)
        activity_notes(datetime(2019, 3, 12, 22, 30, tzinfo=UTC), ce3_id, ce3_navcal_peer_advisor_uid)
        # Another department's note must not leak into this department's totals or scale.
        activity_notes(datetime(2019, 3, 12, 3, 0, tzinfo=pacific), coe_id, coe_mech_peer_advisor_uid)
        fake_auth.login(ce3_navcal_peer_advisor_manager_uid)
        # 2019-03-01 is a Friday and 2019-03-14 a Thursday.
        api_json = self._api_weekly(client, ce3_id, start='2019-03-01', end='2019-03-14')
        assert api_json['weeks'] == [
            {'weekStart': '2019-02-24', 'noteCount': 0},
            {'weekStart': '2019-03-03', 'noteCount': 3},
            {'weekStart': '2019-03-10', 'noteCount': 1},
        ]
        assert api_json['maxHourlyCount'] == 2
        assert api_json['firstHour'] == 15
        assert api_json['lastHour'] == 23


class TestPeerAdvisingMonthActivityReport:
    """Daily note totals for one calendar month, bucketed in the app's local time zone."""

    @classmethod
    def _api_month(cls, client, peer_advising_department_id, month=None, expected_status_code=200):
        query = f'?month={month}' if month else ''
        response = client.get(f'/api/peer_advising/{peer_advising_department_id}/report/activity/month{query}')
        assert response.status_code == expected_status_code
        return response.json

    def test_not_authenticated(self, client):
        """Returns 401 if not authenticated."""
        self._api_month(client, 1, month='2019-03', expected_status_code=401)

    def test_unauthorized(self, client, fake_auth):
        """Returns 401 unless user is admin or manager of the department."""
        ce3_id = _department_id(ce3_navcal_peer_advisor_manager_uid, 'peer_advisor_manager')
        for uid in [l_s_advisor_uid, l_s_director_uid, ce3_navcal_peer_advisor_uid, coe_mech_peer_advisor_manager_uid]:
            fake_auth.login(uid)
            self._api_month(client, ce3_id, month='2019-03', expected_status_code=401)

    def test_authorized(self, client, fake_auth):
        """Manager of the department and admin get a zero-filled month."""
        ce3_id = _department_id(ce3_navcal_peer_advisor_manager_uid, 'peer_advisor_manager')
        for uid in [ce3_navcal_peer_advisor_manager_uid, admin_uid]:
            fake_auth.login(uid)
            api_json = self._api_month(client, ce3_id, month='2019-03')
            assert api_json['month'] == '2019-03'
            assert [d['date'] for d in api_json['days']] == [f'2019-03-{day:02d}' for day in range(1, 32)]
            assert all(d['count'] == 0 for d in api_json['days'])
            assert api_json['totalCount'] == 0
            assert api_json['maxDailyCount'] == 0
            assert 'earliestNoteDate' in api_json

    def test_defaults_to_current_month(self, client, fake_auth):
        """Without month, returns the current local month."""
        fake_auth.login(ce3_navcal_peer_advisor_manager_uid)
        ce3_id = _department_id(ce3_navcal_peer_advisor_manager_uid, 'peer_advisor_manager')
        assert self._api_month(client, ce3_id)['month'] == datetime.now(pacific).strftime('%Y-%m')

    def test_invalid_month(self, client, fake_auth):
        """Returns 400 if month is not YYYY-MM."""
        fake_auth.login(ce3_navcal_peer_advisor_manager_uid)
        ce3_id = _department_id(ce3_navcal_peer_advisor_manager_uid, 'peer_advisor_manager')
        for month in ['garbage', '2019-13', '2019-03-05', '2019']:
            self._api_month(client, ce3_id, month=month, expected_status_code=400)

    def test_buckets_by_local_day_with_month_edges(self, client, fake_auth, activity_notes):
        """The first and last local moments of the month belong to that month, whatever the UTC date."""
        ce3_id = _department_id(ce3_navcal_peer_advisor_manager_uid, 'peer_advisor_manager')
        uid = ce3_navcal_peer_advisor_uid
        # Before the month: 11:50 PM on Feb 28.
        activity_notes(datetime(2019, 2, 28, 23, 50, tzinfo=pacific), ce3_id, uid)
        # First moments of March.
        activity_notes(datetime(2019, 3, 1, 0, 15, tzinfo=pacific), ce3_id, uid)
        activity_notes(datetime(2019, 3, 5, 10, 0, tzinfo=pacific), ce3_id, uid)
        activity_notes(datetime(2019, 3, 5, 16, 30, tzinfo=pacific), ce3_id, uid)
        # 11:45 PM PDT on Mar 31 is already April 1 in UTC.
        activity_notes(datetime(2019, 3, 31, 23, 45, tzinfo=pacific), ce3_id, uid)
        # After the month.
        activity_notes(datetime(2019, 4, 1, 0, 10, tzinfo=pacific), ce3_id, uid)
        fake_auth.login(ce3_navcal_peer_advisor_manager_uid)
        api_json = self._api_month(client, ce3_id, month='2019-03')
        assert {d['date']: d['count'] for d in api_json['days'] if d['count']} == {
            '2019-03-01': 1,
            '2019-03-05': 2,
            '2019-03-31': 1,
        }
        assert len(api_json['days']) == 31
        assert api_json['totalCount'] == 4
        assert api_json['maxDailyCount'] == 2
        assert api_json['earliestNoteDate'] == '2019-02-28'

    def test_counts_only_published_top_level_notes_of_department(self, client, fake_auth, activity_notes):
        """Excludes drafts, deleted notes, replies and notes of other peer advising departments."""
        ce3_id = _department_id(ce3_navcal_peer_advisor_manager_uid, 'peer_advisor_manager')
        coe_id = _department_id(coe_mech_peer_advisor_manager_uid, 'peer_advisor_manager')
        created_at = datetime(2019, 3, 5, 10, 15, tzinfo=pacific)
        counted = activity_notes(created_at, ce3_id, ce3_navcal_peer_advisor_uid)
        activity_notes(created_at, ce3_id, ce3_navcal_peer_advisor_uid, is_draft=True)
        activity_notes(created_at, ce3_id, ce3_navcal_peer_advisor_uid, parent_note_id=counted.id)
        deleted = activity_notes(created_at, ce3_id, ce3_navcal_peer_advisor_uid)
        Note.delete(deleted.id)
        std_commit(allow_test_environment=True)
        activity_notes(created_at, coe_id, coe_mech_peer_advisor_uid)
        fake_auth.login(ce3_navcal_peer_advisor_manager_uid)
        api_json = self._api_month(client, ce3_id, month='2019-03')
        assert {d['date']: d['count'] for d in api_json['days'] if d['count']} == {'2019-03-05': 1}
        assert api_json['totalCount'] == 1


class TestPeerAdvisingYearActivityReport:
    """Monthly note totals for one calendar year, bucketed in the app's local time zone."""

    @classmethod
    def _api_year(cls, client, peer_advising_department_id, year=None, expected_status_code=200):
        query = f'?year={year}' if year else ''
        response = client.get(f'/api/peer_advising/{peer_advising_department_id}/report/activity/year{query}')
        assert response.status_code == expected_status_code
        return response.json

    def test_not_authenticated(self, client):
        """Returns 401 if not authenticated."""
        self._api_year(client, 1, year='2019', expected_status_code=401)

    def test_unauthorized(self, client, fake_auth):
        """Returns 401 unless user is admin or manager of the department."""
        ce3_id = _department_id(ce3_navcal_peer_advisor_manager_uid, 'peer_advisor_manager')
        for uid in [l_s_advisor_uid, l_s_director_uid, ce3_navcal_peer_advisor_uid, coe_mech_peer_advisor_manager_uid]:
            fake_auth.login(uid)
            self._api_year(client, ce3_id, year='2019', expected_status_code=401)

    def test_authorized(self, client, fake_auth):
        """Manager of the department and admin get twelve zero-filled months."""
        ce3_id = _department_id(ce3_navcal_peer_advisor_manager_uid, 'peer_advisor_manager')
        for uid in [ce3_navcal_peer_advisor_manager_uid, admin_uid]:
            fake_auth.login(uid)
            api_json = self._api_year(client, ce3_id, year='2019')
            assert api_json['year'] == 2019
            assert api_json['months'] == [{'month': month, 'noteCount': 0} for month in range(1, 13)]
            assert api_json['totalCount'] == 0
            assert 'earliestNoteDate' in api_json

    def test_defaults_to_current_year(self, client, fake_auth):
        """Without year, returns the current local year."""
        fake_auth.login(ce3_navcal_peer_advisor_manager_uid)
        ce3_id = _department_id(ce3_navcal_peer_advisor_manager_uid, 'peer_advisor_manager')
        assert self._api_year(client, ce3_id)['year'] == datetime.now(pacific).year

    def test_invalid_year(self, client, fake_auth):
        """Returns 400 if year is not four digits."""
        fake_auth.login(ce3_navcal_peer_advisor_manager_uid)
        ce3_id = _department_id(ce3_navcal_peer_advisor_manager_uid, 'peer_advisor_manager')
        for year in ['garbage', '19', '99999', '2019-03']:
            self._api_year(client, ce3_id, year=year, expected_status_code=400)

    def test_buckets_by_local_month_with_year_edges(self, client, fake_auth, activity_notes):
        """New Year's Eve evening belongs to the old year, even though it is already January in UTC."""
        ce3_id = _department_id(ce3_navcal_peer_advisor_manager_uid, 'peer_advisor_manager')
        coe_id = _department_id(coe_mech_peer_advisor_manager_uid, 'peer_advisor_manager')
        uid = ce3_navcal_peer_advisor_uid
        # 11:30 PM PST on Dec 31, 2018 is 7:30 AM UTC on Jan 1, 2019.
        activity_notes(datetime(2018, 12, 31, 23, 30, tzinfo=pacific), ce3_id, uid)
        activity_notes(datetime(2019, 1, 1, 0, 30, tzinfo=pacific), ce3_id, uid)
        activity_notes(datetime(2019, 3, 5, 10, 0, tzinfo=pacific), ce3_id, uid)
        activity_notes(datetime(2019, 3, 20, 10, 0, tzinfo=pacific), ce3_id, uid)
        activity_notes(datetime(2019, 6, 15, 12, 0, tzinfo=pacific), ce3_id, uid)
        activity_notes(datetime(2019, 12, 31, 23, 30, tzinfo=pacific), ce3_id, uid)
        activity_notes(datetime(2020, 1, 1, 0, 30, tzinfo=pacific), ce3_id, uid)
        # Another department's note must not be counted.
        activity_notes(datetime(2019, 3, 5, 10, 0, tzinfo=pacific), coe_id, coe_mech_peer_advisor_uid)
        fake_auth.login(ce3_navcal_peer_advisor_manager_uid)
        api_json = self._api_year(client, ce3_id, year='2019')
        assert [m['month'] for m in api_json['months']] == list(range(1, 13))
        assert {m['month']: m['noteCount'] for m in api_json['months'] if m['noteCount']} == {1: 1, 3: 2, 6: 1, 12: 1}
        assert api_json['totalCount'] == 5
        assert api_json['earliestNoteDate'] == '2018-12-31'
