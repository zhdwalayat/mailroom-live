"""Sending: talk to the practice email server. Nothing here prints."""

import asyncio
import os
import time
from dataclasses import dataclass
from typing import Self, cast

import httpx

from mailroom.plan import Entry
from mailroom.subscribers import EMAIL_PATTERN

URL_SETTING = "RESEND_API_URL"
KEY_SETTING = "RESEND_API_KEY"
DEFAULT_URL = "http://localhost:4000"
DEFAULT_KEY = "re_practice"
SENDER = "onboarding@resend.dev"
START_COMMAND = "npx emulate start --service resend"  # the practice server

# The two guards: where we may send, and to whom.
LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1")
ALLOWED_RECIPIENT_DOMAINS = ("@example.com", "@resend.dev")


class RefusedError(ValueError):
    """A guard refused to send. The message is one sentence."""


class ServerError(RuntimeError):
    """The server could not be reached or gave an unusable answer."""


class NotRunningError(ServerError):
    """Nothing is listening at the server's address."""


class SendStoppedError(ServerError):
    """Sending a plan had to stop before every email was answered."""

    def __init__(self, sentence: str, answers: "list[Answer | None]") -> None:
        super().__init__(sentence)
        self.answers = answers  # one per entry; None where no answer came

    @property
    def accepted(self) -> int:
        """How many emails had been accepted before the stop."""
        return sum(bool(answer and answer.email_id) for answer in self.answers)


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

    @property
    def accepted(self) -> bool:
        """Whether the status code is one of the success codes."""
        return 200 <= self.status_code < 300

    @property
    def email_id(self) -> str | None:
        """The id of the email, if the server accepted it and gave one."""
        found = self.fields.get("id")
        return found if self.accepted and isinstance(found, str) else None

    @property
    def message(self) -> str:
        """The server's own explanation, without a closing full stop."""
        return str(self.fields.get("message") or "no message given").rstrip(".")


def recipient_allowed(recipient: str) -> bool:
    """Our recipient rule: one plain address at an allowed domain."""
    allowed = recipient.lower().endswith(ALLOWED_RECIPIENT_DOMAINS)
    return allowed and bool(EMAIL_PATTERN.fullmatch(recipient))


def refuse_unsafe(server: Server, recipient: str) -> None:
    """Raise RefusedError unless the address is local and the recipient allowed."""
    try:
        # httpx reads the address the same way when it sends.
        address = httpx.URL(server.url)
    except httpx.InvalidURL:
        address = httpx.URL("")
    if address.scheme not in ("http", "https") or address.host not in LOCAL_HOSTS:
        raise RefusedError(f"Refusing to send: {URL_SETTING} is not a localhost address.")
    if not recipient_allowed(recipient):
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


def _failure(url: httpx.URL, error: httpx.HTTPError) -> ServerError:
    """Turn a failed request into a one-sentence error."""
    if isinstance(error, httpx.ConnectError):
        return NotRunningError(
            f"The practice server is not running at {url}; "
            f'start it with "{START_COMMAND}".'
        )
    return ServerError(f"Cannot reach the server at {url}.")


def _read(response: httpx.Response) -> Answer:
    """Read the status code and fields of the server's response."""
    try:
        content: object = response.json()
    except ValueError:
        content = None
    fields = cast(dict[str, object], content) if isinstance(content, dict) else {}
    return Answer(response.status_code, fields)


def _ask(client: httpx.Client, request: httpx.Request) -> Answer:
    """Send one request, once, and read the answer. Nothing is retried."""
    try:
        response = client.send(request)
    except httpx.HTTPError as error:
        raise _failure(client.base_url, error) from None
    return _read(response)


def _email(to: str, subject: str, text: str) -> dict[str, str]:
    """Return what the server needs to send one email."""
    return {"from": SENDER, "to": to, "subject": subject, "text": text}


def post_email(client: httpx.Client, to: str, subject: str, text: str) -> Answer:
    """Ask the server to send one email."""
    email = _email(to, subject, text)
    return _ask(client, client.build_request("POST", "/emails", json=email))


def get_email(client: httpx.Client, email_id: str) -> Answer:
    """Ask the server about an email it accepted."""
    return _ask(client, client.build_request("GET", f"/emails/{email_id}"))


def send_in_turn(
    client: httpx.Client, entries: list[Entry], latency: float
) -> list[Answer]:
    """Send the entries one by one, waiting latency seconds before each request."""
    answers: list[Answer] = []
    for entry in entries:
        time.sleep(latency)
        try:
            answers.append(post_email(client, entry.to, entry.subject, entry.text))
        except ServerError as error:
            unanswered = [None] * (len(entries) - len(answers))
            raise SendStoppedError(str(error), [*answers, *unanswered]) from None
    return answers


def open_async_client(
    server: Server, transport: httpx.AsyncBaseTransport | None = None
) -> httpx.AsyncClient:
    """Like open_client, for sending several emails at once."""
    return httpx.AsyncClient(
        base_url=server.url,
        headers={"Authorization": f"Bearer {server.key}"},
        timeout=10,
        trust_env=False,
        transport=transport,
    )


async def send_at_once(
    client: httpx.AsyncClient, entries: list[Entry], latency: float, limit: int
) -> list[Answer]:
    """Send the entries with at most limit in progress, answers in the plan's order.

    Each request waits latency seconds first. Nothing is retried.
    """
    answers: list[Answer | None] = [None] * len(entries)
    slots = asyncio.Semaphore(limit)

    async def send(position: int, entry: Entry) -> None:
        async with slots:
            await asyncio.sleep(latency)
            email = _email(entry.to, entry.subject, entry.text)
            request = client.build_request("POST", "/emails", json=email)
            try:
                response = await client.send(request)
            except httpx.HTTPError as error:
                raise _failure(client.base_url, error) from None
            answers[position] = _read(response)

    try:
        async with asyncio.TaskGroup() as group:
            for position, entry in enumerate(entries):
                group.create_task(send(position, entry))
    except* ServerError as errors:
        raise SendStoppedError(str(errors.exceptions[0]), answers) from None
    return [answer for answer in answers if answer is not None]
