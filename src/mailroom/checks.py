"""The checks: the rules an email issue must follow, as in docs/email-rules.md."""

from dataclasses import dataclass

from mailroom.issue import FIRST_NAME_PLACEHOLDER, Issue
from mailroom.plan import PLACEHOLDER_PATTERN, PLACEHOLDER_VALUES

SUBJECT_LIMIT = 50  # the longest subject allowed, in characters
PREVIEW_LIMIT = 90  # the longest preview allowed, in characters


def _check_header(value: str | None, name: str, limit: int) -> list[str]:
    """Return the problems with the subject or the preview."""
    if value is None:
        return [f"{name} line is missing"]
    if not value:
        return [f"{name} is empty"]
    if len(value) > limit:
        return [f"{name} is too long: {len(value)} characters, limit {limit}"]
    return []


def check_subject(issue: Issue) -> list[str]:
    """Return the problems with an issue's subject, empty when it is fine."""
    return _check_header(issue.subject, "Subject", SUBJECT_LIMIT)


def _repeats(preview: str | None, subject: str | None) -> bool:
    """Whether the preview contains the whole subject, in any capitals.

    A missing or empty subject or preview is reported by its own rule instead.
    """
    if not preview or not subject:
        return False
    return subject.casefold() in preview.casefold()


def _unknown_placeholders(issue: Issue) -> list[str]:
    """Return each placeholder that a send cannot fill, once, in order."""
    text = "\n".join((issue.subject or "", issue.preview or "", issue.body))
    known = {FIRST_NAME_PLACEHOLDER, *PLACEHOLDER_VALUES}
    found = dict.fromkeys(PLACEHOLDER_PATTERN.findall(text))
    return [name for name in found if name not in known]


@dataclass(frozen=True)
class IssueProblem:
    """One broken rule, and its line when the problem sits on one."""

    message: str
    line: int | None = None

    def __str__(self) -> str:
        return self.message if self.line is None else f"Line {self.line}: {self.message}"


def _placeholder_line(issue: Issue, name: str) -> int | None:
    """Return the line where a placeholder first appears."""
    if name in (issue.subject or ""):
        return issue.subject_line
    if name in (issue.preview or ""):
        return issue.preview_line
    return issue.line_of(name)


def find_issue_problems(issue: Issue) -> list[IssueProblem]:
    """Return every problem in an issue with its line. Missing things have none."""
    problems = [IssueProblem(text, issue.subject_line) for text in check_subject(issue)]
    preview = _check_header(issue.preview, "Preview", PREVIEW_LIMIT)
    problems += [IssueProblem(text, issue.preview_line) for text in preview]
    if _repeats(issue.preview, issue.subject):
        problems.append(IssueProblem("Preview repeats the subject", issue.preview_line))

    body = issue.body
    if FIRST_NAME_PLACEHOLDER not in body:
        problems.append(IssueProblem("Body does not contain {{first_name}}"))
    links = len(issue.links)
    if links != 1:
        problems.append(IssueProblem(f"Body needs exactly one link, found {links}"))
    problems += [
        IssueProblem(f"Link must use https, found {link}", issue.line_of(link))
        for link in issue.links
        if link.lower().startswith("http://")
    ]
    if not any(line.startswith("Hi ") for line in body.split("\n")):
        message = 'Greeting is missing: no body line starts with "Hi "'
        problems.append(IssueProblem(message))
    if "{{company_address}}" not in body or "{{unsubscribe_url}}" not in body:
        message = "Footer needs both {{company_address}} and {{unsubscribe_url}}"
        problems.append(IssueProblem(message))
    problems += [
        IssueProblem(f"Unknown placeholder {name}", _placeholder_line(issue, name))
        for name in _unknown_placeholders(issue)
    ]
    return problems


def check_issue(issue: Issue) -> list[str]:
    """Return every problem in an issue, empty when it is fine."""
    return [problem.message for problem in find_issue_problems(issue)]


def check_planned_subject(subject: str) -> list[str]:
    """Return the problems with the subject of an email in a saved plan."""
    return _check_header(subject.strip(), "Subject", SUBJECT_LIMIT)
