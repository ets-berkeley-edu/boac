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

from flask import current_app as app
from sqlalchemy import and_, text
from sqlalchemy.dialects.postgresql import ARRAY, ENUM
from sqlalchemy.orm import deferred

from boac import db, std_commit
from boac.lib.util import utc_now, vacuum_whitespace
from boac.models.base import Base

generic_permission_type_enum = ENUM(
    'read',
    'read_write',
    name='generic_permission_types',
    create_type=False,
)


class AuthorizedUser(Base):
    __tablename__ = 'authorized_users'

    SEARCH_HISTORY_ITEM_MAX_LENGTH = 256

    id = db.Column(db.Integer, nullable=False, primary_key=True)
    automate_degree_progress_permission = db.Column(db.Boolean, nullable=False)
    can_access_advising_data = db.Column(db.Boolean, nullable=False)
    can_access_canvas_data = db.Column(db.Boolean, nullable=False)
    created_by = db.Column(db.String(255), nullable=False)
    degree_progress_permission = db.Column(generic_permission_type_enum)
    deleted_at = db.Column(db.DateTime, nullable=True)
    disabled_at = db.Column(db.DateTime, nullable=True)
    in_demo_mode = db.Column(db.Boolean, nullable=False)
    is_admin = db.Column(db.Boolean)
    # When True, is_blocked prevents a deleted user from being revived by the automated refresh.
    is_blocked = db.Column(db.Boolean, nullable=False, default=False)
    search_history = deferred(db.Column(ARRAY(db.String), nullable=True))
    uid = db.Column(db.String(255), nullable=False, unique=True)
    department_memberships = db.relationship(
        'UniversityDeptMember',
        back_populates='authorized_user',
        lazy='joined',
    )
    cohort_filters = db.relationship(
        'CohortFilter',
        back_populates='owner',
        lazy='joined',
    )
    alert_views = db.relationship(
        'AlertView',
        back_populates='viewer',
        lazy='joined',
    )

    def __init__(
            self,
            uid,
            created_by,
            automate_degree_progress_permission=False,
            disabled_at=None,
            is_admin=False,
            is_blocked=False,
            in_demo_mode=False,
            can_access_advising_data=True,
            can_access_canvas_data=True,
            degree_progress_permission=None,
            search_history=(),
    ):
        self.automate_degree_progress_permission = automate_degree_progress_permission
        self.can_access_advising_data = can_access_advising_data
        self.can_access_canvas_data = can_access_canvas_data
        self.created_by = created_by
        self.degree_progress_permission = degree_progress_permission
        self.disabled_at = disabled_at
        self.in_demo_mode = in_demo_mode
        self.is_admin = is_admin
        self.is_blocked = is_blocked
        self.search_history = search_history
        self.uid = uid

    def __repr__(self):
        return f"""<AuthorizedUser {self.uid},
                    automate_degree_progress_permission={self.automate_degree_progress_permission},
                    can_access_advising_data={self.can_access_advising_data},
                    can_access_canvas_data={self.can_access_canvas_data},
                    created={self.created_at},
                    created_by={self.created_by},
                    degree_progress_permission={self.degree_progress_permission},
                    deleted={self.deleted_at},
                    disabled={self.disabled_at},
                    in_demo_mode={self.in_demo_mode},
                    is_admin={self.is_admin},
                    is_blocked={self.is_blocked},
                    search_history={self.search_history},
                    updated={self.updated_at}>
                """

    @classmethod
    def delete(cls, uid):
        now = utc_now()
        user = cls.query.filter_by(uid=uid).first()
        user.deleted_at = now
        std_commit()
        return user

    @classmethod
    def un_delete(cls, uid):
        user = cls.query.filter_by(uid=uid).first()
        user.deleted_at = None
        std_commit()
        return user

    @classmethod
    def create_or_restore(
            cls,
            uid,
            created_by,
            automate_degree_progress_permission=False,
            can_access_advising_data=True,
            can_access_canvas_data=True,
            degree_progress_permission=None,
            is_admin=False,
            is_blocked=None,
            is_disabled=None,
    ):
        existing_user = cls.query.filter_by(uid=uid).first()
        if existing_user and existing_user.is_blocked and is_blocked is None:
            # Exit because (1) existing user is blocked and (2) no overriding 'is_blocked' value was given.
            return False
        # Proceed
        is_blocked = bool(is_blocked)
        if existing_user:
            # If restoring a previously deleted user, respect passed-in attributes.
            if existing_user.deleted_at:
                existing_user.automate_degree_progress_permission = automate_degree_progress_permission
                existing_user.is_admin = is_admin
                existing_user.is_blocked = is_blocked
                existing_user.can_access_advising_data = can_access_advising_data
                existing_user.can_access_canvas_data = can_access_canvas_data
                existing_user.created_by = created_by
                existing_user.degree_progress_permission = degree_progress_permission
                existing_user.deleted_at = None
            # If the user currently exists in a non-deleted state, attributes passed in as True
            # should replace existing attributes set to False, but not vice versa.
            else:
                if automate_degree_progress_permission and not existing_user.automate_degree_progress_permission:
                    existing_user.automate_degree_progress_permission = True
                if can_access_advising_data and not existing_user.can_access_advising_data:
                    existing_user.can_access_advising_data = True
                if can_access_canvas_data and not existing_user.can_access_canvas_data:
                    existing_user.can_access_canvas_data = True
                if is_admin and not existing_user.is_admin:
                    existing_user.is_admin = True
                if is_blocked and not existing_user.is_blocked:
                    existing_user.is_blocked = True
                existing_user.degree_progress_permission = degree_progress_permission
                existing_user.created_by = created_by

            # If the disabled account parameter is set to a boolean rather than the default None, update timestamp.
            if is_disabled is True:
                existing_user.disabled_at = utc_now()
            elif is_disabled is False:
                existing_user.disabled_at = None

            user = existing_user
        else:
            user = cls(
                automate_degree_progress_permission=automate_degree_progress_permission,
                can_access_advising_data=can_access_advising_data,
                can_access_canvas_data=can_access_canvas_data,
                created_by=created_by,
                degree_progress_permission=degree_progress_permission,
                disabled_at=utc_now() if is_disabled else None,
                in_demo_mode=False,
                is_admin=is_admin,
                is_blocked=is_blocked,
                uid=uid,
            )
        db.session.add(user)
        std_commit()
        return user

    @classmethod
    def get_id_per_uid(cls, uid, include_deleted=False):
        sql = 'SELECT id FROM authorized_users WHERE uid = :uid'
        if not include_deleted:
            sql += ' AND deleted_at IS NULL'
        query = text(sql)
        result = db.session.execute(query, {'uid': uid}).mappings().first()
        return result and result['id']

    @classmethod
    def get_uid_per_id(cls, user_id, include_deleted=False):
        sql = 'SELECT uid FROM authorized_users WHERE id = :user_id'
        if not include_deleted:
            sql += ' AND deleted_at IS NULL'
        query = text(sql)
        result = db.session.execute(query, {'user_id': user_id}).mappings().first()
        return result and result['uid']

    @classmethod
    def find_by_id(cls, user_id, include_deleted=False):
        query = cls.query.filter_by(id=user_id) if include_deleted else cls.query.filter_by(id=user_id, deleted_at=None)
        return query.first()

    @classmethod
    def get_uids_like(cls, uid_snippet=None):
        sql = 'SELECT uid FROM authorized_users'
        params = {}
        if uid_snippet:
            sql += ' WHERE uid LIKE :uid_snippet'
            params['uid_snippet'] = f'{uid_snippet}%'
        return [row['uid'] for row in db.session.execute(text(sql), params).mappings()]

    @classmethod
    def find_by_uid(cls, uid, ignore_deleted=True):
        query = cls.query.filter_by(uid=uid, deleted_at=None) if ignore_deleted else cls.query.filter_by(uid=uid)
        return query.first()

    @classmethod
    def get_all_active_users(cls):
        return cls.query.filter_by(deleted_at=None, disabled_at=None).all()

    @classmethod
    def get_admin_users(cls, status):
        where_clause = cls.is_admin
        if status == 'active':
            where_clause = and_(
                cls.is_admin,
                cls.is_blocked.isnot(True),
                cls.deleted_at == None,  # noqa: E711
                cls.disabled_at == None,  # noqa: E711
            )
        elif status == 'blocked':
            where_clause = and_(cls.is_admin, cls.is_blocked.isnot(False))
        elif status == 'deleted':
            where_clause = and_(cls.is_admin, cls.deleted_at.isnot(None))
        elif status == 'disabled':
            where_clause = and_(cls.is_admin, cls.disabled_at.isnot(None))
        return cls.query.filter(where_clause).all()

    @classmethod
    def add_to_search_history(cls, user_id, search_phrase):
        search_phrase = vacuum_whitespace(search_phrase)
        sql = 'SELECT search_history FROM authorized_users WHERE id = :user_id'
        result = db.session.execute(text(sql), {'user_id': user_id}).mappings().first()
        if result:
            search_history = result['search_history'] or []
            if len(search_phrase) > cls.SEARCH_HISTORY_ITEM_MAX_LENGTH:
                if ' ' in search_phrase:
                    search_phrase = search_phrase[:cls.SEARCH_HISTORY_ITEM_MAX_LENGTH + 1]
                    search_phrase = search_phrase[:search_phrase.rindex(' ') + 1].strip()
                else:
                    search_phrase = search_phrase[:cls.SEARCH_HISTORY_ITEM_MAX_LENGTH]
            phrase_lowered = search_phrase.lower()
            for idx, entry in enumerate(search_history):
                if phrase_lowered == entry.lower():
                    del search_history[idx]
            search_history.insert(0, search_phrase)

            max_size = app.config['USER_SEARCH_HISTORY_MAX_SIZE']
            if len(search_history) > max_size:
                del search_history[max_size:]

            sql = 'UPDATE authorized_users SET search_history = :history WHERE id = :id'
            db.session.execute(text(sql), {'history': search_history, 'id': user_id})
            std_commit()
            return cls.get_search_history(user_id)
        else:
            return None

    @classmethod
    def get_peer_advising_users(
            cls,
            role_type,
            peer_advising_department_id,
            status='active',
    ):
        query_tables, query_filter, query_bindings = _peer_advising_users_sql(
            peer_advising_department_id=peer_advising_department_id,
            role_type=role_type,
            status=status,
        )
        sql = f"""
            SELECT u.id
            {query_tables}
            {query_filter}
        """
        user_ids = [row['id'] for row in db.session.execute(text(sql), query_bindings).mappings()]
        return cls.query.filter(cls.id.in_(user_ids)).all()

    @classmethod
    def get_search_history(cls, user_id):
        sql = 'SELECT search_history FROM authorized_users WHERE id = :id'
        params = {'id': user_id}
        rows = db.session.execute(text(sql), params).mappings()
        return rows.first()['search_history']

    @classmethod
    def get_users(
            cls,
            dept_code=None,
            role=None,
            status=None,
    ):
        query_tables, query_filter, query_bindings = _users_sql(
            dept_code=dept_code,
            role=role,
            status=status,
        )
        sql = f"""
            SELECT u.id
            {query_tables}
            {query_filter}
        """
        rows = db.session.execute(text(sql), query_bindings).mappings()
        user_ids = [row['id'] for row in rows]
        return cls.query.filter(cls.id.in_(user_ids)).all(), len(user_ids)

    @classmethod
    def get_all_uids_in_scope(cls, scope=()):
        sql = 'SELECT uid FROM authorized_users u '
        if not scope:
            return None
        elif 'ADMIN' in scope:
            sql += 'WHERE u.deleted_at IS NULL'
        else:
            sql += """
                JOIN university_dept_members m ON m.authorized_user_id = u.id
                JOIN university_depts d ON d.id = m.university_dept_id
                WHERE
                d.dept_code = ANY(:scope)
                AND u.deleted_at IS NULL
            """
        results = db.session.execute(text(sql), {'scope': scope})
        return [row['uid'] for row in results.mappings()]

    @classmethod
    def get_existing_uids(cls, uids):
        """Return the subset of the given UIDs that have an authorized_users row, soft-deleted users included."""
        # UIDs can arrive from client JSON as numbers, and a varchar column cannot be compared with an integer.
        uids = [str(uid) for uid in uids]
        if not uids:
            return set()
        # One query for the whole batch, because tagging checks many UIDs on every save.
        sql = 'SELECT uid FROM authorized_users WHERE uid = ANY(:uids)'
        return {row['uid'] for row in db.session.execute(text(sql), {'uids': uids}).mappings()}

    @classmethod
    def get_tag_eligibility(cls, uids):
        """Return the facts the tagging rules need about each UID, keyed by UID. UIDs with no row are omitted."""
        # UIDs can arrive from client JSON as numbers, and a varchar column cannot be compared with an integer.
        uids = [str(uid) for uid in uids]
        if not uids:
            return {}
        # One query for the whole batch: tagging checks many UIDs per save, and the flags come from correlated subqueries.
        sql = f"""
            SELECT {_tag_eligibility_columns_sql()}
            FROM authorized_users u
            WHERE u.uid = ANY(:uids)
        """
        rows = db.session.execute(text(sql), {'uids': uids}).mappings()
        return {row['uid']: _tag_eligibility_from_row(row) for row in rows}

    @classmethod
    def get_tag_candidates(cls, name_words, peer_department_ids=(), uid=None):
        """Return who may read advising notes, or belongs to a given peer department, and whose name or UID matches.

        Each item is the user's `get_tag_eligibility` facts plus 'uid' and 'calnet', the cached CalNet feed or None when
        CalNet has not been asked about that user yet. Users whose cached name lacks any of `name_words` are left out,
        except the one whose UID is exactly `uid`, and an empty list leaves no one out.
        """
        # One query, with the cached name filter and the eligibility flags included, because the people search runs on
        # every pause in typing and each query is a network round trip. LEFT JOIN keeps users with no cached feed, so the
        # caller can fetch theirs. The words may appear in any order and anywhere in the name, so a middle initial between
        # them doesn't block a match. POSITION, unlike LIKE, treats % and _ in a word as plain characters.
        sql = f"""
            SELECT {_tag_eligibility_columns_sql()}, j.json AS calnet
            FROM authorized_users u
            LEFT JOIN json_cache j ON j.key = 'calnet_user_for_uid_' || u.uid
            WHERE u.deleted_at IS NULL
              AND (
                (COALESCE(u.can_access_advising_data, FALSE) AND {_is_advisor_or_director_sql()})
                OR EXISTS (
                  SELECT 1 FROM peer_advising_department_members p
                  WHERE p.authorized_user_id = u.id
                    AND p.deleted_at IS NULL
                    AND p.peer_advising_department_id = ANY(CAST(:peer_department_ids AS INTEGER[]))
                )
              )
              AND (
                j.id IS NULL
                OR u.uid = :uid
                OR NOT EXISTS (
                  SELECT 1 FROM UNNEST(CAST(:name_words AS TEXT[])) AS w(word)
                  WHERE POSITION(LOWER(w.word) IN LOWER(COALESCE(j.json->>'name', ''))) = 0
                )
              )
            ORDER BY u.uid
        """
        params = {'name_words': list(name_words), 'peer_department_ids': list(peer_department_ids), 'uid': uid}
        rows = db.session.execute(text(sql), params).mappings()
        return [{**_tag_eligibility_from_row(row), 'uid': row['uid'], 'calnet': row['calnet']} for row in rows]

    @classmethod
    def is_admin_user(cls, uid):
        sql = 'SELECT is_admin FROM authorized_users WHERE uid = :uid'
        result = db.session.execute(text(sql), {'uid': uid}).first()
        return result[0] if result else None

    @classmethod
    def update_user(
        cls,
        user_id,
        automate_degree_progress_permission=None,
        can_access_advising_data=False,
        can_access_canvas_data=False,
        degree_progress_permission=None,
        is_admin=False,
        is_blocked=False,
        is_disabled=None,
        include_deleted=False,
    ):
        user = AuthorizedUser.find_by_id(user_id, include_deleted)
        if automate_degree_progress_permission is not None:
            user.automate_degree_progress_permission = automate_degree_progress_permission
        user.can_access_advising_data = can_access_advising_data
        user.can_access_canvas_data = can_access_canvas_data
        user.degree_progress_permission = degree_progress_permission
        user.is_admin = is_admin
        if is_disabled is False:
            user.disabled_at = None
        elif is_disabled is True:
            user.disabled_at = utc_now()
        user.is_blocked = is_blocked
        std_commit()
        return user


