"""The commands: read the command line, run a command and print the result.

This is the only module that prints and the only place that reads today's date.
The other modules receive the run date from here.
"""

import argparse
import csv
import sys
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import NoReturn

import httpx

from mailroom.checks import check_issue
from mailroom.issue import Issue
from mailroom.plan import UnfilledPlaceholderError, build_plan, fill_for
from mailroom.sender import (
    RefusedError,
    Server,
    ServerError,
    get_email,
    open_client,
    post_email,
    refuse_unsafe,
)
from mailroom.subscribers import (
    Subscriber,
    WrongColumnsError,
    check_rows,
    count_emails,
    group_subscribers,
    is_date,
    missing_columns,
    next_send_date,
    read_file,
    read_subscribers,
    recent_subscribers,
    subscribers_file,
)


def _stop(sentence: str) -> NoReturn:
    """Stop everything: print one sentence to the error output and exit with 2."""
    print(sentence, file=sys.stderr)
    sys.exit(2)


def _read_text(path: Path) -> str:
    """Return a file's text, or stop if it cannot be read."""
    try:
        return read_file(path)
    except FileNotFoundError:
        _stop(f"Cannot read {path}: there is no such file.")
    except UnicodeDecodeError:
        _stop(f"Cannot read {path}: it is not UTF-8 text.")
    except OSError as error:
        _stop(f"Cannot read {path}: {error.strerror or 'it cannot be opened'}.")


def _stop_for_columns(path: Path, missing: str) -> NoReturn:
    """Stop because the header of a subscriber file lacks columns."""
    columns = missing.removeprefix("Missing columns: ")
    _stop(f"Cannot use {path} because it lacks these columns: {columns}.")


PLAN_FILE = Path("outbox") / "plan.json"
# A single practice email is not addressed to anyone on the list.
PRACTICE_FIRST_NAME = "there"


def read_checked_subscribers(today: date) -> list[Subscriber]:
    """Return the subscribers in the file if every row is good.

    Otherwise print every problem and exit with 1. A file that cannot be read,
    or has the wrong columns, stops everything with exit code 2.
    """
    path = subscribers_file()
    text = _read_text(path)
    try:
        result = read_subscribers(text, today)
    except WrongColumnsError as error:
        _stop_for_columns(path, str(error))
    except csv.Error:
        _stop(f"Cannot read {path}: it is not a readable CSV file.")

    if result.problems:
        print(f"Found {len(result.problems)} problem(s) in {path}:")
        for problem in result.problems:
            print(f"- {problem}")
        sys.exit(1)
    return result.subscribers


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
    importing = commands.add_parser(
        "import", parents=[shared], help="say which rows of a sign-up file are accepted"
    )
    importing.add_argument("signup_file", type=Path)
    send = commands.add_parser(
        "send", parents=[shared], help="plan a send of an issue (dry run only)"
    )
    send.add_argument("issue_file", type=Path)
    send.add_argument(
        "--dry-run", action="store_true", help="write the plan without sending"
    )
    one = commands.add_parser(
        "send-one", help="send one practice email to a server on this computer"
    )
    one.add_argument("issue_file", type=Path)
    one.add_argument("--to", required=True, help="the recipient's address")
    return parser


def _check_issue_file(path: Path) -> None:
    """Print every problem in an issue file and exit with 1, or print OK."""
    problems = check_issue(Issue.from_text(_read_text(path)))
    for problem in problems:
        print(problem)
    if problems:
        sys.exit(1)
    print("OK")


def _import_file(path: Path, run_date: date) -> None:
    """Print whether each row is accepted or rejected, and why.

    Nothing is added to the subscriber list. Exit with 1 if a row is rejected.
    """
    text = _read_text(path)
    try:
        missing = missing_columns(text)
        if missing:
            _stop_for_columns(path, missing)
        rows = check_rows(text, run_date)
    except csv.Error:
        _stop(f"Cannot read {path}: it is not a readable CSV file.")

    for row in rows:
        if row.subscriber:
            print(f"Line {row.line}: accepted")
        else:
            reasons = "; ".join(problem.message for problem in row.problems)
            print(f"Line {row.line}: rejected: {reasons}")
    if any(row.problems for row in rows):
        sys.exit(1)


