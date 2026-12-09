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

import glob
import json
import os
import random
import string
import time
from datetime import UTC, datetime
from unittest import mock

import boto3
import pytest
from flask_login import logout_user
from moto import mock_aws
from sqlalchemy.engine import Engine
from sqlalchemy.orm import scoped_session, sessionmaker

import boac.factory
from boac import std_commit
from boac.models.authorized_user import AuthorizedUser
from boac.models.note import Note
from boac.models.note_read import NoteRead
from boac.models.note_template import NoteTemplate
from boac.models.note_template_attachment import NoteTemplateAttachment
from boac.models.peer_advising_department import PeerAdvisingDepartment
from tests.util import (
    mock_advising_note_s3_bucket,
    override_config,
    refresh_loch_appointment_search_index,
    refresh_loch_eform_search_index,
    refresh_loch_note_search_index,
)

os.environ['BOAC_ENV'] = 'test'
os.environ['EC2_INSTANCE_ID'] = 'test: EC2_INSTANCE_ID'

DATA_LOCH_TEST_DATA_BY_DEPT = {
    'COENG': {
        'advisor_attributes': {
            'dept_code': 'EDDNO',
        },
        'advisor_role': {
            'academic_program_code': 'UCOE',
            'academic_program_description': 'Undergraduate Engineering',
            'advisor_type_code': 'DNDS',
            'cs_permissions': 'UC_CS_AA_CURRICULAR_ADVISOR',
        },
    },
    'GUEST': {
        'advisor_attributes': {
            'dept_code': None,
        },
        'advisor_role': {
            'academic_program_code': 'UBUS',
            'academic_program_description': 'Undergrad Business',
            'advisor_type_code': None,
            'cs_permissions': 'UC_CS_AA_CO_CURRICULAR_ADVISOR',
        },
    },
    'QCADV': {
        'advisor_attributes': {
            'dept_code': 'HENGL',
        },
        'advisor_role': {
            'academic_program_code': 'COLL',
            'academic_program_description': 'Undergrad Letters & Science',
            'advisor_type_code': 'ADVD',
            'cs_permissions': 'UC_CS_AA_CURRICULAR_ADVISOR',
        },
    },
    'QCADVMAJ': {
        'advisor_attributes': {
            'dept_code': 'HFREN',
        },
        'advisor_role': {
            'academic_program_code': 'UCLS',
            'academic_program_description': 'Letters & Science Major Advisors',
            'advisor_type_code': 'MAJ',
            'cs_permissions': 'UC_CS_AA_CURRICULAR_ADVISOR',
        },
    },
    'ZZZZZ': {
        'advisor_attributes': {
            'dept_code': 'EDESS',
        },
        'advisor_role': {
            'academic_program_code': None,
            'academic_program_description': 'Graduate Affairs Advisor',
            'advisor_type_code': None,
            'cs_permissions': 'UC_CS_AA_CURRICULAR_ADVISOR',
        },

    },
}


class FakeAuth:
    def __init__(self, the_app, the_client):
        self.app = the_app
        self.client = the_client

    def login(self, uid):
        with override_config(self.app, 'DEVELOPER_AUTH_ENABLED', True):
            params = {
                'uid': uid,
                'password': self.app.config['DEVELOPER_AUTH_PASSWORD'],
            }
            return self.client.post(
                '/api/auth/dev_auth_login',
                data=json.dumps(params),
                content_type='application/json',
            ).json


# Because app and db fixtures are only created once per pytest run, individual tests
# are not able to modify application configuration values before the app is created.
# Per-test customizations could be supported via a fixture scope of 'function' and
# the @pytest.mark.parametrize annotation.

@pytest.fixture(scope='session')
def app(request):
    """Fixture application object, shared by all tests."""
    _app = boac.factory.create_app()

    # Create app context before running tests.
    ctx = _app.app_context()
    ctx.push()

    # Pop the context after running tests.
    def teardown():
        ctx.pop()
    request.addfinalizer(teardown)  # noqa: PT021

    return _app


# TODO: Perform DB schema creation and deletion outside an app context, enabling test-specific app configurations.
@pytest.fixture(scope='session')
def db(app, fake_loch, fake_aws):
    """Fixture database object, shared by all tests.

    Explicitly depends on 'fake_loch' and 'fake_aws': test data creation below queries the loch and
    generates S3/STS-backed photo URLs, and pytest no longer guarantees autouse fixtures of the same
    scope run before non-autouse fixtures pulled in transitively (as of pytest 9).
    """
    from boac.models import development_db
    # Drop all tables before re-loading the schemas.
    # If we dropped at teardown instead, an interrupted test run would block the next test run.
    development_db.clear()
    return development_db.load(load_test_data=True)


