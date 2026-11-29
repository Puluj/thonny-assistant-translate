"""Thonny plugin entry point for Assistant Translate."""

from __future__ import annotations

from collections.abc import Callable
import logging
from typing import Any

from .actions import COMMAND_TRANSLATE_ASSISTANT, TranslateCoordinator
from .config import ConfigStore, register_default_options
from .config_page import CONFIG_PAGE_KEY, CONFIG_PAGE_ORDER, get_config_page_class
from .i18n import tr
from .ui import attach_translate_button, get_translate_view_class

logger = logging.getLogger(__name__)


def _is_full_workbench(wb: Any) -> bool:
    return all(
        callable(getattr(wb, method_name, None))
        for method_name in ("add_view", "add_command", "bind")
    )


def load_plugin(
    workbench_provider: Callable[[], ConfigStore] | None = None,
    *,
    view_class: type[Any] | None = None,
    attach_button_fn: Callable[[Any, Callable[[], None]], Any] | None = None,
    config_page_class: type[Any] | None = None,
) -> None:
    """Register plugin options, view, command, and UI event bindings safely."""
    try:
        if workbench_provider is None:
            from thonny import get_workbench

            wb: Any = get_workbench()
        else:
            wb = workbench_provider()

        register_default_options(wb)
        if not _is_full_workbench(wb):
            return

        coordinator = TranslateCoordinator(
            wb,
            attach_button_fn=attach_button_fn or attach_translate_button,
        )
        resolved_view_class = (
            view_class if view_class is not None else get_translate_view_class()
        )
        wb.add_view(
            resolved_view_class,
            tr("Assistant Translation"),
            "ne",
            visible_by_default=False,
        )
        wb.add_command(
            COMMAND_TRANSLATE_ASSISTANT,
            "tools",
            tr("Translate Assistant"),
            coordinator.translate_from_assistant,
            tester=coordinator.can_translate,
        )
        wb.bind("ShowView", coordinator.handle_show_view, True)
        wb.bind("WorkbenchReady", coordinator.handle_workbench_ready, True)
        if callable(getattr(wb, "add_configuration_page", None)):
            resolved_config_page_class = (
                config_page_class
                if config_page_class is not None
                else get_config_page_class()
            )
            wb.add_configuration_page(
                CONFIG_PAGE_KEY,
                tr("Assistant Translation"),
                resolved_config_page_class,
                order=CONFIG_PAGE_ORDER,
            )
    except Exception:
        logger.exception("Failed to initialize assistant_translate plugin.")
