"""Localization helper with headless fallback when Thonny is unavailable."""

from __future__ import annotations

try:
    from thonny.languages import tr as _thonny_tr
except ImportError:  # pragma: no cover - headless environments without Thonny
    _thonny_tr = None


def tr(message: str) -> str:
    """Translate UI message via Thonny's `tr` or return it unchanged headless."""
    if _thonny_tr is not None:
        return _thonny_tr(message)
    return message