@pytest.fixture(autouse=True)
def logout():
    logout_user()


@pytest.fixture(autouse=True)
def isolated_app_context(app):
    """Give each test its own app context, nested inside the session-scoped one above.

    Flask's test client reuses whatever app context is already active rather than pushing a new
    one per request, so with only the session-scoped context from the 'app' fixture,
    extensions that cache per-request state on 'g', such as Flask-WTF's generate_csrf(),
    would hand out stale values on later tests.
    """
    with app.app_context():
        yield


@pytest.fixture(autouse=True)
def db_session(db):
    """Fixture database session used for the scope of a single test.

    All executions are wrapped in a session and then rolled back to keep individual tests isolated.
    """
    # Mixing SQL-using test fixtures with SQL-using decorators seems to cause timing issues with pytest's
    # fixture finalizers. Instead of using a finalizer to roll back the session and close connections,
    # we begin by cleaning up any previous invocations.
    # This fixture is marked 'autouse' to ensure that cleanup happens at the start of every test, whether
    # or not it has an explicit database dependency.
    db.session.rollback()
    try:
        bind = db.session.get_bind()
        if isinstance(bind, Engine):
            bind.dispose()
        else:
            bind.close()
    # The session bind will close only if it was provided a specific connection via this fixture.
    except TypeError:
        pass
    db.session.remove()

    connection = db.engine.connect()
    _session = scoped_session(sessionmaker(bind=connection))
    db.session = _session

    return _session


@pytest.fixture
def fake_auth(app, db, client):
    """Shortcut to start an authenticated session."""
    yield FakeAuth(app, client)
    logout_user()


@pytest.fixture(scope='session', autouse=True)
def fake_loch(app):
    """Mimic data loch schemas and tables in a local Postgres database."""
    from sqlalchemy import create_engine
    from sqlalchemy.sql import text
    fixture_path = f"{app.config['BASE_DIR']}/fixtures"
    with open(f'{fixture_path}/loch/loch.sql', 'r') as ddlfile:
        ddltext = ddlfile.read()
    params = {}
    for fixture in glob.glob(f'{fixture_path}/loch/student_*.json'):
        key = fixture.replace(f'{fixture_path}/loch/student_', '').replace('.json', '')
        with open(fixture, 'r') as f:
            params[key] = f.read()
    with create_engine(app.config['DATA_LOCH_RDS_URI']).begin() as conn:
        conn.execute(text(ddltext), params)


@pytest.fixture(scope='session', autouse=True)
def fake_aws(app):
    """Fake the AWS services (STS, SQS) that BOA relies on to deliver S3 content (photos, note attachments) and queue jobs."""
    with mock_aws():
        client = boto3.client('sqs', region_name=app.config['AWS_REGION'])
        queue = client.create_queue(QueueName='fake_sqs')

        # In production, every S3, SQS and SES call assumes a role through STS and builds a new boto3 client.
        # For better test performance, assume the role once here and hand out one client per service for the whole session.
        from boac.externals import aws, s3, ses, sqs
        session = aws.get_session()
        region = app.config['AWS_REGION']
        with (
            override_config(app, 'AWS_SQS_QUEUE_URL', queue['QueueUrl']),
            mock.patch.object(s3, '_get_client', return_value=session.client('s3', region_name=region)),
            mock.patch.object(ses, '_get_client', return_value=session.client('ses', region_name=region)),
            mock.patch.object(sqs, '_get_client', return_value=session.client('sqs', region_name=region)),
        ):
            yield


@pytest.fixture
def create_alerts(client, db_session, fake_auth):
    """Create assignment and midterm grade alerts."""
    # Create three canned alerts for the current term and one for the previous term.
    from boac.models.alert import Alert
    Alert.create(
        sid='11667051',
        alert_type='late_assignment',
        key='2172_100900300',
        message='Week 5 homework in LATIN 100 is late.',
    )
    Alert.create(
        sid='11667051',
        alert_type='late_assignment',
        key='2178_800900300',
        message='Week 5 homework in RUSSIAN 13 is late.',
    )
    Alert.create(
        sid='11667051',
        alert_type='missing_assignment',
        key='2178_500600700',
        message='Week 6 homework in PORTUGUESE 12 is missing.',
    )
    Alert.create(
        sid='2345678901',
        alert_type='late_assignment',
        key='2178_100200300',
        message='Week 5 homework in BOSCRSR 27B is late.',
    )
    # Load our usual student of interest into the cache and generate midterm alerts from fixture data.
    admin_uid = '177473'
    fake_auth.login(admin_uid)
    client.get('/api/student/by_uid/61889')
    Alert.update_all_for_term(2178)


