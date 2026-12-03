"""Sending: talk to the practice email server. Nothing here prints."""

import os
from dataclasses import dataclass
from typing import Self, cast

import httpx

from mailroom.subscribers import EMAIL_PATTERN

URL_SETTING = "RESEND_API_URL"
KEY_SETTING = "RESEND_API_KEY"
DEFAULT_URL = "http://localhost:4000"
DEFAULT_KEY = "re_practice"
SENDER = "onboarding@resend.dev"

# The two guards: where we may send, and to whom.
LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1")
ALLOWED_RECIPIENT_DOMAINS = ("@example.com", "@resend.dev")


class RefusedError(ValueError):
    """A guard refused to send. The message is one sentence."""


class ServerError(RuntimeError):
    """The server could not be reached or gave an unusable answer."""


@dataclass(frozen=True)
class Server:
    """Where to send, and the key to send with."""

    url: str
    key: str

    @classmethod
    def from_environment(cls) -> Self:
        """Read the address and key from the environment, or use the defaults."""
        return cls(
            url=os.environ.get(URL_SETTING) or DEFAULT_URL,
            key=os.environ.get(KEY_SETTING) or DEFAULT_KEY,
        )


@dataclass(frozen=True)
class Answer:
    """What the server said: its status code and the fields it returned."""

    status_code: int
    fields: dict[str, object]


def refuse_unsafe(server: Server, recipient: str) -> None:
    """Raise RefusedError unless the address is local and the recipient allowed."""
    try:
        # httpx reads the address the same way when it sends.
        address = httpx.URL(server.url)
    except httpx.InvalidURL:
        address = httpx.URL("")
    if address.scheme not in ("http", "https") or address.host not in LOCAL_HOSTS:
        raise RefusedError(f"Refusing to send: {URL_SETTING} is not a localhost address.")
    allowed = recipient.lower().endswith(ALLOWED_RECIPIENT_DOMAINS)
    if not allowed or not EMAIL_PATTERN.fullmatch(recipient):
        domains = " or ".join(ALLOWED_RECIPIENT_DOMAINS)
        raise RefusedError(f"Refusing to send: the recipient must be at {domains}.")


def open_client(
    server: Server, transport: httpx.BaseTransport | None = None
) -> httpx.Client:
    """Return a client for the server. Tests pass a transport that stands in."""
    return httpx.Client(
        base_url=server.url,
        headers={"Authorization": f"Bearer {server.key}"},
        timeout=10,
        # Ignore proxy settings, so a request to localhost stays on this computer.
        trust_env=False,
        transport=transport,
    )


def _ask(client: httpx.Client, request: httpx.Request) -> Answer:
    """Send one request and read the answer."""
    try:
        response = client.send(request)
    except httpx.HTTPError:
        raise ServerError(f"Cannot reach the server at {client.base_url}.") from None
    try:
        content: object = response.json()
    except ValueError:
        content = None
    fields = cast(dict[str, object], content) if isinstance(content, dict) else {}
    return Answer(response.status_code, fields)


def post_email(client: httpx.Client, to: str, subject: str, text: str) -> Answer:
    """Ask the server to send one email."""
    email = {"from": SENDER, "to": to, "subject": subject, "text": text}
    return _ask(client, client.build_request("POST", "/emails", json=email))


def get_email(client: httpx.Client, email_id: str) -> Answer:
    """Ask the server about an email it accepted."""
    return _ask(client, client.build_request("GET", f"/emails/{email_id}"))
