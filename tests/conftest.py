from typing import Any

import pytest


class InMemoryConfigStore:
    """Headless in-memory implementation of the ConfigStore protocol."""

    def __init__(self) -> None:
        self.defaults: dict[str, Any] = {}
        self.options: dict[str, Any] = {}

    def set_default(self, name: str, default_value: Any) -> None:
        self.defaults[name] = default_value

    def set_option(self, name: str, value: Any) -> None:
        self.options[name] = value

    def get_option(self, name: str, default: Any = None) -> Any:
        if name in self.options:
            return self.options[name]
        if name in self.defaults:
            return self.defaults[name]
        return default


@pytest.fixture
def config_store() -> InMemoryConfigStore:
    return InMemoryConfigStore()
