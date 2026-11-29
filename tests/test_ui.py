from __future__ import annotations

import sys
from typing import Any, Callable

from thonnycontrib.assistant_translate.ui import (
    AssistantTranslateView,
    attach_translate_button,
    set_readonly_text,
)


class FakeReadonlyText:
    """Fake TweakableText-compatible widget intentionally lacking `.clear()`."""

    def __init__(self, initial: str = "old content") -> None:
        self.content = initial
        self.calls: list[tuple[str, str, str]] = []

    def direct_delete(self, start: str, end: str) -> None:
        self.calls.append(("delete", start, end))
        if start == "1.0" and end == "end":
            self.content = ""

    def direct_insert(self, index: str, chars: str) -> None:
        self.calls.append(("insert", index, chars))
        if index == "1.0":
            self.content = chars + self.content


class FakeWidget:
    def __init__(self, master: Any = None, **kwargs: Any) -> None:
        self.master = master
        self.kwargs = kwargs
        self.grid_calls: list[dict[str, Any]] = []
        self.pack_calls: list[dict[str, Any]] = []

    def grid(self, **kwargs: Any) -> None:
        self.grid_calls.append(kwargs)

    def pack(self, **kwargs: Any) -> None:
        self.pack_calls.append(kwargs)

    def invoke(self) -> Any:
        return self.kwargs["command"]()


class FakeAssistantView:
    pass


class FakeController:
    def __init__(self) -> None:
        self.shutdown_calls = 0

    def shutdown(self) -> None:
        self.shutdown_calls += 1


def test_ui_module_imports_no_tkinter_or_thonny() -> None:
    assert "tkinter" not in sys.modules
    assert "thonny" not in sys.modules


def test_set_readonly_text_uses_direct_delete_and_direct_insert_without_clear() -> None:
    widget = FakeReadonlyText("previous text")
    assert not hasattr(widget, "clear")

    set_readonly_text(widget, "Перекладений текст")

    assert widget.calls == [
        ("delete", "1.0", "end"),
        ("insert", "1.0", "Перекладений текст"),
    ]
    assert widget.content == "Перекладений текст"


def test_attach_translate_button_is_idempotent_and_grids_row_2() -> None:
    assistant_view = FakeAssistantView()
    frames: list[FakeWidget] = []
    buttons: list[FakeWidget] = []
    clicks: list[str] = []

    def frame_factory(master: Any, **kwargs: Any) -> FakeWidget:
        frame = FakeWidget(master, **kwargs)
        frames.append(frame)
        return frame

    def button_factory(master: Any, **kwargs: Any) -> FakeWidget:
        button = FakeWidget(master, **kwargs)
        buttons.append(button)
        return button

    def on_click() -> None:
        clicks.append("clicked")

    bar1 = attach_translate_button(
        assistant_view,
        on_click,
        frame_factory=frame_factory,
        button_factory=button_factory,
    )
    bar2 = attach_translate_button(
        assistant_view,
        on_click,
        frame_factory=frame_factory,
        button_factory=button_factory,
    )

    assert bar1 is bar2
    assert len(frames) == 1
    assert len(buttons) == 1
    assert frames[0].master is assistant_view
    assert frames[0].grid_calls == [
        {"row": 2, "column": 0, "columnspan": 3, "sticky": "ew"}
    ]
    assert buttons[0].master is frames[0]
    assert buttons[0].kwargs["text"] == "Translate"
    assert buttons[0].kwargs["command"] is on_click

    buttons[0].invoke()
    assert clicks == ["clicked"]


def test_assistant_translate_view_states_and_destroy_shutdown() -> None:
    text_widget = FakeReadonlyText("")
    destroyed: list[str] = []
    controller = FakeController()

    view = AssistantTranslateView(
        text_widget=text_widget,
        on_destroy=lambda: destroyed.append("destroyed"),
    )
    view.bind_controller(controller)

    view.show_loading()
    assert text_widget.content == "Translating..."

    view.show_translation("Пояснення помилки українською")
    assert text_widget.content == "Пояснення помилки українською"

    view.show_error("Server error (HTTP 502)")
    assert text_widget.content == "Server error (HTTP 502)"

    view.destroy()
    view.destroy()
    assert controller.shutdown_calls == 1
    assert destroyed == ["destroyed", "destroyed"]
