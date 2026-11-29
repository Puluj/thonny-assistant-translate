"""Tkinter / Thonny UI adapters with lazy imports for headless testability."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from .i18n import tr

_TRANSLATE_BAR_ATTR = "_assistant_translate_bar"


def set_readonly_text(text_widget: Any, content: str) -> None:
    """Replace content of a read-only Thonny text widget without calling `.clear()`."""
    text_widget.direct_delete("1.0", "end")
    text_widget.direct_insert("1.0", content)


def _default_frame_factory(master: Any, **kwargs: Any) -> Any:
    from tkinter import ttk

    return ttk.Frame(master, **kwargs)


def _default_button_factory(master: Any, **kwargs: Any) -> Any:
    from tkinter import ttk

    return ttk.Button(master, **kwargs)


def attach_translate_button(
    assistant_view: Any,
    on_click: Callable[[], None],
    *,
    frame_factory: Callable[..., Any] | None = None,
    button_factory: Callable[..., Any] | None = None,
) -> Any:
    """Idempotently attach a Translate button bar in row=2 of AssistantView."""
    existing_bar = getattr(assistant_view, _TRANSLATE_BAR_ATTR, None)
    if existing_bar is not None:
        return existing_bar

    make_frame = frame_factory if frame_factory is not None else _default_frame_factory
    make_button = button_factory if button_factory is not None else _default_button_factory

    bar = make_frame(assistant_view)
    button = make_button(bar, text=tr("Translate"), command=on_click)
    button.pack(side="right", padx=6, pady=4)
    bar.grid(row=2, column=0, columnspan=3, sticky="ew")

    setattr(assistant_view, _TRANSLATE_BAR_ATTR, bar)
    return bar


class AssistantTranslateView:
    """Dockable view displaying Assistant translations, usable headless or via TextFrame."""

    def __init__(
        self,
        master: Any = None,
        *,
        text_widget: Any = None,
        on_destroy: Callable[[], None] | None = None,
    ) -> None:
        if text_widget is not None:
            self.text = text_widget
        self._on_destroy = on_destroy
        self._controller: Any = None

    def bind_controller(self, controller: Any) -> None:
        """Attach background controller so `destroy()` can cancel active requests."""
        self._controller = controller

    def show_loading(self) -> None:
        """Display loading indicator in the read-only text widget."""
        set_readonly_text(self.text, tr("Translating..."))

    def show_translation(self, text: str) -> None:
        """Display translated text in the read-only text widget."""
        set_readonly_text(self.text, text)

    def show_error(self, message: str) -> None:
        """Display sanitized error message in the read-only text widget."""
        set_readonly_text(self.text, message)

    def destroy(self) -> None:
        """Cancel active background requests and forward destruction."""
        controller = self._controller
        self._controller = None
        if controller is not None:
            controller.shutdown()
        if self._on_destroy is not None:
            self._on_destroy()


def get_translate_view_class() -> type[AssistantTranslateView]:
    """Lazily build the Thonny TextFrame-backed AssistantTranslateView class."""
    from thonny import rst_utils, tktextext, ui_utils

    class _ThonnyAssistantTranslateView(AssistantTranslateView, tktextext.TextFrame):
        def __init__(self, master: Any) -> None:
            tktextext.TextFrame.__init__(
                self,
                master,
                text_class=rst_utils.RstText,
                horizontal_scrollbar_class=ui_utils.AutoScrollbar,
                read_only=True,
                wrap="word",
                relief="flat",
                borderwidth=0,
                padx=20,
                pady=0,
            )
            AssistantTranslateView.__init__(self, master)

        def destroy(self) -> None:
            AssistantTranslateView.destroy(self)
            tktextext.TextFrame.destroy(self)

    _ThonnyAssistantTranslateView.__name__ = "AssistantTranslateView"
    _ThonnyAssistantTranslateView.__qualname__ = "AssistantTranslateView"
    return _ThonnyAssistantTranslateView
