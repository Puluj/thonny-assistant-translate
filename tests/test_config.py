from dataclasses import FrozenInstanceError
import sys
from typing import get_type_hints

import pytest

from conftest import InMemoryConfigStore


def test_register_default_options_sets_all_six_defaults(
    config_store: InMemoryConfigStore,
) -> None:
    from thonnycontrib.assistant_translate.config import register_default_options

    register_default_options(config_store)

    assert config_store.defaults == {
        "assistant_translate.server_url": "",
        "assistant_translate.api_key": "",
        "assistant_translate.source_lang": "en",
        "assistant_translate.target_lang": "uk",
        "assistant_translate.http_timeout_seconds": 10,
        "assistant_translate.max_wait_seconds": 600,
    }
    assert config_store.get_option("assistant_translate.server_url") == ""
    assert config_store.get_option("assistant_translate.api_key") == ""
    assert config_store.get_option("assistant_translate.source_lang") == "en"
    assert config_store.get_option("assistant_translate.target_lang") == "uk"
    assert config_store.get_option("assistant_translate.http_timeout_seconds") == 10
    assert (
        type(config_store.get_option("assistant_translate.http_timeout_seconds"))
        is int
    )
    assert config_store.get_option("assistant_translate.max_wait_seconds") == 600
    assert type(config_store.get_option("assistant_translate.max_wait_seconds")) is int


def test_load_plugin_config_valid_normalizes_values_and_uses_defaults(
    config_store: InMemoryConfigStore,
) -> None:
    from thonnycontrib.assistant_translate.config import (
        PluginConfig,
        load_plugin_config,
        register_default_options,
    )

    register_default_options(config_store)
    config_store.set_option(
        "assistant_translate.server_url",
        " https://translate.example.com/ ",
    )
    config_store.set_option("assistant_translate.api_key", " test-token ")

    config = load_plugin_config(config_store)

    assert isinstance(config, PluginConfig)
    assert config.server_url == "https://translate.example.com"
    assert config.api_key == "test-token"
    assert config.source_lang == "en"
    assert config.target_lang == "uk"
    assert config.http_timeout_seconds == 10
    assert type(config.http_timeout_seconds) is int
    assert config.max_wait_seconds == 600
    assert type(config.max_wait_seconds) is int


def test_load_plugin_config_valid_normalizes_custom_languages_and_boundary_timeouts(
    config_store: InMemoryConfigStore,
) -> None:
    from thonnycontrib.assistant_translate.config import load_plugin_config

    config_store.set_option(
        "assistant_translate.server_url",
        "  http://127.0.0.1:5000///  ",
    )
    config_store.set_option("assistant_translate.api_key", "  sk-live-01  ")
    config_store.set_option("assistant_translate.source_lang", "  pt-BR  ")
    config_store.set_option("assistant_translate.target_lang", "  uk  ")
    config_store.set_option("assistant_translate.http_timeout_seconds", 15)
    config_store.set_option("assistant_translate.max_wait_seconds", 15)

    config = load_plugin_config(config_store)

    assert config.server_url == "http://127.0.0.1:5000"
    assert config.api_key == "sk-live-01"
    assert config.source_lang == "pt-br"
    assert config.target_lang == "uk"
    assert config.http_timeout_seconds == 15
    assert type(config.http_timeout_seconds) is int
    assert config.max_wait_seconds == 15
    assert type(config.max_wait_seconds) is int


def test_plugin_config_is_immutable(config_store: InMemoryConfigStore) -> None:
    from thonnycontrib.assistant_translate.config import (
        load_plugin_config,
        register_default_options,
    )

    register_default_options(config_store)
    config_store.set_option(
        "assistant_translate.server_url",
        "https://translate.example.com",
    )
    config_store.set_option("assistant_translate.api_key", "test-token")

    config = load_plugin_config(config_store)

    with pytest.raises(FrozenInstanceError):
        config.server_url = "https://other.example.com"  # type: ignore[misc]

    with pytest.raises(FrozenInstanceError):
        config.api_key = "other-token"  # type: ignore[misc]

    assert config.server_url == "https://translate.example.com"
    assert config.api_key == "test-token"


