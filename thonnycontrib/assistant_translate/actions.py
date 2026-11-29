"""Headless translation workflow coordinator between AssistantView, config, and controller."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from .config import (
    OPTION_API_KEY,
    OPTION_SERVER_URL,
    PluginConfig,
    load_plugin_config,
)
from .controller import TranslationController
from .errors import PluginConfigError, TextLengthLimitError
from .text_prep import prepare_assistant_text, validate_text_length

CONFIG_PAGE_KEY = "assistant_translate"
TRANSLATE_VIEW_ID = "AssistantTranslateView"
ASSISTANT_VIEW_ID = "AssistantView"
COMMAND_TRANSLATE_ASSISTANT = "translate_assistant"

_OPTIONS_TRIGGER_KEYS = frozenset({OPTION_SERVER_URL, OPTION_API_KEY})


def _default_controller_factory(view: Any) -> TranslationController:
    is_alive = getattr(view, "winfo_exists", None)
    if not callable(is_alive):
        is_alive = lambda: True  # noqa: E731
    return TranslationController(
        scheduler=view,
        on_loading=view.show_loading,
        on_result=lambda result: view.show_translation(result.translated_text),
        on_error=view.show_error,
        is_alive=lambda: bool(is_alive()),
    )


class TranslateCoordinator:
    """Orchestrates reading AssistantView text, validating config, and starting translation."""

    def __init__(
        self,
        workbench: Any,
        *,
        attach_button_fn: Callable[[Any, Callable[[], None]], Any] | None = None,
        controller_factory: Callable[[Any], Any] | None = None,
        config_loader: Callable[[Any], PluginConfig] = load_plugin_config,
    ) -> None:
        self._workbench = workbench
        self._attach_button_fn = attach_button_fn
        self._controller_factory = (
            controller_factory
            if controller_factory is not None
            else _default_controller_factory
        )
        self._config_loader = config_loader
        self._controllers: dict[int, Any] = {}

    def can_translate(self) -> bool:
        """Return True when AssistantView exists and has non-boilerplate text."""
        return self._read_prepared_assistant_text() is not None

    def translate_from_assistant(self) -> None:
        """Read AssistantView text on UI thread, validate, and start background translation."""
        prepared = self._read_prepared_assistant_text()
        if prepared is None:
            return

        try:
            validate_text_length(prepared)
        except TextLengthLimitError as exc:
            self._show_error_in_view(str(exc))
            return

        try:
            config = self._config_loader(self._workbench)
        except PluginConfigError as exc:
            if exc.option_key in _OPTIONS_TRIGGER_KEYS:
                if self._try_show_options():
                    return
            self._show_error_in_view(str(exc))
            return

        view = self._workbench.show_view(TRANSLATE_VIEW_ID, set_focus=False)
        controller = self._get_or_create_controller(view)
        controller.start_translation(prepared, config=config, content_format="plain")

    def handle_workbench_ready(self, event: Any = None) -> None:
        """Attach the Translate button if AssistantView was already instantiated at startup."""
        if self._attach_button_fn is None:
            return
        view = self._get_assistant_view()
        if view is not None:
            self._attach_button_fn(view, self.translate_from_assistant)

    def handle_show_view(self, event: Any) -> None:
        """Attach the Translate button when AssistantView is shown."""
        if self._attach_button_fn is None:
            return
        if getattr(event, "view_id", None) != ASSISTANT_VIEW_ID:
            return
        view = getattr(event, "view", None)
        if view is None:
            view = self._get_assistant_view()
        if view is not None:
            self._attach_button_fn(view, self.translate_from_assistant)

    def _get_assistant_view(self) -> Any | None:
        try:
            return self._workbench.get_view(ASSISTANT_VIEW_ID, create=False)
        except RuntimeError:
            return None

    def _read_prepared_assistant_text(self) -> str | None:
        view = self._get_assistant_view()
        if view is None:
            return None
        text_widget = getattr(view, "text", None)
        if text_widget is None:
            return None
        raw_text = text_widget.get("1.0", "end-1c")
        return prepare_assistant_text(raw_text)

    def _try_show_options(self) -> bool:
        show_options = getattr(self._workbench, "show_options", None)
        if not callable(show_options):
            return False
        try:
            show_options(page_key=CONFIG_PAGE_KEY)
        except Exception:
            return False
        return True

    def _show_error_in_view(self, message: str) -> None:
        view = self._workbench.show_view(TRANSLATE_VIEW_ID, set_focus=False)
        view.show_error(message)

    def _get_or_create_controller(self, view: Any) -> Any:
        key = id(view)
        controller = self._controllers.get(key)
        if controller is None:
            controller = self._controller_factory(view)
            self._controllers[key] = controller
            bind_controller = getattr(view, "bind_controller", None)
            if callable(bind_controller):
                bind_controller(controller)
        return controller
