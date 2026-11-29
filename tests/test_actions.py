from __future__ import annotations

import sys
from types import SimpleNamespace
from typing import Any, Callable

from conftest import InMemoryConfigStore
from thonnycontrib.assistant_translate.actions import (
    ASSISTANT_VIEW_ID,
    COMMAND_TRANSLATE_ASSISTANT,
    CONFIG_PAGE_KEY,
    TRANSLATE_VIEW_ID,
    TranslateCoordinator,
)
from thonnycontrib.assistant_translate.config import (
    OPTION_API_KEY,
    OPTION_SERVER_URL,
    OPTION_TARGET_LANG,
    PluginConfig,
    register_default_options,
)
from thonnycontrib.assistant_translate.text_prep import MAX_TEXT_LENGTH


class FakeTextWidget:
    def __init__(self, content: str) -> None:
        self._content = content

    def get(self, start: str, end: str) -> str:
        assert start == "1.0"
        assert end == "end-1c"
        return self._content


class FakeAssistantView:
    def __init__(self, content: str) -> None:
        self.text = FakeTextWidget(content)


class FakeTranslateView:
    def __init__(self) -> None:
        self.loading_calls = 0
        self.translations: list[str] = []
        self.translation_formats: list[str] = []
        self.errors: list[str] = []
        self.bound_controllers: list[Any] = []

    def bind_controller(self, controller: Any) -> None:
        self.bound_controllers.append(controller)

    def show_loading(self) -> None:
        self.loading_calls += 1

    def show_translation(self, text: str, content_format: str = "plain") -> None:
        self.translations.append(text)
        self.translation_formats.append(content_format)

    def show_error(self, message: str) -> None:
        self.errors.append(message)


class FakeController:
    def __init__(self, view: FakeTranslateView) -> None:
        self.view = view
        self.started_calls: list[tuple[str, PluginConfig, str]] = []

    def start_translation(
        self,
        text: str,
        *,
        config: PluginConfig,
        content_format: str = "plain",
    ) -> int:
        self.started_calls.append((text, config, content_format))
        return len(self.started_calls)


class FakeWorkbench(InMemoryConfigStore):
    def __init__(
        self,
        *,
        assistant_view: FakeAssistantView | None = None,
        translate_view: FakeTranslateView | None = None,
        has_show_options: bool = True,
        show_options_error: Exception | None = None,
    ) -> None:
        super().__init__()
        register_default_options(self)
        self.assistant_view = assistant_view
        self.translate_view = translate_view or FakeTranslateView()
        self.show_view_calls: list[tuple[str, bool]] = []
        self.show_options_calls: list[str | None] = []
        self._show_options_error = show_options_error
        if not has_show_options:
            # Remove show_options from instance dict / hide via __getattribute__
            self._hide_show_options = True
        else:
            self._hide_show_options = False

    def __getattribute__(self, name: str) -> Any:
        if name == "show_options" and super().__getattribute__("_hide_show_options"):
            raise AttributeError("show_options")
        return super().__getattribute__(name)

    def get_view(self, view_id: str, create: bool = True) -> Any:
        if view_id == ASSISTANT_VIEW_ID:
            if self.assistant_view is None:
                raise RuntimeError("AssistantView is not instantiated")
            return self.assistant_view
        if view_id == TRANSLATE_VIEW_ID:
            return self.translate_view
        raise RuntimeError(f"Unknown view {view_id}")

    def show_view(self, view_id: str, set_focus: bool = True) -> Any:
        self.show_view_calls.append((view_id, set_focus))
        if view_id == TRANSLATE_VIEW_ID:
            return self.translate_view
        raise RuntimeError(f"Unknown view {view_id}")

    def show_options(self, page_key: str | None = None) -> None:
        self.show_options_calls.append(page_key)
        if self._show_options_error is not None:
            raise self._show_options_error


def _configure_valid_options(wb: FakeWorkbench) -> None:
    wb.set_option(OPTION_SERVER_URL, "https://translate.example.com")
    wb.set_option(OPTION_API_KEY, "sk-valid-key")
    wb.set_option(OPTION_TARGET_LANG, "uk")


def test_constants_and_headless_imports() -> None:
    assert CONFIG_PAGE_KEY == "assistant_translate"
    assert TRANSLATE_VIEW_ID == "AssistantTranslateView"
    assert ASSISTANT_VIEW_ID == "AssistantView"
    assert COMMAND_TRANSLATE_ASSISTANT == "translate_assistant"
    assert "tkinter" not in sys.modules
    assert "thonny" not in sys.modules


