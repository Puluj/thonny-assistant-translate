from __future__ import annotations

import sys
import threading
import time
from typing import Any, Callable

from thonnycontrib.assistant_translate.config import PluginConfig
from thonnycontrib.assistant_translate.controller import (
    ControllerState,
    TranslationController,
)
from thonnycontrib.assistant_translate.errors import (
    TranslationCancelledError,
    TranslationNetworkError,
)
from thonnycontrib.assistant_translate.http_client import CancelEvent, TranslationResult


class FakeScheduler:
    """Headless test double for Tkinter after/after_cancel."""

    def __init__(self) -> None:
        self._next_id = 1
        self.scheduled: list[tuple[int, int, Callable[[], None]]] = []
        self.cancelled: list[int] = []

    def after(self, delay_ms: int, callback: Callable[[], None]) -> int:
        after_id = self._next_id
        self._next_id += 1
        self.scheduled.append((after_id, delay_ms, callback))
        return after_id

    def after_cancel(self, after_id: Any) -> None:
        self.cancelled.append(after_id)


class FakeThread:
    """Manual thread double allowing deterministic execution of worker target."""

    def __init__(self, target: Callable[[], None]) -> None:
        self._target = target
        self.started = False

    def start(self) -> None:
        self.started = True

    def run_to_completion(self) -> None:
        assert self.started is True
        self._target()


def _make_config(api_key: str = "sk-secret-key-999") -> PluginConfig:
    return PluginConfig(
        server_url="https://translate.example.com",
        api_key=api_key,
        source_lang="en",
        target_lang="uk",
        http_timeout_seconds=10,
        max_wait_seconds=600,
    )


def _make_controller(
    *,
    translate_fn: Callable[[PluginConfig, str, str, CancelEvent], TranslationResult] | None = None,
    is_alive: Callable[[], bool] = lambda: True,
    poll_interval_ms: int = 50,
    thread_factory: Callable[[Callable[[], None]], FakeThread] | None = None,
) -> tuple[
    TranslationController,
    FakeScheduler,
    list[str],
    list[TranslationResult],
    list[str],
]:
    scheduler = FakeScheduler()
    loading_calls: list[str] = []
    results: list[TranslationResult] = []
    errors: list[str] = []

    controller = TranslationController(
        scheduler=scheduler,
        on_loading=lambda: loading_calls.append("loading"),
        on_result=results.append,
        on_error=errors.append,
        translate_fn=translate_fn,
        is_alive=is_alive,
        poll_interval_ms=poll_interval_ms,
        thread_factory=thread_factory,
    )
    return controller, scheduler, loading_calls, results, errors


def test_initial_state_and_headless_imports() -> None:
    controller, scheduler, loading_calls, results, errors = _make_controller()

    initial_state: ControllerState = controller.state
    assert initial_state == "idle"
    assert controller.active_request_id is None
    assert scheduler.scheduled == []
    assert scheduler.cancelled == []
    assert loading_calls == []
    assert results == []
    assert errors == []
    assert "tkinter" not in sys.modules
    assert "thonny" not in sys.modules


def test_start_translation_success_non_blocking_lifecycle() -> None:
    threads: list[FakeThread] = []
    captured_calls: list[tuple[str, str]] = []

    def thread_factory(target: Callable[[], None]) -> FakeThread:
        t = FakeThread(target)
        threads.append(t)
        return t

    def fake_translate(
        config: PluginConfig,
        text: str,
        content_format: str,
        cancel_event: CancelEvent,
    ) -> TranslationResult:
        captured_calls.append((text, content_format))
        assert loading_calls == ["loading"]
        assert results == []
        assert errors == []
        assert cancel_event.is_set() is False
        return TranslationResult(
            id="job-1",
            translated_text="Привіт, світ!",
            cached=False,
        )

    controller, scheduler, loading_calls, results, errors = _make_controller(
        translate_fn=fake_translate,
        poll_interval_ms=50,
        thread_factory=thread_factory,
    )

    req_id = controller.start_translation("Hello, world!", config=_make_config())

    assert req_id == 1
    assert controller.state == "loading"
    assert controller.active_request_id == 1
    assert loading_calls == ["loading"]
    assert len(threads) == 1
    assert threads[0].started is True
    assert len(scheduler.scheduled) == 1
    assert scheduler.scheduled[0][1] == 50

    # Tick while worker has not finished yet -> stays loading, schedules next tick
    controller.poll_once()
    assert controller.state == "loading"
    assert results == []
    assert errors == []
    assert len(scheduler.scheduled) == 2

    # Worker finishes -> poll_once delivers result and stops after-loop
    threads[0].run_to_completion()
    assert captured_calls == [("Hello, world!", "plain")]
    assert results == []  # worker must not touch UI directly

    controller.poll_once()
    assert controller.state == "ready"
    assert results == [
        TranslationResult(id="job-1", translated_text="Привіт, світ!", cached=False)
    ]
    assert errors == []
    assert len(scheduler.scheduled) == 2


