"""Helpers for normalizing and cleaning raw AssistantView diagnostic text."""

from __future__ import annotations

from typing import Any, Literal

from .errors import TextLengthLimitError

MAX_TEXT_LENGTH: int = 16_000

_RST_PRELUDE_DIRECTIVES: tuple[str, ...] = (
    ".. default-role:: code",
    ".. role:: light",
    ".. role:: remark",
)

ASSISTANT_BOILERPLATE_LINES: tuple[str, ...] = (
    "Was it helpful or confusing?",
    "General advice on dealing with errors.",
    "Analyzing your code ...",
)


def prepare_assistant_text(raw_text: str) -> str | None:
    """Normalize line endings, strip Assistant boilerplate lines, and trim edges.

    Returns ``None`` when the resulting text is empty.
    """
    normalized = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    boilerplate = set(ASSISTANT_BOILERPLATE_LINES)
    filtered_lines = [
        line for line in normalized.split("\n") if line.strip() not in boilerplate
    ]
    cleaned = "\n".join(filtered_lines).strip()
    if not cleaned:
        return None
    return cleaned


def validate_text_length(text: str, max_length: int = MAX_TEXT_LENGTH) -> str:
    """Validate that text does not exceed ``max_length`` without silent truncation."""
    actual_length = len(text)
    if actual_length > max_length:
        raise TextLengthLimitError(actual_length=actual_length, max_length=max_length)
    return text


def _strip_rst_prelude(rst_text: str) -> str:
    """Remove leading Thonny RST role prelude lines when combining snapshots."""
    lines = rst_text.replace("\r\n", "\n").replace("\r", "\n").splitlines(keepends=True)
    idx = 0
    while idx < len(lines):
        stripped = lines[idx].strip()
        if stripped == "" or stripped in _RST_PRELUDE_DIRECTIVES:
            idx += 1
        else:
            break
    return "".join(lines[idx:])


def extract_assistant_payload(
    assistant_view: Any,
) -> tuple[str, Literal["rst", "plain"]] | None:
    """Extract RST payload from ``AssistantView._current_snapshot`` or fallback to plain text."""
    if assistant_view is None:
        return None

    snapshot = getattr(assistant_view, "_current_snapshot", None)
    if isinstance(snapshot, dict):
        exc_rst = snapshot.get("exception_rst")
        warn_rst = snapshot.get("warnings_rst")
        has_exc = isinstance(exc_rst, str) and bool(exc_rst.strip())
        has_warn = isinstance(warn_rst, str) and bool(warn_rst.strip())

        if has_exc and has_warn:
            warnings_body = _strip_rst_prelude(warn_rst)
            if warnings_body.strip():
                combined = f"{exc_rst.rstrip()}\n\n{warnings_body.lstrip()}"
            else:
                combined = exc_rst
            return combined, "rst"
        if has_exc:
            return exc_rst, "rst"
        if has_warn:
            return warn_rst, "rst"

    text_widget = getattr(assistant_view, "text", None)
    if text_widget is None:
        return None
    raw_text = text_widget.get("1.0", "end-1c")
    prepared = prepare_assistant_text(raw_text)
    if prepared is None:
        return None
    return prepared, "plain"
