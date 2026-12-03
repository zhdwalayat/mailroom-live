"""The commands: read the command line, run a command and print the result.

This is the only module that prints and the only place that reads today's date.
The other modules receive the run date from here.
"""

import argparse
import sys
from collections.abc import Sequence
from datetime import date
from pathlib import Path

from mailroom.checks import check_issue
from mailroom.issue import Issue
from mailroom.subscribers import (
    Subscriber,
    count_emails,
    find_problems,
    group_subscribers,
    is_date,
    next_send_date,
    parse_subscribers,
    read_file,
    recent_subscribers,
    subscribers_file,
)


def read_checked_subscribers(today: date) -> list[Subscriber]:
    """Return the subscribers in the file after checking it.

    If the file cannot be read or has mistakes, report that and stop.
    """
    path = subscribers_file()
    try:
        text = read_file(path)
    except (OSError, UnicodeDecodeError) as error:
        sys.exit(f"Cannot read {path}: {error}")

    problems = find_problems(text, today)
    if problems:
        print(f"Found {len(problems)} problem(s) in {path}:")
        for problem in problems:
            print(f"- {problem}")
        sys.exit(1)
    return parse_subscribers(text)


def report() -> None:
    """Read the subscriber file, check it and print the size of each group."""
    subscribers = read_checked_subscribers(date.today())
    print(f"Checked {count_emails(subscribers)} subscribers. No problems found.")
    for group, members in group_subscribers(subscribers).items():
        print(f"- {group}: {len(members)}")


def _run_date(value: str) -> date:
    """Turn the --run-date text into a date."""
    if not is_date(value):
        raise argparse.ArgumentTypeError("use a real date written as YYYY-MM-DD")
    return date.fromisoformat(value)


def _day_count(value: str) -> int:
    """Turn the --since-days text into a number."""
    if not value.isdecimal():
        raise argparse.ArgumentTypeError("use a whole number, 0 or more")
    return int(value)


def _parser() -> argparse.ArgumentParser:
    """Describe the commands and their options."""
    shared = argparse.ArgumentParser(add_help=False)
    shared.add_argument(
        "--run-date",
        type=_run_date,
        help="date to treat as today, as YYYY-MM-DD (default: today)",
    )

    parser = argparse.ArgumentParser(
        prog="mailroom-live",
        description="With no command, check the file and count each group.",
    )
    commands = parser.add_subparsers(dest="command")
    subscribers = commands.add_parser(
        "subscribers", parents=[shared], help="count who joined recently"
    )
    subscribers.add_argument("--since-days", type=_day_count, required=True)
    commands.add_parser("next-send", parents=[shared], help="show the next send date")
    check = commands.add_parser("check", help="check an issue against the email rules")
    check.add_argument("issue_file", type=Path)
    return parser


def _check_issue_file(path: Path) -> None:
    """Print every problem in an issue file and exit with 1, or print OK."""
    try:
        text = read_file(path)
    except (OSError, UnicodeDecodeError) as error:
        sys.exit(f"Cannot read {path}: {error}")

    problems = check_issue(Issue.from_text(text))
    for problem in problems:
        print(problem)
    if problems:
        sys.exit(1)
    print("OK")


def main(argv: Sequence[str] | None = None) -> None:
    """Run the command given on the command line."""
    arguments = _parser().parse_args(argv)
    if arguments.command is None:
        report()
        return
    if arguments.command == "check":
        _check_issue_file(arguments.issue_file)
        return

    run_date: date = arguments.run_date or date.today()
    if arguments.command == "next-send":
        print(f"Next send: {next_send_date(run_date)}")
        return

    days: int = arguments.since_days
    # The file is checked against the real date, even for an earlier run date.
    subscribers = read_checked_subscribers(date.today())
    count = len(recent_subscribers(subscribers, run_date, days))
    print(f"{count} subscribers joined in the last {days} days (run date {run_date}).")
