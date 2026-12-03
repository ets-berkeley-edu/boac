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

import re
from datetime import date, datetime, timedelta

from flask import current_app as app
from flask import request

from boac.api.decorators import peer_advisor_manager_in_department
from boac.api.errors import BadRequestError
from boac.lib.http import response_with_csv_download, tolerant_jsonify
from boac.lib.util import localize_datetime, to_iso_format, utc_now
from boac.merged.calnet import get_calnet_users_for_uids
from boac.merged.peer_advising_notes_reports import (
    get_all_peer_advising_notes,
    get_notes_created_by_peer_advisors,
    get_peer_advising_earliest_note_date,
    get_peer_advising_note_activity,
    get_peer_advising_note_author_count,
    get_peer_advising_note_count_since,
    get_peer_advising_note_counts_by_day,
    get_peer_advising_note_template_usage,
    get_peer_advising_note_topic_usage,
    get_total_peer_advising_notes,
)
from boac.merged.user_tag import get_tagged_users_by_body, replace_tags_with_names
from boac.models.peer_advising_department import PeerAdvisingDepartment

DEFAULT_ACTIVITY_WEEKS = 52
SUNDAY = 6  # datetime.weekday() numbering


@app.route('/api/peer_advising/<peer_advising_department_id>/notes/csv', methods=['POST'])
@peer_advisor_manager_in_department
def get_peer_advising_csv_download(peer_advising_department_id):
    rows = []
    notes = get_all_peer_advising_notes(peer_advising_department_id=peer_advising_department_id)
    # One lookup names the tags of every note in the report, instead of one per note.
    tagged_users_per_note = get_tagged_users_by_body([row['body'] for row in notes])
    for row, tagged_users in zip(notes, tagged_users_per_note, strict=True):
        # Show tagged people by name, then clean up line breaks, which cause problems in CSV.
        body = replace_tags_with_names(row['body'], tagged_users)
        body = body.replace('\n', ' ').replace('\r', ' ').strip()
        body = re.sub(r'\s+', ' ', body)
        row['body'] = body
        rows.append(row)
    return response_with_csv_download(
        rows=sorted(rows, key=lambda row: row['created_at'], reverse=True),
        filename_prefix='boa_peer_advising_notes',
        fieldnames=[
            'author_name',
            'author_uid',
            'author_role',
            'author_dept_codes',
            'body',
            'contact_type',
            'peer_advising_department_name',
            'sid',
            'student_first_name',
            'student_last_name',
            'student_email',
            'topics',
            'created_at',
            'updated_at',
        ],
    )


@app.route('/api/peer_advising/<peer_advising_department_id>/report/notes')
@peer_advisor_manager_in_department
def peer_advising_notes_report(peer_advising_department_id):
    today = datetime.today()
    timeframe_month = f"{today.year}-{f'0{today.month}' if today.month < 10 else today.month}"
    peer_advising_department = PeerAdvisingDepartment.get_department_by_id(peer_advising_department_id)
    return tolerant_jsonify({
        'currentMonth': {
            'label': f"{today.strftime('%b')} {today.strftime('%Y')}",
            'month': today.month,
            'noteCount': get_peer_advising_note_count_since(
                peer_advising_department_id=peer_advising_department.id,
                timeframe_month=timeframe_month,
            ),
            'peerAdvisingDepartmentId': int(peer_advising_department_id),
            'peerAdvisors': _peer_advisors_with_note_counts(
                peer_advising_department_id=peer_advising_department.id,
                timeframe_month=timeframe_month,
            ),
            'year': today.year,
        },
        'distinctPeerAdvisorAuthors': get_peer_advising_note_author_count(peer_advising_department.id),
        'noteTemplates': get_peer_advising_note_template_usage(peer_advising_department.id),
        'noteTopics': get_peer_advising_note_topic_usage(peer_advising_department.id),
        'peerAdvisingDepartment': peer_advising_department.to_api_json(),
        'totalPeerAdvisingNoteCount': get_total_peer_advising_notes(peer_advising_department.id),
    })


@app.route('/api/peer_advising/<peer_advising_department_id>/report/historical')
@peer_advisor_manager_in_department
def peer_advising_historical_report(peer_advising_department_id):
    return tolerant_jsonify(_historical_peer_advisors_with_note_counts(
        peer_advising_department_id=peer_advising_department_id,
    ))