def test_race_condition_cancels_first_and_ignores_stale_result_and_error() -> None:
    threads: list[FakeThread] = []
    cancel_events: list[CancelEvent] = []
    outcomes: list[TranslationResult | Exception] = [
        TranslationResult(id="job-1", translated_text="Застарілий переклад", cached=True),
        TranslationResult(id="job-2", translated_text="Другий переклад", cached=False),
    ]

    def thread_factory(target: Callable[[], None]) -> FakeThread:
        t = FakeThread(target)
        threads.append(t)
        return t

    def fake_translate(
        config: PluginConfig,
        text: str,
        content_format: str,
        cancel_event: CancelEvent,
    ) -> TranslationResult:
        cancel_events.append(cancel_event)
        outcome = outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    controller, scheduler, loading_calls, results, errors = _make_controller(
        translate_fn=fake_translate,
        thread_factory=thread_factory,
    )

    req1 = controller.start_translation("First", config=_make_config())
    req2 = controller.start_translation("Second", config=_make_config())

    assert req1 == 1
    assert req2 == 2
    assert controller.active_request_id == 2
    assert loading_calls == ["loading", "loading"]
    assert scheduler.cancelled == [1]

    # Run #1 first so its cancel_event is recorded and its stale result enters queue
    threads[0].run_to_completion()
    assert cancel_events[0].is_set() is True

    # Stale result from #1 must be ignored
    controller.poll_once()
    assert controller.state == "loading"
    assert results == []
    assert errors == []

    # Run #2 -> delivers fresh result
    threads[1].run_to_completion()
    assert cancel_events[1].is_set() is False

    controller.poll_once()
    assert controller.state == "ready"
    assert results == [
        TranslationResult(id="job-2", translated_text="Другий переклад", cached=False)
    ]
    assert errors == []


def test_race_condition_ignores_stale_error_from_first_request() -> None:
    threads: list[FakeThread] = []
    outcomes: list[TranslationResult | Exception] = [
        TranslationNetworkError("stale failure"),
        TranslationResult(id="job-2", translated_text="Свіжий переклад", cached=False),
    ]

    def thread_factory(target: Callable[[], None]) -> FakeThread:
        t = FakeThread(target)
        threads.append(t)
        return t

    def fake_translate(
        config: PluginConfig,
        text: str,
        content_format: str,
        cancel_event: CancelEvent,
    ) -> TranslationResult:
        outcome = outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    controller, _, _, results, errors = _make_controller(
        translate_fn=fake_translate,
        thread_factory=thread_factory,
    )

    controller.start_translation("First", config=_make_config())
    controller.start_translation("Second", config=_make_config())

    threads[0].run_to_completion()
    controller.poll_once()
    assert controller.state == "loading"
    assert errors == []
    assert results == []

    threads[1].run_to_completion()
    controller.poll_once()
    assert controller.state == "ready"
    assert errors == []
    assert results == [
        TranslationResult(id="job-2", translated_text="Свіжий переклад", cached=False)
    ]


def test_error_and_unexpected_exception_sanitize_api_key() -> None:
    for exc in (
        TranslationNetworkError("boom sk-secret-key-999"),
        RuntimeError("oops sk-secret-key-999"),
    ):
        threads: list[FakeThread] = []

        def thread_factory(target: Callable[[], None], _threads: list[FakeThread] = threads) -> FakeThread:
            t = FakeThread(target)
            _threads.append(t)
            return t

        def fake_translate(
            config: PluginConfig,
            text: str,
            content_format: str,
            cancel_event: CancelEvent,
            _exc: Exception = exc,
        ) -> TranslationResult:
            raise _exc

        controller, scheduler, _, results, errors = _make_controller(
            translate_fn=fake_translate,
            thread_factory=thread_factory,
        )

        controller.start_translation("Hello", config=_make_config("sk-secret-key-999"))
        threads[0].run_to_completion()
        scheduled_before = len(scheduler.scheduled)
        controller.poll_once()

        assert controller.state == "error"
        assert results == []
        assert len(errors) == 1
        assert "sk-secret-key-999" not in errors[0]
        assert "[REDACTED]" in errors[0]
        assert len(scheduler.scheduled) == scheduled_before


def test_cancelled_error_sets_cancelled_state_without_on_error() -> None:
    threads: list[FakeThread] = []

    def thread_factory(target: Callable[[], None]) -> FakeThread:
        t = FakeThread(target)
        threads.append(t)
        return t

    def fake_translate(
        config: PluginConfig,
        text: str,
        content_format: str,
        cancel_event: CancelEvent,
    ) -> TranslationResult:
        raise TranslationCancelledError()

    controller, scheduler, _, results, errors = _make_controller(
        translate_fn=fake_translate,
        thread_factory=thread_factory,
    )

    controller.start_translation("Hello", config=_make_config())
    threads[0].run_to_completion()
    scheduled_before = len(scheduler.scheduled)
    controller.poll_once()

    assert controller.state == "cancelled"
    assert results == []
    assert errors == []
    assert len(scheduler.scheduled) == scheduled_before


