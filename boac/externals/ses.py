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

import re
from email.utils import formataddr

from flask import current_app as app

from boac.externals.aws import get_session

"""Client code to send email through Amazon SES."""

# A deliberately loose check that the test recipient is an address and not a typo; SES rejects what it can't deliver.
VALID_ADDRESS_PATTERN = re.compile(r'^[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+$')


def send_email(recipient_address, subject, html_body, text_body):
    """Send one message and return True, or return False, sending nothing, when there is no address to send to.

    In test mode the message goes to EMAIL_TEST_RECIPIENT_ADDRESS, whoever recipient_address is, and both addresses are
    logged. With no usable test address nothing is sent, but the call still returns True: the caller treats the message
    as delivered, so a test run exercises everything but SES. Raises botocore's ClientError if SES rejects the message,
    e.g. when it is throttled or the sender is not verified.
    """
    if app.config['EMAIL_TEST_MODE']:
        to_address = _test_recipient_address()
        # The one place BOA logs an email address, so that a test run shows who each message was meant for.
        outcome = 'Sending to the test recipient.' if to_address else 'Not sending.'
        app.logger.info(f'Email test mode: recipient_address={recipient_address}, _test_recipient_address={to_address}. {outcome}')
        if not to_address:
            return True
    else:
        to_address = recipient_address
        if not to_address:
            return False
    client = _get_client()
    client.send_email(
        Source=formataddr((app.config['EMAIL_SENDER_NAME'], app.config['EMAIL_SENDER_ADDRESS'])),
        Destination={'ToAddresses': [to_address]},
        Message={
            'Subject': {'Data': subject, 'Charset': 'UTF-8'},
            'Body': {
                'Text': {'Data': text_body, 'Charset': 'UTF-8'},
                'Html': {'Data': html_body, 'Charset': 'UTF-8'},
            },
        },
    )
    return True


def _test_recipient_address():
    address = (app.config['EMAIL_TEST_RECIPIENT_ADDRESS'] or '').strip()
    if address and not VALID_ADDRESS_PATTERN.match(address):
        app.logger.warning('EMAIL_TEST_RECIPIENT_ADDRESS is not a valid email address, so no email will be sent.')
        return None
    return address or None


def _get_client():
    session = get_session()
    return session.client('ses', region_name=app.config['AWS_REGION'])
