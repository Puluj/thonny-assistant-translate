from __future__ import annotations

import sys
from typing import Any

from conftest import InMemoryConfigStore
import pytest

from thonnycontrib.assistant_translate.config import (
    OPTION_API_KEY,
    OPTION_HTTP_TIMEOUT_SECONDS,
    OPTION_MAX_WAIT_SECONDS,
    OPTION_SERVER_URL,
    OPTION_SOURCE_LANG,
    OPTION_TARGET_LANG,
    PluginConfig,
    register_default_options,
)
from thonnycontrib.assistant_translate.config_page import (
    CONFIG_PAGE_KEY,
    CONFIG_PAGE_ORDER,
    ConfigFormValues,
    apply_config_form,
    read_config_form_values,
    validate_config_form_values,
)
from thonnycontrib.assistant_translate.errors import PluginConfigError


class _SpyWritableStore(InMemoryConfigStore):
    def __init__(self) -> None:
        super().__init__()
        self.set_option_calls: list[tuple[str, Any]] = []

    def set_option(self, name: str, value: Any) -> None:
        self.set_option_calls.append((name, value))
        super().set_option(name, value)


def test_read_config_form_values_constants_and_headless_imports() -> None:
    assert CONFIG_PAGE_KEY == "assistant_translate"
    assert CONFIG_PAGE_ORDER == 85
    assert "tkinter" not in sys.modules
    assert "thonny" not in sys.modules


def test_read_config_form_values_reads_defaults_custom_and_none_as_empty_string() -> None:
    store = InMemoryConfigStore()
    register_default_options(store)

    defaults = read_config_form_values(store)
    assert defaults == ConfigFormValues(
        server_url="",
        api_key="",
        source_lang="en",
        target_lang="uk",
        http_timeout_seconds="10",
        max_wait_seconds="600",
    )

    store.set_option(OPTION_SERVER_URL, None)
    store.set_option(OPTION_API_KEY, None)
    store.set_option(OPTION_SOURCE_LANG, "de")
    store.set_option(OPTION_TARGET_LANG, None)
    store.set_option(OPTION_HTTP_TIMEOUT_SECONDS, 25)
    store.set_option(OPTION_MAX_WAIT_SECONDS, None)

    loaded = read_config_form_values(store)
    assert loaded == ConfigFormValues(
        server_url="",
        api_key="",
        source_lang="de",
        target_lang="",
        http_timeout_seconds="25",
        max_wait_seconds="",
    )


def test_validate_config_form_values_normalizes_valid_inputs_to_plugin_config() -> None:
    values = ConfigFormValues(
        server_url="  https://example.com/  ",
        api_key="  sk-secret-token  ",
        source_lang="  EN  ",
        target_lang="  UK  ",
        http_timeout_seconds=" 15 ",
        max_wait_seconds=" 300 ",
    )

    config = validate_config_form_values(values)

    assert config == PluginConfig(
        server_url="https://example.com",
        api_key="sk-secret-token",
        source_lang="en",
        target_lang="uk",
        http_timeout_seconds=15,
        max_wait_seconds=300,
    )
    assert type(config.http_timeout_seconds) is int
    assert type(config.max_wait_seconds) is int


@pytest.mark.parametrize(
    "bad_timeout",
    ["", "   ", "10.0", "10.5", "1e2", "-1", "0", "abc", "١٠"],
)
def test_validate_config_form_values_rejects_invalid_timeouts(bad_timeout: str) -> None:
    values = ConfigFormValues(
        server_url="https://example.com",
        api_key="sk-secret-token",
        source_lang="en",
        target_lang="uk",
        http_timeout_seconds=bad_timeout,
        max_wait_seconds="300",
    )

    with pytest.raises(PluginConfigError) as exc_info:
        validate_config_form_values(values)

    assert exc_info.value.option_key == OPTION_HTTP_TIMEOUT_SECONDS


def test_validate_config_form_values_rejects_max_wait_less_than_http_timeout() -> None:
    values = ConfigFormValues(
        server_url="https://example.com",
        api_key="sk-secret-token",
        source_lang="en",
        target_lang="uk",
        http_timeout_seconds="30",
        max_wait_seconds="10",
    )

    with pytest.raises(PluginConfigError) as exc_info:
        validate_config_form_values(values)

    assert exc_info.value.option_key == OPTION_MAX_WAIT_SECONDS


def test_apply_config_form_saves_all_six_normalized_options_with_int_timeouts() -> None:
    store = _SpyWritableStore()
    register_default_options(store)
    values = ConfigFormValues(
        server_url=" https://example.com/ ",
        api_key=" secret-key ",
        source_lang=" EN ",
        target_lang=" UK ",
        http_timeout_seconds="15",
        max_wait_seconds="300",
    )

    ok, error_message = apply_config_form(store, values)

    assert ok is True
    assert error_message is None
    assert dict(store.set_option_calls) == {
        OPTION_SERVER_URL: "https://example.com",
        OPTION_API_KEY: "secret-key",
        OPTION_SOURCE_LANG: "en",
        OPTION_TARGET_LANG: "uk",
        OPTION_HTTP_TIMEOUT_SECONDS: 15,
        OPTION_MAX_WAIT_SECONDS: 300,
    }
    assert type(store.options[OPTION_HTTP_TIMEOUT_SECONDS]) is int
    assert type(store.options[OPTION_MAX_WAIT_SECONDS]) is int


def test_apply_config_form_rolls_back_atomically_and_does_not_leak_api_key() -> None:
    store = _SpyWritableStore()
    register_default_options(store)
    store.options[OPTION_SERVER_URL] = "https://previous.example.com"

    values = ConfigFormValues(
        server_url="not-a-valid-url",
        api_key="sk-top-secret-api-key-999",
        source_lang="en",
        target_lang="uk",
        http_timeout_seconds="15",
        max_wait_seconds="300",
    )

    ok, error_message = apply_config_form(store, values)

    assert ok is False
    assert isinstance(error_message, str)
    assert error_message != ""
    assert "sk-top-secret-api-key-999" not in error_message
    assert store.set_option_calls == []
    assert store.options[OPTION_SERVER_URL] == "https://previous.example.com"
