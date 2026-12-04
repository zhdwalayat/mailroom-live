"""Subscribers: read the subscriber list, check it and count from it."""

import csv
import io
import os
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Literal, get_args

from pydantic import (
    BaseModel,
    ConfigDict,
    ValidationError,
    field_validator,
)
from pydantic_core import PydanticCustomError

FILE_SETTING = "MAILROOM_SUBSCRIBERS_FILE"
DEFAULT_FILE = Path("data") / "subscribers.csv"
COLUMNS = ("first_name", "last_name", "email", "group", "joined_on", "consent")
Group = Literal["daily-drinkers", "gift-buyers", "water-curious"]
KNOWN_GROUPS: tuple[str, ...] = get_args(Group)
EMAIL_DOMAIN = "@example.com"  # our rule: addresses must end with this

EMAIL_PATTERN = re.compile(r"[^@\s,]+@[^@\s,]+\.[^@\s,]+")
DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}")


class Subscriber(BaseModel):
    """One person on the subscriber list.

    Data from outside becomes a Subscriber only if it has this shape. Rules
    that depend on the run date or on our own choices are in check_our_rules.
    """

    model_config = ConfigDict(frozen=True)

    first_name: str
    last_name: str
    email: str
    group: Group
    joined_on: date
    consent: str

    @property
    def full_name(self) -> str:
        """The first and last name together."""
        return f"{self.first_name} {self.last_name}".strip()

    @field_validator("email")
    @classmethod
    def _email_address(cls, value: str) -> str:
        if not EMAIL_PATTERN.fullmatch(value):
            raise PydanticCustomError("email", "email is empty or not valid")
        return value

    @field_validator("group", mode="before")
    @classmethod
    def _known_group(cls, value: object) -> object:
        group = value.strip() if isinstance(value, str) else value
        if group == "":
            raise PydanticCustomError("group_empty", "group is empty")
        if group not in KNOWN_GROUPS:
            raise PydanticCustomError("group_unknown", "unknown group")
        return group

    @field_validator("joined_on", mode="before")
    @classmethod
    def _real_date(cls, value: object) -> date:
        if isinstance(value, str) and is_date(value):
            value = date.fromisoformat(value)
        if not isinstance(value, date):
            raise PydanticCustomError(
                "date_format", "joined_on is not a YYYY-MM-DD date"
            )
        return value

    @field_validator("consent")
    @classmethod
    def _consent_given(cls, value: str) -> str:
        if not value.strip():
            raise PydanticCustomError("consent", "consent is empty")
        return value


@dataclass(frozen=True)
class Problem:
    """One mistake: the line, the field (None for a whole row) and what is wrong.

    The message never includes subscriber details.
    """

    line: int
    field: str | None
    message: str

    def __str__(self) -> str:
        return f"Line {self.line}: {self.message}"


@dataclass(frozen=True)
class CheckedRow:
    """The result of checking one row: a subscriber, or the problems with it."""

    line: int
    subscriber: Subscriber | None
    problems: list[Problem]


@dataclass(frozen=True)
class SubscriberList:
    """The good subscribers in a file, and every problem found."""

    subscribers: list[Subscriber]
    problems: list[Problem]


class WrongColumnsError(ValueError):
    """The file's header lacks columns, so none of its rows can be read."""


def subscribers_file() -> Path:
    """Return the subscriber file location.

    The MAILROOM_SUBSCRIBERS_FILE environment variable sets it. Without that,
    it is data/subscribers.csv inside the folder the program is run from.
    """
    return Path(os.environ.get(FILE_SETTING) or DEFAULT_FILE)


def read_file(path: Path | None = None) -> str:
    """Return the whole subscriber file as text."""
    if path is None:
        path = subscribers_file()
    # "utf-8-sig" also handles the hidden marker Excel can add to CSV files.
    return path.read_text(encoding="utf-8-sig")


def parse_subscribers(text: str, today: date) -> list[Subscriber]:
    """Return a Subscriber for each row of the CSV text.

    Use this on text in which find_problems found no mistakes. A rejected row
    raises ValueError.
    """
    people: list[Subscriber] = []
    for row in check_rows(text, today):
        if row.subscriber is None:
            raise ValueError("; ".join(str(problem) for problem in row.problems))
        people.append(row.subscriber)
    return people


def extract_emails(subscribers: list[Subscriber]) -> list[str]:
    """Return the subscribers' non-empty email addresses."""
    return [person.email for person in subscribers if person.email]


def count_emails(subscribers: list[Subscriber]) -> int:
    """Return the number of subscribers with an email address."""
    return len(extract_emails(subscribers))


