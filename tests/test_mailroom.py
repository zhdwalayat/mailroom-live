"""Tests for reading, checking, grouping and dating subscribers."""

from datetime import date
from pathlib import Path

import pytest

from mailroom.checks import check_issue, check_subject
from mailroom.commands import report as main
from mailroom.issue import Issue
from mailroom.send_dates import next_send_date
from mailroom.subscribers import (
    DEFAULT_FILE,
    FILE_SETTING,
    Subscriber,
    check_our_rules,
    count_emails,
    find_problems,
    group_subscribers,
    parse_subscribers,
    read_file,
    read_subscribers,
    recent_subscribers,
    subscribers_file,
)

DATA_FILE = Path(__file__).parent / "data" / "subscribers.csv"
SIGNUPS_FILE = Path(__file__).parent / "data" / "new-signups.csv"
TODAY = date(2026, 12, 3)  # the date the file checks treat as today

HEADER = "first_name,last_name,email,group,joined_on,consent\n"
GOOD_ROW = "Sam,Lee,sam.lee@example.com,water-curious,2026-09-14,waitlist form\n"
THREE_ROWS = (
    "A,B,a@example.com,water-curious,2026-09-14,form\n"
    "C,D,c@example.com,gift-buyers,2026-09-15,form\n"
    "E,F,e@example.com,water-curious,2026-09-16,form\n"
)


def problems_for_row(row: str) -> list[str]:
    """Return the problems in a file whose only subscriber is the given row."""
    return find_problems(HEADER + row + "\n", TODAY)


def counts_as_recent(joined_on: str) -> bool:
    """Say whether this join date counts in the 30 days up to 2026-11-20."""
    text = HEADER + f"A,B,a@example.com,water-curious,{joined_on},form\n"
    people = parse_subscribers(text, TODAY)
    return len(recent_subscribers(people, date(2026, 11, 20), 30)) == 1


def use_subscribers_file(
    monkeypatch: pytest.MonkeyPatch, folder: Path, text: str
) -> None:
    """Write a temporary subscriber file and point the setting at it."""
    path = folder / "subscribers.csv"
    path.write_text(text, encoding="utf-8")
    monkeypatch.setenv(FILE_SETTING, str(path))


# Reading the file. DATA_FILE is passed in, so the setting is never used here.


def test_read_file_returns_text() -> None:
    assert type(read_file(DATA_FILE)) is str


def test_count_emails_finds_24_in_sample_data() -> None:
    assert count_emails(parse_subscribers(read_file(DATA_FILE), TODAY)) == 24


