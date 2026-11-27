"""Helpers for normalizing and cleaning raw AssistantView diagnostic text."""

from __future__ import annotations

from .errors import TextLengthLimitError

MAX_TEXT_LENGTH: int = 16_000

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
