"""Headless asynchronous translation controller using Thread, Queue, and UI after-polling."""

from __future__ import annotations

from collections.abc import Callable
import queue
import threading
from typing import Any, Literal, Protocol

from .config import PluginConfig
from .errors import TranslationCancelledError
from .http_client import CancelEvent, TranslationHttpClient, TranslationResult

ControllerState = Literal["idle", "loading", "ready", "error", "cancelled"]


class UiScheduler(Protocol):
    """UI-thread timer scheduler compatible with Tkinter after / after_cancel."""

    def after(self, delay_ms: int, callback: Callable[[], None]) -> Any: ...

    def after_cancel(self, after_id: Any) -> None: ...


class ThreadLike(Protocol):
    """Minimal thread interface for dependency injection."""

    def start(self) -> None: ...


TranslateCallable = Callable[
    [PluginConfig, str, str, CancelEvent],
    TranslationResult,
]


def _default_translate(
    config: PluginConfig,
    text: str,
    content_format: str,
    cancel_event: CancelEvent,
) -> TranslationResult:
    return TranslationHttpClient().translate(
        config=config,
        text=text,
        content_format=content_format,
        cancel_event=cancel_event,
    )


def _default_thread_factory(target: Callable[[], None]) -> ThreadLike:
    return threading.Thread(target=target, daemon=True)


def _sanitize_error_message(exc: Exception, api_key: str) -> str:
    message = str(exc) or exc.__class__.__name__
    if api_key:
        message = message.replace(api_key, "[REDACTED]")
    return message


class TranslationController:
    """Coordinate background translation requests without blocking the UI thread."""

    def __init__(
        self,
        scheduler: UiScheduler,
        on_loading: Callable[[], None],
        on_result: Callable[[TranslationResult], None],
        on_error: Callable[[str], None],
        *,
        translate_fn: TranslateCallable | None = None,
        is_alive: Callable[[], bool] = lambda: True,
        poll_interval_ms: int = 50,
        thread_factory: Callable[[Callable[[], None]], ThreadLike] | None = None,
    ) -> None:
        self._scheduler = scheduler
        self._on_loading = on_loading
        self._on_result = on_result
        self._on_error = on_error
        self._translate_fn = translate_fn if translate_fn is not None else _default_translate
        self._is_alive = is_alive
        self._poll_interval_ms = poll_interval_ms
        self._thread_factory = (
            thread_factory if thread_factory is not None else _default_thread_factory
        )

        self._state: ControllerState = "idle"
        self._next_request_id: int = 0
        self._active_request_id: int | None = None
        self._active_cancel_event: threading.Event | None = None
        self._after_id: Any = None
        self._queue: queue.Queue[tuple[int, str, Any]] = queue.Queue()

    @property
    def state(self) -> ControllerState:
        return self._state

    @property
    def active_request_id(self) -> int | None:
        return self._active_request_id

    def start_translation(
        self,
        text: str,
        *,
        config: PluginConfig,
        content_format: str = "plain",
    ) -> int:
        if self._active_cancel_event is not None:
            self._active_cancel_event.set()
        self._cancel_timer()

        self._next_request_id += 1
        request_id = self._next_request_id
        self._active_request_id = request_id
        cancel_event = threading.Event()
        self._active_cancel_event = cancel_event
        self._state = "loading"

        self._on_loading()

        def _worker() -> None:
            try:
                result = self._translate_fn(config, text, content_format, cancel_event)
            except TranslationCancelledError:
                self._queue.put((request_id, "cancelled", None))
            except Exception as exc:
                self._queue.put(
                    (request_id, "error", _sanitize_error_message(exc, config.api_key))
                )
            else:
                self._queue.put((request_id, "result", result))

        worker = self._thread_factory(_worker)
        worker.start()
        self._schedule_poll()
        return request_id

    def poll_once(self) -> None:
        if not self._is_alive():
            self.shutdown()
            return

        self._after_id = None

        while True:
            try:
                req_id, kind, payload = self._queue.get_nowait()
            except queue.Empty:
                break

            if req_id != self._active_request_id:
                continue

            if kind == "result":
                self._state = "ready"
                self._cancel_timer()
                self._on_result(payload)
                return
            if kind == "cancelled":
                self._state = "cancelled"
                self._cancel_timer()
                return
            if kind == "error":
                self._state = "error"
                self._cancel_timer()
                self._on_error(payload)
                return

        if self._state == "loading" and self._is_alive() and self._after_id is None:
            self._schedule_poll()

    def cancel(self) -> None:
        if self._active_cancel_event is not None:
            self._active_cancel_event.set()
        self._cancel_timer()
        self._active_request_id = None
        if self._state == "loading":
            self._state = "cancelled"

    def shutdown(self) -> None:
        if self._active_cancel_event is not None:
            self._active_cancel_event.set()
        self._cancel_timer()
        self._active_request_id = None

    def _schedule_poll(self) -> None:
        self._after_id = self._scheduler.after(self._poll_interval_ms, self.poll_once)

    def _cancel_timer(self) -> None:
        if self._after_id is not None:
            after_id = self._after_id
            self._after_id = None
            self._scheduler.after_cancel(after_id)