def test_subscribers_file_uses_the_setting(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(FILE_SETTING, "elsewhere.csv")

    assert subscribers_file() == Path("elsewhere.csv")


def test_subscribers_file_uses_default_without_setting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(FILE_SETTING, raising=False)

    assert subscribers_file() == DEFAULT_FILE


# Finding mistakes


def test_find_problems_accepts_good_file() -> None:
    assert find_problems(HEADER + GOOD_ROW, TODAY) == []


def test_find_problems_names_missing_column() -> None:
    text = "first_name,last_name,group,joined_on,consent\n"

    assert find_problems(text, TODAY) == ["Missing columns: email"]


def test_find_problems_reports_empty_email() -> None:
    problems = problems_for_row("A,B,,water-curious,2026-09-14,form")

    assert problems == ["Line 2: email is empty or not valid"]


def test_find_problems_reports_email_without_at_sign() -> None:
    problems = problems_for_row("A,B,a.example.com,water-curious,2026-09-14,form")

    assert problems == ["Line 2: email is empty or not valid"]


def test_find_problems_reports_repeated_email_ignoring_capitals() -> None:
    text = HEADER + GOOD_ROW + GOOD_ROW.replace("sam.lee", "Sam.Lee")

    assert find_problems(text, TODAY) == ["Line 3: email repeats line 2"]


def test_find_problems_reports_empty_group() -> None:
    problems = problems_for_row("A,B,a@example.com,,2026-09-14,form")

    assert problems == ["Line 2: group is empty"]


def test_find_problems_reports_date_in_wrong_format() -> None:
    problems = problems_for_row("A,B,a@example.com,water-curious,14/09/2026,form")

    assert problems == ["Line 2: joined_on is not a YYYY-MM-DD date"]


def test_find_problems_reports_date_not_in_calendar() -> None:
    problems = problems_for_row("A,B,a@example.com,water-curious,2026-02-30,form")

    assert problems == ["Line 2: joined_on is not a YYYY-MM-DD date"]


def test_find_problems_reports_empty_consent() -> None:
    problems = problems_for_row("A,B,a@example.com,water-curious,2026-09-14,")

    assert problems == ["Line 2: consent is empty"]


def test_find_problems_reports_wrong_number_of_values() -> None:
    problems = problems_for_row("A,B,a@example.com,g,2026-09-14")

    assert problems == ["Line 2: expected 6 values, found 5"]


def test_find_problems_accepts_a_known_group() -> None:
    assert problems_for_row("A,B,a@example.com,gift-buyers,2026-09-14,form") == []


def test_find_problems_reports_an_unknown_group() -> None:
    problems = problems_for_row("A,B,a@example.com,Gift Buyers,2026-09-14,form")

    assert len(problems) == 1
    assert "unknown group" in problems[0]


def test_find_problems_accepts_a_join_date_of_today() -> None:
    assert problems_for_row("A,B,a@example.com,gift-buyers,2026-12-03,form") == []


def test_find_problems_reports_a_join_date_after_today() -> None:
    problems = problems_for_row("A,B,a@example.com,gift-buyers,2026-12-04,form")

    assert len(problems) == 1
    assert "after today" in problems[0]


def test_find_problems_finds_six_bad_lines_in_new_signups() -> None:
    problems = find_problems(read_file(SIGNUPS_FILE), TODAY)

    lines = [problem.split(":")[0] for problem in problems]
    assert lines == ["Line 3", "Line 4", "Line 5", "Line 6", "Line 7", "Line 8"]


# Our own rules, applied after the model


def subscriber(email: str, joined_on: str) -> Subscriber:
    """Make a Subscriber the model accepts, with this address and join date."""
    return Subscriber.model_validate(
        {
            "first_name": "A",
            "last_name": "B",
            "email": email,
            "group": "water-curious",
            "joined_on": joined_on,
            "consent": "form",
        }
    )


def test_our_rules_reject_an_address_not_at_example_com() -> None:
    problems = check_our_rules(subscriber("a@example.org", "2026-11-06"), TODAY)

    assert len(problems) == 1
    assert "@example.com" in problems[0]


def test_our_rules_reject_a_join_date_after_the_run_date() -> None:
    problems = check_our_rules(subscriber("a@example.com", "2027-01-15"), TODAY)

    assert len(problems) == 1
    assert "after today" in problems[0]


# Grouping


def test_group_subscribers_orders_groups_by_name() -> None:
    groups = group_subscribers(parse_subscribers(HEADER + THREE_ROWS, TODAY))

    assert list(groups) == ["gift-buyers", "water-curious"]


def test_group_subscribers_puts_people_in_their_group() -> None:
    groups = group_subscribers(parse_subscribers(HEADER + THREE_ROWS, TODAY))

    assert [person.email for person in groups["water-curious"]] == [
        "a@example.com",
        "e@example.com",
    ]


def test_group_subscribers_finds_8_in_each_sample_group() -> None:
    groups = group_subscribers(parse_subscribers(read_file(DATA_FILE), TODAY))

    assert {name: len(members) for name, members in groups.items()} == {
        "daily-drinkers": 8,
        "gift-buyers": 8,
        "water-curious": 8,
    }


# The report


def test_main_prints_counts_for_good_file(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    use_subscribers_file(monkeypatch, tmp_path, HEADER + GOOD_ROW)

    main()

    assert capsys.readouterr().out == (
        "Checked 1 subscribers. No problems found.\n- water-curious: 1\n" "Gave consent: 1\n"
    )


def test_main_exits_with_code_1_for_bad_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    use_subscribers_file(monkeypatch, tmp_path, HEADER + GOOD_ROW + GOOD_ROW)

    with pytest.raises(SystemExit) as stopped:
        main()

    assert stopped.value.code == 1


def test_main_hides_subscriber_details_for_bad_file(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    use_subscribers_file(monkeypatch, tmp_path, HEADER + GOOD_ROW + GOOD_ROW)

    with pytest.raises(SystemExit):
        main()

    assert "sam.lee" not in capsys.readouterr().out


def test_main_explains_a_file_it_cannot_read(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    monkeypatch.setenv(FILE_SETTING, str(tmp_path / "none.csv"))

    with pytest.raises(SystemExit) as stopped:
        main()

    assert stopped.value.code == 2
    assert "Cannot read" in capsys.readouterr().err


# Reading subscribers: the good ones and every problem


def test_read_subscribers_returns_2_good_new_signups() -> None:
    result = read_subscribers(read_file(SIGNUPS_FILE), TODAY)

    assert len(result.subscribers) == 2


def test_read_subscribers_returns_6_problems_for_new_signups() -> None:
    result = read_subscribers(read_file(SIGNUPS_FILE), TODAY)

    assert len(result.problems) == 6


def test_read_subscribers_gives_each_problem_its_row_and_field() -> None:
    result = read_subscribers(read_file(SIGNUPS_FILE), TODAY)

    assert [(problem.line, problem.field) for problem in result.problems] == [
        (3, "email"),
        (4, "consent"),
        (5, "group"),
        (6, "joined_on"),
        (7, "email"),
        (8, "joined_on"),
    ]


# Recent subscribers


def test_recent_subscribers_finds_7_in_sample_data() -> None:
    recent = recent_subscribers(
        parse_subscribers(read_file(DATA_FILE), TODAY), date(2026, 11, 20), 30
    )

    assert len(recent) == 7


def test_recent_subscribers_includes_first_day_of_the_period() -> None:
    assert counts_as_recent("2026-10-21")


def test_recent_subscribers_includes_the_run_date() -> None:
    assert counts_as_recent("2026-11-20")


def test_recent_subscribers_excludes_day_before_the_period() -> None:
    assert not counts_as_recent("2026-10-20")


def test_recent_subscribers_excludes_day_after_the_run_date() -> None:
    assert not counts_as_recent("2026-11-21")


def test_recent_subscribers_keeps_the_file_order() -> None:
    # The later date comes first, so sorting by date would also fail this test.
    text = HEADER + (
        "A,B,a@example.com,water-curious,2026-11-20,form\n"
        "C,D,c@example.com,water-curious,2026-10-21,form\n"
    )

    people = parse_subscribers(text, TODAY)
    recent = recent_subscribers(people, date(2026, 11, 20), 30)

    joined = [person.joined_on.isoformat() for person in recent]
    assert joined == ["2026-11-20", "2026-10-21"]


# The next send


def test_next_send_date_is_first_monday_of_next_month() -> None:
    assert next_send_date(date(2026, 11, 20)) == date(2026, 12, 7)


def test_next_send_date_moves_on_when_run_date_is_a_first_monday() -> None:
    assert next_send_date(date(2026, 12, 7)) == date(2027, 1, 4)


# The issue's subject. The cases and their answers were chosen by the project owner.


def test_check_subject_accepts_a_good_subject() -> None:
    issue = "Subject: Sparkletts home delivery starts Monday\n\nHi there,\n"

    assert check_subject(Issue.from_text(issue)) == []


def test_check_subject_accepts_50_characters() -> None:
    issue = "Subject: Your 19 L Big Bottle arrives at your door, Monday.\n\nHi there,\n"

    assert check_subject(Issue.from_text(issue)) == []


def test_check_subject_reports_51_characters_as_too_long() -> None:
    issue = "Subject: Your 19 L Big Bottle arrives at your door on Monday\n\nHi there,\n"

    problems = check_subject(Issue.from_text(issue))

    assert len(problems) == 1
    assert "too long" in problems[0]


def test_check_subject_reports_an_empty_subject() -> None:
    issue = "Subject:\n\nHi there,\n"

    problems = check_subject(Issue.from_text(issue))

    assert len(problems) == 1
    assert "empty" in problems[0]


def test_check_subject_reports_a_subject_of_only_spaces_as_empty() -> None:
    issue = "Subject:    \n\nHi there,\n"

    problems = check_subject(Issue.from_text(issue))

    assert len(problems) == 1
    assert "empty" in problems[0]


def test_check_subject_reports_a_missing_subject_line() -> None:
    issue = "Hi there,\n\nSparkletts home delivery starts Monday.\n"

    problems = check_subject(Issue.from_text(issue))

    assert len(problems) == 1
    assert "missing" in problems[0]


# Lengths count what Python's len() counts. "👍🏽" is two to len(), a thumb and its
# skin tone, although it shows as one character.

EMOJI_START = "👍🏽 Thanks for joining"


def test_check_subject_counts_an_emoji_with_a_skin_tone_as_two() -> None:
    subject = EMOJI_START + " Sparkletts home delivery club"
    issue = f"Subject: {subject}\n\nHi there,\n"

    problems = check_subject(Issue.from_text(issue))

    assert problems == ["Subject is too long: 51 characters, limit 50"]


# The whole issue, against docs/email-rules.md. The cases and their answers were
# chosen by the project owner.

FIRST_ISSUE = Path(__file__).parent / "data" / "issue-01.md"

GOOD_ISSUE = (
    "Subject: Sparkletts home delivery starts Monday\n"
    "Preview: Your first bottle arrives on Monday.\n"
    "\n"
    "Hi {{first_name}},\n"
    "\n"
    "[Start my delivery](https://sparkletts.example/delivery)\n"
    "\n"
    "{{company_address}} - Unsubscribe: {{unsubscribe_url}}\n"
)


def test_check_issue_accepts_the_first_issue() -> None:
    assert check_issue(first_issue()) == []


def test_check_issue_reports_a_preview_of_91_characters() -> None:
    issue = GOOD_ISSUE.replace("Your first bottle arrives on Monday.", "x" * 91)

    problems = check_issue(Issue.from_text(issue))

    assert len(problems) == 1
    assert "Preview is too long" in problems[0]


def test_check_issue_counts_an_emoji_in_the_preview_as_two() -> None:
    preview = EMOJI_START + "x" * 70
    issue = GOOD_ISSUE.replace("Your first bottle arrives on Monday.", preview)

    problems = check_issue(Issue.from_text(issue))

    assert problems == ["Preview is too long: 91 characters, limit 90"]


def test_check_issue_reports_a_body_without_first_name() -> None:
    issue = GOOD_ISSUE.replace("Hi {{first_name}},", "Hi there,")

    problems = check_issue(Issue.from_text(issue))

    assert len(problems) == 1
    assert "{{first_name}}" in problems[0]


def test_check_issue_reports_a_misspelled_placeholder() -> None:
    issue = GOOD_ISSUE.replace("{{company_address}}", "{{frist_name}} {{company_address}}")

    problems = check_issue(Issue.from_text(issue))

    assert problems == ["Unknown placeholder {{frist_name}}"]


def test_check_issue_reports_two_links_and_an_http_link_as_two_problems() -> None:
    issue = GOOD_ISSUE + "Prices: http://sparkletts.example/prices\n"

    problems = check_issue(Issue.from_text(issue))

    assert len(problems) == 2
    assert any("exactly one link" in problem for problem in problems)
    assert any("https" in problem for problem in problems)


def test_check_issue_reports_a_single_http_link() -> None:
    issue = GOOD_ISSUE.replace("https://", "http://")

    problems = check_issue(Issue.from_text(issue))

    assert len(problems) == 1
    assert "https" in problems[0]


def test_check_issue_reports_missing_footer_and_greeting_separately() -> None:
    # {{first_name}} stays in the body, so only the two intended rules are broken.
    issue = GOOD_ISSUE.replace("Hi {{first_name}},", "Good news, {{first_name}}.")
    issue = issue.replace(
        "{{company_address}} - Unsubscribe: {{unsubscribe_url}}\n", ""
    )

    problems = check_issue(Issue.from_text(issue))

    assert len(problems) == 2
    assert any("Greeting" in problem for problem in problems)
    assert any("Footer" in problem for problem in problems)


# The Issue object. The cases and their answers were chosen by the project owner.


def first_issue() -> Issue:
    """Return the tests' own copy of the first issue as an Issue."""
    return Issue.from_text(read_file(FIRST_ISSUE))


def test_first_issue_has_one_link() -> None:
    assert first_issue().links == ["https://sparkletts.example/delivery"]


def test_personalize_puts_the_first_name_in() -> None:
    body = first_issue().personalize("Ayesha").body

    assert "Hi Ayesha," in body
    assert "{{first_name}}" not in body


def test_personalize_leaves_the_unsubscribe_placeholder() -> None:
    body = first_issue().personalize("Ayesha").body

    assert "{{unsubscribe_url}}" in body


# The preview must not repeat the subject. The cases were chosen by the project owner.


def issue_with_preview(preview: str) -> Issue:
    """Return the good issue with this preview."""
    text = GOOD_ISSUE.replace("Your first bottle arrives on Monday.", preview)
    return Issue.from_text(text)


def test_check_issue_reports_a_preview_that_is_the_subject() -> None:
    problems = check_issue(issue_with_preview("Sparkletts home delivery starts Monday"))

    assert len(problems) == 1
    assert "repeats the subject" in problems[0]


def test_check_issue_reports_a_preview_containing_the_subject_in_capitals() -> None:
    preview = "SPARKLETTS HOME DELIVERY STARTS MONDAY. Order now"

    problems = check_issue(issue_with_preview(preview))

    assert len(problems) == 1
    assert "repeats the subject" in problems[0]


def test_check_issue_accepts_a_preview_worded_differently() -> None:
    assert check_issue(issue_with_preview("Your first bottle is on its way.")) == []


def test_a_subscriber_has_a_full_name() -> None:
    first = parse_subscribers(read_file(DATA_FILE), TODAY)[0]

    assert first.full_name == "Ayesha Khan"