def test_plugin_config_repr_and_str_hide_api_key(
    config_store: InMemoryConfigStore,
) -> None:
    from thonnycontrib.assistant_translate.config import (
        load_plugin_config,
        register_default_options,
    )

    register_default_options(config_store)
    config_store.set_option(
        "assistant_translate.server_url",
        "https://translate.example.com",
    )
    config_store.set_option(
        "assistant_translate.api_key",
        "super-secret-api-token-9876",
    )

    config = load_plugin_config(config_store)
    config_repr = repr(config)
    config_str = str(config)

    assert "super-secret-api-token-9876" not in config_repr
    assert "super-secret-api-token-9876" not in config_str
    assert "api_key" not in config_repr
    assert "https://translate.example.com" in config_repr


def test_i18n_tr_default_headless_fallback_returns_original_message() -> None:
    from thonnycontrib.assistant_translate.i18n import tr

    assert (
        tr("Missing configuration option: assistant_translate.server_url")
        == "Missing configuration option: assistant_translate.server_url"
    )
    assert "tkinter" not in sys.modules


def _configure_valid_options(config_store: InMemoryConfigStore) -> None:
    config_store.set_option(
        "assistant_translate.server_url",
        "https://translate.example.com",
    )
    config_store.set_option(
        "assistant_translate.api_key",
        "super-secret-token-xyz-999",
    )
    config_store.set_option("assistant_translate.source_lang", "en")
    config_store.set_option("assistant_translate.target_lang", "uk")
    config_store.set_option("assistant_translate.http_timeout_seconds", 10)
    config_store.set_option("assistant_translate.max_wait_seconds", 600)


def test_plugin_config_error_hierarchy_and_default_empty_store_validation(
    config_store: InMemoryConfigStore,
) -> None:
    from thonnycontrib.assistant_translate.config import (
        load_plugin_config,
        register_default_options,
    )
    from thonnycontrib.assistant_translate.errors import (
        AssistantTranslateError,
        PluginConfigError,
    )

    assert issubclass(AssistantTranslateError, Exception)
    assert issubclass(PluginConfigError, AssistantTranslateError)

    direct_error = PluginConfigError(
        "assistant_translate.server_url",
        "Invalid option assistant_translate.server_url",
    )
    assert direct_error.option_key == "assistant_translate.server_url"
    assert str(direct_error) == "Invalid option assistant_translate.server_url"

    register_default_options(config_store)
    with pytest.raises(PluginConfigError) as exc_info:
        load_plugin_config(config_store)

    err = exc_info.value
    message = str(err)
    assert isinstance(err, AssistantTranslateError)
    assert err.option_key == "assistant_translate.server_url"
    assert "assistant_translate.server_url" in message
    assert message.isascii()
    assert len(message) > len("assistant_translate.server_url")
    assert "tkinter" not in sys.modules


@pytest.mark.parametrize(
    "invalid_url",
    [
        pytest.param("", id="empty"),
        pytest.param("   \t\n  ", id="whitespace-only"),
        pytest.param("translate.example.com", id="missing-scheme"),
        pytest.param("ftp://translate.example.com", id="unsupported-scheme-ftp"),
        pytest.param("http://", id="missing-host"),
        pytest.param("https://:8080", id="port-without-host"),
        pytest.param("https://translate.example.com/api v1", id="space-in-path"),
        pytest.param("https://translate example.com", id="space-in-host"),
        pytest.param(None, id="none"),
        pytest.param(12345, id="int"),
        pytest.param(["https://translate.example.com"], id="list"),
    ],
)
def test_load_plugin_config_rejects_invalid_server_url_without_leaking_api_key(
    config_store: InMemoryConfigStore,
    invalid_url: object,
) -> None:
    from thonnycontrib.assistant_translate.config import load_plugin_config
    from thonnycontrib.assistant_translate.errors import (
        AssistantTranslateError,
        PluginConfigError,
    )

    _configure_valid_options(config_store)
    config_store.set_option("assistant_translate.server_url", invalid_url)

    with pytest.raises(PluginConfigError) as exc_info:
        load_plugin_config(config_store)

    err = exc_info.value
    message = str(err)
    assert isinstance(err, AssistantTranslateError)
    assert err.option_key == "assistant_translate.server_url"
    assert "assistant_translate.server_url" in message
    assert message.isascii()
    assert len(message) > len("assistant_translate.server_url")
    assert "super-secret-token-xyz-999" not in message
    assert "super-secret-token-xyz-999" not in repr(err)