@app.route('/api/peer_advising/<peer_advising_department_id>/report/activity')
@peer_advisor_manager_in_department
def peer_advising_activity_report(peer_advising_department_id):
    week_start_param = request.args.get('weekStart')
    if week_start_param:
        week_start = _parse_date(week_start_param)
        if week_start.weekday() != SUNDAY:
            raise BadRequestError('weekStart must be a Sunday')
    else:
        week_start = _sunday_on_or_before(_local_today())
    cells = get_peer_advising_note_activity(
        peer_advising_department_id=peer_advising_department_id,
        start_date=week_start,
        end_date=week_start + timedelta(days=7),
    )
    return tolerant_jsonify({
        'cells': [
            {
                'count': cell['count'],
                'date': cell['date'].isoformat(),
                'dayOfWeek': (cell['date'].weekday() + 1) % 7,
                'hour': cell['hour'],
            } for cell in cells
        ],
        'totalCount': sum(cell['count'] for cell in cells),
        'weekStart': week_start.isoformat(),
    })


@app.route('/api/peer_advising/<peer_advising_department_id>/report/activity/weekly')
@peer_advisor_manager_in_department
def peer_advising_weekly_activity_report(peer_advising_department_id):
    start_param = request.args.get('start')
    end_param = request.args.get('end')
    end = _parse_date(end_param) if end_param else _local_today()
    last_week = _sunday_on_or_before(end)
    if start_param:
        start = _parse_date(start_param)
        if end < start:
            raise BadRequestError('end must not precede start')
        first_week = _sunday_on_or_before(start)
    else:
        first_week = last_week - timedelta(weeks=DEFAULT_ACTIVITY_WEEKS - 1)
    cells = get_peer_advising_note_activity(
        peer_advising_department_id=peer_advising_department_id,
        start_date=first_week,
        end_date=last_week + timedelta(days=7),
    )
    note_counts = {}
    week = first_week
    while week <= last_week:
        note_counts[week] = 0
        week += timedelta(weeks=1)
    for cell in cells:
        note_counts[_sunday_on_or_before(cell['date'])] += cell['count']
    return tolerant_jsonify({
        'firstHour': min((cell['hour'] for cell in cells), default=None),
        'lastHour': max((cell['hour'] for cell in cells), default=None),
        'maxHourlyCount': max((cell['count'] for cell in cells), default=0),
        'weeks': [{'noteCount': count, 'weekStart': week.isoformat()} for week, count in note_counts.items()],
    })


@app.route('/api/peer_advising/<peer_advising_department_id>/report/activity/month')
@peer_advisor_manager_in_department
def peer_advising_month_activity_report(peer_advising_department_id):
    month_param = request.args.get('month')
    first_day = _parse_month(month_param) if month_param else _local_today().replace(day=1)
    next_month = (first_day + timedelta(days=31)).replace(day=1)
    counts_by_date = {
        row['date']: row['count']
        for row in get_peer_advising_note_counts_by_day(
            peer_advising_department_id=peer_advising_department_id,
            start_date=first_day,
            end_date=next_month,
        )
    }
    days = [first_day + timedelta(days=i) for i in range((next_month - first_day).days)]
    earliest = get_peer_advising_earliest_note_date(peer_advising_department_id)
    return tolerant_jsonify({
        'days': [{'count': counts_by_date.get(day, 0), 'date': day.isoformat()} for day in days],
        'earliestNoteDate': earliest.isoformat() if earliest else None,
        'maxDailyCount': max(counts_by_date.values(), default=0),
        'month': first_day.strftime('%Y-%m'),
        'totalCount': sum(counts_by_date.values()),
    })


@app.route('/api/peer_advising/<peer_advising_department_id>/report/activity/year')
@peer_advisor_manager_in_department
def peer_advising_year_activity_report(peer_advising_department_id):
    year_param = request.args.get('year')
    year = _parse_year(year_param) if year_param else _local_today().year
    counts_by_month = dict.fromkeys(range(1, 13), 0)
    for row in get_peer_advising_note_counts_by_day(
        peer_advising_department_id=peer_advising_department_id,
        start_date=date(year, 1, 1),
        end_date=date(year + 1, 1, 1),
    ):
        counts_by_month[row['date'].month] += row['count']
    earliest = get_peer_advising_earliest_note_date(peer_advising_department_id)
    return tolerant_jsonify({
        'earliestNoteDate': earliest.isoformat() if earliest else None,
        'months': [{'month': month, 'noteCount': count} for month, count in counts_by_month.items()],
        'totalCount': sum(counts_by_month.values()),
        'year': year,
    })


def _local_today():
    return localize_datetime(utc_now()).date()


def _parse_date(value):
    try:
        return datetime.strptime(value, '%Y-%m-%d').date()
    except ValueError:
        raise BadRequestError(f'Invalid date: {value}')