def _print_next_send(run_date: date) -> None:
    """Print the next send date, or stop if the calendar has no later one."""
    try:
        send_date = next_send_date(run_date)
    except OverflowError:
        _stop(f"There is no later send date after the run date {run_date}.")
    print(f"Next send: {send_date}")


def _read_checked_issue(path: Path) -> Issue:
    """Return the issue, or print its problems and exit with 1."""
    issue = Issue.from_text(_read_text(path))
    problems = check_issue(issue)
    if problems:
        for problem in problems:
            print(problem)
        sys.exit(1)
    return issue


def _send_one(path: Path, to: str, transport: httpx.BaseTransport | None) -> None:
    """Send one email to the practice server, then ask the server about it."""
    server = Server.from_environment()
    try:
        refuse_unsafe(server, to)
    except RefusedError as error:
        _stop(str(error))
    issue = _read_checked_issue(path)
    try:
        subject, text = fill_for(issue, PRACTICE_FIRST_NAME)
    except UnfilledPlaceholderError as error:
        print(f"Nothing sent: there is no value for {error}.")
        sys.exit(1)

    try:
        with open_client(server, transport) as client:
            sent = post_email(client, to, subject, text)
            email_id = sent.fields.get("id")
            print(f"Status code: {sent.status_code}")
            if not 200 <= sent.status_code < 300 or not isinstance(email_id, str):
                print("The server did not accept the email.")
                sys.exit(1)
            print(f"Id: {email_id}")
            found = get_email(client, email_id)
    except ServerError as error:
        _stop(str(error))

    if not 200 <= found.status_code < 300:
        print(f"Could not read the email back: status code {found.status_code}.")
        sys.exit(1)
    status = found.fields.get("last_event") or found.fields.get("status")
    print(f"Email status: {status or 'not given by the server'}")


def _plan_send(path: Path, run_date: date) -> None:
    """Check the issue and the list, then write the plan. Nothing is sent."""
    issue = _read_checked_issue(path)
    subscribers = read_checked_subscribers(run_date)
    try:
        plan = build_plan(issue, subscribers, run_date)
    except UnfilledPlaceholderError as error:
        print(f"No plan written: there is no value for {error}.")
        sys.exit(1)

    try:
        PLAN_FILE.parent.mkdir(exist_ok=True)
        PLAN_FILE.write_text(plan.to_json(), encoding="utf-8")
    except OSError as error:
        _stop(f"Cannot write {PLAN_FILE}: {error.strerror or 'it cannot be saved'}.")
    count = len(plan.entries)
    print(f"Dry run: wrote {count} entries to {PLAN_FILE.as_posix()}. Nothing sent.")


def main(
    argv: Sequence[str] | None = None, transport: httpx.BaseTransport | None = None
) -> None:
    """Run the command given on the command line.

    Tests pass a transport that stands in for the practice server.
    """
    arguments = _parser().parse_args(argv)
    if arguments.command is None:
        report()
        return
    if arguments.command == "check":
        _check_issue_file(arguments.issue_file)
        return
    if arguments.command == "send-one":
        _send_one(arguments.issue_file, arguments.to, transport)
        return
    if arguments.command == "import":
        _import_file(arguments.signup_file, arguments.run_date or date.today())
        return

    run_date: date = arguments.run_date or date.today()
    if arguments.command == "send":
        if not arguments.dry_run:
            _stop("Real sending is not built yet, so add --dry-run.")
        _plan_send(arguments.issue_file, run_date)
        return
    if arguments.command == "next-send":
        _print_next_send(run_date)
        return

    days: int = arguments.since_days
    # The file is checked against the real date, even for an earlier run date.
    subscribers = read_checked_subscribers(date.today())
    count = len(recent_subscribers(subscribers, run_date, days))
    print(f"{count} subscribers joined in the last {days} days (run date {run_date}).")