def test_translate_from_assistant_skips_when_text_is_empty_or_boilerplate() -> None:
    for raw in (
        "",
        "   \n\t ",
        "Analyzing your code ...\nWas it helpful or confusing?\nGeneral advice on dealing with errors.",
    ):
        wb = FakeWorkbench(assistant_view=FakeAssistantView(raw))
        _configure_valid_options(wb)
        created_controllers: list[FakeController] = []

        coordinator = TranslateCoordinator(
            wb,
            controller_factory=lambda view: created_controllers.append(FakeController(view)) or created_controllers[-1],
        )
        coordinator.translate_from_assistant()

        assert wb.show_view_calls == []
        assert wb.show_options_calls == []
        assert created_controllers == []


def test_translate_from_assistant_shows_error_when_text_exceeds_max_length() -> None:
    too_long = "x" * (MAX_TEXT_LENGTH + 1)
    wb = FakeWorkbench(assistant_view=FakeAssistantView(too_long))
    _configure_valid_options(wb)
    created_controllers: list[FakeController] = []

    coordinator = TranslateCoordinator(
        wb,
        controller_factory=lambda view: created_controllers.append(FakeController(view)) or created_controllers[-1],
    )
    coordinator.translate_from_assistant()

    assert wb.show_view_calls == [(TRANSLATE_VIEW_ID, False)]
    assert len(wb.translate_view.errors) == 1
    assert str(MAX_TEXT_LENGTH + 1) in wb.translate_view.errors[0]
    assert str(MAX_TEXT_LENGTH) in wb.translate_view.errors[0]
    assert created_controllers == []


def test_translate_from_assistant_opens_options_for_missing_server_url_or_api_key() -> None:
    for missing_key in (OPTION_SERVER_URL, OPTION_API_KEY):
        wb = FakeWorkbench(assistant_view=FakeAssistantView("NameError: name 'x' is not defined"))
        _configure_valid_options(wb)
        wb.set_option(missing_key, "")
        created_controllers: list[FakeController] = []

        coordinator = TranslateCoordinator(
            wb,
            controller_factory=lambda view: created_controllers.append(FakeController(view)) or created_controllers[-1],
        )
        coordinator.translate_from_assistant()

        assert wb.show_options_calls == ["assistant_translate"]
        assert wb.show_view_calls == []
        assert wb.translate_view.errors == []
        assert created_controllers == []


def test_translate_from_assistant_falls_back_to_view_error_if_show_options_fails_or_missing() -> None:
    for wb in (
        FakeWorkbench(
            assistant_view=FakeAssistantView("SyntaxError: invalid syntax"),
            has_show_options=False,
        ),
        FakeWorkbench(
            assistant_view=FakeAssistantView("SyntaxError: invalid syntax"),
            show_options_error=RuntimeError("options dialog failed"),
        ),
    ):
        coordinator = TranslateCoordinator(wb)
        coordinator.translate_from_assistant()

        assert wb.show_view_calls == [(TRANSLATE_VIEW_ID, False)]
        assert len(wb.translate_view.errors) == 1
        assert OPTION_SERVER_URL in wb.translate_view.errors[0]


def test_translate_from_assistant_shows_error_for_other_config_errors() -> None:
    wb = FakeWorkbench(assistant_view=FakeAssistantView("TypeError: bad operand"))
    _configure_valid_options(wb)
    wb.set_option(OPTION_TARGET_LANG, "invalid_lang_code_too_long")

    coordinator = TranslateCoordinator(wb)
    coordinator.translate_from_assistant()

    assert wb.show_options_calls == []
    assert wb.show_view_calls == [(TRANSLATE_VIEW_ID, False)]
    assert len(wb.translate_view.errors) == 1
    assert OPTION_TARGET_LANG in wb.translate_view.errors[0]