@pytest.fixture
def mock_advising_note(app, db):
    """Create advising note with attachment (mock s3)."""
    note = _create_mock_note(
        app=app,
        attachment='fixtures/mock_advising_note_attachment_1.txt',
        author_dept_codes=['UWASC'],
        author_uid='90412',
        db=db,
        topics=['collaborative synergies', 'integrated architectures', 'vertical solutions', 'Other / Reason not listed'],
    )
    refresh_loch_note_search_index(app, notes=[note])
    std_commit(allow_test_environment=True)
    yield note
    Note.delete(note_id=note.id)
    refresh_loch_note_search_index(app, deleted_notes=[note])
    std_commit(allow_test_environment=True)


@pytest.fixture
def mock_ce3_advising_note(app, db):
    """Create CE3 advising note with attachment (mock s3)."""
    note = _create_mock_note(
        app=app,
        attachment='fixtures/mock_advising_note_attachment_1.txt',
        author_dept_codes=['ZCEEE'],
        author_uid='5405613',
        db=db,
        topics=['Other / Reason not listed'],
    )
    refresh_loch_note_search_index(app, notes=[note])
    std_commit(allow_test_environment=True)
    yield note
    Note.delete(note_id=note.id)
    refresh_loch_note_search_index(app, deleted_notes=[note])
    std_commit(allow_test_environment=True)


@pytest.fixture
def mock_advising_note_with_comments(app, db, fake_auth, mock_advising_note):
    """Create advising note with comments."""
    asc_advisor_uid = '1081940'
    ce3_advisor_uid = '2525'

    # Add a comment from the note author
    fake_auth.login(mock_advising_note.author_uid)
    author_comment = Note.create(
        author_uid=mock_advising_note.author_uid,
        author_name='COE Add Visor',
        author_role='advisor',
        author_dept_codes=['UWASC'],
        sid=mock_advising_note.sid,
        body='A comment from the note author.',
        parent_note_id=mock_advising_note.id,
        subject='This student is on campus',
    )
    db.session.add(author_comment)
    logout_user()

    # Add a comment from an advisor in the same department
    fake_auth.login(asc_advisor_uid)
    dept_comment = Note.create(
        author_uid=asc_advisor_uid,
        author_name='Milt Deacon',
        author_role='advisor',
        author_dept_codes=['UWASC'],
        sid=mock_advising_note.sid,
        body='A comment from an advisor in the author\'s department.',
        parent_note_id=mock_advising_note.id,
        subject='',
    )
    db.session.add(dept_comment)
    logout_user()

    # Add a comment from an advisor in a different department
    fake_auth.login(ce3_advisor_uid)
    comment = Note.create(
        author_uid=ce3_advisor_uid,
        author_name='Grigsby Columbo',
        author_role='advisor',
        author_dept_codes=['ZCEEE'],
        sid=mock_advising_note.sid,
        body='A comment from an advisor in a different department.',
        parent_note_id=mock_advising_note.id,
        subject='',
    )
    db.session.add(comment)
    logout_user()

    refresh_loch_note_search_index(app, notes=[author_comment, dept_comment, comment])
    std_commit(allow_test_environment=True)
    yield Note.find_by_id(note_id=mock_advising_note.id)

    Note.delete(note_id=mock_advising_note.id)
    refresh_loch_note_search_index(app, deleted_notes=[author_comment, dept_comment, comment])
    std_commit(allow_test_environment=True)


@pytest.fixture
def mock_appointment_comment(app, db):
    from boac.models.comment import Comment
    from boac.models.comment_parent import CommentParent
    comment_parent = CommentParent.find_or_create(parent_type='appointment', parent_id='11667051-00010')
    comment = Comment.create(
        author_uid='1133399',
        author_name='COE Advisor',
        author_role='advisor',
        author_dept_codes=['COENG'],
        comment_parent_id=comment_parent.id,
        body='Life is like a comment on an appointment.',
    )
    db.session.add(comment)
    std_commit(allow_test_environment=True)
    refresh_loch_appointment_search_index(app, comments=[comment])
    yield comment
    comment.soft_delete()
    std_commit(allow_test_environment=True)
    refresh_loch_appointment_search_index(app, deleted_comments=[comment])


@pytest.fixture
def mock_eform_comment(db):
    from boac.models.comment import Comment
    from boac.models.comment_parent import CommentParent
    comment_parent = CommentParent.find_or_create(parent_type='course_load_eform', parent_id='eform-10096')
    return Comment.create(
        author_uid='1133399',
        author_name='COE Advisor',
        author_role='advisor',
        author_dept_codes=['COENG'],
        comment_parent_id=comment_parent.id,
        body='Comment on an eForm.',
    )