@pytest.mark.parametrize(
    ("invalid_api_key", "secret_fragment"),
    [
        pytest.param("", None, id="empty"),
        pytest.param("   \t\n  ", None, id="whitespace-only"),
        pytest.param(None, None, id="none"),
        pytest.param(987654321, "987654321", id="int-non-str"),
        pytest.param(
            ["secret-token-in-list"],
            "secret-token-in-list",
            id="list-non-str",
        ),
        pytest.param(True, None, id="bool-non-str"),
    ],
)
def test_load_plugin_config_rejects_invalid_api_key_without_leaking_secret(
    config_store: InMemoryConfigStore,
    invalid_api_key: object,
    secret_fragment: str | None,
) -> None:
    from thonnycontrib.assistant_translate.config import load_plugin_config
    from thonnycontrib.assistant_translate.errors import (
        AssistantTranslateError,
        PluginConfigError,
    )

    _configure_valid_options(config_store)
    config_store.set_option("assistant_translate.api_key", invalid_api_key)

    with pytest.raises(PluginConfigError) as exc_info:
        load_plugin_config(config_store)

    err = exc_info.value
    message = str(err)
    assert isinstance(err, AssistantTranslateError)
    assert err.option_key == "assistant_translate.api_key"
    assert "assistant_translate.api_key" in message
    assert message.isascii()
    assert len(message) > len("assistant_translate.api_key")
    if secret_fragment is not None:
        assert secret_fragment not in message
        assert secret_fragment not in repr(err)


@pytest.mark.parametrize(
    "option_key",
    [
        "assistant_translate.source_lang",
        "assistant_translate.target_lang",
    ],
)
@pytest.mark.parametrize(
    ("raw_lang", "expected_lang"),
    [
        pytest.param("  pt-BR  ", "pt-br", id="spaces-mixed-case-region"),
        pytest.param(" ZH-Hans ", "zh-hans", id="spaces-script-subtag"),
        pytest.param("fil", "fil", id="three-letter-primary"),
        pytest.param("en-USA", "en-usa", id="three-letter-region"),
        pytest.param("es-419", "es-419", id="numeric-region-subtag"),
        pytest.param("zh-Hant-TW", "zh-hant-tw", id="ten-char-zh-hant-tw"),
        pytest.param("sr-Cyrl-RS", "sr-cyrl-rs", id="ten-char-sr-cyrl-rs"),
        pytest.param("  zh-Hant-TW  ", "zh-hant-tw", id="spaces-ten-char-boundary"),
        pytest.param("\tUK\n", "uk", id="tab-newline-uppercase"),
    ],
)
def test_load_plugin_config_normalizes_valid_bcp47_language_codes(
    config_store: InMemoryConfigStore,
    option_key: str,
    raw_lang: str,
    expected_lang: str,
) -> None:
    from thonnycontrib.assistant_translate.config import load_plugin_config

    _configure_valid_options(config_store)
    config_store.set_option(option_key, raw_lang)

    config = load_plugin_config(config_store)

    if option_key == "assistant_translate.source_lang":
        assert config.source_lang == expected_lang
        assert config.target_lang == "uk"
    else:
        assert config.target_lang == expected_lang
        assert config.source_lang == "en"
    assert "tkinter" not in sys.modules


