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

from sqlalchemy import and_, text
from sqlalchemy.dialects.postgresql import ENUM

from boac import db, std_commit
from boac.lib.util import find_user_tag_uids, strip_user_tags, to_iso_format, unescape_at_signs, utc_now
from boac.models.authorized_user import AuthorizedUser
from boac.models.base import Base

# The user's active tags grouped by the record they sit in. A tag in a note or a note comment belongs to the top-level
# note, and a tag in an appointment or eForm comment belongs to its comment_parents row. A tag whose note or comment
# row is gone stays in a group of its own, with no message_type, so no message type filter matches it. Every tag in a
# group has the same message_type, so MAX only picks that value. message_type matches the frontend's object.type values,
# so the /messages page can filter its counts the same way it filters its list.
_GROUPS_SQL = """
    SELECT * FROM (
        SELECT
            ARRAY_AGG(t.id ORDER BY t.created_at DESC, t.id DESC) AS user_tag_ids,
            BOOL_AND(t.archived_by_user) AS archived_by_user,
            BOOL_AND(t.read_by_user) AS read_by_user,
            MAX(t.created_at) AS latest_created_at,
            MAX(t.id) AS latest_id,
            MAX(
                CASE
                    WHEN n.id IS NOT NULL THEN 'note'
                    WHEN cp.parent_type = 'appointment' THEN 'appointment'
                    WHEN cp.id IS NOT NULL THEN 'eForm'
                END
            ) AS message_type
        FROM user_tags t
        LEFT JOIN notes n ON t.object_type = 'note' AND n.id = t.object_id
        LEFT JOIN comments c ON t.object_type = 'comment' AND c.id = t.object_id
        LEFT JOIN comment_parents cp ON cp.id = c.comment_parent_id
        WHERE t.user_id = :user_id AND t.deleted_at IS NULL
        GROUP BY COALESCE(
            'note-' || COALESCE(n.parent_note_id, n.id),
            'comment_parent-' || c.comment_parent_id,
            'user_tag-' || t.id
        )
    ) AS user_tag_groups
"""

# The kinds of record a user can be tagged in, as the /messages page names them.
MESSAGE_TYPES = ('appointment', 'eForm', 'note')

user_tag_object_type_enum = ENUM(
    'note',
    'comment',
    name='user_tag_object_types',
    create_type=False,
)


