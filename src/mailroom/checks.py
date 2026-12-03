"""The checks: the rules an email issue must follow, as in docs/email-rules.md."""

import re

from mailroom.issue import body_lines, header_value

SUBJECT_LIMIT = 50  # the longest subject allowed, in characters
PREVIEW_LIMIT = 90  # the longest preview allowed, in characters
LINK_PATTERN = re.compile(r"https?://", re.IGNORECASE)


def _check_header(issue_text: str, name: str, limit: int) -> list[str]:
    """Return the problems with the "Subject:" or "Preview:" line."""
    value = header_value(issue_text, name)
    if value is None:
        return [f"{name} line is missing"]
    if not value:
        return [f"{name} is empty"]
    if len(value) > limit:
        return [f"{name} is too long: {len(value)} characters, limit {limit}"]
    return []


def check_subject(issue_text: str) -> list[str]:
    """Return the problems with an issue's subject, empty when it is fine."""
    return _check_header(issue_text, "Subject", SUBJECT_LIMIT)


def check_issue(issue_text: str) -> list[str]:
    """Return every problem in an issue, empty when it is fine."""
    problems = check_subject(issue_text)
    problems += _check_header(issue_text, "Preview", PREVIEW_LIMIT)

    lines = body_lines(issue_text)
    body = "\n".join(lines)
    if "{{first_name}}" not in body:
        problems.append("Body does not contain {{first_name}}")
    links = len(LINK_PATTERN.findall(body))
    if links != 1:
        problems.append(f"Body needs exactly one link, found {links}")
    if not any(line.startswith("Hi ") for line in lines):
        problems.append('Greeting is missing: no body line starts with "Hi "')
    if "{{company_address}}" not in body or "{{unsubscribe_url}}" not in body:
        problems.append(
            "Footer needs both {{company_address}} and {{unsubscribe_url}}"
        )
    return problems