@pytest.mark.parametrize(
    "option_key",
    [
        "assistant_translate.source_lang",
        "assistant_translate.target_lang",
    ],
)
@pytest.mark.parametrize(
    "invalid_lang",
    [
        pytest.param("", id="empty"),
        pytest.param("   ", id="whitespace-only"),
        pytest.param("e", id="too-short"),
        pytest.param("a-us", id="single-char-primary-with-subtag"),
        pytest.param("engl", id="four-letter-primary"),
        pytest.param("en1", id="digits-in-primary"),
        pytest.param("12", id="digits-only-primary"),
        pytest.param("-en", id="leading-hyphen"),
        pytest.param("en-", id="trailing-hyphen"),
        pytest.param("en--us", id="double-hyphen"),
        pytest.param("en-a", id="single-letter-subtag"),
        pytest.param("en-1", id="single-digit-subtag"),
        pytest.param("en-latnx", id="five-char-subtag"),
        pytest.param("zh-hans-cn1", id="too-long-11-zh-hans-cn1"),
        pytest.param("eng-latn-us", id="too-long-11-eng-latn-us"),
        pytest.param("sr-cyrl-srb", id="too-long-11-sr-cyrl-srb"),
        pytest.param("pt_BR", id="underscore"),
        pytest.param("ук", id="cyrillic"),
        pytest.param("en-ук", id="cyrillic-subtag"),
        pytest.param("en-١٢", id="arabic-indic-digits"),
        pytest.param("en uk", id="space-inside"),
        pytest.param("en\nuk", id="newline-inside"),
        pytest.param(None, id="none"),
        pytest.param(42, id="int"),
        pytest.param(True, id="bool"),
    ],
)
def test_load_plugin_config_rejects_invalid_language_codes(
    config_store: InMemoryConfigStore,
    option_key: str,
    invalid_lang: object,
) -> None:
    from thonnycontrib.assistant_translate.config import load_plugin_config
    from thonnycontrib.assistant_translate.errors import (
        AssistantTranslateError,
        PluginConfigError,
    )

    _configure_valid_options(config_store)
    config_store.set_option(option_key, invalid_lang)

    with pytest.raises(PluginConfigError) as exc_info:
        load_plugin_config(config_store)

    err = exc_info.value
    message = str(err)
    assert isinstance(err, AssistantTranslateError)
    assert err.option_key == option_key
    assert option_key in message
    assert message.isascii()
    assert len(message) > len(option_key)
    assert "super-secret-token-xyz-999" not in message
    assert "super-secret-token-xyz-999" not in repr(err)
    assert "tkinter" not in sys.modules


@pytest.mark.parametrize(
    ("http_timeout", "max_wait"),
    [
        pytest.param(1, 1, id="min-positive-int-equal"),
        pytest.param(15, 15, id="equal-custom-int"),
        pytest.param(1, 600, id="min-http-default-max-wait"),
    ],
)
def test_plugin_config_timeout_type_hints_and_positive_int_boundaries(
    config_store: InMemoryConfigStore,
    http_timeout: int,
    max_wait: int,
) -> None:
    from thonnycontrib.assistant_translate.config import (
        PluginConfig,
        load_plugin_config,
    )

    hints = get_type_hints(PluginConfig)
    assert hints["http_timeout_seconds"] is int
    assert hints["max_wait_seconds"] is int

    _configure_valid_options(config_store)
    config_store.set_option(
        "assistant_translate.http_timeout_seconds",
        http_timeout,
    )
    config_store.set_option("assistant_translate.max_wait_seconds", max_wait)

    config = load_plugin_config(config_store)

    assert config.http_timeout_seconds == http_timeout
    assert type(config.http_timeout_seconds) is int
    assert config.max_wait_seconds == max_wait
    assert type(config.max_wait_seconds) is int
    assert "tkinter" not in sys.modules


