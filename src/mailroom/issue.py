"""The issue: find the parts of an email issue."""


def header_value(issue_text: str, name: str) -> str | None:
    """Return the text after "<name>:" on the first line that starts with it.

    Spaces around the value are removed. Return None if no line starts with it.
    """
    prefix = f"{name}:"
    for line in issue_text.splitlines():
        if line.startswith(prefix):
            return line.removeprefix(prefix).strip()
    return None


def body_lines(issue_text: str) -> list[str]:
    """Return the issue's lines without its subject and preview lines."""
    lines = issue_text.splitlines()
    for prefix in ("Subject:", "Preview:"):
        for index, line in enumerate(lines):
            if line.startswith(prefix):
                del lines[index]
                break
    return lines