@pytest.fixture
def mock_searchable_appointment_comments(app, db):
    """Create appointment comments, indexed in the loch, that vary by search term, author, student and date."""
    comments = [
        _create_mock_comment(
            parent_type='appointment',
            parent_id='11667051-00010',
            author_uid='1133399',
            body='Life lessons from the lab.',
            timestamp=datetime(2019, 6, 1, tzinfo=UTC),
        ),
        _create_mock_comment(
            parent_type='appointment',
            parent_id='9100000000-00010',
            author_uid='1081940',
            body='Life is like a comment on an appointment.',
        ),
        _create_mock_comment(
            parent_type='appointment',
            parent_id='11667051-00012',
            author_uid='90412',
            body='Rescheduled for next week.',
            timestamp=datetime(2016, 6, 1, tzinfo=UTC),
        ),
    ]
    refresh_loch_appointment_search_index(app, comments=comments)
    yield comments
    for comment in comments:
        comment.soft_delete()
    std_commit(allow_test_environment=True)
    refresh_loch_appointment_search_index(app, deleted_comments=comments)


@pytest.fixture
def mock_searchable_eform_comments(app, db):
    """Create eForm comments, indexed in the loch, that vary by search term, student and date. Each is on a different eForm."""
    comments = [
        _create_mock_comment(
            parent_type='late_drop_eform',
            parent_id='eform-10099',
            author_uid='1133399',
            body='Competing grand designs',
            timestamp=datetime(2020, 12, 15, tzinfo=UTC),
        ),
        _create_mock_comment(
            parent_type='late_drop_eform',
            parent_id='eform-10098',
            author_uid='1133399',
            body='it appears that the designing of type has been taken in hand by artists of capacity',
        ),
        _create_mock_comment(
            parent_type='late_drop_eform',
            parent_id='eform-101',
            author_uid='1133399',
            body='Reviewed with student.',
            timestamp=datetime(2019, 1, 1, tzinfo=UTC),
        ),
    ]
    refresh_loch_eform_search_index(app, comments=comments)
    yield comments
    for comment in comments:
        comment.soft_delete()
    std_commit(allow_test_environment=True)
    refresh_loch_eform_search_index(app, deleted_comments=comments)


@pytest.fixture
def mock_searchable_advising_notes(app, db):
    """Create BOA advising notes, indexed in the loch, that vary by search term, author, student, topic and date.

    The last note is private but otherwise matches the same filters as the first.
    """
    in_range = datetime(2019, 6, 1, tzinfo=UTC)
    note_attributes = [
        # Matches every note filter.
        {'author_uid': '1133399', 'sid': '11667051', 'subject': 'Make a plan', 'topics': ['Good Show'], 'timestamp': in_range},
        # Author is outside COENG; student, topic and date differ.
        {'author_uid': '1081940', 'sid': '9000000000', 'subject': 'Make it count', 'topics': []},
        # Author is in COENG; no search term match; created before the date range.
        {
            'author_uid': '90412',
            'sid': '11667051',
            'subject': 'Plan ahead',
            'topics': ['Good Show'],
            'timestamp': datetime(2013, 6, 1, tzinfo=UTC),
        },
        # Author is a COENG peer advisor.
        {'author_uid': '1913062', 'sid': '11667051', 'subject': 'Make a plan', 'topics': [], 'timestamp': in_range},
        {
            'author_uid': '1133399',
            'sid': '11667051',
            'subject': 'Make a plan',
            'topics': ['Good Show'],
            'timestamp': in_range,
            'is_private': True,
        },
    ]
    notes = []
    for attributes in note_attributes:
        note = Note.create(
            author_uid=attributes['author_uid'],
            author_name='Joni Mitchell',
            author_role='advisor',
            author_dept_codes=['COENG'],
            sid=attributes['sid'],
            subject=attributes['subject'],
            body='Students who plan ahead tend to progress.',
            is_private=attributes.get('is_private', False),
            topics=attributes['topics'],
        )
        db.session.add(note)
        _backdate(note, attributes.get('timestamp'))
        notes.append(note)
    std_commit(allow_test_environment=True)
    refresh_loch_note_search_index(app, notes=notes)
    yield notes
    for note in notes:
        Note.delete(note_id=note.id)
    std_commit(allow_test_environment=True)
    refresh_loch_note_search_index(app, deleted_notes=notes)