@pytest.mark.parametrize(
    "invalid_timeout",
    [
        pytest.param(0, id="zero-int"),
        pytest.param(0.0, id="zero-float"),
        pytest.param(-1, id="negative-int"),
        pytest.param(-0.5, id="negative-float"),
        pytest.param(1.0, id="one-float"),
        pytest.param(10.0, id="ten-float"),
        pytest.param(0.5, id="fraction-below-one-float"),
        pytest.param(15.5, id="fraction-float"),
        pytest.param(True, id="bool-true"),
        pytest.param(False, id="bool-false"),
        pytest.param(float("nan"), id="nan"),
        pytest.param(float("inf"), id="pos-inf"),
        pytest.param(float("-inf"), id="neg-inf"),
        pytest.param("10", id="numeric-str"),
        pytest.param("abc", id="non-numeric-str"),
        pytest.param(None, id="none"),
    ],
)
def test_load_plugin_config_rejects_invalid_http_timeout_seconds(
    config_store: InMemoryConfigStore,
    invalid_timeout: object,
) -> None:
    from thonnycontrib.assistant_translate.config import load_plugin_config
    from thonnycontrib.assistant_translate.errors import (
        AssistantTranslateError,
        PluginConfigError,
    )

    _configure_valid_options(config_store)
    config_store.set_option(
        "assistant_translate.http_timeout_seconds",
        invalid_timeout,
    )

    with pytest.raises(PluginConfigError) as exc_info:
        load_plugin_config(config_store)

    err = exc_info.value
    message = str(err)
    assert isinstance(err, AssistantTranslateError)
    assert err.option_key == "assistant_translate.http_timeout_seconds"
    assert "assistant_translate.http_timeout_seconds" in message
    assert message.isascii()
    assert len(message) > len("assistant_translate.http_timeout_seconds")
    assert "super-secret-token-xyz-999" not in message
    assert "super-secret-token-xyz-999" not in repr(err)
    assert "tkinter" not in sys.modules


@pytest.mark.parametrize(
    "invalid_max_wait",
    [
        pytest.param(0, id="zero-int"),
        pytest.param(0.0, id="zero-float"),
        pytest.param(-5, id="negative-int"),
        pytest.param(-0.1, id="negative-float"),
        pytest.param(9, id="less-than-http-timeout-int"),
        pytest.param(9.99, id="less-than-http-timeout-float"),
        pytest.param(10.0, id="ten-float"),
        pytest.param(600.0, id="six-hundred-float"),
        pytest.param(15.5, id="fraction-float"),
        pytest.param(0.5, id="fraction-below-one-float"),
        pytest.param(True, id="bool-true"),
        pytest.param(False, id="bool-false"),
        pytest.param(float("nan"), id="nan"),
        pytest.param(float("inf"), id="pos-inf"),
        pytest.param(float("-inf"), id="neg-inf"),
        pytest.param("600", id="numeric-str"),
        pytest.param("abc", id="non-numeric-str"),
        pytest.param(None, id="none"),
    ],
)
def test_load_plugin_config_rejects_invalid_max_wait_seconds(
    config_store: InMemoryConfigStore,
    invalid_max_wait: object,
) -> None:
    from thonnycontrib.assistant_translate.config import load_plugin_config
    from thonnycontrib.assistant_translate.errors import (
        AssistantTranslateError,
        PluginConfigError,
    )

    _configure_valid_options(config_store)
    config_store.set_option(
        "assistant_translate.max_wait_seconds",
        invalid_max_wait,
    )

    with pytest.raises(PluginConfigError) as exc_info:
        load_plugin_config(config_store)

    err = exc_info.value
    message = str(err)
    assert isinstance(err, AssistantTranslateError)
    assert err.option_key == "assistant_translate.max_wait_seconds"
    assert "assistant_translate.max_wait_seconds" in message
    assert message.isascii()
    assert len(message) > len("assistant_translate.max_wait_seconds")
    assert "super-secret-token-xyz-999" not in message
    assert "super-secret-token-xyz-999" not in repr(err)
    assert "tkinter" not in sys.modules
