import logging
import sys
from typing import Any

from conftest import InMemoryConfigStore
from thonnycontrib.assistant_translate import load_plugin


class _SpyConfigStore(InMemoryConfigStore):
    def __init__(self) -> None:
        super().__init__()
        self.get_view_calls = 0

    def get_view(self, *args: Any, **kwargs: Any) -> None:
        self.get_view_calls += 1


class _FailingSetDefaultStore(InMemoryConfigStore):
    def set_default(self, name: str, default_value: Any) -> None:
        raise RuntimeError("cannot write default")


def test_load_plugin_registers_defaults_without_get_view() -> None:
    store = _SpyConfigStore()

    result = load_plugin(workbench_provider=lambda: store)

    assert result is None
    assert store.defaults == {
        "assistant_translate.server_url": "",
        "assistant_translate.api_key": "",
        "assistant_translate.source_lang": "en",
        "assistant_translate.target_lang": "uk",
        "assistant_translate.http_timeout_seconds": 10,
        "assistant_translate.max_wait_seconds": 600,
    }
    assert store.get_view_calls == 0


def test_load_plugin_without_args_is_headless_safe_and_logs_error(
    caplog: Any,
) -> None:
    caplog.set_level(logging.ERROR, logger="thonnycontrib.assistant_translate")

    result = load_plugin()

    assert result is None
    assert "tkinter" not in sys.modules

    matching = [
        record
        for record in caplog.records
        if record.name == "thonnycontrib.assistant_translate"
        and record.levelno == logging.ERROR
    ]
    assert len(matching) == 1
    assert matching[0].exc_info is not None


def test_load_plugin_isolates_workbench_provider_exception(caplog: Any) -> None:
    caplog.set_level(logging.ERROR, logger="thonnycontrib.assistant_translate")

    def failing_provider() -> InMemoryConfigStore:
        raise RuntimeError("workbench unavailable")

    result = load_plugin(workbench_provider=failing_provider)

    assert result is None

    matching = [
        record
        for record in caplog.records
        if record.name == "thonnycontrib.assistant_translate"
        and record.levelno == logging.ERROR
    ]
    assert len(matching) == 1
    assert matching[0].exc_info is not None
    assert "workbench unavailable" in str(matching[0].exc_info[1])


def test_load_plugin_isolates_set_default_exception(caplog: Any) -> None:
    caplog.set_level(logging.ERROR, logger="thonnycontrib.assistant_translate")
    store = _FailingSetDefaultStore()

    result = load_plugin(workbench_provider=lambda: store)

    assert result is None

    matching = [
        record
        for record in caplog.records
        if record.name == "thonnycontrib.assistant_translate"
        and record.levelno == logging.ERROR
    ]
    assert len(matching) == 1
    assert matching[0].exc_info is not None
    assert "cannot write default" in str(matching[0].exc_info[1])
