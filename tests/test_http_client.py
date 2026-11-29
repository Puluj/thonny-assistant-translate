from __future__ import annotations

from dataclasses import dataclass
import json
import sys
from typing import Any, Callable, Mapping

import pytest

from thonnycontrib.assistant_translate.config import PluginConfig


@dataclass(frozen=True)
class RecordedRequest:
    method: str
    url: str
    headers: dict[str, str]
    body: bytes | None
    timeout: float


class FakeHttpTransport:
    """Scripted headless HTTP transport for testing TranslationHttpClient."""

    def __init__(
        self,
        outcomes: list[Any],
        *,
        on_request: Callable[[RecordedRequest], None] | None = None,
    ) -> None:
        self._outcomes = list(outcomes)
        self._on_request = on_request
        self.requests: list[RecordedRequest] = []

    def request(
        self,
        method: str,
        url: str,
        headers: Mapping[str, str],
        body: bytes | None,
        timeout: float,
    ) -> Any:
        recorded = RecordedRequest(
            method=method,
            url=url,
            headers=dict(headers),
            body=body,
            timeout=timeout,
        )
        self.requests.append(recorded)
        if self._on_request is not None:
            self._on_request(recorded)
        if not self._outcomes:
            raise AssertionError(f"Unexpected HTTP request #{len(self.requests)}: {recorded}")
        outcome = self._outcomes.pop(0)
        if callable(outcome) and not isinstance(outcome, Exception):
            outcome = outcome(recorded)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


class FakeClock:
    """Deterministic monotonic clock and sleep recorder."""

    def __init__(self, start: float = 100.0) -> None:
        self.now = start
        self.sleeps: list[float] = []

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


class FakeCancelEvent:
    """Deterministic CancelEvent compatible with threading.Event."""

    def __init__(
        self,
        *,
        initially_set: bool = False,
        clock: FakeClock | None = None,
        set_on_wait_call: int | None = None,
    ) -> None:
        self._set = initially_set
        self._clock = clock
        self._set_on_wait_call = set_on_wait_call
        self.waits: list[float] = []

    def set(self) -> None:
        self._set = True

    def is_set(self) -> bool:
        return self._set

    def wait(self, timeout: float) -> bool:
        self.waits.append(timeout)
        if self._set_on_wait_call is not None and len(self.waits) >= self._set_on_wait_call:
            self._set = True
        if self._set:
            return True
        if self._clock is not None:
            self._clock.now += timeout
        return False


def _make_config(
    *,
    server_url: str = "https://translate.example.com/",
    api_key: str = "secret-key-123",
    source_lang: str = "en",
    target_lang: str = "uk",
    http_timeout_seconds: int = 10,
    max_wait_seconds: int = 60,
) -> PluginConfig:
    return PluginConfig(
        server_url=server_url,
        api_key=api_key,
        source_lang=source_lang,
        target_lang=target_lang,
        http_timeout_seconds=http_timeout_seconds,
        max_wait_seconds=max_wait_seconds,
    )


def _json_response(
    status_code: int,
    payload: Any,
    *,
    headers: Mapping[str, str] | None = None,
) -> Any:
    from thonnycontrib.assistant_translate.http_client import HttpResponse

    return HttpResponse(
        status_code=status_code,
        headers=dict(headers or {"Content-Type": "application/json"}),
        body=json.dumps(payload).encode("utf-8"),
    )


@pytest.mark.parametrize("content_format", ["plain", "rst"])
def test_cache_hit_post_translate_plain_and_rst(content_format: str) -> None:
    from thonnycontrib.assistant_translate.http_client import (
        TranslationHttpClient,
        TranslationResult,
    )

    transport = FakeHttpTransport(
        [
            _json_response(
                200,
                {
                    "id": "tr-1",
                    "status": "ready",
                    "translated_text": "Привіт",
                    "cached": True,
                    "provider": "openrouter",
                    "model": "openai/gpt-4o-mini",
                },
            )
        ]
    )
    clock = FakeClock()
    client = TranslationHttpClient(
        _make_config(),
        transport=transport,
        monotonic=clock.monotonic,
        sleep=clock.sleep,
    )

    result = client.translate("Hello π", content_format=content_format)

    assert result == TranslationResult(
        id="tr-1",
        translated_text="Привіт",
        cached=True,
        provider="openrouter",
        model="openai/gpt-4o-mini",
    )
    assert len(transport.requests) == 1
    req = transport.requests[0]
    assert req.method == "POST"
    assert req.url == "https://translate.example.com/api/v1/translate"
    assert req.headers == {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "X-API-Key": "secret-key-123",
    }
    assert req.timeout == 10.0
    assert json.loads(req.body.decode("utf-8")) == {
        "text": "Hello π",
        "source_lang": "en",
        "target_lang": "uk",
        "content_format": content_format,
    }
    assert clock.sleeps == []


