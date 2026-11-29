"""Headless HTTP client for the Assistant Translate service."""

from __future__ import annotations

from dataclasses import dataclass
import json
import time
from typing import Any, Callable, Mapping, Protocol

from .config import PluginConfig
from .errors import TranslationProtocolError, TranslationRequestError
from .i18n import tr
from .text_prep import validate_text_length

VALID_CONTENT_FORMATS = frozenset({"plain", "rst"})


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


class TranslationHttpClient:
    """Headless HTTP client implementing POST /api/v1/translate."""

    def __init__(
        self,
        config: PluginConfig,
        *,
        transport: HttpTransport,
        monotonic: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._config = config
        self._transport = transport
        self._monotonic = monotonic
        self._sleep = sleep

    def translate(
        self,
        text: str,
        *,
        content_format: str = "plain",
        cancel_event: CancelEvent | None = None,
    ) -> TranslationResult:
        """Translate text via POST /api/v1/translate."""
        if not isinstance(text, str) or not text.strip():
            raise TranslationRequestError(tr("Text to translate must not be empty."))
        if content_format not in VALID_CONTENT_FORMATS:
            raise TranslationRequestError(
                tr("Unsupported content format: {content_format}.").format(
                    content_format=content_format
                )
            )
        validate_text_length(text)

        base_url = self._config.server_url.rstrip("/")
        post_url = f"{base_url}/api/v1/translate"
        headers = {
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

        response = self._transport.request(
            "POST",
            post_url,
            headers,
            payload,
            float(self._config.http_timeout_seconds),
        )
        data = self._decode_json_object(response.body)
        if response.status_code == 200:
            return self._parse_ready_result(data, default_cached=True)
        raise TranslationProtocolError()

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
        )
