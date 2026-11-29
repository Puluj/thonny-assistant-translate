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


def test_polling_202_through_pending_and_processing_to_ready() -> None:
    from thonnycontrib.assistant_translate.http_client import (
        TranslationHttpClient,
        TranslationResult,
    )

    transport = FakeHttpTransport(
        [
            _json_response(
                202,
                {
                    "id": "job/42?a=1",
                    "status": "pending",
                    "cached": False,
                    "poll_after_seconds": 2,
                },
            ),
            _json_response(
                200,
                {
                    "id": "job/42?a=1",
                    "status": "processing",
                    "poll_after_seconds": 3,
                },
            ),
            _json_response(
                200,
                {
                    "id": "job/42?a=1",
                    "status": "ready",
                    "translated_text": "Переклад готовий",
                    "provider": "openrouter",
                    "model": "openai/gpt-4o-mini",
                },
            ),
        ]
    )
    clock = FakeClock(start=100.0)
    client = TranslationHttpClient(
        _make_config(http_timeout_seconds=10, max_wait_seconds=60),
        transport=transport,
        monotonic=clock.monotonic,
        sleep=clock.sleep,
    )

    result = client.translate("Hello world")

    assert result == TranslationResult(
        id="job/42?a=1",
        translated_text="Переклад готовий",
        cached=False,
        provider="openrouter",
        model="openai/gpt-4o-mini",
    )
    assert clock.sleeps == [2.0, 3.0]
    assert len(transport.requests) == 3
    assert transport.requests[0].method == "POST"
    assert transport.requests[1].method == "GET"
    assert (
        transport.requests[1].url
        == "https://translate.example.com/api/v1/translations/job%2F42%3Fa%3D1"
    )
    assert transport.requests[1].headers == {
        "Accept": "application/json",
        "X-API-Key": "secret-key-123",
    }
    assert transport.requests[1].body is None
    assert transport.requests[1].timeout == 10.0
    assert transport.requests[2].method == "GET"
    assert (
        transport.requests[2].url
        == "https://translate.example.com/api/v1/translations/job%2F42%3Fa%3D1"
    )


@pytest.mark.parametrize("bad_poll_after", [None, 0, -1, "bad", True])
def test_polling_invalid_or_missing_poll_after_seconds_uses_default_two_seconds(
    bad_poll_after: Any,
) -> None:
    from thonnycontrib.assistant_translate.http_client import TranslationHttpClient

    post_payload: dict[str, Any] = {
        "id": "job-1",
        "status": "pending",
        "cached": False,
    }
    if bad_poll_after is not None:
        post_payload["poll_after_seconds"] = bad_poll_after

    transport = FakeHttpTransport(
        [
            _json_response(202, post_payload),
            _json_response(
                200,
                {
                    "id": "job-1",
                    "status": "ready",
                    "translated_text": "Готово",
                },
            ),
        ]
    )
    clock = FakeClock(start=10.0)
    client = TranslationHttpClient(
        _make_config(),
        transport=transport,
        monotonic=clock.monotonic,
        sleep=clock.sleep,
    )

    result = client.translate("Hello")

    assert result.translated_text == "Готово"
    assert result.cached is False
    assert clock.sleeps == [2.0]


def test_cancel_before_post_raises_without_http_request() -> None:
    from thonnycontrib.assistant_translate.errors import TranslationCancelledError
    from thonnycontrib.assistant_translate.http_client import TranslationHttpClient

    transport = FakeHttpTransport([])
    cancel_event = FakeCancelEvent(initially_set=True)
    client = TranslationHttpClient(_make_config(), transport=transport)

    with pytest.raises(TranslationCancelledError):
        client.translate("Hello", cancel_event=cancel_event)

    assert transport.requests == []
    assert cancel_event.waits == []


