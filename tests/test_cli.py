"""Tests for the command line."""

from datetime import date
from pathlib import Path
from typing import Self

import pytest

from mailroom import commands as cli
from mailroom.subscribers import FILE_SETTING

DATA_FILE = Path(__file__).parent / "data" / "subscribers.csv"
FIRST_ISSUE = Path(__file__).parent.parent / "issues" / "issue-01.md"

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


def test_cli_rejects_run_date_not_in_calendar() -> None:
    with pytest.raises(SystemExit) as stopped:
        cli.main(["next-send", "--run-date", "2026-02-30"])

    assert stopped.value.code == 2


def test_cli_rejects_run_date_without_dashes() -> None:
    with pytest.raises(SystemExit) as stopped:
        cli.main(["next-send", "--run-date", "20261120"])

    assert stopped.value.code == 2