class UserTag(Base):
    """A mention of a BOA user in a note or comment. The text lives in notes or comments; this row links the two."""

    __tablename__ = 'user_tags'

    id = db.Column(db.Integer, nullable=False, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('authorized_users.id'), nullable=False)
    # Points to notes.id or comments.id depending on object_type. The database also keeps generated note_id and
    # comment_id columns, which carry the real foreign keys; they are never written from here.
    object_id = db.Column(db.Integer, nullable=False)
    object_type = db.Column(user_tag_object_type_enum, nullable=False)
    email_notification_sent = db.Column(db.Boolean, nullable=False, default=False)
    read_by_user = db.Column(db.Boolean, nullable=False, default=False)
    archived_by_user = db.Column(db.Boolean, nullable=False, default=False)
    deleted_at = db.Column(db.DateTime, nullable=True)

    def __init__(self, user_id, object_id, object_type):
        self.user_id = user_id
        self.object_id = object_id
        self.object_type = object_type

    def __repr__(self):
        return f"""<UserTag id={self.id},
                    user_id={self.user_id},
                    object_id={self.object_id},
                    object_type={self.object_type},
                    email_notification_sent={self.email_notification_sent},
                    read_by_user={self.read_by_user},
                    archived_by_user={self.archived_by_user},
                    created_at={self.created_at},
                    updated_at={self.updated_at},
                    deleted_at={self.deleted_at}>"""

    @classmethod
    def create(cls, user_id, object_id, object_type):
        _validate_object_type(object_type)
        # Saving a note or comment again with the same mention must not tag the user twice.
        user_tag = cls.find(user_id=user_id, object_id=object_id, object_type=object_type)
        if user_tag:
            return user_tag
        user_tag = cls(user_id=user_id, object_id=object_id, object_type=object_type)
        db.session.add(user_tag)
        std_commit()
        return user_tag

    @classmethod
    def delete(cls, user_id, object_id, object_type):
        # For a mention removed from a note or comment that is otherwise still there.
        _validate_object_type(object_type)
        user_tag = cls.find(user_id=user_id, object_id=object_id, object_type=object_type)
        if user_tag:
            user_tag.deleted_at = utc_now()
            std_commit()
            return True
        return False

    @classmethod
    def delete_for_object(cls, object_id, object_type, except_user_ids=()):
        # For a deleted note or comment. Pass except_user_ids to keep the tags that are still in an edited text.
        _validate_object_type(object_type)
        criteria = [
            cls.object_id == int(object_id),
            cls.object_type == object_type,
            cls.deleted_at == None,  # noqa: E711
        ]
        if except_user_ids:
            criteria.append(cls.user_id.notin_(except_user_ids))
        now = utc_now()
        user_tags = cls.query.filter(and_(*criteria)).all()
        for user_tag in user_tags:
            user_tag.deleted_at = now
        std_commit()
        return len(user_tags)

    @classmethod
    def find(cls, user_id, object_id, object_type):
        return cls.query.filter(
            and_(
                cls.user_id == user_id,
                cls.object_id == int(object_id),
                cls.object_type == object_type,
                cls.deleted_at == None,  # noqa: E711
            ),
        ).first()

    @classmethod
    def get_without_email_notification(cls, limit=500):
        # Oldest first, so that a backlog goes out in the order people were tagged.
        return cls.query.filter(
            and_(cls.deleted_at == None, cls.email_notification_sent == False),  # noqa: E711, E712
        ).order_by(cls.created_at.asc(), cls.id.asc()).limit(limit).all()

    def mark_email_notification_sent(self):
        self.email_notification_sent = True
        std_commit()

    @classmethod
    def update_flags(cls, user_tag_ids, user_id, read_by_user=None, archived_by_user=None):
        # Updates the user's own active tags among user_tag_ids. Other ids are skipped, so the result can be shorter.
        user_tags = cls.query.filter(
            and_(
                cls.id.in_([int(i) for i in user_tag_ids]),
                cls.user_id == user_id,
                cls.deleted_at == None,  # noqa: E711
            ),
        ).all() if user_tag_ids else []
        for user_tag in user_tags:
            if read_by_user is not None:
                user_tag.read_by_user = read_by_user
            if archived_by_user is not None:
                user_tag.archived_by_user = archived_by_user
        std_commit()
        return user_tags

    @classmethod
    def get_active_user_ids(cls, object_id, object_type):
        # The people already tagged in a saved note or comment. Tag validation uses this to tell kept tags from new ones.
        _validate_object_type(object_type)
        rows = cls.query.with_entities(cls.user_id).filter(
            and_(
                cls.object_id == int(object_id),
                cls.object_type == object_type,
                cls.deleted_at == None,  # noqa: E711
            ),
        ).all()
        return {row.user_id for row in rows}

    @classmethod
    def get_all_for_user(cls, user_id):
        return cls.query.filter(
            and_(cls.user_id == user_id, cls.deleted_at == None),  # noqa: E711
        ).order_by(cls.created_at.desc(), cls.id.desc()).all()

    @classmethod
    def get_groups_for_user(cls, user_id, archived=False, limit=10, offset=0, message_types=None, read_by_user=None):
        """Return a page of the user's tags grouped by the note, appointment or eForm they sit in, newest group first.

        Each group is a dict of user_tags (newest first), read_by_user and archived_by_user. A group counts as read only
        when all its tags are read, and as archived only when all its tags are archived, so a new mention brings it back.
        Pass message_types (from MESSAGE_TYPES) or read_by_user to keep only matching groups.
        """
        criteria, params = _group_criteria(user_id, archived, message_types, read_by_user)
        sql = f"""{_GROUPS_SQL}
            WHERE {criteria}
            ORDER BY latest_created_at DESC, latest_id DESC
            OFFSET :offset LIMIT :limit"""
        rows = db.session.execute(text(sql), {**params, 'limit': limit, 'offset': offset}).mappings().all()
        tag_ids = [tag_id for row in rows for tag_id in row['user_tag_ids']]
        tags_by_id = {t.id: t for t in cls.query.filter(cls.id.in_(tag_ids)).all()} if tag_ids else {}
        return [
            {
                'archived_by_user': row['archived_by_user'],
                'read_by_user': row['read_by_user'],
                'user_tags': [tags_by_id[tag_id] for tag_id in row['user_tag_ids']],
            }
            for row in rows
        ]

    @classmethod
    def count_groups_for_user(cls, user_id, archived=False, message_types=None, read_by_user=None):
        criteria, params = _group_criteria(user_id, archived, message_types, read_by_user)
        sql = f'SELECT COUNT(*) FROM ({_GROUPS_SQL} WHERE {criteria}) AS g'
        return db.session.execute(text(sql), params).scalar()

    @classmethod
    def get_unread_count(cls, user_id):
        # Counts inbox groups, to match the /messages list: one per note, appointment or eForm with any unread tag.
        sql = f'SELECT COUNT(*) FROM ({_GROUPS_SQL} WHERE archived_by_user IS FALSE AND read_by_user IS FALSE) AS g'
        return db.session.execute(text(sql), {'user_id': user_id}).scalar()

    @classmethod
    def get_unread_count_by_type(cls, user_id):
        # The same inbox groups as get_unread_count, split by message type so the /messages page's "New" label can
        # follow its type filters. Every type is present, with zero when the user has nothing unread of that type.
        sql = f"""
            SELECT message_type, COUNT(*) AS unread_count
            FROM ({_GROUPS_SQL} WHERE archived_by_user IS FALSE AND read_by_user IS FALSE) AS g
            WHERE message_type IS NOT NULL
            GROUP BY message_type"""
        rows = db.session.execute(text(sql), {'user_id': user_id}).mappings().all()
        return {**dict.fromkeys(MESSAGE_TYPES, 0), **{row['message_type']: row['unread_count'] for row in rows}}

    @classmethod
    def strip_tags_for_search(cls, body):
        """Return the body without its user tags, for the copy that goes to the search index."""
        # The search index lives in the data loch and is built from SQS messages. A stored @UID left in that copy would
        # let anyone find every note that tags a colleague by searching the colleague's UID. Only UIDs with a BOA user
        # row (deleted users included) are tags, so other @digits text stays searchable.
        tag_uids = AuthorizedUser.get_existing_uids(find_user_tag_uids(body))
        # Plain @digits text is stored with its @ escaped. Search gets the @ itself, the way readers see it.
        return unescape_at_signs(strip_user_tags(body, tag_uids) if tag_uids else body)

    def to_api_json(self):
        return {
            'id': self.id,
            'userId': self.user_id,
            'objectId': self.object_id,
            'objectType': self.object_type,
            'emailNotificationSent': self.email_notification_sent,
            'readByUser': self.read_by_user,
            'archivedByUser': self.archived_by_user,
            'createdAt': to_iso_format(self.created_at),
            'updatedAt': to_iso_format(self.updated_at),
        }


def _group_criteria(user_id, archived, message_types, read_by_user):
    # The page query and its count share these criteria, so the total always describes the filtered list. The SQL is made
    # of fixed strings only, and every value is a bound parameter.
    criteria = ['archived_by_user = :archived']
    params = {'archived': archived, 'user_id': user_id}
    if message_types:
        criteria.append('message_type = ANY(:message_types)')
        params['message_types'] = list(message_types)
    if read_by_user is not None:
        criteria.append('read_by_user = :read_by_user')
        params['read_by_user'] = read_by_user
    return ' AND '.join(criteria), params


def _validate_object_type(object_type):
    if object_type not in user_tag_object_type_enum.enums:
        raise ValueError(f'Invalid user tag object type: {object_type}')
