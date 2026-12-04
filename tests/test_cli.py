"""Tests for the command line."""

import asyncio
import csv
import io
import json
import sys
import time
from contextlib import suppress
from datetime import date
from pathlib import Path
from typing import Self, TypedDict, cast

import httpx
import pytest

from mailroom import commands as cli
from mailroom.subscribers import FILE_SETTING

DATA_FILE = Path(__file__).parent / "data" / "subscribers.csv"
FIRST_ISSUE = Path(__file__).parent / "data" / "issue-01.md"

# No greeting and no footer.
ISSUE_WITH_TWO_PROBLEMS = (
    "Subject: Sparkletts home delivery starts Monday\n"
    "Preview: Your first bottle arrives on Monday.\n"
    "\n"
    "Good news, {{first_name}}.\n"
    "https://sparkletts.example/delivery\n"
)


class FixedDate(date):
    """A date whose today() is always 2026-11-20."""

    @classmethod
    def today(cls) -> Self:
        return cls(2026, 11, 20)


@pytest.fixture(autouse=True)
def use_sample_data(monkeypatch: pytest.MonkeyPatch) -> None:
    """Point every test here at the made-up sample file."""
    monkeypatch.setenv(FILE_SETTING, str(DATA_FILE))


@pytest.fixture
def today_is_20_november(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make the command line see 2026-11-20 as today."""
    monkeypatch.setattr(cli, "date", FixedDate)


def test_cli_without_command_checks_the_file(
    capsys: pytest.CaptureFixture[str],
) -> None:
    cli.main([])

    assert capsys.readouterr().out.startswith("Checked 24 subscribers.")


def test_subscribers_command_counts_up_to_the_given_run_date(
    capsys: pytest.CaptureFixture[str],
) -> None:
    cli.main(["subscribers", "--since-days", "30", "--run-date", "2026-11-20"])

    assert capsys.readouterr().out == (
        "7 subscribers joined in the last 30 days (run date 2026-11-20).\n"
    )


@pytest.mark.usefixtures("today_is_20_november")
def test_subscribers_command_uses_today_without_run_date(
    capsys: pytest.CaptureFixture[str],
) -> None:
    cli.main(["subscribers", "--since-days", "30"])

    assert capsys.readouterr().out == (
        "7 subscribers joined in the last 30 days (run date 2026-11-20).\n"
    )


def test_next_send_command_uses_the_given_run_date(
    capsys: pytest.CaptureFixture[str],
) -> None:
    cli.main(["next-send", "--run-date", "2026-11-20"])

    assert capsys.readouterr().out == "Next send: 2026-12-07\n"


@pytest.mark.usefixtures("today_is_20_november")
def test_next_send_command_uses_today_without_run_date(
    capsys: pytest.CaptureFixture[str],
) -> None:
    cli.main(["next-send"])

    assert capsys.readouterr().out == "Next send: 2026-12-07\n"


def test_check_command_prints_ok_for_a_good_issue(
    capsys: pytest.CaptureFixture[str],
) -> None:
    cli.main(["check", str(FIRST_ISSUE)])

    assert capsys.readouterr().out == "OK\n"


def test_check_command_prints_each_problem_on_its_own_line(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    issue = tmp_path / "issue.md"
    issue.write_text(ISSUE_WITH_TWO_PROBLEMS, encoding="utf-8")

    with pytest.raises(SystemExit):
        cli.main(["check", str(issue)])

    assert len(capsys.readouterr().out.splitlines()) == 2


def test_check_command_exits_with_code_1_for_problems(tmp_path: Path) -> None:
    issue = tmp_path / "issue.md"
    issue.write_text(ISSUE_WITH_TWO_PROBLEMS, encoding="utf-8")

    with pytest.raises(SystemExit) as stopped:
        cli.main(["check", str(issue)])

    assert stopped.value.code == 1


# Importing the new sign-ups. The predictions were made by the project owner.

SIGNUPS_FILE = Path(__file__).parent / "data" / "new-signups.csv"


class SignupDay(date):
    """A date whose today() is always 2026-12-03."""

    @classmethod
    def today(cls) -> Self:
        return cls(2026, 12, 3)


@pytest.fixture
def signup_report(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> list[str]:
    """Return what "import" prints for the new sign-ups on 2026-12-03."""
    monkeypatch.setattr(cli, "date", SignupDay)
    with suppress(SystemExit):
        cli.main(["import", str(SIGNUPS_FILE)])
    return capsys.readouterr().out.splitlines()


def report_for_line(report: list[str], line: int) -> str:
    """Return the report about one line of the file, or "" if there is none."""
    return next((text for text in report if text.startswith(f"Line {line}:")), "")


def test_import_reports_every_row(signup_report: list[str]) -> None:
    assert len(signup_report) == 8


def test_import_accepts_maria(signup_report: list[str]) -> None:
    assert report_for_line(signup_report, 2) == "Line 2: accepted"


def test_import_rejects_sara_for_the_email_domain(signup_report: list[str]) -> None:
    text = report_for_line(signup_report, 7)

    assert "rejected" in text
    assert "@example.com" in text


def test_import_rejects_tom_for_joining_after_the_given_run_date(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with suppress(SystemExit):
        cli.main(["import", str(SIGNUPS_FILE), "--run-date", "2026-12-03"])

    text = report_for_line(capsys.readouterr().out.splitlines(), 8)
    assert "rejected" in text
    assert "after today" in text


def test_import_accepts_ines(signup_report: list[str]) -> None:
    assert report_for_line(signup_report, 9) == "Line 9: accepted"


def test_import_rejects_omar_for_the_email(signup_report: list[str]) -> None:
    text = report_for_line(signup_report, 3)

    assert "rejected" in text
    assert "email" in text


def test_import_rejects_lena_for_the_consent(signup_report: list[str]) -> None:
    text = report_for_line(signup_report, 4)

    assert "rejected" in text
    assert "consent" in text


def test_import_rejects_kofi_for_the_group(signup_report: list[str]) -> None:
    text = report_for_line(signup_report, 5)

    assert "rejected" in text
    assert "group" in text


def test_import_rejects_hana_for_the_date(signup_report: list[str]) -> None:
    text = report_for_line(signup_report, 6)

    assert "rejected" in text
    assert "YYYY-MM-DD" in text


def test_import_rejects_tom_for_a_future_date(signup_report: list[str]) -> None:
    text = report_for_line(signup_report, 8)

    assert "rejected" in text
    assert "after today" in text


def test_import_exits_with_code_1_when_rows_are_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(cli, "date", SignupDay)

    with pytest.raises(SystemExit) as stopped:
        cli.main(["import", str(SIGNUPS_FILE)])

    assert stopped.value.code == 1


def test_cli_rejects_run_date_not_in_calendar() -> None:
    with pytest.raises(SystemExit) as stopped:
        cli.main(["next-send", "--run-date", "2026-02-30"])

    assert stopped.value.code == 2


def test_cli_rejects_run_date_without_dashes() -> None:
    with pytest.raises(SystemExit) as stopped:
        cli.main(["next-send", "--run-date", "20261120"])

    assert stopped.value.code == 2


# Bad data is reported. A missing file or wrong columns stop with exit code 2.


def run_on(
    file: Path, monkeypatch: pytest.MonkeyPatch
) -> pytest.ExceptionInfo[SystemExit]:
    """Run the program on a subscriber file on 2026-12-03, expecting it to stop."""
    monkeypatch.setenv(FILE_SETTING, str(file))
    monkeypatch.setattr(cli, "date", SignupDay)
    with pytest.raises(SystemExit) as stopped:
        cli.main([])
    return stopped


def wrong_columns_file(folder: Path) -> Path:
    """Write a subscriber file whose header lacks the email column."""
    path = folder / "wrong.csv"
    path.write_text("first_name,last_name,group,joined_on,consent\n", "utf-8")
    return path


def test_cli_prints_every_problem_in_a_subscriber_file(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    run_on(SIGNUPS_FILE, monkeypatch)

    lines = capsys.readouterr().out.splitlines()
    assert len([line for line in lines if line.startswith("- Line ")]) == 6


def test_cli_exits_with_code_1_for_bad_rows(monkeypatch: pytest.MonkeyPatch) -> None:
    assert run_on(SIGNUPS_FILE, monkeypatch).value.code == 1


def test_cli_exits_with_code_2_without_a_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    assert run_on(tmp_path / "none.csv", monkeypatch).value.code == 2


def test_cli_explains_a_missing_file_in_one_sentence(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    run_on(tmp_path / "none.csv", monkeypatch)

    error = capsys.readouterr().err.splitlines()
    assert len(error) == 1
    assert error[0].startswith("Cannot read")
    assert error[0].endswith(".")


def test_cli_exits_with_code_2_for_wrong_columns(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    assert run_on(wrong_columns_file(tmp_path), monkeypatch).value.code == 2


def test_cli_explains_wrong_columns_in_one_sentence(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    run_on(wrong_columns_file(tmp_path), monkeypatch)

    error = capsys.readouterr().err.splitlines()
    assert len(error) == 1
    assert "email" in error[0]
    assert error[0].endswith(".")


def test_next_send_exits_with_code_2_when_there_is_no_later_date() -> None:
    with pytest.raises(SystemExit) as stopped:
        cli.main(["next-send", "--run-date", "9999-12-01"])

    assert stopped.value.code == 2


def test_next_send_explains_in_one_sentence_that_there_is_no_later_date(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit):
        cli.main(["next-send", "--run-date", "9999-12-01"])

    error = capsys.readouterr().err.splitlines()
    assert len(error) == 1
    assert "no later send date" in error[0]
    assert error[0].endswith(".")


# The send dry run. The cases and their answers were chosen by the project owner.


class Entry(TypedDict):
    to: str
    subject: str
    text: str


class PlanFile(TypedDict):
    run_date: str
    entries: list[Entry]


def dry_run(issue: Path) -> None:
    """Plan a send of the issue for 2026-12-07 without sending it."""
    cli.main(["send", str(issue), "--dry-run", "--run-date", "2026-12-07"])


@pytest.fixture
def first_issue_plan(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> PlanFile:
    """Return the plan written for the first issue, in a temporary folder."""
    monkeypatch.chdir(tmp_path)
    dry_run(FIRST_ISSUE)
    written = (tmp_path / "outbox" / "plan.json").read_text(encoding="utf-8")
    return cast(PlanFile, json.loads(written))


def test_send_dry_run_plans_24_entries(first_issue_plan: PlanFile) -> None:
    assert len(first_issue_plan["entries"]) == 24


def test_send_dry_run_addresses_the_first_entry_to_ayesha(
    first_issue_plan: PlanFile,
) -> None:
    assert first_issue_plan["entries"][0]["to"] == "ayesha.khan@example.com"


def test_send_dry_run_greets_the_first_entry_by_name(
    first_issue_plan: PlanFile,
) -> None:
    assert "Hi Ayesha" in first_issue_plan["entries"][0]["text"]


def test_send_dry_run_fills_in_the_sparkletts_company_address(
    first_issue_plan: PlanFile,
) -> None:
    address = "3-National Park Road, Chaklala Cantt, Rawalpindi, Punjab"

    assert address in first_issue_plan["entries"][0]["text"]


def test_send_writes_no_plan_when_the_issue_fails_the_check(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    issue = tmp_path / "issue.md"
    issue.write_text(ISSUE_WITH_TWO_PROBLEMS, encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    with pytest.raises(SystemExit) as stopped:
        dry_run(issue)

    assert stopped.value.code == 1
    assert not (tmp_path / "outbox" / "plan.json").exists()


# Sending one email. A fake server stands in, so no real server is needed.


class PracticeServer:
    """Remember each request and answer like the practice server."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []

    def answer(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if request.method == "POST":
            return httpx.Response(200, json={"id": "email-1"})
        return httpx.Response(200, json={"id": "email-1", "last_event": "delivered"})


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch) -> PracticeServer:
    """A fake server, with no address or key set in the environment."""
    monkeypatch.delenv("RESEND_API_URL", raising=False)
    monkeypatch.delenv("RESEND_API_KEY", raising=False)
    return PracticeServer()


def send_one(server: PracticeServer, to: str = "delivered@resend.dev") -> None:
    transport = httpx.MockTransport(server.answer)
    cli.main(["send-one", str(FIRST_ISSUE), "--to", to], transport)


def test_send_one_posts_to_emails_on_the_default_address(
    server: PracticeServer,
) -> None:
    send_one(server)

    first = server.requests[0]
    assert (first.method, str(first.url)) == ("POST", "http://localhost:4000/emails")


def test_send_one_sends_the_practice_key_as_a_bearer_header(
    server: PracticeServer,
) -> None:
    send_one(server)

    assert server.requests[0].headers["Authorization"] == "Bearer re_practice"


def test_send_one_sends_sender_recipient_subject_and_text(
    server: PracticeServer,
) -> None:
    send_one(server)

    body = json.loads(server.requests[0].content)
    assert sorted(body) == ["from", "subject", "text", "to"]
    assert body["from"] == "onboarding@resend.dev"
    assert body["to"] == "delivered@resend.dev"
    assert body["subject"] == "Sparkletts home delivery starts Monday"
    assert "{{" not in body["text"]


def test_send_one_takes_the_address_and_key_from_the_environment(
    server: PracticeServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RESEND_API_URL", "http://localhost:5055")
    monkeypatch.setenv("RESEND_API_KEY", "re_other_practice")

    send_one(server)

    first = server.requests[0]
    assert str(first.url) == "http://localhost:5055/emails"
    assert first.headers["Authorization"] == "Bearer re_other_practice"


@pytest.mark.parametrize(
    "address", ["https://api.resend.com", "http://localhost.example.com:4000"]
)
def test_send_one_refuses_an_address_that_is_not_localhost(
    address: str, server: PracticeServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RESEND_API_URL", address)

    with pytest.raises(SystemExit) as stopped:
        send_one(server)

    assert stopped.value.code == 2
    assert server.requests == []


def test_send_one_refuses_a_recipient_at_another_domain(
    server: PracticeServer,
) -> None:
    with pytest.raises(SystemExit) as stopped:
        send_one(server, "someone@gmail.com")

    assert stopped.value.code == 2
    assert server.requests == []


def test_send_one_allows_a_recipient_at_example_com(server: PracticeServer) -> None:
    send_one(server, "someone@example.com")

    assert json.loads(server.requests[0].content)["to"] == "someone@example.com"


def test_send_one_prints_the_status_code_and_id(
    server: PracticeServer, capsys: pytest.CaptureFixture[str]
) -> None:
    send_one(server)

    output = capsys.readouterr().out
    assert "200" in output
    assert "email-1" in output


def test_send_one_gets_the_email_back_and_prints_its_status(
    server: PracticeServer, capsys: pytest.CaptureFixture[str]
) -> None:
    send_one(server)

    second = server.requests[1]
    assert (second.method, second.url.path) == ("GET", "/emails/email-1")
    assert "delivered" in capsys.readouterr().out


def test_send_one_explains_a_server_that_is_not_running_in_one_sentence(
    server: PracticeServer, capsys: pytest.CaptureFixture[str]
) -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    arguments = ["send-one", str(FIRST_ISSUE), "--to", "delivered@resend.dev"]
    with pytest.raises(SystemExit) as stopped:
        cli.main(arguments, httpx.MockTransport(refuse))

    assert stopped.value.code == 2
    assert len(capsys.readouterr().err.splitlines()) == 1


# Each answer from the server is handled on purpose.


def run_send_one(handler: httpx.MockTransport) -> None:
    cli.main(["send-one", str(FIRST_ISSUE), "--to", "delivered@resend.dev"], handler)


class RejectingServer(PracticeServer):
    """Refuse every email with a 422, as for a missing subject."""

    def answer(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return httpx.Response(422, json={"message": "Missing required field: subject"})


class ForgetfulServer(PracticeServer):
    """Accept an email, then answer 404 when asked about it."""

    def answer(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if request.method == "POST":
            return httpx.Response(200, json={"id": "email-1"})
        return httpx.Response(404, json={"message": "Email not found"})


def not_running(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("connection refused", request=request)


@pytest.mark.usefixtures("server")
def test_send_one_shows_the_servers_message_for_a_422(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit):
        run_send_one(httpx.MockTransport(RejectingServer().answer))

    assert "Missing required field: subject" in capsys.readouterr().out


@pytest.mark.usefixtures("server")
def test_send_one_never_retries_a_422() -> None:
    rejecting = RejectingServer()

    with pytest.raises(SystemExit):
        run_send_one(httpx.MockTransport(rejecting.answer))

    assert len(rejecting.requests) == 1


@pytest.mark.usefixtures("server")
def test_send_one_says_the_id_is_unknown_for_a_404(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit):
        run_send_one(httpx.MockTransport(ForgetfulServer().answer))

    assert "does not know the email id email-1" in capsys.readouterr().out


@pytest.mark.usefixtures("server")
def test_send_one_says_the_practice_server_is_not_running(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit):
        run_send_one(httpx.MockTransport(not_running))

    assert "practice server is not running" in capsys.readouterr().err


@pytest.mark.usefixtures("server")
def test_send_one_says_how_to_start_the_practice_server(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit):
        run_send_one(httpx.MockTransport(not_running))

    assert "npx emulate start --service resend" in capsys.readouterr().err


# Sending the whole plan with a limit on how many run at once.


def sample_emails() -> list[str]:
    """The sample subscribers' addresses, in the file's order."""
    with DATA_FILE.open(encoding="utf-8", newline="") as file:
        return [row["email"] for row in csv.DictReader(file)]


class SlowServer:
    """Answer slowly, and out of order, while counting the requests in progress."""

    def __init__(self) -> None:
        self.running = 0
        self.most = 0
        self.finished: list[str] = []

    async def answer(self, request: httpx.Request) -> httpx.Response:
        to = str(json.loads(request.content)["to"])
        self.running += 1
        self.most = max(self.most, self.running)
        # Within each five, a later subscriber is answered sooner.
        await asyncio.sleep(0.005 * (5 - sample_emails().index(to) % 5))
        self.running -= 1
        self.finished.append(to)
        return httpx.Response(200, json={"id": f"id-for-{to}"})


@pytest.fixture
def slow_server(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> SlowServer:
    """Send the first issue to a slow fake server, at most five at a time."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("RESEND_API_URL", raising=False)
    monkeypatch.delenv("RESEND_API_KEY", raising=False)
    server = SlowServer()
    arguments = ["send", str(FIRST_ISSUE), "--run-date", "2026-12-07"]
    cli.main(
        [*arguments, "--at-once", "5"],
        async_transport=httpx.MockTransport(server.answer),
    )
    return server


def test_send_at_once_keeps_the_results_in_plan_order(
    # capsys comes first, so it is recording while slow_server sends.
    capsys: pytest.CaptureFixture[str],
    slow_server: SlowServer,
) -> None:
    output = capsys.readouterr().out.splitlines()
    printed = [line.split("id-for-")[1] for line in output if "id-for-" in line]

    assert slow_server.finished != sample_emails()  # the answers came out of order
    assert printed == sample_emails()


def test_send_at_once_never_runs_more_than_five(slow_server: SlowServer) -> None:
    assert len(slow_server.finished) == 24
    assert slow_server.most <= 5


# The report on what a send did. The case was chosen by the project owner.


@pytest.fixture
def report_after_a_full_send(
    server: PracticeServer,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> str:
    """Send to all 24 sample subscribers, then return what "report" prints."""
    monkeypatch.chdir(tmp_path)
    arguments = ["send", str(FIRST_ISSUE), "--run-date", "2026-12-07"]
    cli.main(arguments, httpx.MockTransport(server.answer))
    capsys.readouterr()  # keep only what the report prints
    cli.main(["report"])
    return capsys.readouterr().out


def test_report_counts_8_emails_in_each_group(report_after_a_full_send: str) -> None:
    lines = report_after_a_full_send.splitlines()

    assert "- daily-drinkers: 8" in lines
    assert "- gift-buyers: 8" in lines
    assert "- water-curious: 8" in lines


def test_report_shows_no_failures_after_a_good_send(
    report_after_a_full_send: str,
) -> None:
    assert "No failures." in report_after_a_full_send.splitlines()


# The guard for a Claude Code hook. The first three cases and their answers were
# chosen by the project owner; the others follow from what was asked for.


def guard(monkeypatch: pytest.MonkeyPatch, call: object) -> None:
    """Run "guard" with the tool call as JSON on standard input."""
    data = io.BytesIO(json.dumps(call).encode("utf-8"))
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(data, encoding="utf-8"))
    cli.main(["guard"])


def refused(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    call: object,
) -> str:
    """Return what "guard" writes to standard error when it exits with 2."""
    with pytest.raises(SystemExit) as stopped:
        guard(monkeypatch, call)
    assert stopped.value.code == 2
    return capsys.readouterr().err


def email_call(tool: str = "send-email", **email: object) -> dict[str, object]:
    """A call of a sending tool, to delivered@resend.dev unless told otherwise."""
    return {"tool_name": tool, "tool_input": {"to": "delivered@resend.dev", **email}}


def test_guard_blocks_a_recipient_at_gmail_with_a_reason(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    reason = refused(monkeypatch, capsys, email_call(to=["sara.ali@gmail.com"]))

    assert "sara.ali@gmail.com" in reason


def test_guard_allows_delivered_at_resend_dev(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    guard(monkeypatch, email_call(to=["delivered@resend.dev"]))

    assert capsys.readouterr().err == ""


def test_guard_allows_another_tool(monkeypatch: pytest.MonkeyPatch) -> None:
    guard(monkeypatch, {"tool_name": "Bash", "tool_input": {"command": "dir"}})


@pytest.mark.parametrize("field", ["cc", "bcc"])
def test_guard_checks_copy_addresses(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    field: str,
) -> None:
    call = email_call("send-email", **{field: ["sara.ali@gmail.com"]})

    assert field in refused(monkeypatch, capsys, call)


def test_guard_checks_every_email_of_a_batch(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    emails = [{"to": ["delivered@resend.dev"]}, {"to": ["sara.ali@gmail.com"]}]
    call = {"tool_name": "send-batch-emails", "tool_input": {"emails": emails}}

    assert "sara.ali@gmail.com" in refused(monkeypatch, capsys, call)


def test_guard_knows_a_tool_named_with_its_server(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    call = email_call("mcp__resend__send-email", to=["sara.ali@gmail.com"])

    assert "sara.ali@gmail.com" in refused(monkeypatch, capsys, call)


def test_guard_blocks_a_sending_call_it_cannot_read(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    call: dict[str, object] = {"tool_name": "send-email", "tool_input": {}}

    assert "Blocked send-email" in refused(monkeypatch, capsys, call)


# The --subscribers option, for every command that reads the subscriber list.


@pytest.fixture
def setting_names_no_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Point the environment at a file that is not there."""
    monkeypatch.setenv(FILE_SETTING, str(tmp_path / "missing.csv"))


@pytest.mark.usefixtures("setting_names_no_file")
def test_cli_without_command_reads_the_given_subscriber_file(
    capsys: pytest.CaptureFixture[str],
) -> None:
    cli.main(["--subscribers", str(DATA_FILE)])

    assert capsys.readouterr().out.startswith("Checked 24 subscribers.")


@pytest.mark.usefixtures("setting_names_no_file")
def test_subscribers_command_reads_the_given_subscriber_file(
    capsys: pytest.CaptureFixture[str],
) -> None:
    arguments = ["subscribers", "--since-days", "30", "--run-date", "2026-11-20"]

    cli.main([*arguments, "--subscribers", str(DATA_FILE)])

    assert capsys.readouterr().out.startswith("7 subscribers joined")


@pytest.mark.usefixtures("setting_names_no_file")
def test_send_reads_the_given_subscriber_file(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    monkeypatch.chdir(tmp_path)
    arguments = ["send", str(FIRST_ISSUE), "--run-date", "2026-12-07", "--dry-run"]

    cli.main([*arguments, "--subscribers", str(DATA_FILE)])

    assert "wrote 24 entries" in capsys.readouterr().out


def test_report_reads_the_given_subscriber_file(
    report_after_a_full_send: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    monkeypatch.setenv(FILE_SETTING, str(tmp_path / "missing.csv"))

    cli.main(["report", "--subscribers", str(DATA_FILE)])

    assert "- gift-buyers: 8" in capsys.readouterr().out.splitlines()


def test_cli_refuses_subscribers_for_a_command_that_reads_none(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as stopped:
        cli.main(["--subscribers", str(DATA_FILE), "check", str(FIRST_ISSUE)])

    assert stopped.value.code == 2
    assert "does not read subscribers" in capsys.readouterr().err


# Retries and idempotency keys. The cases follow step 18 of the lab: retry only
# no connection, a timeout, a 429 or a 5xx, at most three tries, growing waits.

Failure = int | type[httpx.TransportError]


class FlakyServer(PracticeServer):
    """Fail the first sends in the given ways, then answer like the server."""

    def __init__(self, *failures: Failure) -> None:
        super().__init__()
        self.failures = list(failures)

    def answer(self, request: httpx.Request) -> httpx.Response:
        if request.method != "POST" or not self.failures:
            return super().answer(request)
        self.requests.append(request)
        failure = self.failures.pop(0)
        if isinstance(failure, int):
            return httpx.Response(failure, json={"message": "refused"})
        raise failure("no answer", request=request)


def posts(server: PracticeServer) -> list[httpx.Request]:
    """The requests that asked the server to send an email."""
    return [request for request in server.requests if request.method == "POST"]


def keys(server: PracticeServer) -> list[str]:
    """The idempotency key of each send, in the order the server got them."""
    return [request.headers["Idempotency-Key"] for request in posts(server)]


@pytest.fixture
def waits(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Record the waits instead of waiting."""
    recorded: list[float] = []
    monkeypatch.setattr(time, "sleep", recorded.append)
    return recorded


def send_whole_plan(server: PracticeServer, *options: str) -> None:
    arguments = ["send", str(FIRST_ISSUE), "--run-date", "2026-12-07", *options]
    transport = httpx.MockTransport(server.answer)
    cli.main(arguments, transport, async_transport=transport)


@pytest.mark.parametrize(
    "failure",
    [429, 500, 503, httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout],
)
@pytest.mark.usefixtures("server", "waits")
def test_send_one_retries_what_can_succeed_later(failure: Failure) -> None:
    flaky = FlakyServer(failure)

    send_one(flaky)

    assert len(posts(flaky)) == 2


@pytest.mark.usefixtures("server", "waits")
def test_send_one_tries_at_most_three_times() -> None:
    flaky = FlakyServer(500, 500, 500, 500)

    with pytest.raises(SystemExit):
        send_one(flaky)

    assert len(posts(flaky)) == 3


@pytest.mark.usefixtures("server")
def test_send_one_waits_longer_before_each_retry(waits: list[float]) -> None:
    send_one(FlakyServer(500, 500))

    assert len(waits) == 2
    assert 0 < waits[0] < waits[1]


@pytest.mark.parametrize("status", [400, 401, 403, 404, 409])
@pytest.mark.usefixtures("server", "waits")
def test_send_one_does_not_retry_another_4xx(status: int) -> None:
    flaky = FlakyServer(status)

    with pytest.raises(SystemExit):
        send_one(flaky)

    assert len(posts(flaky)) == 1


@pytest.mark.usefixtures("server", "waits")
def test_every_try_of_an_email_has_the_same_idempotency_key() -> None:
    flaky = FlakyServer(500)

    send_one(flaky)

    first, second = keys(flaky)
    assert first == second != ""


def test_the_same_issue_and_recipient_get_the_same_key(
    server: PracticeServer,
) -> None:
    send_one(server)
    send_one(server)

    first, second = keys(server)
    assert first == second


def test_another_issue_gets_another_key(
    server: PracticeServer, tmp_path: Path
) -> None:
    other = tmp_path / "issue-02.md"
    other.write_text(FIRST_ISSUE.read_text(encoding="utf-8"), encoding="utf-8")

    send_one(server)
    arguments = ["send-one", str(other), "--to", "delivered@resend.dev"]
    cli.main(arguments, httpx.MockTransport(server.answer))

    first, second = keys(server)
    assert first != second


def test_each_recipient_of_a_send_gets_their_own_key(
    server: PracticeServer, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)

    send_whole_plan(server)

    assert len(set(keys(server))) == 24


@pytest.mark.parametrize("options", [(), ("--at-once", "5")])
@pytest.mark.usefixtures("server")
def test_send_retries_an_email_of_the_plan(
    options: tuple[str, ...],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    monkeypatch.chdir(tmp_path)
    flaky = FlakyServer(500)

    send_whole_plan(flaky, *options)

    assert len(posts(flaky)) == 25
    assert "Accepted 24 of 24" in capsys.readouterr().out


# The Modify changes of the lab. The project owner approved each expected answer.

ISSUE_WITH_A_LONG_PREVIEW = (
    "Subject: Sparkletts home delivery starts Monday\n"
    f"Preview: {'x' * 91}\n"
    "\n"
    "Hi {{first_name}},\n"
    "\n"
    "[Start my delivery](https://sparkletts.example/delivery)\n"
    "\n"
    "{{company_address}} - Unsubscribe: {{unsubscribe_url}}\n"
)


def test_cli_without_command_counts_who_gave_consent(
    capsys: pytest.CaptureFixture[str],
) -> None:
    cli.main([])

    assert "Gave consent: 24" in capsys.readouterr().out.splitlines()


def test_subscribers_command_counts_who_joined_since_a_date(
    capsys: pytest.CaptureFixture[str],
) -> None:
    cli.main(["subscribers", "--since", "2026-10-01", "--run-date", "2026-11-20"])

    assert capsys.readouterr().out == (
        "12 subscribers joined since 2026-10-01 (run date 2026-11-20).\n"
    )


def test_subscribers_since_counts_someone_who_joined_on_that_date(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    listing = tmp_path / "list.csv"
    listing.write_text(
        "first_name,last_name,email,group,joined_on,consent\n"
        "Sam,Lee,sam.lee@example.com,water-curious,2026-10-21,waitlist form\n",
        encoding="utf-8",
    )
    arguments = ["subscribers", "--since", "2026-10-21", "--run-date", "2026-11-20"]

    cli.main([*arguments, "--subscribers", str(listing)])

    assert capsys.readouterr().out.startswith("1 subscribers joined since 2026-10-21")


def test_check_command_shows_the_line_of_a_long_preview(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    issue = tmp_path / "issue.md"
    issue.write_text(ISSUE_WITH_A_LONG_PREVIEW, encoding="utf-8")

    with pytest.raises(SystemExit):
        cli.main(["check", str(issue)])

    assert capsys.readouterr().out == (
        "Line 2: Preview is too long: 91 characters, limit 90\n"
    )


def test_check_command_gives_no_line_for_something_missing(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    issue = tmp_path / "issue.md"
    text = ISSUE_WITH_A_LONG_PREVIEW.replace("x" * 91, "Your first bottle.")
    issue.write_text(text.replace("Hi {{", "Dear {{"), encoding="utf-8")

    with pytest.raises(SystemExit):
        cli.main(["check", str(issue)])

    assert capsys.readouterr().out == (
        'Greeting is missing: no body line starts with "Hi "\n'
    )


def test_import_strict_stops_at_the_first_rejected_row(
    capsys: pytest.CaptureFixture[str],
) -> None:
    signups = Path(__file__).parent / "data" / "new-signups.csv"

    with pytest.raises(SystemExit) as stopped:
        cli.main(["import", str(signups), "--run-date", "2026-11-20", "--strict"])

    assert stopped.value.code == 1
    assert capsys.readouterr().out == (
        "Line 2: accepted\nLine 3: rejected: email is empty or not valid\n"
    )


@pytest.mark.usefixtures("server", "waits")
def test_send_from_plan_stops_at_an_edited_subject_that_is_too_long(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    monkeypatch.chdir(tmp_path)
    dry_run(FIRST_ISSUE)
    plan_file = tmp_path / "outbox" / "plan.json"
    plan = cast(PlanFile, json.loads(plan_file.read_text(encoding="utf-8")))
    plan["entries"][0]["subject"] = "x" * 60
    plan_file.write_text(json.dumps(plan), encoding="utf-8")
    capsys.readouterr()
    practice = PracticeServer()

    with pytest.raises(SystemExit) as stopped:
        cli.main(["send", "--from-plan"], httpx.MockTransport(practice.answer))

    assert stopped.value.code == 1
    assert capsys.readouterr().out == (
        "Entry 1: Subject is too long: 60 characters, limit 50\n"
    )
    assert posts(practice) == []


@pytest.mark.usefixtures("server", "waits")
def test_send_from_an_unedited_plan_sends_like_a_normal_send(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    normal, planned = PracticeServer(), PracticeServer()
    send_whole_plan(normal)
    dry_run(FIRST_ISSUE)

    cli.main(["send", "--from-plan"], httpx.MockTransport(planned.answer))

    assert len(posts(planned)) == 24
    assert keys(planned) == keys(normal)
    assert [post.content for post in posts(planned)] == [
        post.content for post in posts(normal)
    ]


@pytest.mark.usefixtures("server", "waits")
def test_send_one_shows_each_retry_and_its_wait(
    capsys: pytest.CaptureFixture[str],
) -> None:
    send_one(FlakyServer(500, 500))

    lines = capsys.readouterr().out.splitlines()
    assert "Try 1 failed, waiting 0.5 s" in lines
    assert "Try 2 failed, waiting 1.0 s" in lines
