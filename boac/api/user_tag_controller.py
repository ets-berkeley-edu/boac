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
from flask import request
from flask_login import current_user

from boac.api.decorators import advisor_or_peer_advisor_required
from boac.api.errors import BadRequestError, ResourceNotFoundError
from boac.api.util import get_user_tag_object_sid, get_user_tag_objects
from boac.externals.data_loch import get_students_by_sids
from boac.lib.http import tolerant_jsonify
from boac.lib.util import is_int, join_if_present
from boac.models.comment import Comment
from boac.models.comment_parent import CommentParent
from boac.models.note import Note
from boac.models.user_tag import MESSAGE_TYPES, UserTag

UPDATABLE_FLAGS = {'archivedByUser', 'readByUser'}
DEFAULT_PAGE_LIMIT = 10
MAX_PAGE_LIMIT = 100
READ_STATES = {'read': True, 'unread': False}


@app.route('/api/user_tag/archived')
@advisor_or_peer_advisor_required
def archived_user_tags():
    return tolerant_jsonify(_get_page_of_user_tags(archived=True, key='archived'))


@app.route('/api/user_tag/list')
@advisor_or_peer_advisor_required
def list_user_tags():
    page = _get_page_of_user_tags(archived=False, key='notifications')
    # The inbox shows a "New" count that follows its type filters, so it needs the unread count of each type.
    page['myUnreadMessageCountByType'] = UserTag.get_unread_count_by_type(current_user.get_id())
    return tolerant_jsonify(page)


@app.route('/api/user_tags', methods=['PATCH'])
@advisor_or_peer_advisor_required
def update_user_tags():
    # The /messages page acts on a whole note, appointment or eForm at once, so one request updates all of its tags.
    params = request.get_json(silent=True)
    if not isinstance(params, dict):
        raise BadRequestError('Request body must be a JSON object')
    ids = params.get('ids')
    if not isinstance(ids, list) or not ids or not all(isinstance(i, int) and not isinstance(i, bool) for i in ids):
        raise BadRequestError('ids must be a non-empty list of user tag ids')
    flags = {key: value for key, value in params.items() if key != 'ids'}
    if not flags or set(flags) - UPDATABLE_FLAGS:
        raise BadRequestError('Request body must contain archivedByUser, readByUser, or both, and nothing else besides ids')
    for key, value in flags.items():
        if not isinstance(value, bool):
            raise BadRequestError(f'{key} must be true or false')

    user_id = current_user.get_id()
    # Ids that aren't the user's own active tags are skipped, so a tag removed since the page loaded doesn't fail the rest.
    user_tags = UserTag.update_flags(
        ids,
        user_id,
        read_by_user=flags.get('readByUser'),
        archived_by_user=flags.get('archivedByUser'),
    )
    if not user_tags:
        raise ResourceNotFoundError('User tag not found')
    return tolerant_jsonify({
        'myUnreadMessageCount': UserTag.get_unread_count(user_id),
        'myUnreadMessageCountByType': UserTag.get_unread_count_by_type(user_id),
        'userTags': [user_tag.to_api_json() for user_tag in user_tags],
    })


def _get_page_of_user_tags(archived, key):
    limit = _get_int_param('limit', DEFAULT_PAGE_LIMIT)
    offset = _get_int_param('offset', 0)
    if not 1 <= limit <= MAX_PAGE_LIMIT or offset < 0:
        raise BadRequestError(f'limit must be 1 to {MAX_PAGE_LIMIT}, and offset must not be negative')
    user_id = current_user.get_id()
    filters = {
        'archived': archived,
        'message_types': _get_message_types_param(),
        'read_by_user': _get_read_state_param(),
    }
    groups = UserTag.get_groups_for_user(user_id, limit=limit, offset=offset, **filters)
    return {
        key: _build_notifications_feed(groups),
        'pageSize': limit,
        'totalCount': UserTag.count_groups_for_user(user_id, **filters),
    }


def _get_int_param(name, default):
    value = request.args.get(name)
    if value is None:
        return default
    if not is_int(value):
        raise BadRequestError(f'{name} must be an integer')
    return int(value)


def _get_message_types_param():
    # A comma-separated list. No parameter means every type.
    value = request.args.get('messageTypes')
    if value is None:
        return None
    message_types = value.split(',')
    if set(message_types) - set(MESSAGE_TYPES):
        raise BadRequestError(f'messageTypes must be one or more of {", ".join(MESSAGE_TYPES)}')
    return message_types


def _get_read_state_param():
    value = request.args.get('readState')
    if value is None:
        return None
    if value not in READ_STATES:
        raise BadRequestError(f'readState must be one of {", ".join(READ_STATES)}')
    return READ_STATES[value]


def _build_notifications_feed(groups):
    newest_tags = [group['user_tags'][0] for group in groups]
    comment_ids = [tag.object_id for tag in newest_tags if tag.object_type == 'comment']
    note_ids = [tag.object_id for tag in newest_tags if tag.object_type == 'note']
    comments = {comment.id: comment for comment in Comment.fetch_by_ids(comment_ids)}
    parent_ids = {comment.comment_parent_id for comment in comments.values()}
    comment_parents = CommentParent.find_by_ids(parent_ids) if parent_ids else []

    notes = {note.id: note for note in Note.find_by_ids(note_ids)}
    # Each item's object is the note, appointment or eForm its tags sit in, with all of that record's comments.
    objects = get_user_tag_objects(list(notes.values()), list(comments.values()), comment_parents)
    student_sids = {sid for sid in (get_user_tag_object_sid(o) for o in objects.values()) if sid}
    students_by_sid = {student.get('sid'): student for student in get_students_by_sids(list(student_sids))} if len(student_sids) else []

    feed = []
    for group, newest_tag in zip(groups, newest_tags, strict=True):
        tag_object = objects.get((newest_tag.object_type, newest_tag.object_id))
        user_tags = [tag.to_api_json() for tag in group['user_tags']]
        feed_item = {
            'archivedByUser': group['archived_by_user'],
            # The newest tag's time, which also sets the item's place in the list.
            'createdAt': user_tags[0]['createdAt'],
            'object': tag_object,
            'readByUser': group['read_by_user'],
            'userTags': user_tags,
        }
        student_sid = get_user_tag_object_sid(tag_object)
        if (student_sid and students_by_sid.get(student_sid)):
            student = students_by_sid.get(student_sid)
            feed_item['object']['student'] = {
                'name': join_if_present(' ', [student.get('first_name'), student.get('last_name')]),
                'uid': student.get('uid'),
                'sid': student_sid,
            }
        feed.append(feed_item)
    return feed