def _peer_advising_users_sql(
        peer_advising_department_id=None,
        role_type=None,
        status=None,
):
    query_tables = 'FROM authorized_users u '
    query_bindings = {
        'peer_advising_department_id': peer_advising_department_id,
        'role_type': role_type,
    }
    if peer_advising_department_id and role_type:
        query_tables += f"""
            JOIN peer_advising_departments d ON
                d.id = :peer_advising_department_id
            JOIN peer_advising_department_members m ON
                m.peer_advising_department_id = d.id
                AND m.role_type = :role_type
                AND m.authorized_user_id = u.id
                {_get_deleted_at_condition(status)}
        """
    elif not peer_advising_department_id and role_type:
        query_tables += f"""
            JOIN peer_advising_department_members m ON
                m.authorized_user_id = u.id
                AND m.role_type = :role_type
                {_get_deleted_at_condition(status)}
        """
    elif peer_advising_department_id and not role_type:
        query_tables += f"""
            JOIN peer_advising_departments d ON
                d.id = :peer_advising_department_id
            JOIN peer_advising_department_members m ON
                m.peer_advising_department_id = d.id
                AND m.authorized_user_id = u.id
                {_get_deleted_at_condition(status)}
        """
    elif not peer_advising_department_id and not role_type:
        query_tables += f"""
            JOIN peer_advising_department_members m ON
                m.authorized_user_id = u.id
                {_get_deleted_at_condition(status)}
        """
    # 'active' and 'deleted' are fully expressed by the membership join condition above. The user-level where clause would
    # exclude disabled peers from 'deleted' (they have no deleted_at), leaving them in neither list.
    query_filter = 'WHERE TRUE ' if status in ('active', 'deleted') else _users_sql_where_clause(status)
    return query_tables, query_filter, query_bindings


