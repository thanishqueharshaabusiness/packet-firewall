from datetime import UTC, datetime

import pytest


@pytest.fixture
def now() -> datetime:
    return datetime(2026, 12, 21, 12, 0, tzinfo=UTC)
