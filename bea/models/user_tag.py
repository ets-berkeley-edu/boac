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

class UserTag(object):
    """A mention of a BOA user in a note or comment, as listed on that user's Messages page. Mirrors a user_tags row."""

    def __init__(self, data=None):
        self.data = data or {}

    @property
    def created_date(self):
        # When the tag was created. The Messages page lists tags newest first by this date.
        return self.data.get('created_date')

    @created_date.setter
    def created_date(self, value):
        self.data['created_date'] = value

    @property
    def deleted_date(self):
        # Set when the mention is removed from its note or comment, or the note or comment is deleted.
        return self.data.get('deleted_date')

    @deleted_date.setter
    def deleted_date(self, value):
        self.data['deleted_date'] = value

    @property
    def email_notification_sent(self):
        return self.data.get('email_notification_sent')

    @email_notification_sent.setter
    def email_notification_sent(self, value):
        self.data['email_notification_sent'] = value

    @property
    def id(self):
        # The user_tags row id. The Messages page groups tags by note, appointment or eForm, so its element ids don't use it.
        return self.data.get('id')

    @id.setter
    def id(self, value):
        self.data['id'] = value

    @property
    def is_archived(self):
        return self.data.get('is_archived')

    @is_archived.setter
    def is_archived(self, value):
        self.data['is_archived'] = value

    @property
    def is_read(self):
        return self.data.get('is_read')

    @is_read.setter
    def is_read(self, value):
        self.data['is_read'] = value

    @property
    def object_id(self):
        # The id of the tagged note or comment: notes.id when object_type is 'note', comments.id when it's 'comment'.
        return self.data.get('object_id')

    @object_id.setter
    def object_id(self, value):
        self.data['object_id'] = value

    @property
    def object_type(self):
        # 'note' for a note or note comment, 'comment' for an appointment or eForm comment.
        return self.data.get('object_type')

    @object_type.setter
    def object_type(self, value):
        self.data['object_type'] = value

    @property
    def tagged_object(self):
        # The Note or NoteComment whose text mentions the tagged user.
        return self.data.get('tagged_object')

    @tagged_object.setter
    def tagged_object(self, value):
        self.data['tagged_object'] = value

    @property
    def tagged_user(self):
        # The User who was tagged, and who sees the tag on their Messages page.
        return self.data.get('tagged_user')

    @tagged_user.setter
    def tagged_user(self, value):
        self.data['tagged_user'] = value

    @property
    def updated_date(self):
        return self.data.get('updated_date')

    @updated_date.setter
    def updated_date(self, value):
        self.data['updated_date'] = value
