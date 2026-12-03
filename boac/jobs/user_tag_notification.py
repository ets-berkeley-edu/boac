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

# The recurring job that emails people who have been tagged in a note or comment. It runs from the scheduler loop in
# boac/lib/background.py. A tag's email_notification_sent flag is what keeps a person from being told twice.

from html import escape

from flask import current_app as app

from boac.externals import ses
from boac.lib.background import bg_execute
from boac.lib.berkeley import BERKELEY_DEPT_CODE_TO_NAME
from boac.merged.calnet import get_calnet_user_for_uid
from boac.models.authorized_user import AuthorizedUser
from boac.models.comment import Comment
from boac.models.note import Note
from boac.models.user_tag import UserTag

# The most notifications one run sends; a larger backlog continues on the next run.
MAX_NOTIFICATIONS_PER_RUN = 500


def run_user_tag_notifications():
    """Entry point for the scheduler loop."""
    # The advisory lock keeps two app processes from sending the same notification at once.
    bg_execute(method=send_pending_user_tag_notifications, thread_name='send_user_tag_notifications')


def send_pending_user_tag_notifications(db_session=None):
    """Send one email per tag that has not been announced yet, and return how many were sent, skipped and failed.

    In email test mode without a test recipient address nothing really goes out, yet each tag counts as sent and is marked
    so, which lets a test run work through the whole job.
    """
    counts = {'sent': 0, 'skipped': 0, 'failed': 0}
    user_tags = UserTag.get_without_email_notification(limit=MAX_NOTIFICATIONS_PER_RUN)
    for user_tag in user_tags:
        # Log ids and counts only: never the person's name, email address or the note text.
        try:
            message = _compose_message(user_tag)
            if not message:
                counts['skipped'] += 1
                continue
            if not ses.send_email(**message):
                app.logger.warning(f'No email address to send the notification for user tag {user_tag.id} to')
                counts['skipped'] += 1
                continue
            user_tag.mark_email_notification_sent()
            counts['sent'] += 1
        except Exception:
            # One failed tag, such as an SES throttle, must not hold back the rest. It stays unsent and is retried next run.
            app.logger.exception(f'Failed to send notification for user tag {user_tag.id}')
            counts['failed'] += 1
    if user_tags:
        app.logger.info(f'User tag notifications: {counts["sent"]} sent, {counts["skipped"]} skipped, {counts["failed"]} failed.')
    return counts


def compose_notification(recipient_first_name, author_name, author_role, author_dept_codes):
    """Return the subject, HTML body and plain-text body of a tag notification."""
    author = _single_line(author_name)
    author_description = ', '.join(filter(None, [_single_line(author_role), *_dept_names(author_dept_codes)]))
    author_with_description = f'{author} ({author_description})' if author_description else author
    greeting = f'Hello, {_single_line(recipient_first_name)}.' if recipient_first_name else 'Hello.'
    boa_url = app.config['BOA_URL']
    support_email = app.config['BOAC_SUPPORT_EMAIL']
    tagged_you = 'has tagged you in a Berkeley Online Advising (BOA) note. To read the note, visit'
    footer = 'This message was sent by BOA. Problem? Question? Suggestion? Email'
    text_body = (
        f'{greeting}\n\n'
        f'{author_with_description} {tagged_you} {boa_url} for details.\n\n'
        f'{footer} {support_email}.\n'
    )
    # Names come from the people who wrote the note, so they are escaped before they go into HTML.
    html_body = (
        '<html><body>'
        f'<p>{escape(greeting)}</p>'
        f'<p>{escape(author_with_description)} {tagged_you} <a href="{escape(boa_url)}">{escape(boa_url)}</a> for details.</p>'
        '<p style="color: #666666; font-size: 12px; font-style: italic;">'
        f'{footer} <a href="mailto:{escape(support_email)}" style="color: #666666;">{escape(support_email)}</a>.</p>'
        '</body></html>'
    )
    return {
        'subject': f'New BOA message from {author}.',
        'html_body': html_body,
        'text_body': text_body,
    }


def _compose_message(user_tag):
    """Return the arguments for ses.send_email, or None when this tag should not be announced by email."""
    recipient = AuthorizedUser.find_by_id(user_tag.user_id)
    # A deleted or disabled user can't use BOA, so there is nothing to point them to.
    if not recipient or recipient.disabled_at:
        return None
    author = _find_object(user_tag)
    if not author:
        return None
    calnet_user = get_calnet_user_for_uid(app, recipient.uid)
    return {
        # None when CalNet has no address. In test mode the message goes to the test address anyway.
        'recipient_address': calnet_user.get('email') or calnet_user.get('campusEmail'),
        **compose_notification(
            recipient_first_name=calnet_user.get('firstName'),
            author_name=author.author_name,
            author_role=author.author_role,
            author_dept_codes=author.author_dept_codes,
        ),
    }


def _find_object(user_tag):
    # Only a note or comment that still exists is worth announcing.
    model = Note if user_tag.object_type == 'note' else Comment
    return model.find_by_id(user_tag.object_id)


def _dept_names(dept_codes):
    return [BERKELEY_DEPT_CODE_TO_NAME.get(code, code) for code in (dept_codes or []) if code]


def _single_line(value):
    # Collapses line breaks and runs of spaces, so a name can't break the subject line or the layout.
    return ' '.join(str(value or '').split())
