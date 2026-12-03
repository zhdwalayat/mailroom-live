"""Read the subscriber list, check it for mistakes and report the result."""

import csv
import io
import os
import re
import sys
from datetime import date, timedelta
from pathlib import Path

FILE_SETTING = "MAILROOM_SUBSCRIBERS_FILE"
DEFAULT_FILE = Path("data") / "subscribers.csv"
COLUMNS = ("first_name", "last_name", "email", "group", "joined_on", "consent")

EMAIL_PATTERN = re.compile(r"[^@\s,]+@[^@\s,]+\.[^@\s,]+")
DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}")

# The email rules are described in docs/email-rules.md.
SUBJECT_LIMIT = 50  # the longest subject allowed, in characters
PREVIEW_LIMIT = 90  # the longest preview allowed, in characters
LINK_PATTERN = re.compile(r"https?://", re.IGNORECASE)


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


def extract_emails(text: str) -> list[str]:
    """Return the non-empty email addresses from the CSV text."""
    reader = csv.DictReader(io.StringIO(text))
    return [row["email"] for row in reader if row["email"]]


def count_emails(text: str) -> int:
    """Return the number of non-empty email addresses in the CSV text."""
    return len(extract_emails(text))


def is_date(value: str) -> bool:
    """Return True if the value is a real date written as YYYY-MM-DD."""
    if not DATE_PATTERN.fullmatch(value):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def find_problems(text: str) -> list[str]:
    """Return a description of each mistake in the CSV text.

    The descriptions give line numbers and never include subscriber details.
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

        if not row["group"].strip():
            problems.append(f"Line {line}: group is empty")
        if not is_date(row["joined_on"]):
            problems.append(f"Line {line}: joined_on is not a YYYY-MM-DD date")
        if not row["consent"].strip():
            problems.append(f"Line {line}: consent is empty")

    return problems


def group_subscribers(text: str) -> dict[str, list[dict[str, str]]]:
    """Return the subscribers in each group, with the groups in name order.

    Use this on text in which find_problems found no mistakes.
    """
    groups: dict[str, list[dict[str, str]]] = {}
    for row in csv.DictReader(io.StringIO(text)):
        groups.setdefault(row["group"].strip(), []).append(row)
    return dict(sorted(groups.items()))


def recent_subscribers(text: str, run_date: date, days: int) -> list[dict[str, str]]:
    """Return who joined in the given number of days up to the run date.

    The run date counts, and so does the date that many days before it.
    Use this on text in which find_problems found no mistakes.
    """
    return [
        row
        for row in csv.DictReader(io.StringIO(text))
        if 0 <= (run_date - date.fromisoformat(row["joined_on"])).days <= days
    ]


def next_send_date(run_date: date) -> date:
    """Return the first Monday of the month after the run date's month."""
    # 32 days after the 1st of a month always falls in the next month.
    next_month = (run_date.replace(day=1) + timedelta(days=32)).replace(day=1)
    # weekday() numbers Monday as 0.
    return next_month + timedelta(days=-next_month.weekday() % 7)


def _check_header(issue_text: str, name: str, limit: int) -> list[str]:
    """Return the problems with the "Subject:" or "Preview:" line.

    The value is the text after the name on the first line that starts with it.
    Spaces around the value are not counted.
    """
    prefix = f"{name}:"
    for line in issue_text.splitlines():
        if line.startswith(prefix):
            value = line.removeprefix(prefix).strip()
            break
    else:
        return [f"{name} line is missing"]

    if not value:
        return [f"{name} is empty"]
    if len(value) > limit:
        return [f"{name} is too long: {len(value)} characters, limit {limit}"]
    return []


def check_subject(issue_text: str) -> list[str]:
    """Return the problems with an issue's subject, empty when it is fine."""
    return _check_header(issue_text, "Subject", SUBJECT_LIMIT)


def _body_lines(issue_text: str) -> list[str]:
    """Return the issue's lines without its subject and preview lines."""
    lines = issue_text.splitlines()
    for prefix in ("Subject:", "Preview:"):
        for index, line in enumerate(lines):
            if line.startswith(prefix):
                del lines[index]
                break
    return lines


def check_issue(issue_text: str) -> list[str]:
    """Return every problem in an issue, empty when it is fine."""
    problems = check_subject(issue_text)
    problems += _check_header(issue_text, "Preview", PREVIEW_LIMIT)

    lines = _body_lines(issue_text)
    body = "\n".join(lines)
    if "{{first_name}}" not in body:
        problems.append("Body does not contain {{first_name}}")
    links = len(LINK_PATTERN.findall(body))
    if links != 1:
        problems.append(f"Body needs exactly one link, found {links}")
    if not any(line.startswith("Hi ") for line in lines):
        problems.append('Greeting is missing: no body line starts with "Hi "')
    if "{{company_address}}" not in body or "{{unsubscribe_url}}" not in body:
        problems.append(
            "Footer needs both {{company_address}} and {{unsubscribe_url}}"
        )
    return problems


def read_checked_file() -> str:
    """Return the subscriber file text after checking it.

    If the file cannot be read or has mistakes, report that and stop.
    """
    path = subscribers_file()
    try:
        text = read_file(path)
    except (OSError, UnicodeDecodeError) as error:
        sys.exit(f"Cannot read {path}: {error}")

    problems = find_problems(text)
    if problems:
        print(f"Found {len(problems)} problem(s) in {path}:")
        for problem in problems:
            print(f"- {problem}")
        sys.exit(1)
    return text


def main() -> None:
    """Read the subscriber file, check it and print the size of each group."""
    text = read_checked_file()
    print(f"Checked {count_emails(text)} subscribers. No problems found.")
    for group, members in group_subscribers(text).items():
        print(f"- {group}: {len(members)}")
