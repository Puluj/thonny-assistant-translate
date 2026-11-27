"""Thonny plugin entry point for Assistant Translate."""

from __future__ import annotations

from collections.abc import Callable
import logging

from .config import ConfigStore, register_default_options

logger = logging.getLogger(__name__)


def load_plugin(workbench_provider: Callable[[], ConfigStore] | None = None) -> None:
    """Register default plugin options in Thonny Workbench without breaking IDE startup."""
    try:
        if workbench_provider is None:
            from thonny import get_workbench

            store: ConfigStore = get_workbench()
        else:
            store = workbench_provider()
        register_default_options(store)
    except Exception:
        logger.exception("Failed to initialize assistant_translate plugin.")