def _users_sql(
        dept_code=None,
        role=None,
        status=None,
):
    query_tables = 'FROM authorized_users u '
    query_bindings = {
        'dept_code': dept_code,
        'role': role,
    }
    if dept_code and role:
        query_tables += """
            JOIN university_depts d ON
                d.dept_code = :dept_code
            JOIN university_dept_members m ON
                m.university_dept_id = d.id
                AND m.authorized_user_id = u.id
                AND m.role = :role
        """
    elif not dept_code and role:
        query_tables += """
            JOIN university_dept_members m ON
                m.authorized_user_id = u.id
                AND m.role = :role
        """
    elif dept_code and not role:
        query_tables += """
            JOIN university_depts d ON d.dept_code = :dept_code
            JOIN university_dept_members m ON
                m.university_dept_id = d.id
                AND m.authorized_user_id = u.id
        """
    return query_tables, _users_sql_where_clause(status), query_bindings


def _users_sql_where_clause(status):
    query_filter = 'WHERE TRUE '
    if status == 'blocked':
        query_filter += 'AND u.is_blocked IS TRUE '
    elif status == 'deleted':
        query_filter += 'AND u.deleted_at IS NOT NULL '
    elif status == 'disabled':
        query_filter += 'AND u.disabled_at IS NOT NULL '
    elif status == 'active':
        query_filter += 'AND u.deleted_at IS NULL AND u.disabled_at IS NULL '
    return query_filter