def test_cancel_immediately_after_202_raises_without_polling() -> None:
    from thonnycontrib.assistant_translate.errors import TranslationCancelledError
    from thonnycontrib.assistant_translate.http_client import TranslationHttpClient

    clock = FakeClock()
    cancel_event = FakeCancelEvent(clock=clock)

    def _set_on_post(_req: RecordedRequest) -> None:
        cancel_event.set()

    transport = FakeHttpTransport(
        [
            _json_response(
                202,
                {
                    "id": "job-2",
                    "status": "pending",
                    "cached": False,
                    "poll_after_seconds": 2,
                },
            )
        ],
        on_request=_set_on_post,
    )
    client = TranslationHttpClient(
        _make_config(),
        transport=transport,
        monotonic=clock.monotonic,
        sleep=clock.sleep,
    )

    with pytest.raises(TranslationCancelledError):
        client.translate("Hello", cancel_event=cancel_event)

    assert len(transport.requests) == 1
    assert transport.requests[0].method == "POST"
    assert cancel_event.waits == []


def test_cancel_during_polling_wait_raises_without_next_get() -> None:
    from thonnycontrib.assistant_translate.errors import TranslationCancelledError
    from thonnycontrib.assistant_translate.http_client import TranslationHttpClient

    clock = FakeClock()
    cancel_event = FakeCancelEvent(clock=clock, set_on_wait_call=1)
    transport = FakeHttpTransport(
        [
            _json_response(
                202,
                {
                    "id": "job-3",
                    "status": "pending",
                    "cached": False,
                    "poll_after_seconds": 2,
                },
            )
        ]
    )
    client = TranslationHttpClient(
        _make_config(),
        transport=transport,
        monotonic=clock.monotonic,
        sleep=clock.sleep,
    )

    with pytest.raises(TranslationCancelledError):
        client.translate("Hello", cancel_event=cancel_event)

    assert len(transport.requests) == 1
    assert cancel_event.waits == [2.0]
    assert clock.sleeps == []


def test_cancel_before_subsequent_get_raises_without_extra_request() -> None:
    from thonnycontrib.assistant_translate.errors import TranslationCancelledError
    from thonnycontrib.assistant_translate.http_client import TranslationHttpClient

    clock = FakeClock()
    cancel_event = FakeCancelEvent(clock=clock)

    def _on_request(req: RecordedRequest) -> None:
        if req.method == "GET":
            cancel_event.set()

    transport = FakeHttpTransport(
        [
            _json_response(
                202,
                {
                    "id": "job-4",
                    "status": "pending",
                    "cached": False,
                    "poll_after_seconds": 2,
                },
            ),
            _json_response(
                200,
                {
                    "id": "job-4",
                    "status": "processing",
                    "poll_after_seconds": 2,
                },
            ),
        ],
        on_request=_on_request,
    )
    client = TranslationHttpClient(
        _make_config(),
        transport=transport,
        monotonic=clock.monotonic,
        sleep=clock.sleep,
    )

    with pytest.raises(TranslationCancelledError):
        client.translate("Hello", cancel_event=cancel_event)

    assert [req.method for req in transport.requests] == ["POST", "GET"]
    assert cancel_event.waits == [2.0]


def test_deadline_max_wait_seconds_caps_sleep_and_request_timeout_and_raises_timeout() -> (
    None
):
    from thonnycontrib.assistant_translate.errors import TranslationTimeoutError
    from thonnycontrib.assistant_translate.http_client import TranslationHttpClient

    clock = FakeClock(start=100.0)

    def _on_request(req: RecordedRequest) -> None:
        # Simulate each network round-trip taking 1.5s
        clock.now += 1.5

    transport = FakeHttpTransport(
        [
            _json_response(
                202,
                {
                    "id": "job-5",
                    "status": "pending",
                    "cached": False,
                    "poll_after_seconds": 3,
                },
            ),
            _json_response(
                200,
                {
                    "id": "job-5",
                    "status": "processing",
                    "poll_after_seconds": 3,
                },
            ),
        ],
        on_request=_on_request,
    )
    client = TranslationHttpClient(
        _make_config(http_timeout_seconds=10, max_wait_seconds=5),
        transport=transport,
        monotonic=clock.monotonic,
        sleep=clock.sleep,
    )

    with pytest.raises(TranslationTimeoutError):
        client.translate("Hello")

    # Start: 100.0, deadline: 105.0
    # POST timeout=5.0, takes 1.5s -> now=101.5, remaining=3.5
    # sleep(min(3.0, 3.5)) -> 3.0s -> now=104.5, remaining=0.5
    # GET timeout=min(10.0, 0.5)=0.5, takes 1.5s -> now=106.0, remaining=-1.0 <= 0 -> TimeoutError
    assert [req.timeout for req in transport.requests] == [5.0, 0.5]
    assert clock.sleeps == [3.0]


