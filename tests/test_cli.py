"""Tests for the command line."""

from datetime import date
from pathlib import Path
from typing import Self

import pytest

from mailroom_live import cli
from mailroom_live.mailroom import FILE_SETTING

DATA_FILE = Path(__file__).parent / "data" / "subscribers.csv"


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


def test_cli_rejects_run_date_not_in_calendar() -> None:
    with pytest.raises(SystemExit) as stopped:
        cli.main(["next-send", "--run-date", "2026-02-30"])

    assert stopped.value.code == 2


def test_cli_rejects_run_date_without_dashes() -> None:
    with pytest.raises(SystemExit) as stopped:
        cli.main(["next-send", "--run-date", "20261120"])

    assert stopped.value.code == 2
