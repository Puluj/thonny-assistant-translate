"""Headless HTTP client for the Assistant Translate service."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import math
import time
from typing import Any, Callable, Mapping, Protocol
import urllib.error
from urllib.parse import quote
import urllib.request

from .config import PluginConfig
from .errors import (
    TranslationAuthError,
    TranslationCancelledError,
    TranslationNetworkError,
    TranslationNotFoundError,
    TranslationPayloadTooLargeError,
    TranslationProtocolError,
    TranslationProviderError,
    TranslationRateLimitError,
    TranslationRequestError,
    TranslationServerError,
    TranslationTimeoutError,
)
from .i18n import tr
from .text_prep import validate_text_length

VALID_CONTENT_FORMATS = frozenset({"plain", "rst"})
DEFAULT_POLL_AFTER_SECONDS: float = 2.0


@dataclass(frozen=True)
class HttpResponse:
    """Minimal HTTP response returned by an HttpTransport."""

    status_code: int
    headers: Mapping[str, str]
    body: bytes


@dataclass(frozen=True)
class TranslationResult:
    """Completed translation returned by TranslationHttpClient."""

    id: str
    translated_text: str
    cached: bool
    provider: str | None = None
    model: str | None = None
    content_format: str = field(default="plain", compare=False)


class HttpTransport(Protocol):
    """Abstract HTTP transport seam for dependency injection."""

    def request(
        self,
        method: str,
        url: str,
        headers: Mapping[str, str],
        body: bytes | None,
        timeout: float,
    ) -> HttpResponse: ...


class CancelEvent(Protocol):
    """Cancellation signal compatible with threading.Event."""

    def is_set(self) -> bool: ...

    def wait(self, timeout: float) -> bool: ...


class UrllibHttpTransport:
    """Standard-library urllib.request implementation of HttpTransport."""

    def __init__(
        self,
        opener: Callable[..., Any] | None = None,
    ) -> None:
        self._opener = opener

    def request(
        self,
        method: str,
        url: str,
        headers: Mapping[str, str],
        body: bytes | None,
        timeout: float,
    ) -> HttpResponse:
        req = urllib.request.Request(
            url=url,
            data=body,
            headers=dict(headers),
            method=method,
        )
        opener = self._opener if self._opener is not None else urllib.request.urlopen
        try:
            with opener(req, timeout=timeout) as resp:
                raw_headers = dict(resp.headers.items()) if resp.headers is not None else {}
                return HttpResponse(
                    status_code=int(resp.status),
                    headers=raw_headers,
                    body=resp.read(),
                )
        except urllib.error.HTTPError as exc:
            raw_headers = dict(exc.headers.items()) if exc.headers is not None else {}
            raw_body = exc.read() if hasattr(exc, "read") else b""
            return HttpResponse(
                status_code=int(exc.code),
                headers=raw_headers,
                body=raw_body,
            )
        except TimeoutError as exc:
            raise TranslationTimeoutError() from exc
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, TimeoutError):
                raise TranslationTimeoutError() from exc
            raise TranslationNetworkError() from exc
        except OSError as exc:
            raise TranslationNetworkError() from exc


class TranslationHttpClient:
    """Headless HTTP client implementing POST /api/v1/translate and polling."""

    def __init__(
        self,
        config: PluginConfig,
        *,
        transport: HttpTransport | None = None,
        monotonic: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._config = config
        self._transport = transport if transport is not None else UrllibHttpTransport()
        self._monotonic = monotonic
        self._sleep = sleep

    def translate(
        self,
        text: str,
        *,
        content_format: str = "plain",
        cancel_event: CancelEvent | None = None,
    ) -> TranslationResult:
        """Translate text via POST /api/v1/translate with async 202 polling."""
        if not isinstance(text, str) or not text.strip():
            raise TranslationRequestError(tr("Text to translate must not be empty."))
        if content_format not in VALID_CONTENT_FORMATS:
            raise TranslationRequestError(
                tr("Unsupported content format: {content_format}.").format(
                    content_format=content_format
                )
            )
        validate_text_length(text)
        self._check_cancelled(cancel_event)

        deadline = self._monotonic() + float(self._config.max_wait_seconds)
        base_url = self._config.server_url.rstrip("/")
        post_url = f"{base_url}/api/v1/translate"
        post_headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "X-API-Key": self._config.api_key,
        }
        payload = json.dumps(
            {
                "text": text,
                "source_lang": self._config.source_lang,
                "target_lang": self._config.target_lang,
                "content_format": content_format,
            }
        ).encode("utf-8")

        response = self._send_request(
            "POST",
            post_url,
            post_headers,
            payload,
            self._compute_request_timeout(deadline),
        )
        if response.status_code not in {200, 202}:
            self._raise_for_http_status(response)

        data = self._decode_json_object(response.body)
        if response.status_code == 200:
            return self._parse_ready_result(
                data,
                default_cached=True,
                content_format=content_format,
            )

        status = data.get("status")
        if status not in {"pending", "processing"}:
            raise TranslationProtocolError()
        translation_id = data.get("id")
        if not isinstance(translation_id, str) or not translation_id:
            raise TranslationProtocolError()

        poll_after = self._parse_poll_after(data.get("poll_after_seconds"))
        get_url = f"{base_url}/api/v1/translations/{quote(translation_id, safe='')}"
        get_headers = {
            "Accept": "application/json",
            "X-API-Key": self._config.api_key,
        }

        while True:
            self._check_cancelled(cancel_event)
            self._wait_before_poll(poll_after, deadline, cancel_event)
            self._check_cancelled(cancel_event)

            poll_response = self._send_request(
                "GET",
                get_url,
                get_headers,
                None,
                self._compute_request_timeout(deadline),
            )
            if poll_response.status_code != 200:
                self._raise_for_http_status(poll_response)

            poll_data = self._decode_json_object(poll_response.body)
            poll_status = poll_data.get("status")
            if poll_status == "ready":
                return self._parse_ready_result(
                    poll_data,
                    default_cached=False,
                    content_format=content_format,
                )
            if poll_status in {"pending", "processing"}:
                poll_after = self._parse_poll_after(poll_data.get("poll_after_seconds"))
                continue
            if poll_status == "failed":
                self._raise_for_failed_status(poll_data)
            raise TranslationProtocolError()

    def _send_request(
        self,
        method: str,
        url: str,
        headers: Mapping[str, str],
        body: bytes | None,
        timeout: float,
    ) -> HttpResponse:
        try:
            return self._transport.request(method, url, headers, body, timeout)
        except urllib.error.HTTPError as exc:
            raw_headers = dict(exc.headers.items()) if exc.headers is not None else {}
            raw_body = exc.read() if hasattr(exc, "read") else b""
            return HttpResponse(
                status_code=int(exc.code),
                headers=raw_headers,
                body=raw_body,
            )
        except TimeoutError as exc:
            raise TranslationTimeoutError() from exc
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, TimeoutError):
                raise TranslationTimeoutError() from exc
            raise TranslationNetworkError() from exc
        except OSError as exc:
            raise TranslationNetworkError() from exc

    @staticmethod
    def _raise_for_http_status(response: HttpResponse) -> None:
        code = response.status_code
        if code in {400, 422}:
            raise TranslationRequestError(status_code=code)
        if code in {401, 403}:
            raise TranslationAuthError(status_code=code)
        if code == 404:
            raise TranslationNotFoundError(status_code=code)
        if code == 413:
            raise TranslationPayloadTooLargeError(status_code=code)
        if code == 429:
            retry_after = TranslationHttpClient._parse_retry_after(response.headers)
            raise TranslationRateLimitError(status_code=429, retry_after=retry_after)
        raise TranslationServerError(status_code=code)

    @staticmethod
    def _parse_retry_after(headers: Mapping[str, str]) -> int | None:
        for key, value in headers.items():
            if key.lower() == "retry-after":
                try:
                    parsed = int(value.strip())
                except (AttributeError, ValueError):
                    return None
                return parsed if parsed >= 0 else None
        return None

    @staticmethod
    def _raise_for_failed_status(poll_data: Mapping[str, Any]) -> None:
        error_code = poll_data.get("error_code")
        if not isinstance(error_code, str) or not error_code:
            raise TranslationProtocolError()
        if error_code == "rate_limited":
            raise TranslationRateLimitError(error_code="rate_limited")
        if error_code == "timeout":
            raise TranslationTimeoutError(error_code="timeout")
        raise TranslationProviderError(error_code=error_code)

    @staticmethod
    def _check_cancelled(cancel_event: CancelEvent | None) -> None:
        if cancel_event is not None and cancel_event.is_set():
            raise TranslationCancelledError()

    def _compute_request_timeout(self, deadline: float) -> float:
        remaining = deadline - self._monotonic()
        if remaining <= 0:
            raise TranslationTimeoutError()
        return min(float(self._config.http_timeout_seconds), remaining)

    def _wait_before_poll(
        self,
        poll_after: float,
        deadline: float,
        cancel_event: CancelEvent | None,
    ) -> None:
        remaining = deadline - self._monotonic()
        if remaining <= 0:
            raise TranslationTimeoutError()
        delay = min(poll_after, remaining)
        if cancel_event is not None:
            if cancel_event.wait(delay):
                raise TranslationCancelledError()
        else:
            self._sleep(delay)

    @staticmethod
    def _parse_poll_after(raw_value: Any) -> float:
        if isinstance(raw_value, bool) or not isinstance(raw_value, (int, float)):
            return DEFAULT_POLL_AFTER_SECONDS
        value = float(raw_value)
        if not math.isfinite(value) or value <= 0:
            return DEFAULT_POLL_AFTER_SECONDS
        return value

    @staticmethod
    def _decode_json_object(raw_body: bytes) -> dict[str, Any]:
        try:
            decoded = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise TranslationProtocolError() from exc
        if not isinstance(decoded, dict):
            raise TranslationProtocolError()
        return decoded

    @staticmethod
    def _parse_ready_result(
        data: Mapping[str, Any],
        *,
        default_cached: bool,
        content_format: str = "plain",
    ) -> TranslationResult:
        if data.get("status") != "ready":
            raise TranslationProtocolError()
        translation_id = data.get("id")
        translated_text = data.get("translated_text")
        if not isinstance(translation_id, str) or not translation_id:
            raise TranslationProtocolError()
        if not isinstance(translated_text, str):
            raise TranslationProtocolError()
        raw_cached = data.get("cached", default_cached)
        if not isinstance(raw_cached, bool):
            raise TranslationProtocolError()
        provider = data.get("provider")
        model = data.get("model")
        if provider is not None and not isinstance(provider, str):
            raise TranslationProtocolError()
        if model is not None and not isinstance(model, str):
            raise TranslationProtocolError()
        return TranslationResult(
            id=translation_id,
            translated_text=translated_text,
            cached=raw_cached,
            provider=provider,
            model=model,
            content_format=content_format,
        )