@pytest.mark.parametrize(
    ("status_code", "expected_cls_name"),
    [
        (400, "TranslationRequestError"),
        (422, "TranslationRequestError"),
        (401, "TranslationAuthError"),
        (403, "TranslationAuthError"),
        (404, "TranslationNotFoundError"),
        (413, "TranslationPayloadTooLargeError"),
        (500, "TranslationServerError"),
        (503, "TranslationServerError"),
        (418, "TranslationServerError"),
    ],
)
def test_http_error_status_mapping_on_post(
    status_code: int,
    expected_cls_name: str,
) -> None:
    from thonnycontrib.assistant_translate import errors
    from thonnycontrib.assistant_translate.http_client import (
        HttpResponse,
        TranslationHttpClient,
    )

    expected_cls = getattr(errors, expected_cls_name)
    transport = FakeHttpTransport(
        [
            HttpResponse(
                status_code=status_code,
                headers={"Content-Type": "application/json"},
                body=b'{"error": "boom"}',
            )
        ]
    )
    client = TranslationHttpClient(_make_config(), transport=transport)

    with pytest.raises(expected_cls) as exc_info:
        client.translate("Hello")

    assert exc_info.value.status_code == status_code
    assert len(transport.requests) == 1


def test_http_error_on_get_stops_polling_immediately() -> None:
    from thonnycontrib.assistant_translate.errors import TranslationNotFoundError
    from thonnycontrib.assistant_translate.http_client import (
        HttpResponse,
        TranslationHttpClient,
    )

    clock = FakeClock()
    transport = FakeHttpTransport(
        [
            _json_response(
                202,
                {
                    "id": "job-404",
                    "status": "pending",
                    "cached": False,
                    "poll_after_seconds": 2,
                },
            ),
            HttpResponse(
                status_code=404,
                headers={"Content-Type": "application/json"},
                body=b'{"error": "not found"}',
            ),
        ]
    )
    client = TranslationHttpClient(
        _make_config(),
        transport=transport,
        monotonic=clock.monotonic,
        sleep=clock.sleep,
    )

    with pytest.raises(TranslationNotFoundError) as exc_info:
        client.translate("Hello")

    assert exc_info.value.status_code == 404
    assert [req.method for req in transport.requests] == ["POST", "GET"]
    assert clock.sleeps == [2.0]


@pytest.mark.parametrize(
    ("headers", "expected_retry_after"),
    [
        ({"retry-after": "15"}, 15),
        ({"Retry-After": "0"}, 0),
        ({"RETRY-AFTER": "abc"}, None),
        ({"Retry-After": "-5"}, None),
        ({}, None),
    ],
)
def test_http_error_429_parses_retry_after_case_insensitively(
    headers: dict[str, str],
    expected_retry_after: int | None,
) -> None:
    from thonnycontrib.assistant_translate.errors import TranslationRateLimitError
    from thonnycontrib.assistant_translate.http_client import (
        HttpResponse,
        TranslationHttpClient,
    )

    transport = FakeHttpTransport(
        [HttpResponse(status_code=429, headers=headers, body=b'{"error": "limit"}')]
    )
    client = TranslationHttpClient(_make_config(), transport=transport)

    with pytest.raises(TranslationRateLimitError) as exc_info:
        client.translate("Hello")

    assert exc_info.value.status_code == 429
    assert exc_info.value.retry_after == expected_retry_after


