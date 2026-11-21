from datetime import datetime
from zoneinfo import ZoneInfo
import pytest
from src.config import TIMEZONE


@pytest.fixture
def mock_now() -> datetime:
    # Фиксированное время для тестов: 18 ноября 2026 года, 12:00 (Астана)
    return datetime(2026, 11, 18, 12, 0, 0, tzinfo=ZoneInfo(TIMEZONE))