def _get_deleted_at_condition(status):
    query_filter = ''
    if status == 'deleted':
        query_filter += ' AND (m.deleted_at IS NOT NULL OR u.deleted_at IS NOT NULL OR u.disabled_at IS NOT NULL)'
    elif status == 'active':
        query_filter += ' AND m.deleted_at IS NULL AND u.deleted_at IS NULL AND u.disabled_at IS NULL'
    return query_filter


def _is_advisor_or_director_sql():
    # SQL fragment for "holds an advisor or director role in any department", correlated on the outer alias u.
    return """EXISTS (
                SELECT 1 FROM university_dept_members m
                WHERE m.authorized_user_id = u.id AND m.role IN ('advisor', 'director')
              )"""


def _tag_eligibility_columns_sql():
    # SQL select list of the facts the tagging rules need about a user, correlated on the outer alias u. The columns
    # are read back by _tag_eligibility_from_row.
    return f"""
              u.uid,
              u.id,
              (u.deleted_at IS NOT NULL) AS is_deleted,
              COALESCE(u.can_access_advising_data, FALSE) AS can_access_advising_data,
              {_is_advisor_or_director_sql()} AS is_advisor_or_director,
              EXISTS (
                SELECT 1 FROM university_dept_members m
                JOIN university_depts d ON d.id = m.university_dept_id
                WHERE m.authorized_user_id = u.id AND m.role IN ('advisor', 'director') AND d.dept_code = 'ZCEEE'
              ) AS is_ce3,
              ARRAY(
                SELECT p.peer_advising_department_id FROM peer_advising_department_members p
                WHERE p.authorized_user_id = u.id AND p.deleted_at IS NULL
              ) AS peer_department_ids"""


def _tag_eligibility_from_row(row):
    return {
        'id': row['id'],
        'is_deleted': row['is_deleted'],
        'can_access_advising_data': row['can_access_advising_data'],
        'is_advisor_or_director': row['is_advisor_or_director'],
        'is_ce3': row['is_ce3'],
        'peer_department_ids': set(row['peer_department_ids']),
    }
