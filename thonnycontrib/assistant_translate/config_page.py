"""Configuration page form model and validation for Assistant Translate."""

from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Any, Protocol

from .config import (
    DEFAULT_OPTIONS,
    OPTION_API_KEY,
    OPTION_HTTP_TIMEOUT_SECONDS,
    OPTION_MAX_WAIT_SECONDS,
    OPTION_SERVER_URL,
    OPTION_SOURCE_LANG,
    OPTION_TARGET_LANG,
    ConfigStore,
    PluginConfig,
    load_plugin_config,
)
from .errors import PluginConfigError
from .i18n import tr

CONFIG_PAGE_ORDER: int = 85
CONFIG_PAGE_KEY: str = "assistant_translate"

_STRICT_UINT_RE = re.compile(r"^[0-9]+$", re.ASCII)


class WritableConfigStore(ConfigStore, Protocol):
    """Workbench-compatible configuration store supporting `set_option`."""

    def set_option(self, name: str, value: Any) -> None: ...


@dataclass(frozen=True)
class ConfigFormValues:
    """Raw string form fields for the Assistant Translate configuration page."""

    server_url: str
    api_key: str = field(repr=False)
    source_lang: str
    target_lang: str
    http_timeout_seconds: str
    max_wait_seconds: str


class _DictConfigStore:
    """In-memory adapter to reuse `load_plugin_config` for form validation."""

    def __init__(self, options: dict[str, Any]) -> None:
        self._options = options

    def set_default(self, name: str, default_value: Any) -> None:  # pragma: no cover
        self._options.setdefault(name, default_value)

    def get_option(self, name: str, default: Any = None) -> Any:
        return self._options.get(name, default)


def _read_str_option(store: ConfigStore, key: str) -> str:
    value = store.get_option(key, DEFAULT_OPTIONS[key])
    if value is None:
        return ""
    return str(value)


def _parse_strict_positive_int(option_key: str, raw_value: str) -> int:
    stripped = raw_value.strip()
    if not _STRICT_UINT_RE.fullmatch(stripped):
        raise PluginConfigError(
            option_key,
            tr(
                f"Invalid configuration option {option_key}: "
                "expected a positive integer."
            ),
        )
    return int(stripped, 10)


def read_config_form_values(store: ConfigStore) -> ConfigFormValues:
    """Read all 6 options from `store`, converting `None` to empty string."""
    return ConfigFormValues(
        server_url=_read_str_option(store, OPTION_SERVER_URL),
        api_key=_read_str_option(store, OPTION_API_KEY),
        source_lang=_read_str_option(store, OPTION_SOURCE_LANG),
        target_lang=_read_str_option(store, OPTION_TARGET_LANG),
        http_timeout_seconds=_read_str_option(store, OPTION_HTTP_TIMEOUT_SECONDS),
        max_wait_seconds=_read_str_option(store, OPTION_MAX_WAIT_SECONDS),
    )


def validate_config_form_values(values: ConfigFormValues) -> PluginConfig:
    """Parse integer timeouts strictly and validate all fields via `load_plugin_config`."""
    http_timeout = _parse_strict_positive_int(
        OPTION_HTTP_TIMEOUT_SECONDS,
        values.http_timeout_seconds,
    )
    max_wait = _parse_strict_positive_int(
        OPTION_MAX_WAIT_SECONDS,
        values.max_wait_seconds,
    )
    temp_store = _DictConfigStore(
        {
            OPTION_SERVER_URL: values.server_url,
            OPTION_API_KEY: values.api_key,
            OPTION_SOURCE_LANG: values.source_lang,
            OPTION_TARGET_LANG: values.target_lang,
            OPTION_HTTP_TIMEOUT_SECONDS: http_timeout,
            OPTION_MAX_WAIT_SECONDS: max_wait,
        }
    )
    return load_plugin_config(temp_store)


def apply_config_form(
    store: WritableConfigStore,
    values: ConfigFormValues,
) -> tuple[bool, str | None]:
    """Validate and atomically persist all 6 options; never leaks `api_key` on error."""
    try:
        config = validate_config_form_values(values)
    except PluginConfigError as exc:
        message = str(exc)
        stripped_key = values.api_key.strip()
        if stripped_key:
            message = message.replace(stripped_key, "[REDACTED]")
        if values.api_key:
            message = message.replace(values.api_key, "[REDACTED]")
        return False, message

    store.set_option(OPTION_SERVER_URL, config.server_url)
    store.set_option(OPTION_API_KEY, config.api_key)
    store.set_option(OPTION_SOURCE_LANG, config.source_lang)
    store.set_option(OPTION_TARGET_LANG, config.target_lang)
    store.set_option(OPTION_HTTP_TIMEOUT_SECONDS, config.http_timeout_seconds)
    store.set_option(OPTION_MAX_WAIT_SECONDS, config.max_wait_seconds)
    return True, None
