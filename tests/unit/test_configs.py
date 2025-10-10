"""
Unit tests for application configuration
"""

import pytest

from app.configs import Settings, get_settings


@pytest.mark.unit
class TestSettings:
    """Тесты для Settings класса"""

    def test_settings_from_conftest(self, monkeypatch):
        """Проверяет значения настроек из conftest"""
        # В conftest уже установлены тестовые значения
        get_settings.cache_clear()
        settings = get_settings()

        # Meeting settings (из conftest)
        assert settings.meet_url == "https://meet.google.com/test-meeting"
        assert settings.meeting_end_time is None
        assert settings.bot_name == "TestBot"  # из conftest
        assert settings.event_id == "test-event-123"  # из conftest
        assert settings.bot_id == "test-bot-456"  # из conftest
        assert settings.meeting_title == "Test Meeting"  # из conftest
        assert settings.project == "test-project"  # из conftest

        # NATS settings
        assert settings.nats_hosts == "nats://localhost:4222"
        assert settings.nats_jetstream_enabled is True
        assert settings.nats_jetstream_audio_stream == "audio"
        assert settings.nats_jetstream_meetings_stream == "meetings"
        assert settings.nats_jetstream_transcriber_stream == "transcriber"
        assert settings.nats_jetstream_errors_stream == "errors"
        assert settings.nats_jetstream_max_age == 86400
        assert settings.nats_jetstream_max_bytes == 3579139410
        assert settings.nats_jetstream_max_messages == -1
        assert settings.nats_jetstream_storage_type == "file"

        # MinIO settings (из conftest)
        assert settings.minio_endpoint == "localhost:9000"
        assert settings.minio_root_user == "test_user"
        assert settings.minio_root_password == "test_password"
        assert settings.minio_secure is False

    def test_settings_custom_values(self, monkeypatch):
        """Проверяет кастомные значения настроек"""
        # Meeting
        monkeypatch.setenv("MEET_URL", "https://custom.meet.com/abc")
        monkeypatch.setenv("MEETING_END_TIME", "15:30")
        monkeypatch.setenv("BOT_NAME", "CustomBot")
        monkeypatch.setenv("EVENT_ID", "custom-event")
        monkeypatch.setenv("BOT_ID", "custom-bot-123")
        monkeypatch.setenv("MEETING_TITLE", "Custom Meeting")
        monkeypatch.setenv("PROJECT", "custom-project")

        # NATS
        monkeypatch.setenv("NATS_HOSTS", "nats://custom:4222")
        monkeypatch.setenv("NATS_JETSTREAM_ENABLED", "false")

        # MinIO
        monkeypatch.setenv("MINIO_ENDPOINT", "custom-minio:9000")
        monkeypatch.setenv("MINIO_SECURE", "true")

        get_settings.cache_clear()
        settings = get_settings()

        # Meeting
        assert settings.meet_url == "https://custom.meet.com/abc"
        assert settings.meeting_end_time == "15:30"
        assert settings.bot_name == "CustomBot"
        assert settings.event_id == "custom-event"
        assert settings.bot_id == "custom-bot-123"
        assert settings.meeting_title == "Custom Meeting"
        assert settings.project == "custom-project"

        # NATS
        assert settings.nats_hosts == "nats://custom:4222"
        assert settings.nats_jetstream_enabled is False

        # MinIO
        assert settings.minio_endpoint == "custom-minio:9000"
        assert settings.minio_secure is True

    def test_settings_case_insensitive(self, monkeypatch):
        """Проверяет что настройки case-insensitive"""
        monkeypatch.setenv("meet_URL", "https://meet.google.com/test")  # lowercase
        monkeypatch.setenv("BOT_name", "TestBot")  # mixed case

        get_settings.cache_clear()
        settings = get_settings()

        assert settings.meet_url == "https://meet.google.com/test"
        assert settings.bot_name == "TestBot"

    def test_settings_boolean_parsing(self, monkeypatch):
        """Проверяет парсинг boolean значений"""
        monkeypatch.setenv("MEET_URL", "https://meet.google.com/test")

        # True variants
        for value in ["true", "True", "TRUE", "1", "yes", "Yes"]:
            monkeypatch.setenv("NATS_JETSTREAM_ENABLED", value)
            get_settings.cache_clear()
            settings = get_settings()
            assert settings.nats_jetstream_enabled is True

        # False variants
        for value in ["false", "False", "FALSE", "0", "no", "No"]:
            monkeypatch.setenv("NATS_JETSTREAM_ENABLED", value)
            get_settings.cache_clear()
            settings = get_settings()
            assert settings.nats_jetstream_enabled is False


@pytest.mark.unit
class TestGetSettings:
    """Тесты для функции get_settings"""

    def test_get_settings_singleton(self, monkeypatch):
        """Проверяет что get_settings возвращает один и тот же экземпляр"""
        monkeypatch.setenv("MEET_URL", "https://meet.google.com/test")
        get_settings.cache_clear()

        settings1 = get_settings()
        settings2 = get_settings()

        assert settings1 is settings2

    def test_get_settings_cache_clear(self, monkeypatch):
        """Проверяет что cache_clear создает новый экземпляр"""
        monkeypatch.setenv("MEET_URL", "https://meet.google.com/test")
        get_settings.cache_clear()

        settings1 = get_settings()
        get_settings.cache_clear()
        settings2 = get_settings()

        # Должны быть разные экземпляры после cache_clear
        assert settings1 is not settings2


@pytest.mark.unit
class TestSettingsIntegration:
    """Интеграционные тесты для Settings"""

    def test_settings_used_by_clients(self, monkeypatch):
        """Проверяет что Settings используется клиентами"""
        monkeypatch.setenv("MEET_URL", "https://meet.google.com/test")
        monkeypatch.setenv("MINIO_ENDPOINT", "test-minio:9009")
        monkeypatch.setenv("NATS_HOSTS", "nats://test-nats:4222")

        get_settings.cache_clear()
        get_settings()

        # Создаем клиентов и проверяем что они используют settings
        from app.storage.minio_client import MinIOClient

        minio = MinIOClient()
        assert minio.endpoint == "test-minio:9009"

        from app.messaging.nats_client import NATSPublisher

        nats = NATSPublisher()
        assert nats.nats_url == "nats://test-nats:4222"