@pytest.fixture
def mock_legacy_ucbconversion_records(app):
    """Add UCBCONVERSION appointments and notes to the loch, whose created_at and updated_at fall on opposite sides of a date filter."""
    from sqlalchemy import create_engine
    from sqlalchemy.sql import text
    appointments = [
        {'id': 'ucbconversion-appt-1', 'created_at': '2018-01-01', 'updated_at': '2022-01-01', 'body': 'Life after graduation.'},
        {'id': 'ucbconversion-appt-2', 'created_at': '2016-01-01', 'updated_at': '2018-01-01', 'body': 'Study abroad options.'},
    ]
    notes = [
        {'id': 'ucbconversion-note-1', 'created_at': '2015-01-01', 'updated_at': '2021-01-01'},
        {'id': 'ucbconversion-note-2', 'created_at': '2013-01-01', 'updated_at': '2016-01-01'},
    ]
    engine = create_engine(app.config['DATA_LOCH_RDS_URI'])
    try:
        with engine.begin() as conn:
            conn.execute(
                text("""INSERT INTO boac_advising_appointments.advising_appointments
                    (id, student_sid, advisor_uid, advisor_sid, body, created_by, created_at, updated_at)
                    VALUES (:id, '11667051', '1133399', '800700600', :body, 'UCBCONVERSION', :created_at, :updated_at);
                  INSERT INTO boac_advising_appointments.advising_appointments_search_index (id, fts_index)
                    VALUES (:id, TO_TSVECTOR('english', :body))"""),
                appointments,
            )
            conn.execute(
                text("""INSERT INTO boac_advising_notes.advising_notes
                    (id, student_sid, advisor_sid, note_body, is_private, created_by, created_at, updated_at)
                    VALUES (:id, '11667051', '800700600', 'Is this a student?', FALSE, 'UCBCONVERSION', :created_at, :updated_at)"""),
                notes,
            )
        yield
    finally:
        with engine.begin() as conn:
            conn.execute(
                text("""DELETE FROM boac_advising_appointments.advising_appointments WHERE id = ANY(:appointment_ids);
                  DELETE FROM boac_advising_appointments.advising_appointments_search_index WHERE id = ANY(:appointment_ids);
                  DELETE FROM boac_advising_notes.advising_notes WHERE id = ANY(:note_ids)"""),
                {'appointment_ids': [a['id'] for a in appointments], 'note_ids': [n['id'] for n in notes]},
            )
        engine.dispose()


@pytest.fixture
def mock_note_draft(app, db):
    """Create advising note draft with attachment (mock s3)."""
    note = _create_mock_note(
        app=app,
        attachment='fixtures/mock_advising_note_attachment_1.txt',
        author_dept_codes=['UWASC'],
        author_uid='90412',
        db=db,
        is_draft=True,
        topics=['collaborative synergies', 'integrated architectures', 'vertical solutions'],
    )
    yield note
    Note.delete(note_id=note.id)
    refresh_loch_note_search_index(app, deleted_notes=[note])
    std_commit(allow_test_environment=True)


@pytest.fixture
def mock_note_template(app, db):
    """Create advising note template with attachment (mock s3)."""
    with mock_advising_note_s3_bucket(app):
        base_dir = app.config['BASE_DIR']
        path_to_file = f'{base_dir}/fixtures/mock_note_template_attachment_1.txt'
        timestamp = datetime.now().timestamp()
        with open(path_to_file, 'r') as file:
            uid = '242881'
            note_template = NoteTemplate.create(
                creator_id=AuthorizedUser.get_id_per_uid(uid),
                title=f'Potholes in my lawn ({timestamp})',
                subject=f'It\'s unwise to leave my garden untended ({timestamp})',
                body="""
                    See, I've found that everyone's sayin'
                    What to do when suckers are preyin'
                """,
                topics=['Three Feet High', 'Rising'],
            )
            NoteTemplateAttachment.create(
                note_template_id=note_template.id,
                name=path_to_file.rsplit('/', 1)[-1],
                byte_stream=file.read(),
                uploaded_by=uid,
            )
            std_commit(allow_test_environment=True)

            yield NoteTemplate.find_by_id(note_template.id)

            NoteTemplate.delete(note_template_id=note_template.id)


@pytest.fixture
def mock_peer_advising_note_template(app, db):
    """Create peer advising note template."""
    timestamp = datetime.now().timestamp()
    uid = '2525'
    navcal_department = PeerAdvisingDepartment.get_department_by_name('NAVCAL')

    note_template = NoteTemplate.create(
        creator_id=AuthorizedUser.get_id_per_uid(uid),
        title=f'Potholes in my lawn ({timestamp})',
        subject=f'It\'s unwise to leave my garden untended ({timestamp})',
        body="""
            See, I've found that everyone's sayin'
            What to do when suckers are preyin'
        """,
        topics=['Three Feet High', 'Rising'],
        peer_advising_department_id=navcal_department.id,
    )
    std_commit(allow_test_environment=True)

    yield NoteTemplate.find_by_id(note_template.id)

    NoteTemplate.delete(note_template_id=note_template.id)


