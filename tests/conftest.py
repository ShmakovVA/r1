"""
Pytest configuration and shared fixtures
"""

import os
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock

import pytest


@pytest.fixture(scope="session", autouse=True)
def set_test_env():
    """Устанавливает тестовые переменные окружения"""
    os.environ["TESTING"] = "true"
    os.environ["MEET_URL"] = "https://meet.google.com/test-meeting"
    os.environ["BOT_NAME"] = "TestBot"
    os.environ["EVENT_ID"] = "test-event-123"
    os.environ["BOT_ID"] = "test-bot-456"
    os.environ["MEETING_TITLE"] = "Test Meeting"
    os.environ["PROJECT"] = "test-project"

    # NATS settings
    os.environ["NATS_HOSTS"] = "nats://localhost:4222"
    os.environ["NATS_JETSTREAM_ENABLED"] = "true"

    # MinIO settings
    os.environ["MINIO_ENDPOINT"] = "localhost:9000"
    os.environ["MINIO_ROOT_USER"] = "test_user"
    os.environ["MINIO_ROOT_PASSWORD"] = "test_password"
    os.environ["MINIO_SECURE"] = "false"


@pytest.fixture(autouse=True)
def reset_settings_after_test():
    """Сбрасывает settings после каждого теста"""
    yield
    # После теста сбрасываем кэш settings чтобы env изменения применились
    from app.configs import get_settings

    get_settings.cache_clear()


@pytest.fixture
def mock_nats_client():
    """Мок для NATS клиента"""
    mock = AsyncMock()
    mock.publish = AsyncMock()
    mock.close = AsyncMock()
    mock.jetstream = MagicMock()
    return mock


@pytest.fixture
def mock_minio_client():
    """Мок для MinIO клиента"""
    mock = MagicMock()
    mock.client = MagicMock()
    mock.bucket_name = "test-recordings"
    mock.upload_file = MagicMock(return_value="test-object-name")
    mock.upload_data = MagicMock(return_value="test-object-name")
    mock.get_object_url = MagicMock(
        return_value="http://localhost:9000/test-recordings/test-object"
    )
    mock.list_objects = MagicMock(return_value=[])
    return mock


@pytest.fixture
def mock_playwright_page():
    """Мок для Playwright page объекта"""
    mock = AsyncMock()
    mock.goto = AsyncMock()
    mock.wait_for_selector = AsyncMock()
    mock.locator = MagicMock(return_value=AsyncMock())
    mock.screenshot = AsyncMock()
    mock.close = AsyncMock()
    mock.count = AsyncMock(return_value=1)
    mock.is_visible = AsyncMock(return_value=True)
    return mock


@pytest.fixture
def sample_meeting_data():
    """Пример данных встречи для тестов"""
    return {
        "meeting_id": "test-meeting-123",
        "bot_id": "test-bot-456",
        "meet_url": "https://meet.google.com/abc-def-ghi",
        "meeting_title": "Test Meeting",
        "timestamp": datetime(2025, 10, 10, 12, 0, 0),
    }


@pytest.fixture
def sample_audio_chunk_data():
    """Пример данных аудио чанка для тестов"""
    return {
        "meeting_id": "test-meeting-123",
        "chunk_id": "chunk-001",
        "s3_bucket": "recordings",
        "s3_key": "test-project/test-meeting/20251010_120000_test.wav",
        "start_time": 0.0,
        "end_time": 10.5,
    }


@pytest.fixture
def temp_audio_file(tmp_path):
    """Создает временный аудио файл для тестов"""
    audio_file = tmp_path / "test_audio.wav"
    # Создаем фейковый WAV файл с минимальным заголовком
    with open(audio_file, "wb") as f:
        f.write(b"RIFF" + b"\x00" * 4 + b"WAVEfmt " + b"\x00" * 100)
    return audio_file


@pytest.fixture
def temp_log_file(tmp_path):
    """Создает временный лог файл для тестов"""
    log_file = tmp_path / "test.log"
    log_file.write_text("2025-10-10 12:00:00 - John Doe\n")
    return log_file
