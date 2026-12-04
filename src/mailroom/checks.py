"""The checks: the rules an email issue must follow, as in docs/email-rules.md."""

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


def check_issue(issue: Issue) -> list[str]:
    """Return every problem in an issue, empty when it is fine."""
    problems = check_subject(issue)
    problems += _check_header(issue.preview, "Preview", PREVIEW_LIMIT)
    if _repeats(issue.preview, issue.subject):
        problems.append("Preview repeats the subject")

    body = issue.body
    if FIRST_NAME_PLACEHOLDER not in body:
        problems.append("Body does not contain {{first_name}}")
    links = len(issue.links)
    if links != 1:
        problems.append(f"Body needs exactly one link, found {links}")
    problems += [
        f"Link must use https, found {link}"
        for link in issue.links
        if link.lower().startswith("http://")
    ]
    if not any(line.startswith("Hi ") for line in body.split("\n")):
        problems.append('Greeting is missing: no body line starts with "Hi "')
    if "{{company_address}}" not in body or "{{unsubscribe_url}}" not in body:
        problems.append(
            "Footer needs both {{company_address}} and {{unsubscribe_url}}"
        )
    problems += [f"Unknown placeholder {name}" for name in _unknown_placeholders(issue)]
    return problems