def test_cache_hit_post_translate_defaults_cached_to_true_when_omitted() -> None:
    from thonnycontrib.assistant_translate.http_client import (
        TranslationHttpClient,
        TranslationResult,
    )

    transport = FakeHttpTransport(
        [
            _json_response(
                200,
                {
                    "id": "tr-2",
                    "status": "ready",
                    "translated_text": "Готово",
                },
            )
        ]
    )
    client = TranslationHttpClient(_make_config(), transport=transport)

    result = client.translate("Done")

    assert result == TranslationResult(
        id="tr-2",
        translated_text="Готово",
        cached=True,
        provider=None,
        model=None,
    )


@pytest.mark.parametrize("bad_text", ["", "   ", "\n\t\r "])
def test_validation_rejects_empty_whitespace_text_without_http_request(
    bad_text: str,
) -> None:
    from thonnycontrib.assistant_translate.errors import (
        AssistantTranslateError,
        TranslationError,
        TranslationRequestError,
    )
    from thonnycontrib.assistant_translate.http_client import TranslationHttpClient

    transport = FakeHttpTransport([])
    client = TranslationHttpClient(_make_config(), transport=transport)

    with pytest.raises(TranslationRequestError) as exc_info:
        client.translate(bad_text)

    assert isinstance(exc_info.value, TranslationError)
    assert isinstance(exc_info.value, AssistantTranslateError)
    assert transport.requests == []


@pytest.mark.parametrize("bad_format", ["markdown", "html", "", "PLAIN"])
def test_validation_rejects_unsupported_content_format_without_http_request(
    bad_format: str,
) -> None:
    from thonnycontrib.assistant_translate.errors import TranslationRequestError
    from thonnycontrib.assistant_translate.http_client import TranslationHttpClient

    transport = FakeHttpTransport([])
    client = TranslationHttpClient(_make_config(), transport=transport)

    with pytest.raises(TranslationRequestError):
        client.translate("Hello", content_format=bad_format)

    assert transport.requests == []


def test_validation_rejects_text_above_max_length_without_http_request() -> None:
    from thonnycontrib.assistant_translate.errors import TextLengthLimitError
    from thonnycontrib.assistant_translate.http_client import TranslationHttpClient

    transport = FakeHttpTransport([])
    client = TranslationHttpClient(_make_config(), transport=transport)

    with pytest.raises(TextLengthLimitError) as exc_info:
        client.translate("a" * 16001)

    assert exc_info.value.actual_length == 16001
    assert exc_info.value.max_length == 16000
    assert transport.requests == []


def test_isolation_http_client_and_errors_do_not_import_tkinter_or_thonny() -> None:
    from thonnycontrib.assistant_translate import errors, http_client

    assert "tkinter" not in sys.modules
    assert "thonny" not in sys.modules

    error_classes = (
        errors.TranslationError,
        errors.TranslationCancelledError,
        errors.TranslationRequestError,
        errors.TranslationAuthError,
        errors.TranslationNotFoundError,
        errors.TranslationPayloadTooLargeError,
        errors.TranslationRateLimitError,
        errors.TranslationTimeoutError,
        errors.TranslationProviderError,
        errors.TranslationServerError,
        errors.TranslationNetworkError,
        errors.TranslationProtocolError,
    )
    for cls in error_classes:
        assert issubclass(cls, errors.TranslationError)
        assert issubclass(cls, errors.AssistantTranslateError)

    assert hasattr(http_client, "TranslationHttpClient")
    assert hasattr(http_client, "HttpResponse")
    assert hasattr(http_client, "TranslationResult")