def test_http_error_raised_as_urllib_http_error_is_mapped() -> None:
    from email.message import Message
    from io import BytesIO
    import urllib.error

    from thonnycontrib.assistant_translate.errors import TranslationAuthError
    from thonnycontrib.assistant_translate.http_client import TranslationHttpClient

    hdrs = Message()
    hdrs["Content-Type"] = "application/json"
    err = urllib.error.HTTPError(
        "https://translate.example.com/api/v1/translate",
        401,
        "Unauthorized",
        hdrs,
        BytesIO(b'{"error": "invalid key"}'),
    )
    transport = FakeHttpTransport([err])
    client = TranslationHttpClient(_make_config(), transport=transport)

    with pytest.raises(TranslationAuthError) as exc_info:
        client.translate("Hello")

    assert exc_info.value.status_code == 401


@pytest.mark.parametrize(
    ("error_code", "expected_cls_name"),
    [
        ("rate_limited", "TranslationRateLimitError"),
        ("timeout", "TranslationTimeoutError"),
        ("provider_unavailable", "TranslationProviderError"),
        ("provider_error", "TranslationProviderError"),
        ("unexpected_backend_code", "TranslationProviderError"),
    ],
)
def test_failed_status_mapping_stops_polling(
    error_code: str,
    expected_cls_name: str,
) -> None:
    from thonnycontrib.assistant_translate import errors
    from thonnycontrib.assistant_translate.http_client import TranslationHttpClient

    expected_cls = getattr(errors, expected_cls_name)
    clock = FakeClock()
    transport = FakeHttpTransport(
        [
            _json_response(
                202,
                {
                    "id": "job-fail",
                    "status": "pending",
                    "cached": False,
                    "poll_after_seconds": 2,
                },
            ),
            _json_response(
                200,
                {
                    "id": "job-fail",
                    "status": "failed",
                    "error_code": error_code,
                    "error_message": "backend failed",
                },
            ),
        ]
    )
    client = TranslationHttpClient(
        _make_config(),
        transport=transport,
        monotonic=clock.monotonic,
        sleep=clock.sleep,
    )

    with pytest.raises(expected_cls) as exc_info:
        client.translate("Hello")

    assert exc_info.value.error_code == error_code
    assert [req.method for req in transport.requests] == ["POST", "GET"]


@pytest.mark.parametrize(
    "responses",
    [
        pytest.param(
            lambda: [
                __import__(
                    "thonnycontrib.assistant_translate.http_client",
                    fromlist=["HttpResponse"],
                ).HttpResponse(status_code=200, headers={}, body=b"not-json")
            ],
            id="non-json-bytes",
        ),
        pytest.param(
            lambda: [_json_response(200, ["unexpected", "list"])],
            id="json-list-instead-of-object",
        ),
        pytest.param(
            lambda: [_json_response(200, {"status": "ready", "translated_text": "hi"})],
            id="post-200-missing-id",
        ),
        pytest.param(
            lambda: [_json_response(200, {"id": "1", "status": "ready"})],
            id="post-200-missing-translated-text",
        ),
        pytest.param(
            lambda: [
                _json_response(
                    200, {"id": "1", "status": "pending", "translated_text": "hi"}
                )
            ],
            id="post-200-wrong-status",
        ),
        pytest.param(
            lambda: [_json_response(202, {"status": "pending"})],
            id="post-202-missing-id",
        ),
        pytest.param(
            lambda: [_json_response(202, {"id": "1", "status": "ready"})],
            id="post-202-invalid-status",
        ),
        pytest.param(
            lambda: [
                _json_response(202, {"id": "1", "status": "pending"}),
                _json_response(200, {"id": "1", "status": "unknown_status"}),
            ],
            id="get-200-unknown-status",
        ),
        pytest.param(
            lambda: [
                _json_response(202, {"id": "1", "status": "pending"}),
                _json_response(200, {"id": "1", "status": "failed"}),
            ],
            id="get-200-failed-missing-error-code",
        ),
    ],
)
def test_protocol_error_for_malformed_json_and_invalid_payloads(
    responses: Callable[[], list[Any]],
) -> None:
    from thonnycontrib.assistant_translate.errors import TranslationProtocolError
    from thonnycontrib.assistant_translate.http_client import TranslationHttpClient

    clock = FakeClock()
    transport = FakeHttpTransport(responses())
    client = TranslationHttpClient(
        _make_config(),
        transport=transport,
        monotonic=clock.monotonic,
        sleep=clock.sleep,
    )

    with pytest.raises(TranslationProtocolError):
        client.translate("Hello")


