"""The same send as sender.py, written with the official resend package.

Nothing here prints.
"""

import resend
from resend.exceptions import ResendError

from mailroom.sender import (
    SENDER,
    Answer,
    Server,
    ServerError,
    idempotency_key,
    refuse_unsafe,
)


def post_email_with_resend(
    server: Server, to: str, subject: str, text: str, issue_name: str
) -> Answer:
    """Ask the server to send one email, using the resend package.

    The same guards apply as for sender.post_email. Nothing is retried.
    """
    refuse_unsafe(server, to)
    # The package keeps its settings in module variables. Set both every time, so
    # it never falls back to its own default address, https://api.resend.com.
    resend.api_url = server.url
    resend.api_key = server.key
    email: resend.Emails.SendParams = {
        "from": SENDER,
        "to": to,
        "subject": subject,
        "text": text,
    }
    try:
        key = idempotency_key(issue_name, to)
        sent = resend.Emails.send(email, {"idempotency_key": key})
    except ResendError as error:
        # The package reports a failed connection as an error of this type.
        if error.error_type == "HttpClientError":
            raise ServerError(f"Cannot reach the server at {server.url}.") from None
        return Answer(int(error.code), {"message": error.message})
    # The package does not hand back the status code of a successful request.
    return Answer(200, {"id": sent["id"]})
