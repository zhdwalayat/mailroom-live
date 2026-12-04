"""The issue: an email issue and its parts."""

import re
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from typing import Self

# A link starts "http://" or "https://" and ends at a space, a bracket or the
# start of another link.
LINK_PATTERN = re.compile(r"https?://(?:(?!https?://)[^\s()<>\[\]])*", re.IGNORECASE)
FIRST_NAME_PLACEHOLDER = "{{first_name}}"


@dataclass(frozen=True)
class Issue:
    """An email issue.

    The subject or preview is None when the issue has no such line.
    """

    subject: str | None
    preview: str | None
    body: str
    # Where each part was in the file, so a problem can name its line.
    subject_line: int | None = field(default=None, compare=False)
    preview_line: int | None = field(default=None, compare=False)
    body_lines: tuple[int, ...] = field(default=(), compare=False)

    @classmethod
    def from_text(cls, text: str) -> Self:
        """Make an issue from the text of an issue file."""
        lines = text.splitlines()
        subject_line = _header_line(lines, "Subject")
        preview_line = _header_line(lines, "Preview")
        body = [
            (number, line)
            for number, line in enumerate(lines, start=1)
            if number not in (subject_line, preview_line)
        ]
        return cls(
            subject=_header_value(lines, "Subject", subject_line),
            preview=_header_value(lines, "Preview", preview_line),
            body="\n".join(line for _, line in body),
            subject_line=subject_line,
            preview_line=preview_line,
            body_lines=tuple(number for number, _ in body),
        )

    def line_of(self, text: str) -> int | None:
        """The file line of the first body line that contains the text."""
        for number, line in zip(self.body_lines, self.body.split("\n")):
            if text in line:
                return number
        return None

    @property
    def links(self) -> list[str]:
        """The links in the body, in order."""
        return [link.rstrip(".,;:!?") for link in LINK_PATTERN.findall(self.body)]

    def personalize(self, first_name: str) -> Self:
        """Return a copy with {{first_name}} replaced by the person's name.

        Other placeholders are left as they are.
        """
        return self.fill({FIRST_NAME_PLACEHOLDER: first_name})

    def fill(self, values: Mapping[str, str]) -> Self:
        """Return a copy with each placeholder replaced by its value."""

        def fill_text(text: str) -> str:
            for placeholder, value in values.items():
                text = text.replace(placeholder, value)
            return text

        return replace(
            self,
            subject=None if self.subject is None else fill_text(self.subject),
            preview=None if self.preview is None else fill_text(self.preview),
            body=fill_text(self.body),
        )


def _header_line(lines: list[str], name: str) -> int | None:
    """Return the number of the first line that starts with "<name>:", or None."""
    for number, line in enumerate(lines, start=1):
        if line.startswith(f"{name}:"):
            return number
    return None


def _header_value(lines: list[str], name: str, number: int | None) -> str | None:
    """Return the text after "<name>:" on that line, without spaces around it."""
    if number is None:
        return None
    return lines[number - 1].removeprefix(f"{name}:").strip()
