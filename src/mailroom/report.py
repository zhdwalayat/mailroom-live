"""The record of a send, and the report on it. Nothing here prints."""

from collections.abc import Sequence
from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict, TypeAdapter

from mailroom.plan import Entry
from mailroom.sender import Answer
from mailroom.subscribers import Subscriber

ACCEPTED = "accepted"
NOT_CONFIRMED = "failed: not confirmed"  # no answer: it may or may not have gone
NOT_LISTED = "not on the list"


class SentEmail(BaseModel):
    """One line of the record: what happened to one email."""

    model_config = ConfigDict(frozen=True)

    id: str | None
    recipient: str
    status: str


_RECORD = TypeAdapter(list[SentEmail])


@dataclass(frozen=True)
class Failure:
    """An email the server did not accept, by its number in the record."""

    number: int
    group: str
    status: str


@dataclass(frozen=True)
class Report:
    """How many emails each group got, and what failed."""

    by_group: dict[str, int]
    failures: list[Failure]


def record_of(
    entries: list[Entry], answers: Sequence[Answer | None]
) -> list[SentEmail]:
    """Pair each entry of the plan with the server's answer, if there was one."""
    record: list[SentEmail] = []
    for entry, answer in zip(entries, answers, strict=True):
        if answer is None:
            email_id, status = None, NOT_CONFIRMED
        elif answer.email_id:
            email_id, status = answer.email_id, ACCEPTED
        else:
            email_id, status = None, f"failed: {answer.status_code} {answer.message}"
        record.append(SentEmail(id=email_id, recipient=entry.to, status=status))
    return record


def to_json(record: list[SentEmail]) -> str:
    """Return the record as the text of a JSON file."""
    return _RECORD.dump_json(record, indent=2).decode("utf-8") + "\n"


def from_json(text: str) -> list[SentEmail]:
    """Read a record through the model. Bad content raises ValidationError."""
    return _RECORD.validate_json(text)


def build_report(record: list[SentEmail], subscribers: list[Subscriber]) -> Report:
    """Count the accepted emails in each group and collect the failures."""
    group_of = {person.email.lower(): person.group for person in subscribers}
    by_group: dict[str, int] = {name: 0 for name in sorted(set(group_of.values()))}
    failures: list[Failure] = []
    for number, email in enumerate(record, start=1):
        group = group_of.get(email.recipient.lower(), NOT_LISTED)
        if email.status == ACCEPTED:
            by_group[group] = by_group.get(group, 0) + 1
        else:
            failures.append(Failure(number, group, email.status))
    return Report(by_group, failures)
