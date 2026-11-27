"""Typed exceptions for the Assistant Translate plugin."""

from __future__ import annotations

from .i18n import tr


class AssistantTranslateError(Exception):
    """Base exception for all Assistant Translate plugin errors."""


class PluginConfigError(AssistantTranslateError):
    """Raised when a plugin configuration option is missing or invalid."""

    def __init__(self, option_key: str, message: str) -> None:
        super().__init__(message)
        self.option_key = option_key


class TextLengthLimitError(AssistantTranslateError):
    """Raised when prepared Assistant text exceeds the maximum allowed length."""

    def __init__(self, actual_length: int, max_length: int) -> None:
        message = tr(
            "Assistant text is too long ({actual_length} characters; limit is {max_length})."
        ).format(actual_length=actual_length, max_length=max_length)
        super().__init__(message)
        self.actual_length = actual_length
        self.max_length = max_length
