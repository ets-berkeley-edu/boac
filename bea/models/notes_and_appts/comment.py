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

from bea.models.notes_and_appts.note_comment import NoteComment


class Comment(NoteComment):
    """A comment on an appointment or eForm. These live in BOA's comments table, unlike note comments, which are notes.

    It extends NoteComment, so the page methods written for comments (which read comment_id, body and attachments) work
    with either kind.
    """

    @property
    def advisor(self):
        # The User who wrote the comment.
        return self.data.get('advisor')

    @advisor.setter
    def advisor(self, value):
        self.data['advisor'] = value

    @property
    def created_date(self):
        return self.data.get('created_date')

    @created_date.setter
    def created_date(self, value):
        self.data['created_date'] = value

    @property
    def deleted_date(self):
        return self.data.get('deleted_date')

    @deleted_date.setter
    def deleted_date(self, value):
        self.data['deleted_date'] = value

    @property
    def parent(self):
        # The Appointment or TimelineEForm the comment is on.
        return self.data.get('parent')

    @parent.setter
    def parent(self, value):
        self.data['parent'] = value

    @property
    def parent_type(self):
        # BOA's comment_parents.parent_type: 'appointment', 'course_load_eform', 'cpp_change_eform' or 'late_drop_eform'.
        return self.data.get('parent_type')

    @parent_type.setter
    def parent_type(self, value):
        self.data['parent_type'] = value

    @property
    def updated_date(self):
        return self.data.get('updated_date')

    @updated_date.setter
    def updated_date(self, value):
        self.data['updated_date'] = value