def is_date(value: str) -> bool:
    """Return True if the value is a real date written as YYYY-MM-DD."""
    if not DATE_PATTERN.fullmatch(value):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def _email_rules(email: str) -> list[str]:
    """Return our own reasons against an email address."""
    if email.lower().endswith(EMAIL_DOMAIN):
        return []
    return [f"email is not at {EMAIL_DOMAIN}"]


def _join_date_rules(joined_on: date, run_date: date) -> list[str]:
    """Return our own reasons against a join date."""
    if joined_on <= run_date:
        return []
    return ["joined_on is after today"]


def check_our_rules(person: Subscriber, run_date: date) -> list[str]:
    """Return our own reasons against a subscriber the model accepted.

    The run date is the date treated as today.
    """
    return _email_rules(person.email) + _join_date_rules(person.joined_on, run_date)


def missing_columns(text: str) -> str | None:
    """Return a description of the columns the header lacks, or None."""
    header = next(csv.reader(io.StringIO(text)), list[str]())
    missing = [column for column in COLUMNS if column not in header]
    if missing:
        return f"Missing columns: {', '.join(missing)}"
    return None


def check_rows(text: str, today: date) -> list[CheckedRow]:
    """Check each row with the Subscriber model and with our own rules.

    Every problem in a row is reported: our rules also run on each field the
    model accepted, and a repeated email address counts. today is the run date.
    Use this on text for which missing_columns returned None.
    """
    reader = csv.reader(io.StringIO(text))
    header = next(reader, list[str]())
    results: list[CheckedRow] = []
    first_lines: dict[str, int] = {}
    for values in reader:
        if not values:  # blank line
            continue
        line = reader.line_num
        if len(values) != len(header):
            message = f"expected {len(header)} values, found {len(values)}"
            results.append(CheckedRow(line, None, [Problem(line, None, message)]))
            continue

        row = dict(zip(header, values))
        person: Subscriber | None = None
        found: list[tuple[str, str]] = []  # (field, message)
        try:
            person = Subscriber.model_validate(row)
        except ValidationError as error:
            found = [(str(item["loc"][0]), item["msg"]) for item in error.errors()]
        refused = {field for field, _ in found}

        email = row["email"]
        if "email" not in refused:
            found += [("email", message) for message in _email_rules(email)]
        if "joined_on" not in refused:
            joined_on = date.fromisoformat(row["joined_on"])
            reasons = _join_date_rules(joined_on, today)
            found += [("joined_on", message) for message in reasons]
        if EMAIL_PATTERN.fullmatch(email):
            first = first_lines.setdefault(email.lower(), line)
            if first != line:
                found.insert(0, ("email", f"email repeats line {first}"))

        found.sort(key=lambda item: COLUMNS.index(item[0]))
        problems = [Problem(line, field, message) for field, message in found]
        results.append(CheckedRow(line, None if problems else person, problems))
    return results


def read_subscribers(text: str, today: date) -> SubscriberList:
    """Return the good subscribers in the CSV text, and every problem.

    Raise WrongColumnsError if the header lacks columns.
    """
    missing = missing_columns(text)
    if missing:
        raise WrongColumnsError(missing)
    rows = check_rows(text, today)
    return SubscriberList(
        subscribers=[row.subscriber for row in rows if row.subscriber],
        problems=[problem for row in rows for problem in row.problems],
    )


def find_problems(text: str, today: date) -> list[str]:
    """Return a description of each mistake in the CSV text.

    Our own rules treat today as the run date. The descriptions give line
    numbers and never include subscriber details.
    """
    try:
        result = read_subscribers(text, today)
    except WrongColumnsError as error:
        return [str(error)]
    return [str(problem) for problem in result.problems]


def count_consent(subscribers: list[Subscriber]) -> int:
    """Return the number of subscribers who gave consent."""
    return sum(bool(person.consent.strip()) for person in subscribers)


def joined_since(
    subscribers: list[Subscriber], since: date, run_date: date
) -> list[Subscriber]:
    """Return who joined from the since date up to the run date, both included."""
    return [person for person in subscribers if since <= person.joined_on <= run_date]


def group_subscribers(subscribers: list[Subscriber]) -> dict[str, list[Subscriber]]:
    """Return the subscribers in each group, with the groups in name order."""
    groups: dict[str, list[Subscriber]] = {}
    for person in subscribers:
        groups.setdefault(person.group, []).append(person)
    return dict(sorted(groups.items()))


def recent_subscribers(
    subscribers: list[Subscriber], run_date: date, days: int
) -> list[Subscriber]:
    """Return who joined in the given number of days up to the run date.

    The run date counts, and so does the date that many days before it.
    """
    return [
        person
        for person in subscribers
        if 0 <= (run_date - person.joined_on).days <= days
    ]