@pytest.fixture
def mock_eop_peer_advising_note(app, fake_auth, db):
    """Create an EOP Peer Advising Note."""
    # Set up the test by creating a note authored by EOP Peer Advisor.
    peer_advisor_author_uid = '1563405'
    fake_auth.login(peer_advisor_author_uid)

    eop_department = PeerAdvisingDepartment.get_department_by_name('Educational Opportunity Program')
    # Create the note
    note = Note.create(
        author_uid=peer_advisor_author_uid,
        author_name='Peer',
        author_role='peer_advisor',
        author_dept_codes=[],
        sid='9000000000',
        body='Anastasia has two note attachments.',
        peer_advising_department_id=eop_department.id,
        subject='Test Note',
        topics=['topic1', 'topic2', 'topic3'],
    )
    db.session.add(note)
    refresh_loch_note_search_index(app, notes=[note])
    std_commit(allow_test_environment=True)
    logout_user()

    yield Note.find_by_id(note.id)

    Note.delete(note.id)
    refresh_loch_note_search_index(app, deleted_notes=[note])
    std_commit(allow_test_environment=True)


@pytest.fixture
def mock_navcal_peer_advising_note(app, fake_auth, db):
    """Create a CE3 NAVCAL Peer Advising Note."""
    peer_advisor_author_uid = '188444'
    fake_auth.login(peer_advisor_author_uid)

    navcal_department = PeerAdvisingDepartment.get_department_by_name('NAVCAL')
    # Create the note
    note = Note.create(
        author_uid=peer_advisor_author_uid,
        author_name='Peer',
        author_role='peer_advisor',
        author_dept_codes=[],
        sid='9000000000',
        body='Anastasia has two note attachments.',
        peer_advising_department_id=navcal_department.id,
        subject='Test Note',
        topics=['topic1', 'topic2', 'topic3'],
    )
    db.session.add(note)
    refresh_loch_note_search_index(app, notes=[note])
    std_commit(allow_test_environment=True)
    logout_user()

    yield Note.find_by_id(note.id)

    Note.delete(note.id)
    refresh_loch_note_search_index(app, deleted_notes=[note])
    std_commit(allow_test_environment=True)


@pytest.fixture
def mock_navcal_peer_advising_manager_note(app, fake_auth, db):
    """CE3 NAVCAL Peer Advising Note created by a Peer Advising Manager."""
    peer_advising_manager_uid = '2525'
    fake_auth.login(peer_advising_manager_uid)

    navcal_department = PeerAdvisingDepartment.get_department_by_name('NAVCAL')
    # Create the note
    note = Note.create(
        author_uid=peer_advising_manager_uid,
        author_name='Grigsby Columbo',
        author_role='peer_advisor_manager',
        author_dept_codes=[],
        sid='9000000000',
        body='Whoopsy daisy yoo hoo!',
        peer_advising_department_id=navcal_department.id,
        subject='Test Note',
        topics=['topic1', 'topic2', 'topic3'],
    )
    db.session.add(note)
    refresh_loch_note_search_index(app, notes=[note])
    std_commit(allow_test_environment=True)
    logout_user()

    yield Note.find_by_id(note.id)

    Note.delete(note.id)
    refresh_loch_note_search_index(app, deleted_notes=[note])
    std_commit(allow_test_environment=True)


