"""Subscribers and dates: read the subscriber list, check it and count from it."""

import csv
import io
import os
import re
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

FILE_SETTING = "MAILROOM_SUBSCRIBERS_FILE"
DEFAULT_FILE = Path("data") / "subscribers.csv"
COLUMNS = ("first_name", "last_name", "email", "group", "joined_on", "consent")
KNOWN_GROUPS = ("daily-drinkers", "gift-buyers", "tea-curious")

EMAIL_PATTERN = re.compile(r"[^@\s,]+@[^@\s,]+\.[^@\s,]+")
DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}")


@dataclass(frozen=True)
class Subscriber:
    """One person on the subscriber list."""

    first_name: str
    last_name: str
    email: str
    group: str
    joined_on: date
    consent: str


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


def parse_subscribers(text: str) -> list[Subscriber]:
    """Make a Subscriber from each row of the CSV text.

    Use this on text in which find_problems found no mistakes.
    """
    return [
        Subscriber(
            first_name=row["first_name"],
            last_name=row["last_name"],
            email=row["email"],
            group=row["group"].strip(),
            joined_on=date.fromisoformat(row["joined_on"]),
            consent=row["consent"],
        )
        for row in csv.DictReader(io.StringIO(text))
    ]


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


def find_problems(text: str, today: date) -> list[str]:
    """Return a description of each mistake in the CSV text.

    A join date after the given day counts as a mistake. The descriptions give
    line numbers and never include subscriber details.
    """
    reader = csv.reader(io.StringIO(text))
    header = next(reader, list[str]())
    missing = [column for column in COLUMNS if column not in header]
    if missing:
        return [f"Missing columns: {', '.join(missing)}"]

    problems: list[str] = []
    first_lines: dict[str, int] = {}
    for values in reader:
        if not values:  # blank line
            continue
        line = reader.line_num
        if len(values) != len(header):
            problems.append(
                f"Line {line}: expected {len(header)} values, found {len(values)}"
            )
            continue

        row = dict(zip(header, values))
        email = row["email"]
        if not EMAIL_PATTERN.fullmatch(email):
            problems.append(f"Line {line}: email is empty or not valid")
        elif email.lower() in first_lines:
            first = first_lines[email.lower()]
            problems.append(f"Line {line}: email repeats line {first}")
        else:
            first_lines[email.lower()] = line

        group = row["group"].strip()
        if not group:
            problems.append(f"Line {line}: group is empty")
        elif group not in KNOWN_GROUPS:
            problems.append(f"Line {line}: unknown group")
        if not is_date(row["joined_on"]):
            problems.append(f"Line {line}: joined_on is not a YYYY-MM-DD date")
        elif date.fromisoformat(row["joined_on"]) > today:
            problems.append(f"Line {line}: joined_on is after today")
        if not row["consent"].strip():
            problems.append(f"Line {line}: consent is empty")

    return problems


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


def next_send_date(run_date: date) -> date:
    """Return the first Monday of the month after the run date's month."""
    # 32 days after the 1st of a month always falls in the next month.
    next_month = (run_date.replace(day=1) + timedelta(days=32)).replace(day=1)
    # weekday() numbers Monday as 0.
    return next_month + timedelta(days=-next_month.weekday() % 7)
