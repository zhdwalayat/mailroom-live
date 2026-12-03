"""The guard: may a Claude Code tool call send its email? Nothing here prints.

A hook hands over the call as JSON. Only the two sending tools are checked, and
a sending call that cannot be read is blocked.
"""

from typing import Annotated

from pydantic import BaseModel, Field, ValidationError

from mailroom.sender import ALLOWED_RECIPIENT_DOMAINS, recipient_allowed

SINGLE_TOOL = "send-email"
BATCH_TOOL = "send-batch-emails"
FIELDS = ("to", "cc", "bcc")

Addresses = str | list[str]


class ToolCall(BaseModel):
    """The parts of a hook's input that the guard uses."""

    tool_name: str
    tool_input: object = None


class Email(BaseModel):
    """The recipients of one email. It must be addressed to somebody."""

    to: str | Annotated[list[str], Field(min_length=1)]
    cc: Addresses | None = None
    bcc: Addresses | None = None


class Batch(BaseModel):
    """The input of the tool that sends several emails."""

    emails: Annotated[list[Email], Field(min_length=1)]


def _tool(name: str) -> str:
    """Return the tool's own name: a server's tool is "mcp__<server>__<tool>"."""
    return name.rsplit("__", 1)[-1] if name.startswith("mcp__") else name


def _addresses(value: Addresses | None) -> list[str]:
    """Return the addresses of one field as a list."""
    if value is None:
        return []
    return [value] if isinstance(value, str) else value


def _refusals(email: Email, where: str) -> list[str]:
    """Return one sentence for each address the recipient rule does not allow."""
    domains = " or ".join(ALLOWED_RECIPIENT_DOMAINS)
    values = (email.to, email.cc, email.bcc)
    return [
        f"Blocked {where}: the {field} address {address!r} is not at {domains}."
        for field, value in zip(FIELDS, values, strict=True)
        for address in _addresses(value)
        if not recipient_allowed(address)
    ]


def guard_problems(text: str) -> list[str]:
    """Return why a tool call must be blocked, empty when it may go ahead."""
    try:
        call = ToolCall.model_validate_json(text)
    except ValidationError:
        return ["Blocked: the input is not a tool call written as JSON."]

    tool = _tool(call.tool_name)
    try:
        if tool == SINGLE_TOOL:
            return _refusals(Email.model_validate(call.tool_input), tool)
        if tool == BATCH_TOOL:
            emails = Batch.model_validate(call.tool_input).emails
            return [
                refusal
                for number, email in enumerate(emails, start=1)
                for refusal in _refusals(email, f"{tool}, email {number}")
            ]
    except ValidationError:
        return [f"Blocked {tool}: its recipients cannot be read."]
    return []
