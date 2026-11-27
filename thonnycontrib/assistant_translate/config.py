"""Configuration contract and Workbench option helpers for the plugin."""

from __future__ import annotations

from dataclasses import dataclass, field
import math
import re
from typing import Any, Protocol
from urllib.parse import urlsplit

from .errors import PluginConfigError
from .i18n import tr

_LANG_CODE_RE = re.compile(r"^[a-z]{2,3}(-[a-z0-9]{2,4})*$", re.ASCII)

OPTION_SERVER_URL = "assistant_translate.server_url"
OPTION_API_KEY = "assistant_translate.api_key"
OPTION_SOURCE_LANG = "assistant_translate.source_lang"
OPTION_TARGET_LANG = "assistant_translate.target_lang"
OPTION_HTTP_TIMEOUT_SECONDS = "assistant_translate.http_timeout_seconds"
OPTION_MAX_WAIT_SECONDS = "assistant_translate.max_wait_seconds"

DEFAULT_OPTIONS: dict[str, str | int] = {
    OPTION_SERVER_URL: "",
    OPTION_API_KEY: "",
    OPTION_SOURCE_LANG: "en",
    OPTION_TARGET_LANG: "uk",
    OPTION_HTTP_TIMEOUT_SECONDS: 10,
    OPTION_MAX_WAIT_SECONDS: 600,
}


class ConfigStore(Protocol):
    """Minimal Workbench-compatible configuration store protocol."""

    def set_default(self, name: str, default_value: Any) -> None: ...

    def get_option(self, name: str, default: Any = None) -> Any: ...


@dataclass(frozen=True)
class PluginConfig:
    """Immutable validated plugin configuration."""

    server_url: str
    api_key: str = field(repr=False)
    source_lang: str
    target_lang: str
    http_timeout_seconds: int | float
    max_wait_seconds: int | float


def register_default_options(store: ConfigStore) -> None:
    """Register all six default plugin options in the configuration store."""
    for key, default_value in DEFAULT_OPTIONS.items():
        store.set_default(key, default_value)


def _validate_server_url(raw_value: Any) -> str:
    if not isinstance(raw_value, str):
        raise PluginConfigError(
            OPTION_SERVER_URL,
            tr(
                f"Invalid configuration option {OPTION_SERVER_URL}: "
                "expected an http:// or https:// URL."
            ),
        )
    server_url = raw_value.strip().rstrip("/")
    if not server_url or any(ch.isspace() for ch in server_url):
        raise PluginConfigError(
            OPTION_SERVER_URL,
            tr(
                f"Invalid configuration option {OPTION_SERVER_URL}: "
                "expected a non-empty URL without whitespace."
            ),
        )
    parsed = urlsplit(server_url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise PluginConfigError(
            OPTION_SERVER_URL,
            tr(
                f"Invalid configuration option {OPTION_SERVER_URL}: "
                "expected an http:// or https:// URL with a host."
            ),
        )
    return server_url


def _validate_api_key(raw_value: Any) -> str:
    if not isinstance(raw_value, str):
        raise PluginConfigError(
            OPTION_API_KEY,
            tr(
                f"Invalid configuration option {OPTION_API_KEY}: "
                "expected a non-empty API key string."
            ),
        )
    api_key = raw_value.strip()
    if not api_key:
        raise PluginConfigError(
            OPTION_API_KEY,
            tr(
                f"Missing configuration option {OPTION_API_KEY}: "
                "expected a non-empty API key."
            ),
        )
    return api_key


def _validate_language_code(option_key: str, raw_value: Any) -> str:
    if not isinstance(raw_value, str):
        raise PluginConfigError(
            option_key,
            tr(
                f"Invalid configuration option {option_key}: "
                "expected a language code string."
            ),
        )
    lang = raw_value.strip().lower()
    if len(lang) > 10 or not _LANG_CODE_RE.fullmatch(lang):
        raise PluginConfigError(
            option_key,
            tr(
                f"Invalid configuration option {option_key}: "
                "expected an ASCII BCP 47 language code up to 10 characters."
            ),
        )
    return lang


def _validate_positive_number(option_key: str, raw_value: Any) -> int | float:
    if isinstance(raw_value, bool) or not isinstance(raw_value, (int, float)):
        raise PluginConfigError(
            option_key,
            tr(
                f"Invalid configuration option {option_key}: "
                "expected a positive number."
            ),
        )
    if not math.isfinite(raw_value) or raw_value <= 0:
        raise PluginConfigError(
            option_key,
            tr(
                f"Invalid configuration option {option_key}: "
                "expected a finite number greater than 0."
            ),
        )
    return raw_value


def load_plugin_config(store: ConfigStore) -> PluginConfig:
    """Load, validate, and normalize plugin configuration from the given store."""
    raw_server_url = store.get_option(
        OPTION_SERVER_URL,
        DEFAULT_OPTIONS[OPTION_SERVER_URL],
    )
    raw_api_key = store.get_option(
        OPTION_API_KEY,
        DEFAULT_OPTIONS[OPTION_API_KEY],
    )
    raw_source_lang = store.get_option(
        OPTION_SOURCE_LANG,
        DEFAULT_OPTIONS[OPTION_SOURCE_LANG],
    )
    raw_target_lang = store.get_option(
        OPTION_TARGET_LANG,
        DEFAULT_OPTIONS[OPTION_TARGET_LANG],
    )
    raw_http_timeout = store.get_option(
        OPTION_HTTP_TIMEOUT_SECONDS,
        DEFAULT_OPTIONS[OPTION_HTTP_TIMEOUT_SECONDS],
    )
    raw_max_wait = store.get_option(
        OPTION_MAX_WAIT_SECONDS,
        DEFAULT_OPTIONS[OPTION_MAX_WAIT_SECONDS],
    )

    server_url = _validate_server_url(raw_server_url)
    api_key = _validate_api_key(raw_api_key)
    source_lang = _validate_language_code(OPTION_SOURCE_LANG, raw_source_lang)
    target_lang = _validate_language_code(OPTION_TARGET_LANG, raw_target_lang)
    http_timeout_seconds = _validate_positive_number(
        OPTION_HTTP_TIMEOUT_SECONDS,
        raw_http_timeout,
    )
    max_wait_seconds = _validate_positive_number(
        OPTION_MAX_WAIT_SECONDS,
        raw_max_wait,
    )
    if max_wait_seconds < http_timeout_seconds:
        raise PluginConfigError(
            OPTION_MAX_WAIT_SECONDS,
            tr(
                f"Invalid configuration option {OPTION_MAX_WAIT_SECONDS}: "
                f"must be >= {OPTION_HTTP_TIMEOUT_SECONDS}."
            ),
        )

    return PluginConfig(
        server_url=server_url,
        api_key=api_key,
        source_lang=source_lang,
        target_lang=target_lang,
        http_timeout_seconds=http_timeout_seconds,
        max_wait_seconds=max_wait_seconds,
    )
