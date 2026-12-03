"""The issue: an email issue and its parts."""

import re
from collections.abc import Mapping
from dataclasses import dataclass, replace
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

    @classmethod
    def from_text(cls, text: str) -> Self:
        """Make an issue from the text of an issue file."""
        return cls(
            subject=_header_value(text, "Subject"),
            preview=_header_value(text, "Preview"),
            body="\n".join(_body_lines(text)),
        )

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


def _header_value(issue_text: str, name: str) -> str | None:
    """Return the text after "<name>:" on the first line that starts with it.

    Spaces around the value are removed. Return None if no line starts with it.
    """
    prefix = f"{name}:"
    for line in issue_text.splitlines():
        if line.startswith(prefix):
            return line.removeprefix(prefix).strip()
    return None


def _body_lines(issue_text: str) -> list[str]:
    """Return the issue's lines without its subject and preview lines."""
    lines = issue_text.splitlines()
    for prefix in ("Subject:", "Preview:"):
        for index, line in enumerate(lines):
            if line.startswith(prefix):
                del lines[index]
                break
    return lines