@pytest.fixture
def mock_navcal_peer_advising_note_with_comments(app, fake_auth, db, mock_navcal_peer_advising_note):
    """Create a NAVCAL Peer Advising Note with comments."""
    navcal_peer_advisor_author_uid = '188444'
    navcal_peer_advisor_uid = '1133400'
    navcal_peer_advising_manager_uid = '2525'
    mech_eng_peer_advising_manager_uid = '1133399'
    non_pam_advisor_uid = '242881'
    navcal_department = PeerAdvisingDepartment.get_department_by_name('NAVCAL')
    mech_eng_department = PeerAdvisingDepartment.get_department_by_name('Mechanical Engineering')

    # Add a comment from the note author
    fake_auth.login(navcal_peer_advisor_author_uid)
    author_comment = Note.create(
        author_uid=navcal_peer_advisor_author_uid,
        author_name='Peer',
        author_role='peer_advisor',
        author_dept_codes=[],
        sid=mock_navcal_peer_advising_note.sid,
        body='A comment from a peer.',
        parent_note_id=mock_navcal_peer_advising_note.id,
        peer_advising_department_id=navcal_department.id,
        subject='',
    )
    db.session.add(author_comment)
    logout_user()

    # Add a comment from another peer advisor
    fake_auth.login(navcal_peer_advisor_uid)
    peer_comment = Note.create(
        author_uid=navcal_peer_advisor_uid,
        author_name='Peer',
        author_role='peer_advisor',
        author_dept_codes=[],
        sid=mock_navcal_peer_advising_note.sid,
        body='A comment from a peer.',
        parent_note_id=mock_navcal_peer_advising_note.id,
        peer_advising_department_id=navcal_department.id,
        subject='',
    )
    db.session.add(peer_comment)
    logout_user()

    # Add a comment from a Peer Advising Manager in the same department
    fake_auth.login(navcal_peer_advising_manager_uid)
    dept_advisor_comment = Note.create(
        author_uid=navcal_peer_advising_manager_uid,
        author_name='Grigsby Columbo',
        author_role='peer_advisor_manager',
        author_dept_codes=[],
        sid=mock_navcal_peer_advising_note.sid,
        body='A comment from the advisor.',
        parent_note_id=mock_navcal_peer_advising_note.id,
        peer_advising_department_id=navcal_department.id,
        subject='',
    )
    db.session.add(dept_advisor_comment)
    logout_user()

    # Add a comment from Peer Advising Manager in a different department
    fake_auth.login(mech_eng_peer_advising_manager_uid)
    advisor_comment = Note.create(
        author_uid=mech_eng_peer_advising_manager_uid,
        author_name='Joni Mitchell',
        author_role='peer_advisor_manager',
        author_dept_codes=[],
        sid=mock_navcal_peer_advising_note.sid,
        body='A comment from a different department.',
        parent_note_id=mock_navcal_peer_advising_note.id,
        peer_advising_department_id=mech_eng_department.id,
        subject='',
    )
    db.session.add(advisor_comment)
    logout_user()

    # Add a comment from an advisor who is not a Peer Advisor Manager
    fake_auth.login(non_pam_advisor_uid)
    advisor_comment = Note.create(
        author_uid=non_pam_advisor_uid,
        author_name='Mort Korn',
        author_role='advisor',
        author_dept_codes=[],
        sid=mock_navcal_peer_advising_note.sid,
        body='A comment from a regular non-PAM advisor.',
        parent_note_id=mock_navcal_peer_advising_note.id,
        peer_advising_department_id=None,
        subject='',
    )
    db.session.add(advisor_comment)
    logout_user()
    refresh_loch_note_search_index(app, notes=[author_comment, peer_comment, dept_advisor_comment, advisor_comment])
    std_commit(allow_test_environment=True)
    yield Note.find_by_id(mock_navcal_peer_advising_note.id)

    Note.delete(mock_navcal_peer_advising_note.id)
    refresh_loch_note_search_index(app, deleted_notes=[author_comment, peer_comment, dept_advisor_comment, advisor_comment])
    std_commit(allow_test_environment=True)


@pytest.fixture
def mock_private_advising_note(app, db):
    """Create a private advising note with attachment (mock s3)."""
    note = _create_mock_note(
        app=app,
        attachment='fixtures/mock_advising_note_attachment_1.txt',
        author_dept_codes=['ZCEEE'],
        author_uid='2525',
        db=db,
        is_private=True,
    )
    refresh_loch_note_search_index(app, notes=[note])
    std_commit(allow_test_environment=True)
    yield note
    Note.delete(note_id=note.id)
    refresh_loch_note_search_index(app, deleted_notes=[note])
    std_commit(allow_test_environment=True)


@pytest.fixture
def user_factory(app, db):
    def _user_factory(
            automate_degree_progress_permission=None,
            can_access_canvas_data=True,
            dept_codes=None,
            degree_progress_permission=None,
            has_calnet_record=True,
            is_admin=False,
    ):
        return _create_user(
            app=app,
            automate_degree_progress_permission=automate_degree_progress_permission,
            can_access_canvas_data=can_access_canvas_data,
            db=db,
            degree_progress_permission=degree_progress_permission,
            dept_codes=dept_codes or ['COENG'],
            has_calnet_record=has_calnet_record,
            is_admin=is_admin,
        )
    return _user_factory


def pytest_itemcollected(item):
    """Print docstrings during test runs for more readable output."""
    par = item.parent.obj
    node = item.obj
    pref = par.__doc__.strip() if par.__doc__ else par.__class__.__name__
    suf = node.__doc__.strip() if node.__doc__ else node.__name__
    if pref or suf:
        item._nodeid = ' '.join((pref, suf))


def _backdate(record, timestamp):
    """Set timestamps before a record is copied to the loch, so that date filters have something on either side of them."""
    if timestamp:
        record.created_at = timestamp
        record.updated_at = timestamp


def _create_mock_comment(parent_type, parent_id, author_uid, body, timestamp=None):
    from boac.models.comment import Comment
    from boac.models.comment_parent import CommentParent
    comment_parent = CommentParent.find_or_create(parent_type=parent_type, parent_id=parent_id)
    comment = Comment.create(
        author_uid=author_uid,
        author_name='Joni Mitchell',
        author_role='advisor',
        author_dept_codes=['COENG'],
        comment_parent_id=comment_parent.id,
        body=body,
    )
    _backdate(comment, timestamp)
    std_commit(allow_test_environment=True)
    return comment


