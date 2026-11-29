# --- Backend pytest collection hooks -----------------------------------------
#
# Applies a test marker when the first directory under tests/ matches one.
#
# Related files
#   - .pytest.toml registers the markers that pytest accepts.
#
# Recipes
#   `just test`, `just cov`, `just test-report`, `just test-container`.

"""Test markers for the directories declared in .pytest.toml."""

from pathlib import Path
from typing import Final

import pytest


_LAYER_MARKERS: Final[frozenset[str]] = frozenset({"unit", "integration", "e2e"})


# --- Collection --------------------------------------------------------------


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Apply the marker named by a test's top-level directory under tests."""
    tests_root: Path = Path(__file__).parent
    for item in items:
        if item.path.is_relative_to(tests_root):
            layer: str = item.path.relative_to(tests_root).parts[0]
            if layer in _LAYER_MARKERS:
                item.add_marker(layer)
