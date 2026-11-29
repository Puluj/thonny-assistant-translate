import logging
import sys
from types import SimpleNamespace
from typing import Any, Callable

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


class _FakeFullWorkbench(InMemoryConfigStore):
    def __init__(
        self,
        *,
        assistant_view: Any = None,
        raise_on_add_view: Exception | None = None,
    ) -> None:
        super().__init__()
        self.assistant_view = assistant_view
        self.raise_on_add_view = raise_on_add_view
        self.get_view_calls: list[tuple[str, bool]] = []
        self.added_views: list[tuple[Any, str, str, bool]] = []
        self.added_commands: list[dict[str, Any]] = []
        self.bindings: list[tuple[str, Callable[..., Any], bool]] = []

    def add_view(
        self,
        cls: Any,
        label: str,
        default_location: str,
        visible_by_default: bool = False,
    ) -> None:
        if self.raise_on_add_view is not None:
            raise self.raise_on_add_view
        self.added_views.append((cls, label, default_location, visible_by_default))

    def add_command(
        self,
        command_id: str,
        menu_name: str,
        command_label: str,
        handler: Callable[[], None],
        *,
        tester: Callable[[], bool] | None = None,
    ) -> None:
        self.added_commands.append(
            {
                "command_id": command_id,
                "menu_name": menu_name,
                "command_label": command_label,
                "handler": handler,
                "tester": tester,
            }
        )

    def bind(
        self,
        sequence: str,
        func: Callable[..., Any],
        add: bool = False,
    ) -> None:
        self.bindings.append((sequence, func, add))

    def get_view(self, view_id: str, create: bool = True) -> Any:
        self.get_view_calls.append((view_id, create))
        if view_id == "AssistantView" and self.assistant_view is not None:
            return self.assistant_view
        raise RuntimeError(f"View {view_id} not instantiated")


class _DummyTranslateView:
    pass


def test_load_plugin_registers_view_command_and_bindings_on_full_workbench() -> None:
    assistant_view = SimpleNamespace()
    wb = _FakeFullWorkbench(assistant_view=assistant_view)
    attached: list[tuple[Any, Callable[[], None]]] = []

    result = load_plugin(
        workbench_provider=lambda: wb,
        view_class=_DummyTranslateView,
        attach_button_fn=lambda view, cb: attached.append((view, cb)),
    )

    assert result is None
    assert "tkinter" not in sys.modules
    assert "thonny" not in sys.modules
    assert wb.get_view_calls == []
    assert wb.added_views == [
        (_DummyTranslateView, "Assistant Translation", "ne", False)
    ]

    assert len(wb.added_commands) == 1
    cmd = wb.added_commands[0]
    assert cmd["command_id"] == "translate_assistant"
    assert cmd["menu_name"] == "tools"
    assert cmd["command_label"] == "Translate Assistant"
    assert callable(cmd["handler"])
    assert callable(cmd["tester"])

    assert [(seq, add) for seq, _, add in wb.bindings] == [
        ("ShowView", True),
        ("WorkbenchReady", True),
    ]

    # Trigger WorkbenchReady and ShowView callbacks
    show_view_cb = wb.bindings[0][1]
    ready_cb = wb.bindings[1][1]
    ready_cb(None)
    show_view_cb(SimpleNamespace(view_id="AssistantView", view=assistant_view))

    assert len(attached) == 2
    assert attached[0][0] is assistant_view
    assert attached[1][0] is assistant_view


def test_load_plugin_isolates_add_view_exception_on_full_workbench(caplog: Any) -> None:
    caplog.set_level(logging.ERROR, logger="thonnycontrib.assistant_translate")
    wb = _FakeFullWorkbench(raise_on_add_view=RuntimeError("add_view failed"))

    result = load_plugin(
        workbench_provider=lambda: wb,
        view_class=_DummyTranslateView,
    )

    assert result is None
    matching = [
        record
        for record in caplog.records
        if record.name == "thonnycontrib.assistant_translate"
        and record.levelno == logging.ERROR
    ]
    assert len(matching) == 1
    assert matching[0].exc_info is not None
    assert "add_view failed" in str(matching[0].exc_info[1])


class _FakeWorkbenchWithConfigPage(_FakeFullWorkbench):
    def __init__(
        self,
        *,
        assistant_view: Any = None,
        raise_on_add_config_page: Exception | None = None,
    ) -> None:
        super().__init__(assistant_view=assistant_view)
        self.raise_on_add_config_page = raise_on_add_config_page
        self.added_config_pages: list[tuple[str, str, type[Any], int]] = []

    def add_configuration_page(
        self,
        key: str,
        title: str,
        page_class: type[Any],
        order: int = 90,
    ) -> None:
        if self.raise_on_add_config_page is not None:
            raise self.raise_on_add_config_page
        self.added_config_pages.append((key, title, page_class, order))


class _DummyConfigPage:
    pass


def test_load_plugin_registers_config_page_with_order_85() -> None:
    wb = _FakeWorkbenchWithConfigPage()

    result = load_plugin(
        workbench_provider=lambda: wb,
        view_class=_DummyTranslateView,
        config_page_class=_DummyConfigPage,
    )

    assert result is None
    assert "tkinter" not in sys.modules
    assert "thonny" not in sys.modules
    assert wb.get_view_calls == []
    assert wb.added_config_pages == [
        ("assistant_translate", "Assistant Translation", _DummyConfigPage, 85)
    ]


def test_load_plugin_isolates_add_configuration_page_exception(caplog: Any) -> None:
    caplog.set_level(logging.ERROR, logger="thonnycontrib.assistant_translate")
    wb = _FakeWorkbenchWithConfigPage(
        raise_on_add_config_page=RuntimeError("add_configuration_page failed")
    )

    result = load_plugin(
        workbench_provider=lambda: wb,
        view_class=_DummyTranslateView,
        config_page_class=_DummyConfigPage,
    )

    assert result is None
    matching = [
        record
        for record in caplog.records
        if record.name == "thonnycontrib.assistant_translate"
        and record.levelno == logging.ERROR
    ]
    assert len(matching) == 1
    assert matching[0].exc_info is not None
    assert "add_configuration_page failed" in str(matching[0].exc_info[1])