def test_api_key_never_leaks_in_any_error_message_or_repr() -> None:
    import urllib.error

    from thonnycontrib.assistant_translate.errors import TranslationError
    from thonnycontrib.assistant_translate.http_client import (
        HttpResponse,
        TranslationHttpClient,
    )

    secret = "super-secret-api-key-9999"
    cfg = _make_config(api_key=secret)
    cases: list[list[Any]] = [
        [
            HttpResponse(
                status_code=401,
                headers={},
                body=f'{{"error": "bad key {secret}"}}'.encode("utf-8"),
            )
        ],
        [
            HttpResponse(
                status_code=500,
                headers={},
                body=f"internal error for {secret}".encode("utf-8"),
            )
        ],
        [
            _json_response(202, {"id": "1", "status": "pending"}),
            _json_response(
                200,
                {
                    "id": "1",
                    "status": "failed",
                    "error_code": "provider_error",
                    "error_message": f"leaked {secret}",
                },
            ),
        ],
        [HttpResponse(status_code=200, headers={}, body=f"not json {secret}".encode())],
        [TimeoutError(f"timed out with {secret}")],
        [urllib.error.URLError(f"cannot reach host with {secret}")],
    ]

    for outcomes in cases:
        clock = FakeClock()
        client = TranslationHttpClient(
            cfg,
            transport=FakeHttpTransport(outcomes),
            monotonic=clock.monotonic,
            sleep=clock.sleep,
        )
        with pytest.raises(TranslationError) as exc_info:
            client.translate("Hello")
        assert secret not in str(exc_info.value)
        assert secret not in repr(exc_info.value)


class _FakeUrllibResponse:
    def __init__(
        self,
        *,
        status: int,
        headers: dict[str, str],
        body: bytes,
    ) -> None:
        self.status = status
        self.headers = headers
        self._body = body

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> _FakeUrllibResponse:
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        return None


def test_urllib_transport_builds_request_and_returns_http_response() -> None:
    import urllib.request

    from thonnycontrib.assistant_translate.http_client import (
        HttpResponse,
        UrllibHttpTransport,
    )

    captured: list[tuple[urllib.request.Request, float]] = []

    def fake_opener(
        req: urllib.request.Request,
        *,
        timeout: float,
    ) -> _FakeUrllibResponse:
        captured.append((req, timeout))
        return _FakeUrllibResponse(
            status=200,
            headers={"Content-Type": "application/json"},
            body=b'{"ok": true}',
        )

    transport = UrllibHttpTransport(opener=fake_opener)
    response = transport.request(
        "POST",
        "https://translate.example.com/api/v1/translate",
        {"Content-Type": "application/json", "X-API-Key": "secret"},
        b'{"text": "hi"}',
        7.5,
    )

    assert response == HttpResponse(
        status_code=200,
        headers={"Content-Type": "application/json"},
        body=b'{"ok": true}',
    )
    assert len(captured) == 1
    req, timeout = captured[0]
    assert req.full_url == "https://translate.example.com/api/v1/translate"
    assert req.get_method() == "POST"
    assert req.data == b'{"text": "hi"}'
    assert req.get_header("Content-type") == "application/json"
    assert req.get_header("X-api-key") == "secret"
    assert timeout == 7.5