def test_translate_from_assistant_starts_controller_with_prepared_text_and_binds_view() -> None:
    raw = "Analyzing your code ...\r\nNameError: name 'foo' is not defined\r\nWas it helpful or confusing?"
    wb = FakeWorkbench(assistant_view=FakeAssistantView(raw))
    _configure_valid_options(wb)
    created_controllers: list[FakeController] = []

    def controller_factory(view: FakeTranslateView) -> FakeController:
        ctrl = FakeController(view)
        created_controllers.append(ctrl)
        return ctrl

    coordinator = TranslateCoordinator(wb, controller_factory=controller_factory)
    coordinator.translate_from_assistant()
    coordinator.translate_from_assistant()

    assert wb.show_view_calls == [
        (TRANSLATE_VIEW_ID, False),
        (TRANSLATE_VIEW_ID, False),
    ]
    assert len(created_controllers) == 1
    assert wb.translate_view.bound_controllers == [created_controllers[0]]
    assert len(created_controllers[0].started_calls) == 2
    text_arg, config_arg, format_arg = created_controllers[0].started_calls[0]
    assert text_arg == "NameError: name 'foo' is not defined"
    assert config_arg.server_url == "https://translate.example.com"
    assert config_arg.api_key == "sk-valid-key"
    assert format_arg == "plain"


def test_can_translate_checks_assistant_view_availability_and_cleaned_text() -> None:
    wb_missing = FakeWorkbench(assistant_view=None)
    assert TranslateCoordinator(wb_missing).can_translate() is False

    wb_boilerplate = FakeWorkbench(
        assistant_view=FakeAssistantView("Was it helpful or confusing?")
    )
    assert TranslateCoordinator(wb_boilerplate).can_translate() is False

    wb_ready = FakeWorkbench(
        assistant_view=FakeAssistantView("ZeroDivisionError: division by zero")
    )
    assert TranslateCoordinator(wb_ready).can_translate() is True


def test_handle_workbench_ready_and_show_view_inject_button_only_for_assistant_view() -> None:
    attached: list[tuple[Any, Callable[[], None]]] = []
    assistant_view = FakeAssistantView("Hello")
    wb = FakeWorkbench(assistant_view=assistant_view)

    coordinator = TranslateCoordinator(
        wb,
        attach_button_fn=lambda view, cb: attached.append((view, cb)),
    )

    coordinator.handle_workbench_ready()
    assert len(attached) == 1
    assert attached[0][0] is assistant_view
    assert attached[0][1] == coordinator.translate_from_assistant

    # Missing AssistantView raises RuntimeError inside get_view -> ignored safely
    wb_no_view = FakeWorkbench(assistant_view=None)
    attached_missing: list[Any] = []
    TranslateCoordinator(
        wb_no_view,
        attach_button_fn=lambda view, cb: attached_missing.append(view),
    ).handle_workbench_ready()
    assert attached_missing == []

    # ShowView for another view_id -> ignored
    coordinator.handle_show_view(SimpleNamespace(view_id="HelpView", view=object()))
    assert len(attached) == 1

    # ShowView for AssistantView -> attaches button
    other_assistant_view = FakeAssistantView("Error")
    coordinator.handle_show_view(
        SimpleNamespace(view_id=ASSISTANT_VIEW_ID, view=other_assistant_view)
    )
    assert len(attached) == 2
    assert attached[1][0] is other_assistant_view


def test_translate_from_assistant_uses_rst_from_snapshot_and_passes_content_format() -> None:
    rst_doc = ".. default-role:: code\n\nNameError: x\n============\n"
    assistant_view = FakeAssistantView("plain fallback")
    assistant_view._current_snapshot = {"exception_rst": rst_doc}

    wb = FakeWorkbench(assistant_view=assistant_view)
    wb.set_option(OPTION_SERVER_URL, "https://translate.example.com")
    wb.set_option(OPTION_API_KEY, "secret-key")

    controllers: list[FakeController] = []

    def _factory(view: FakeTranslateView) -> FakeController:
        ctrl = FakeController(view)
        controllers.append(ctrl)
        return ctrl

    coordinator = TranslateCoordinator(wb, controller_factory=_factory)
    assert coordinator.can_translate() is True

    coordinator.translate_from_assistant()

    assert len(controllers) == 1
    assert len(controllers[0].started_calls) == 1
    started_text, _cfg, started_format = controllers[0].started_calls[0]
    assert started_text == rst_doc
    assert started_format == "rst"


def test_default_controller_factory_forwards_content_format_to_view() -> None:
    from thonnycontrib.assistant_translate.actions import _default_controller_factory
    from thonnycontrib.assistant_translate.http_client import TranslationResult

    view = FakeTranslateView()
    controller = _default_controller_factory(view)
    result = TranslationResult(
        id="req-1",
        translated_text="Перекладений RST",
        cached=False,
        content_format="rst",
    )
    controller._on_result(result)

    assert view.translations == ["Перекладений RST"]
    assert view.translation_formats == ["rst"]
