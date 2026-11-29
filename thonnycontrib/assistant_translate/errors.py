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


class TranslationError(AssistantTranslateError):
    """Base exception for HTTP translation client errors."""


class TranslationCancelledError(TranslationError):
    """Raised when a translation request is cancelled via cancel_event."""

    def __init__(self, message: str | None = None) -> None:
        super().__init__(message or tr("Translation request was cancelled."))


class TranslationRequestError(TranslationError):
    """Raised on invalid local input or HTTP 400/422 responses."""

    def __init__(
        self,
        message: str | None = None,
        *,
        status_code: int | None = None,
    ) -> None:
        if message is None:
            if status_code is not None:
                message = tr("Translation request was rejected (HTTP {status_code}).").format(
                    status_code=status_code
                )
            else:
                message = tr("Translation request parameters are invalid.")
        super().__init__(message)
        self.status_code = status_code


class TranslationAuthError(TranslationError):
    """Raised on HTTP 401 or 403 authentication/authorization failures."""

    def __init__(self, status_code: int, message: str | None = None) -> None:
        super().__init__(
            message
            or tr(
                "Translation server authentication failed (HTTP {status_code}). Check your API key."
            ).format(status_code=status_code)
        )
        self.status_code = status_code


class TranslationNotFoundError(TranslationError):
    """Raised on HTTP 404 when a translation job or endpoint is not found."""

    def __init__(self, status_code: int = 404, message: str | None = None) -> None:
        super().__init__(
            message
            or tr("Translation job was not found on the server (HTTP {status_code}).").format(
                status_code=status_code
            )
        )
        self.status_code = status_code


class TranslationPayloadTooLargeError(TranslationError):
    """Raised on HTTP 413 when the server rejects the payload as too large."""

    def __init__(self, status_code: int = 413, message: str | None = None) -> None:
        super().__init__(
            message
            or tr(
                "Translation payload is too large for the server (HTTP {status_code})."
            ).format(status_code=status_code)
        )
        self.status_code = status_code


class TranslationRateLimitError(TranslationError):
    """Raised on HTTP 429 or background error_code == 'rate_limited'."""

    def __init__(
        self,
        *,
        status_code: int | None = None,
        retry_after: int | None = None,
        error_code: str | None = None,
        message: str | None = None,
    ) -> None:
        if message is None:
            if retry_after is not None:
                message = tr(
                    "Translation rate limit exceeded. Retry after {retry_after} seconds."
                ).format(retry_after=retry_after)
            else:
                message = tr("Translation rate limit exceeded. Please try again later.")
        super().__init__(message)
        self.status_code = status_code
        self.retry_after = retry_after
        self.error_code = error_code


class TranslationTimeoutError(TranslationError):
    """Raised on network timeout, max_wait_seconds deadline, or error_code == 'timeout'."""

    def __init__(
        self,
        *,
        error_code: str | None = None,
        message: str | None = None,
    ) -> None:
        super().__init__(message or tr("Translation request timed out."))
        self.error_code = error_code


class TranslationProviderError(TranslationError):
    """Raised when background translation fails with a provider error."""

    def __init__(self, error_code: str, message: str | None = None) -> None:
        super().__init__(
            message
            or tr("Translation provider failed ({error_code}).").format(
                error_code=error_code
            )
        )
        self.error_code = error_code


class TranslationServerError(TranslationError):
    """Raised on HTTP 5xx or unexpected non-success HTTP status codes."""

    def __init__(self, status_code: int, message: str | None = None) -> None:
        super().__init__(
            message
            or tr("Translation server error (HTTP {status_code}).").format(
                status_code=status_code
            )
        )
        self.status_code = status_code


class TranslationNetworkError(TranslationError):
    """Raised on network transport failures (URLError/OSError)."""

    def __init__(self, message: str | None = None) -> None:
        super().__init__(
            message or tr("Could not connect to the translation server.")
        )


class TranslationProtocolError(TranslationError):
    """Raised when the server returns malformed JSON or violates the API contract."""

    def __init__(self, message: str | None = None) -> None:
        super().__init__(
            message or tr("Translation server returned an invalid response.")
        )
