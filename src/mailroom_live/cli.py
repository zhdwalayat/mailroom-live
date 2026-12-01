"""The command line: read the arguments and run the matching command.

This is the only place that reads today's date. The logic in mailroom.py
receives the run date from here.
"""

import argparse
import sys
from collections.abc import Sequence
from datetime import date
from pathlib import Path

from mailroom_live import mailroom


def _run_date(value: str) -> date:
    """Turn the --run-date text into a date."""
    if not mailroom.is_date(value):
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
        text = mailroom.read_file(path)
    except (OSError, UnicodeDecodeError) as error:
        sys.exit(f"Cannot read {path}: {error}")

    problems = mailroom.check_issue(text)
    for problem in problems:
        print(problem)
    if problems:
        sys.exit(1)
    print("OK")


def main(argv: Sequence[str] | None = None) -> None:
    """Run the command given on the command line."""
    arguments = _parser().parse_args(argv)
    if arguments.command is None:
        mailroom.main()
        return
    if arguments.command == "check":
        _check_issue_file(arguments.issue_file)
        return

    run_date: date = arguments.run_date or date.today()
    if arguments.command == "next-send":
        print(f"Next send: {mailroom.next_send_date(run_date)}")
        return

    days: int = arguments.since_days
    text = mailroom.read_checked_file()
    count = len(mailroom.recent_subscribers(text, run_date, days))
    print(f"{count} subscribers joined in the last {days} days (run date {run_date}).")