def _create_mock_note(
        app,
        attachment,
        author_dept_codes,
        author_uid,
        db,
        is_draft=False,
        is_private=False,
        topics=(),
):
    with mock_advising_note_s3_bucket(app):
        base_dir = app.config['BASE_DIR']
        attachment = f'{base_dir}/{attachment}'
        with open(attachment, 'r') as file:
            note = Note.create(
                attachments=[
                    {
                        'name': attachment.rsplit('/', 1)[-1],
                        'byte_stream': file.read(),
                    },
                ],
                author_uid=author_uid,
                author_name='Joni Mitchell CC',
                author_role='Director',
                author_dept_codes=author_dept_codes,
                body="""
                    My darling dime store thief, in the War of Independence
                    Rock 'n Roll rang sweet as victory, under neon signs
                """,
                is_draft=is_draft,
                is_private=is_private,
                sid='11667051',
                subject='In France they kiss on main street',
                topics=topics,
            )
            author_id = AuthorizedUser.get_id_per_uid(author_uid)
            note_reads = NoteRead.find_or_create(author_id, [note.id])
            db.session.add(note)
            db.session.add(note_reads[0])
            std_commit(allow_test_environment=True)
            return note


def _create_user(
        app,
        automate_degree_progress_permission,
        can_access_canvas_data,
        db,
        dept_codes,
        degree_progress_permission,
        has_calnet_record,
        is_admin,
):
    from sqlalchemy import create_engine
    from sqlalchemy.sql import text

    from boac.models.json_cache import insert_row as insert_in_json_cache
    from boac.models.university_dept import UniversityDept
    from boac.models.university_dept_member import UniversityDeptMember

    uid = str(round(time.time() * 1000))
    csid = datetime.now().strftime('%H%M%S%f')
    data_loch_test_data = [DATA_LOCH_TEST_DATA_BY_DEPT[dept_code] for dept_code in dept_codes]
    first_name = ''.join(random.choices(string.ascii_uppercase, k=6))
    last_name = ''.join(random.choices(string.ascii_uppercase, k=6))

    if data_loch_test_data:
        sql = ''
        for data_loch_row in data_loch_test_data:
            def _to_sql_value(value):
                return 'NULL' if value is None else f"'{value}'"

            advisor_attributes = data_loch_row['advisor_attributes']
            advisor_role = data_loch_row['advisor_role']
            sql += f"""
                INSERT INTO boac_advisor.advisor_attributes
                (sid, uid, first_name, last_name, title, dept_code, email, campus_email)
                VALUES
                (
                    '{csid}', '{uid}', '{first_name}', '{last_name}', 'Academic Advisor',
                    {_to_sql_value(advisor_attributes['dept_code'])}, NULL, '{uid}@berkeley.edu'
                );
                INSERT INTO boac_advisor.advisor_roles
                (sid, uid, advisor_type_code, advisor_type, instructor_type_code, instructor_type, academic_program_code, academic_program, cs_permissions)
                VALUES
                (
                    '{csid}', '{uid}', {_to_sql_value(advisor_role['advisor_type_code'])}, 'College Advisor', 'ADV', 'Advisor Only',
                    {_to_sql_value(advisor_role['academic_program_code'])},
                    {_to_sql_value(advisor_role['academic_program_description'])},
                    {_to_sql_value(advisor_role['cs_permissions'])}
                );
            """  # noqa: E501
        with create_engine(app.config['DATA_LOCH_RDS_URI']).connect() as conn:
            conn.execute(text(sql))
            conn.commit()

    if has_calnet_record:
        insert_in_json_cache(
            f'calnet_user_for_uid_{uid}',
            {
                'uid': uid,
                'csid': csid,
                'firstName': first_name,
                'lastName': last_name,
                'name': f'{first_name} {last_name}',
            },
        )
    is_coe = 'COENG' in dept_codes
    authorized_user = AuthorizedUser(
        automate_degree_progress_permission=is_coe if automate_degree_progress_permission is None else automate_degree_progress_permission,
        can_access_canvas_data=can_access_canvas_data,
        created_by='0',
        degree_progress_permission=degree_progress_permission,
        is_admin=is_admin,
        uid=uid,
    )
    db.session.add(authorized_user)
    for dept_code in dept_codes:
        university_dept = UniversityDept.find_by_dept_code(dept_code)
        UniversityDeptMember.create_or_update_membership(
            university_dept_id=university_dept.id,
            authorized_user_id=authorized_user.id,
            role='advisor',
            automate_membership=True,
        )

    std_commit(allow_test_environment=True)
    return authorized_user