def _parse_month(value):
    if not re.fullmatch(r'\d{4}-\d{2}', value):
        raise BadRequestError(f'Invalid month: {value}')
    try:
        return datetime.strptime(value, '%Y-%m').date()
    except ValueError:
        raise BadRequestError(f'Invalid month: {value}')


def _parse_year(value):
    # Four digits, and a year Python dates can represent with room for the following year.
    if not re.fullmatch(r'\d{4}', value) or not 1 <= int(value) < 9999:
        raise BadRequestError(f'Invalid year: {value}')
    return int(value)


def _sunday_on_or_before(day):
    return day - timedelta(days=(day.weekday() + 1) % 7)


def _historical_peer_advisors_with_note_counts(peer_advising_department_id):
    peer_advisors = get_notes_created_by_peer_advisors(peer_advising_department_id)
    calnet_users_by_uids = get_calnet_users_for_uids(app, [p['uid'] for p in peer_advisors])
    # Merge all Peer Advising notes into one list.
    notes = []
    for peer_advisor in peer_advisors:
        def _to_json(note):
            return {
                **note,
                'author_deleted_at': peer_advisor['deleted_at'],
            }
        notes = notes + [_to_json(n) for n in peer_advisor['notes']]

    years_json = []
    today = datetime.today()
    for note in notes:
        created_at = note['created_at']
        is_historical = created_at.year != today.year or created_at.month != today.month
        if is_historical:
            year_json = next((y for y in years_json if y['year'] == created_at.year), None)
            if not year_json:
                year_json = {
                    'year': created_at.year,
                    'label': created_at.year,
                    'months': [],
                }
                years_json.append(year_json)
            month_json = next((m for m in year_json['months'] if m['month'] == created_at.month), None)
            if not month_json:
                month_json = {
                    'label': f"{created_at.strftime('%b')} {created_at.strftime('%Y')}",
                    'month': created_at.month,
                    'noteCount': 0,
                    'peerAdvisors': [],
                    'year': created_at.year,
                }
                year_json['months'].append(month_json)
            author_uid = note['author_uid']
            peer_advisor = next((p for p in month_json['peerAdvisors'] if p['uid'] == author_uid), None)
            if not peer_advisor:
                calnet_user = calnet_users_by_uids[author_uid]
                if author_uid in calnet_users_by_uids:
                    author_name = calnet_user['name'] or f"{calnet_user['firstName']} {calnet_user['lastName']}"
                else:
                    author_name = f'UID: {author_uid}'
                author_deleted_at = note['author_deleted_at']
                peer_advisor = {
                    'deletedAt': to_iso_format(author_deleted_at) if author_deleted_at else None,
                    'name': author_name,
                    'noteCount': 0,
                    'uid': author_uid,
                }
                month_json['peerAdvisors'].append(peer_advisor)
            peer_advisor['noteCount'] = peer_advisor['noteCount'] + 1
            month_json['noteCount'] = month_json['noteCount'] + 1
    # Next, sort in reverse chronological.
    years_json = sorted(years_json, key=lambda y: y['year'], reverse=True)
    for year in years_json:
        year['months'] = sorted(year['months'], key=lambda m: m['month'], reverse=True)
        for month in year['months']:
            month['peerAdvisors'] = sorted(month['peerAdvisors'], key=lambda p: p['name'])
    return years_json


def _peer_advisors_with_note_counts(peer_advising_department_id, timeframe_month):
    peer_advisors = []
    for row in get_notes_created_by_peer_advisors(
        peer_advising_department_id=peer_advising_department_id,
        timeframe_month=timeframe_month,
    ):
        uid = row['uid']
        peer_advisor = next((p for p in peer_advisors if p['uid'] == uid), None)
        if not peer_advisor:
            deleted_at = row['deleted_at']
            peer_advisor = {
                'deletedAt': to_iso_format(deleted_at) if deleted_at else None,
                'name': f'UID: {uid}',
                'noteCount': len(row['notes']),
                'uid': uid,
            }
            peer_advisors.append(peer_advisor)
    calnet_users_by_uids = get_calnet_users_for_uids(app, [p['uid'] for p in peer_advisors])
    for peer_advisor in peer_advisors:
        if peer_advisor['uid'] in calnet_users_by_uids:
            calnet_user = calnet_users_by_uids[peer_advisor['uid']]
            peer_advisor['name'] = calnet_user['name'] or f"{calnet_user['firstName']} {calnet_user['lastName']}"
    return sorted(peer_advisors, key=lambda p: p['name'])