def test_is_alive_false_cancel_and_shutdown_stop_timers_and_callbacks() -> None:
    # 1. is_alive() == False on poll_once
    alive = True
    threads: list[FakeThread] = []
    seen_events: list[CancelEvent] = []

    def thread_factory(target: Callable[[], None]) -> FakeThread:
        t = FakeThread(target)
        threads.append(t)
        return t

    def fake_translate(
        config: PluginConfig,
        text: str,
        content_format: str,
        cancel_event: CancelEvent,
    ) -> TranslationResult:
        seen_events.append(cancel_event)
        return TranslationResult(id="job-1", translated_text="OK", cached=False)

    controller, scheduler, _, results, errors = _make_controller(
        translate_fn=fake_translate,
        is_alive=lambda: alive,
        thread_factory=thread_factory,
    )
    controller.start_translation("Hello", config=_make_config())
    threads[0].run_to_completion()
    alive = False
    scheduled_before = len(scheduler.scheduled)

    controller.poll_once()
    assert seen_events[0].is_set() is True
    assert scheduler.cancelled == [1]
    assert len(scheduler.scheduled) == scheduled_before
    assert results == []
    assert errors == []

    # 2. explicit cancel()
    threads.clear()
    seen_events.clear()
    alive = True
    controller2, scheduler2, _, results2, errors2 = _make_controller(
        translate_fn=fake_translate,
        thread_factory=thread_factory,
    )
    controller2.start_translation("Hello", config=_make_config())
    controller2.cancel()
    assert controller2.state == "cancelled"
    assert controller2.active_request_id is None
    assert scheduler2.cancelled == [1]
    threads[0].run_to_completion()
    assert seen_events[0].is_set() is True
    controller2.poll_once()
    assert results2 == []
    assert errors2 == []

    # 3. explicit shutdown()
    threads.clear()
    seen_events.clear()
    controller3, scheduler3, _, results3, errors3 = _make_controller(
        translate_fn=fake_translate,
        thread_factory=thread_factory,
    )
    controller3.start_translation("Hello", config=_make_config())
    controller3.shutdown()
    assert controller3.active_request_id is None
    assert scheduler3.cancelled == [1]
    threads[0].run_to_completion()
    assert seen_events[0].is_set() is True
    controller3.poll_once()
    assert results3 == []
    assert errors3 == []


def test_default_thread_factory_runs_in_daemon_background_thread() -> None:
    worker_thread_info: list[tuple[int, bool]] = []
    done = threading.Event()

    def fake_translate(
        config: PluginConfig,
        text: str,
        content_format: str,
        cancel_event: CancelEvent,
    ) -> TranslationResult:
        current = threading.current_thread()
        worker_thread_info.append((current.ident or 0, current.daemon))
        done.set()
        return TranslationResult(id="job-bg", translated_text="Готово", cached=False)

    controller, _, _, results, errors = _make_controller(translate_fn=fake_translate)

    controller.start_translation("Hello", config=_make_config())
    assert done.wait(timeout=2.0) is True
    assert worker_thread_info == [(worker_thread_info[0][0], True)]
    assert worker_thread_info[0][0] != threading.get_ident()

    # Wait briefly for worker to enqueue result after done.set()
    deadline = time.monotonic() + 1.0
    while controller.state == "loading" and time.monotonic() < deadline:
        controller.poll_once()
        time.sleep(0.01)

    assert controller.state == "ready"
    assert results == [
        TranslationResult(id="job-bg", translated_text="Готово", cached=False)
    ]
    assert errors == []


def test_controller_default_translate_passes_config_to_http_client(
    monkeypatch: Any,
) -> None:
    import json
    import urllib.request

    class _FakeUrlopenResponse:
        status = 200
        headers = {"Content-Type": "application/json"}

        def read(self) -> bytes:
            return json.dumps(
                {
                    "id": "t-1",
                    "status": "ready",
                    "translated_text": "Привіт",
                    "cached": True,
                    "provider": "fake",
                    "model": "m1",
                }
            ).encode("utf-8")

        def __enter__(self) -> _FakeUrlopenResponse:
            return self

        def __exit__(self, *args: object) -> None:
            return None

    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda req, timeout=None: _FakeUrlopenResponse(),
    )

    scheduler = FakeScheduler()
    threads: list[FakeThread] = []
    results: list[TranslationResult] = []
    errors: list[str] = []

    def thread_factory(target: Callable[[], None]) -> FakeThread:
        t = FakeThread(target)
        threads.append(t)
        return t

    controller = TranslationController(
        scheduler=scheduler,
        on_loading=lambda: None,
        on_result=results.append,
        on_error=errors.append,
        thread_factory=thread_factory,
    )
    controller.start_translation("Hello", config=_make_config())
    threads[0].run_to_completion()
    controller.poll_once()

    assert errors == []
    assert results == [
        TranslationResult(
            id="t-1",
            translated_text="Привіт",
            cached=True,
            provider="fake",
            model="m1",
        )
    ]
