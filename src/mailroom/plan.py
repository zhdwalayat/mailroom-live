"""The send plan: who would get which text. Nothing here sends or prints."""

import json
import re
from dataclasses import asdict, dataclass
from datetime import date
from typing import Self

from pydantic import TypeAdapter

from mailroom.issue import Issue
from mailroom.subscribers import Subscriber

# The offer and the delivery areas are marked samples: replace them before any
# real send.
PLACEHOLDER_VALUES = {
    "{{company_address}}": "3-National Park Road, Chaklala Cantt, Rawalpindi, Punjab",
    "{{unsubscribe_url}}": "https://sparkletts.example/unsubscribe",
    "{{offer}}": "[sample offer]",
    "{{delivery_areas}}": "[sample areas]",
}
PLACEHOLDER_PATTERN = re.compile(r"\{\{[^{}]*\}\}")


class UnfilledPlaceholderError(ValueError):
    """The issue has placeholders that nothing fills."""


@dataclass(frozen=True)
class Entry:
    """One email that would be sent."""

    to: str
    subject: str
    text: str


@dataclass(frozen=True)
class Plan:
    """Everything that would be sent on the run date."""

    issue: str  # the issue's name, part of every idempotency key
    run_date: date
    entries: list[Entry]

    @classmethod
    def from_json(cls, text: str) -> Self:
        """Read a saved plan through a model. Raise ValidationError if it is not one."""
        return TypeAdapter(cls).validate_json(text)

    def to_json(self) -> str:
        """Return the plan as the text of a JSON file."""
        content = {
            "issue": self.issue,
            "run_date": self.run_date.isoformat(),
            "entries": [asdict(entry) for entry in self.entries],
        }
        return json.dumps(content, indent=2, ensure_ascii=False) + "\n"


def fill_for(issue: Issue, first_name: str) -> tuple[str, str]:
    """Return the subject and text for one person, with every placeholder filled.

    Raise UnfilledPlaceholderError if a placeholder has no value.
    """
    filled = issue.personalize(first_name).fill(PLACEHOLDER_VALUES)
    subject = filled.subject or ""
    text = filled.body.strip()
    left = sorted(set(PLACEHOLDER_PATTERN.findall(f"{subject}\n{text}")))
    if left:
        raise UnfilledPlaceholderError(", ".join(left))
    return subject, text


def build_plan(
    issue: Issue, subscribers: list[Subscriber], run_date: date, issue_name: str
) -> Plan:
    """Return one entry per subscriber, with every placeholder filled.

    Raise UnfilledPlaceholderError if a placeholder has no value.
    """
    entries: list[Entry] = []
    for person in subscribers:
        subject, text = fill_for(issue, person.first_name)
        entries.append(Entry(to=person.email, subject=subject, text=text))
    return Plan(issue=issue_name, run_date=run_date, entries=entries)
