from datetime import UTC, datetime
from typing import Final

import pytest


_FIXED_TIME: Final[datetime] = datetime(2026, 1, 1, tzinfo=UTC)


@pytest.fixture
def fixed_time() -> datetime:
    return _FIXED_TIME
