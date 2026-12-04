"""The commands: read the command line, run a command and print the result.

This is the only module that prints and the only place that reads today's date.
The other modules receive the run date from here.
"""

import argparse
import asyncio
import csv
import math
import sys
import time
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import NoReturn

import httpx
from pydantic import ValidationError

from mailroom.checks import check_issue, check_planned_subject, find_issue_problems
from mailroom.guard import guard_problems
from mailroom.issue import Issue
from mailroom.plan import (
    Entry,
    Plan,
    UnfilledPlaceholderError,
    build_plan,
    fill_for,
)
from mailroom.report import build_report, from_json, record_of, to_json
from mailroom.send_dates import next_send_date
from mailroom.sender import (
    Answer,
    RefusedError,
    SendStoppedError,
    Server,
    ServerError,
    get_email,
    idempotency_key,
    open_async_client,
    open_client,
    post_email,
    refuse_unsafe,
    send_at_once,
    send_in_turn,
)
from mailroom.subscribers import (
    Subscriber,
    WrongColumnsError,
    check_rows,
    count_consent,
    count_emails,
    group_subscribers,
    is_date,
    joined_since,
    missing_columns,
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
SENT_FILE = Path("outbox") / "sent.json"
# A single practice email is not addressed to anyone on the list.
PRACTICE_FIRST_NAME = "there"


def read_checked_subscribers(
    today: date, path: Path | None = None
) -> list[Subscriber]:
    """Return the subscribers in the file if every row is good.

    The file is the one given, or else the one subscribers_file() names.
    Otherwise print every problem and exit with 1. A file that cannot be read,
    or has the wrong columns, stops everything with exit code 2.
    """
    path = path or subscribers_file()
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


def report(path: Path | None = None) -> None:
    """Read the subscriber file, check it and print the size of each group."""
    subscribers = read_checked_subscribers(date.today(), path)
    print(f"Checked {count_emails(subscribers)} subscribers. No problems found.")
    for group, members in group_subscribers(subscribers).items():
        print(f"- {group}: {len(members)}")
    print(f"Gave consent: {count_consent(subscribers)}")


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


def _seconds(value: str) -> float:
    """Turn the --latency text into a number of seconds."""
    try:
        seconds = float(value)
    except ValueError:
        seconds = -1.0
    if not math.isfinite(seconds) or seconds < 0:
        raise argparse.ArgumentTypeError("use a number of seconds, 0 or more")
    return seconds


def _limit(value: str) -> int:
    """Turn the --at-once text into a number of emails."""
    if not value.isdecimal() or int(value) < 1:
        raise argparse.ArgumentTypeError("use a whole number, 1 or more")
    return int(value)


def _parser() -> argparse.ArgumentParser:
    """Describe the commands and their options."""
    shared = argparse.ArgumentParser(add_help=False)
    shared.add_argument(
        "--run-date",
        type=_run_date,
        help="date to treat as today, as YYYY-MM-DD (default: today)",
    )

    listed = argparse.ArgumentParser(add_help=False)
    listed.add_argument(
        "--subscribers",
        type=Path,
        # Left out here, it keeps a value given before the command's name.
        default=argparse.SUPPRESS,
        help="the subscriber file to read",
    )

    parser = argparse.ArgumentParser(
        prog="mailroom-live",
        description="With no command, check the file and count each group.",
    )
    parser.add_argument(
        "--subscribers", type=Path, help="the subscriber file to read"
    )
    commands = parser.add_subparsers(dest="command")
    subscribers = commands.add_parser(
        "subscribers", parents=[shared, listed], help="count who joined recently"
    )
    period = subscribers.add_mutually_exclusive_group(required=True)
    period.add_argument("--since-days", type=_day_count)
    period.add_argument("--since", type=_run_date, help="a date, as YYYY-MM-DD")
    commands.add_parser("next-send", parents=[shared], help="show the next send date")
    commands.add_parser(
        "report", parents=[listed], help="report on the last send"
    )
    check = commands.add_parser("check", help="check an issue against the email rules")
    check.add_argument("issue_file", type=Path)
    importing = commands.add_parser(
        "import", parents=[shared], help="say which rows of a sign-up file are accepted"
    )
    importing.add_argument("signup_file", type=Path)
    importing.add_argument(
        "--strict", action="store_true", help="stop at the first rejected row"
    )
    send = commands.add_parser(
        "send",
        parents=[shared, listed],
        help="send an issue to the practice server",
    )
    send.add_argument("issue_file", type=Path, nargs="?")
    way = send.add_mutually_exclusive_group()
    way.add_argument(
        "--dry-run", action="store_true", help="write the plan without sending"
    )
    way.add_argument(
        "--from-plan", action="store_true", help="check and send the saved plan"
    )
    send.add_argument(
        "--latency", type=_seconds, default=0.0, help="wait before each request"
    )
    send.add_argument(
        "--at-once", type=_limit, help="send together, at most this many at a time"
    )
    one = commands.add_parser(
        "send-one", help="send one practice email to a server on this computer"
    )
    one.add_argument("issue_file", type=Path)
    one.add_argument("--to", required=True, help="the recipient's address")
    commands.add_parser(
        "guard", help="check a Claude Code tool call before it sends"
    )
    return parser


def _check_issue_file(path: Path) -> None:
    """Print every problem in an issue file and exit with 1, or print OK."""
    problems = find_issue_problems(Issue.from_text(_read_text(path)))
    for problem in problems:
        print(problem)
    if problems:
        sys.exit(1)
    print("OK")


def _import_file(path: Path, run_date: date, strict: bool) -> None:
    """Print whether each row is accepted or rejected, and why.

    Nothing is added to the subscriber list. Exit with 1 if a row is rejected.
    When strict, stop at the first rejected row.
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
            if strict:
                break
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


def _require_accepted_email(sent: Answer) -> str:
    """Return the new email's id, or say why there is none and exit with 1."""
    print(f"Status code: {sent.status_code}")
    email_id = sent.fields.get("id")
    if sent.status_code == 422:
        print(f"The server rejected the email: {sent.message}.")
    elif not sent.accepted:
        print(f"The server did not accept the email: {sent.message}.")
    elif not isinstance(email_id, str):
        print("The server did not give an id for the email.")
    else:
        return email_id
    sys.exit(1)


def _require_found_email(found: Answer, email_id: str) -> None:
    """Print the email's status, or say why it cannot be read and exit with 1."""
    if found.status_code == 404:
        print(f"The server does not know the email id {email_id}.")
    elif not found.accepted:
        print(f"Could not read the email back ({found.status_code}): {found.message}.")
    else:
        status = found.fields.get("last_event") or found.fields.get("status")
        print(f"Email status: {status or 'not given by the server'}")
        return
    sys.exit(1)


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
            key = idempotency_key(path.stem, to)
            sent = post_email(client, to, subject, text, key, _say_retry)
            email_id = _require_accepted_email(sent)
            print(f"Id: {email_id}")
            _require_found_email(get_email(client, email_id), email_id)
    except ServerError as error:
        _stop(str(error))


def _checked_plan(path: Path, run_date: date, listing: Path | None) -> Plan:
    """Check the issue and the list, then return the plan."""
    issue = _read_checked_issue(path)
    subscribers = read_checked_subscribers(run_date, listing)
    try:
        return build_plan(issue, subscribers, run_date, path.stem)
    except UnfilledPlaceholderError as error:
        print(f"No plan made: there is no value for {error}.")
        sys.exit(1)


async def _send_together(
    server: Server,
    plan: Plan,
    latency: float,
    limit: int,
    transport: httpx.AsyncBaseTransport | None,
) -> list[Answer]:
    """Send the plan with asyncio, at most limit at a time."""
    async with open_async_client(server, transport) as client:
        return await send_at_once(
            client, plan.entries, latency, limit, plan.issue, _say_retry
        )


def _saved_plan() -> Plan:
    """Read the saved plan and check its subjects again.

    Stop if it is not a plan. Print every bad subject and exit with 1.
    """
    text = _read_text(PLAN_FILE)
    try:
        plan = Plan.from_json(text)
    except ValidationError:
        _stop(f"Cannot use {PLAN_FILE.as_posix()}: it is not a send plan.")
    problems = [
        f"Entry {number}: {problem}"
        for number, entry in enumerate(plan.entries, start=1)
        for problem in check_planned_subject(entry.subject)
    ]
    for problem in problems:
        print(problem)
    if problems:
        sys.exit(1)
    return plan


def _say_retry(number: int, wait: float) -> None:
    """Print which try failed and how long until the next one."""
    print(f"Try {number} failed, waiting {wait} s")


def _save(path: Path, text: str) -> None:
    """Write a file in outbox, or stop if it cannot be saved."""
    try:
        path.parent.mkdir(exist_ok=True)
        path.write_text(text, encoding="utf-8")
    except OSError as error:
        _stop(f"Cannot write {path}: {error.strerror or 'it cannot be saved'}.")


def _save_record(entries: list[Entry], answers: Sequence[Answer | None]) -> None:
    """Write what happened to each email of the plan."""
    _save(SENT_FILE, to_json(record_of(entries, answers)))


def _send_report(listing: Path | None) -> None:
    """Print how many emails each group got in the last send, and any failures."""
    text = _read_text(SENT_FILE)
    try:
        record = from_json(text)
    except ValidationError:
        _stop(f"Cannot use {SENT_FILE}: it is not a record of a send.")
    subscribers = read_checked_subscribers(date.today(), listing)
    report_ = build_report(record, subscribers)

    print("Accepted by the server, by group:")
    for group, count in report_.by_group.items():
        print(f"- {group}: {count}")
    if not report_.failures:
        print("No failures.")
        return
    print(f"Failures: {len(report_.failures)}")
    for failure in report_.failures:
        print(f"- email {failure.number} ({failure.group}): {failure.status}")
    sys.exit(1)


def _send_plan(
    path: Path | None,
    run_date: date,
    listing: Path | None,
    latency: float,
    limit: int | None,
    transport: httpx.BaseTransport | None,
    async_transport: httpx.AsyncBaseTransport | None,
) -> None:
    """Send a whole plan to the practice server and say how long it took.

    With no issue file, the saved plan is checked and sent.
    """
    server = Server.from_environment()
    plan = _saved_plan() if path is None else _checked_plan(path, run_date, listing)
    try:
        # Every recipient passes the guards before the first email is sent.
        for entry in plan.entries:
            refuse_unsafe(server, entry.to)
    except RefusedError as error:
        _stop(str(error))

    # Written before the first email, so a send that is cut short leaves no
    # older record behind, and an unwritable outbox stops it before anything goes.
    _save_record(plan.entries, [None] * len(plan.entries))
    started = time.perf_counter()
    try:
        if limit is None:
            with open_client(server, transport) as client:
                answers = send_in_turn(
                    client, plan.entries, latency, plan.issue, _say_retry
                )
        else:
            sending = _send_together(server, plan, latency, limit, async_transport)
            answers = asyncio.run(sending)
    except SendStoppedError as error:
        _save_record(plan.entries, error.answers)
        total = len(plan.entries)
        reason = str(error).rstrip(".")
        _stop(f"{reason} (accepted before this: {error.accepted} of {total}).")
    seconds = time.perf_counter() - started
    _save_record(plan.entries, answers)

    for number, answer in enumerate(answers, start=1):
        if answer.email_id:
            print(f"{number}: accepted, id {answer.email_id}")
        else:
            print(f"{number}: not accepted ({answer.status_code}): {answer.message}")
    accepted = sum(answer.email_id is not None for answer in answers)
    how = "one at a time" if limit is None else f"at most {limit} at a time"
    total = len(plan.entries)
    print(f"Accepted {accepted} of {total} emails in {seconds:.1f} s, {how}.")
    if accepted < len(plan.entries):
        sys.exit(1)


def _plan_send(path: Path, run_date: date, listing: Path | None) -> None:
    """Check the issue and the list, then write the plan. Nothing is sent."""
    plan = _checked_plan(path, run_date, listing)
    _save(PLAN_FILE, plan.to_json())
    count = len(plan.entries)
    print(f"Dry run: wrote {count} entries to {PLAN_FILE.as_posix()}. Nothing sent.")


def _guard() -> None:
    """Exit with 2 unless the tool call on standard input may go ahead.

    A hook blocks a call only on exit code 2, so a failure here ends that way too.
    """
    try:
        problems = guard_problems(sys.stdin.buffer.read().decode("utf-8-sig"))
    except Exception:  # any other exit code would let the call through
        problems = ["Blocked: the tool call could not be checked."]
    for problem in problems:
        print(problem, file=sys.stderr)
    if problems:
        sys.exit(2)


# The commands that read the subscriber list. None is the bare "mailroom".
READS_SUBSCRIBERS = (None, "subscribers", "send", "report")


def main(
    argv: Sequence[str] | None = None,
    transport: httpx.BaseTransport | None = None,
    async_transport: httpx.AsyncBaseTransport | None = None,
) -> None:
    """Run the command given on the command line.

    Tests pass transports that stand in for the practice server.
    """
    parser = _parser()
    arguments = parser.parse_args(argv)
    listing: Path | None = arguments.subscribers
    if listing and arguments.command not in READS_SUBSCRIBERS:
        parser.error(f"the {arguments.command} command does not read subscribers")
    if arguments.command is None:
        report(listing)
        return
    if arguments.command == "guard":
        _guard()
        return
    if arguments.command == "check":
        _check_issue_file(arguments.issue_file)
        return
    if arguments.command == "report":
        _send_report(listing)
        return
    if arguments.command == "send-one":
        _send_one(arguments.issue_file, arguments.to, transport)
        return
    if arguments.command == "import":
        run_on = arguments.run_date or date.today()
        _import_file(arguments.signup_file, run_on, arguments.strict)
        return

    run_date: date = arguments.run_date or date.today()
    if arguments.command == "send":
        if arguments.from_plan and (arguments.issue_file or listing):
            parser.error("--from-plan takes no issue file and no subscriber file")
        if not arguments.from_plan and not arguments.issue_file:
            parser.error("send needs an issue file, or --from-plan")
        if arguments.dry_run:
            _plan_send(arguments.issue_file, run_date, listing)
        else:
            _send_plan(
                arguments.issue_file,
                run_date,
                listing,
                arguments.latency,
                arguments.at_once,
                transport,
                async_transport,
            )
        return
    if arguments.command == "next-send":
        _print_next_send(run_date)
        return

    # The file is checked against the real date, even for an earlier run date.
    subscribers = read_checked_subscribers(date.today(), listing)
    since: date | None = arguments.since
    if since:
        count = len(joined_since(subscribers, since, run_date))
        period = f"since {since}"
    else:
        days: int = arguments.since_days
        count = len(recent_subscribers(subscribers, run_date, days))
        period = f"in the last {days} days"
    print(f"{count} subscribers joined {period} (run date {run_date}).")