def test_urllib_transport_catches_http_error_before_url_error_and_returns_response() -> (
    None
):
    from email.message import Message
    from io import BytesIO
    import urllib.error

    from thonnycontrib.assistant_translate.http_client import (
        HttpResponse,
        UrllibHttpTransport,
    )

    hdrs = Message()
    hdrs["Retry-After"] = "12"

    def fake_opener(req: Any, *, timeout: float) -> Any:
        raise urllib.error.HTTPError(
            req.full_url,
            429,
            "Too Many Requests",
            hdrs,
            BytesIO(b'{"error":"rate"}'),
        )

    transport = UrllibHttpTransport(opener=fake_opener)
    response = transport.request(
        "GET",
        "https://translate.example.com/api/v1/translations/1",
        {"Accept": "application/json"},
        None,
        5.0,
    )

    assert response == HttpResponse(
        status_code=429,
        headers={"Retry-After": "12"},
        body=b'{"error":"rate"}',
    )


@pytest.mark.parametrize(
    ("exc_factory", "expected_cls_name"),
    [
        (lambda: TimeoutError("timed out"), "TranslationTimeoutError"),
        (
            lambda: __import__("urllib.error", fromlist=["URLError"]).URLError(
                TimeoutError("timed out")
            ),
            "TranslationTimeoutError",
        ),
        (
            lambda: __import__("urllib.error", fromlist=["URLError"]).URLError(
                "connection refused"
            ),
            "TranslationNetworkError",
        ),
        (lambda: OSError("network unreachable"), "TranslationNetworkError"),
    ],
)
def test_urllib_transport_maps_timeout_url_error_and_os_error(
    exc_factory: Callable[[], BaseException],
    expected_cls_name: str,
) -> None:
    from thonnycontrib.assistant_translate import errors
    from thonnycontrib.assistant_translate.http_client import UrllibHttpTransport

    expected_cls = getattr(errors, expected_cls_name)

    def fake_opener(req: Any, *, timeout: float) -> Any:
        raise exc_factory()

    transport = UrllibHttpTransport(opener=fake_opener)

    with pytest.raises(expected_cls):
        transport.request(
            "POST",
            "https://translate.example.com/api/v1/translate",
            {},
            b"{}",
            5.0,
        )


def test_urllib_transport_is_default_in_translation_http_client(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import urllib.request

    from thonnycontrib.assistant_translate.http_client import (
        TranslationHttpClient,
        TranslationResult,
    )

    captured: list[tuple[urllib.request.Request, float]] = []

    def fake_urlopen(
        req: urllib.request.Request,
        *,
        timeout: float,
    ) -> _FakeUrllibResponse:
        captured.append((req, timeout))
        return _FakeUrllibResponse(
            status=200,
            headers={"Content-Type": "application/json"},
            body=json.dumps(
                {
                    "id": "tr-default",
                    "status": "ready",
                    "translated_text": "Дефолт",
                    "cached": True,
                    "provider": "openrouter",
                    "model": "gpt-4o-mini",
                }
            ).encode("utf-8"),
        )

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    client = TranslationHttpClient(_make_config())
    result = client.translate("Default transport")

    assert result == TranslationResult(
        id="tr-default",
        translated_text="Дефолт",
        cached=True,
        provider="openrouter",
        model="gpt-4o-mini",
    )
    assert len(captured) == 1
    req, timeout = captured[0]
    assert req.full_url == "https://translate.example.com/api/v1/translate"
    assert req.get_method() == "POST"
    assert req.get_header("X-api-key") == "secret-key-123"
    assert timeout == 10.0
    assert "tkinter" not in sys.modules
    assert "thonny" not in sys.modules
