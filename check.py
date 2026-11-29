"""Tests for the subscriber reader, checks and program."""

from pathlib import Path

import pytest

from mailroom_live.mailroom import (
    DEFAULT_FILE,
    FILE_SETTING,
    extract_emails,
    find_problems,
    group_subscribers,
    main,
    read_file,
    subscribers_file,
)

DATA_FILE = Path(__file__).parent / "data" / "subscribers.csv"

HEADER = "first_name,last_name,email,group,joined_on,consent\n"
GOOD_ROW = "Sam,Lee,sam.lee@example.com,tea-curious,2026-09-14,waitlist form\n"


# The file tests pass DATA_FILE, so they never read a file named by the setting.
def test_read_file_returns_string() -> None:
    content = read_file(DATA_FILE)

    assert type(content) is str


def test_total_number_of_emails_is_24() -> None:
    emails = extract_emails(read_file(DATA_FILE))

    assert len(emails) == 24


def test_setting_given_returns_that_path(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(FILE_SETTING, "elsewhere.csv")

    assert subscribers_file() == Path("elsewhere.csv")


def test_setting_missing_returns_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(FILE_SETTING, raising=False)

    assert subscribers_file() == DEFAULT_FILE


def test_find_problems_good_file_returns_nothing() -> None:
    assert find_problems(HEADER + GOOD_ROW) == []


def test_find_problems_missing_column_names_it() -> None:
    text = "first_name,last_name,group,joined_on,consent\n"

    assert find_problems(text) == ["Missing columns: email"]


@pytest.mark.parametrize(
    ("row", "problem"),
    [
        ("A,B,,g,2026-09-14,form", "email is empty or not valid"),
        ("A,B,a.example.com,g,2026-09-14,form", "email is empty or not valid"),
        ("A,B,a@example.com,,2026-09-14,form", "group is empty"),
        ("A,B,a@example.com,g,14/09/2026,form", "joined_on is not a YYYY-MM-DD date"),
        ("A,B,a@example.com,g,2026-02-30,form", "joined_on is not a YYYY-MM-DD date"),
        ("A,B,a@example.com,g,2026-09-14,", "consent is empty"),
        ("A,B,a@example.com,g,2026-09-14", "expected 6 values, found 5"),
    ],
)
def test_find_problems_bad_row_reports_line(row: str, problem: str) -> None:
    assert find_problems(HEADER + row + "\n") == [f"Line 2: {problem}"]


def test_find_problems_repeated_email_ignores_capitals() -> None:
    text = HEADER + GOOD_ROW + GOOD_ROW.replace("sam.lee", "Sam.Lee")

    assert find_problems(text) == ["Line 3: email repeats line 2"]


def test_group_subscribers_sorts_people_into_groups() -> None:
    text = HEADER + (
        "A,B,a@example.com,tea-curious,2026-09-14,form\n"
        "C,D,c@example.com,gift-buyers,2026-09-15,form\n"
        "E,F,e@example.com,tea-curious,2026-09-16,form\n"
    )

    groups = group_subscribers(text)

    assert list(groups) == ["gift-buyers", "tea-curious"]
    assert [row["email"] for row in groups["tea-curious"]] == [
        "a@example.com",
        "e@example.com",
    ]


def test_group_subscribers_data_file_has_8_in_each_group() -> None:
    groups = group_subscribers(read_file(DATA_FILE))

    assert {name: len(members) for name, members in groups.items()} == {
        "daily-drinkers": 8,
        "gift-buyers": 8,
        "tea-curious": 8,
    }


def test_main_good_file_prints_counts(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    path = tmp_path / "subscribers.csv"
    path.write_text(HEADER + GOOD_ROW, encoding="utf-8")
    monkeypatch.setenv(FILE_SETTING, str(path))

    main()

    assert capsys.readouterr().out == (
        "Checked 1 subscribers. No problems found.\n- tea-curious: 1\n"
    )


def test_main_bad_file_exits_without_printing_details(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    path = tmp_path / "subscribers.csv"
    path.write_text(HEADER + GOOD_ROW + GOOD_ROW, encoding="utf-8")
    monkeypatch.setenv(FILE_SETTING, str(path))

    with pytest.raises(SystemExit) as stopped:
        main()

    assert stopped.value.code == 1
    assert "sam.lee" not in capsys.readouterr().out


def test_main_missing_file_exits_with_message(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv(FILE_SETTING, str(tmp_path / "none.csv"))

    with pytest.raises(SystemExit, match="Cannot read"):
        main()


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
