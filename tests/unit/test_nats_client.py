"""
Unit tests for NATS client
"""

import json
import os
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.messaging.nats_client import NATSPublisher, get_nats_publisher, init_nats
from app.messaging.schemas import (
    ComputeType,
    Device,
    MeetingEndReason,
    WhisperModel,
)


@pytest.mark.unit
class TestNATSPublisherInit:
    """Тесты инициализации NATS клиента"""

    def test_init_with_default_env(self):
        """Проверяет инициализацию с дефолтными значениями"""
        publisher = NATSPublisher()

        assert publisher.nats_url == "nats://localhost:4222"
        assert publisher.nats_client is None
        assert publisher.jetstream_enabled is True

    def test_init_with_custom_env(self, monkeypatch):
        """Проверяет инициализацию с кастомными env переменными"""
        monkeypatch.setenv("NATS_HOSTS", "nats://custom-host:4222")
        monkeypatch.setenv("NATS_JETSTREAM_ENABLED", "false")

        publisher = NATSPublisher()

        assert publisher.nats_url == "nats://custom-host:4222"
        assert publisher.jetstream_enabled is False

    def test_init_jetstream_enabled_true_variants(self, monkeypatch):
        """Проверяет различные варианты включения JetStream"""
        for value in ["true", "True", "TRUE"]:
            monkeypatch.setenv("NATS_JETSTREAM_ENABLED", value)
            publisher = NATSPublisher()
            assert publisher.jetstream_enabled is True


@pytest.mark.unit
class TestNATSPublisherConnect:
    """Тесты подключения к NATS"""

    @pytest.mark.asyncio
    async def test_connect_success_without_jetstream(self, monkeypatch):
        """Проверяет успешное подключение без JetStream"""
        monkeypatch.setenv("NATS_JETSTREAM_ENABLED", "false")

        publisher = NATSPublisher()

        with patch("app.messaging.nats_client.nats.connect") as mock_connect:
            mock_client = AsyncMock()
            mock_connect.return_value = mock_client

            await publisher.connect()

            assert publisher.nats_client is mock_client
            mock_connect.assert_called_once_with(
                publisher.nats_url,
                name="conference-bot-google-meet",
                verbose=False,
                allow_reconnect=True,
                max_reconnect_attempts=10,
                reconnect_time_wait=2,
            )

    @pytest.mark.asyncio
    async def test_connect_success_with_jetstream(self, monkeypatch):
        """Проверяет успешное подключение с JetStream"""
        monkeypatch.setenv("NATS_JETSTREAM_ENABLED", "true")

        publisher = NATSPublisher()

        with patch("app.messaging.nats_client.nats.connect") as mock_connect:
            mock_client = AsyncMock()
            mock_js = AsyncMock()
            mock_client.jetstream.return_value = mock_js
            mock_connect.return_value = mock_client

            with patch.object(publisher, "_setup_jetstream_streams") as mock_setup:
                mock_setup.return_value = None

                await publisher.connect()

                assert publisher.nats_client is mock_client
                mock_client.jetstream.assert_called_once()
                # Проверяем что был вызван метод настройки streams
                mock_setup.assert_called_once()

    @pytest.mark.asyncio
    async def test_connect_failure(self):
        """Проверяет обработку ошибки при подключении"""
        publisher = NATSPublisher()

        with patch("app.messaging.nats_client.nats.connect") as mock_connect:
            mock_connect.side_effect = Exception("Connection failed")

            with pytest.raises(Exception, match="Connection failed"):
                await publisher.connect()

            assert publisher.nats_client is None

    @pytest.mark.asyncio
    async def test_jetstream_disabled_no_setup(self, monkeypatch):
        """Проверяет что JetStream не настраивается когда отключен"""
        monkeypatch.setenv("NATS_JETSTREAM_ENABLED", "false")

        publisher = NATSPublisher()

        with patch("app.messaging.nats_client.nats.connect") as mock_connect:
            mock_client = AsyncMock()
            mock_connect.return_value = mock_client

            await publisher.connect()

            assert publisher.nats_client is mock_client
            # Проверяем что jetstream НЕ был вызван
            mock_client.jetstream.assert_not_called()


@pytest.mark.unit
class TestNATSPublisherDisconnect:
    """Тесты отключения от NATS"""

    def _setup_publisher_mocks(self, publisher):
        """Настраивает моки для publisher"""
        mock_client = AsyncMock()
        mock_js = AsyncMock()
        publisher.nats_client = mock_client
        publisher.js = mock_js
        publisher.jetstream_enabled = True
        return mock_client, mock_js

    @pytest.mark.asyncio
    async def test_disconnect_success(self):
        """Проверяет успешное отключение"""
        publisher = NATSPublisher()
        mock_client, mock_js = self._setup_publisher_mocks(publisher)

        await publisher.disconnect()

        mock_client.close.assert_called_once()
        assert publisher.nats_client is None

    @pytest.mark.asyncio
    async def test_disconnect_when_not_connected(self):
        """Проверяет отключение когда соединение не установлено"""
        publisher = NATSPublisher()
        publisher.nats_client = None

        # Не должно быть ошибки
        await publisher.disconnect()

        assert publisher.nats_client is None


@pytest.mark.unit
class TestNATSPublisherPublishMessage:
    """Тесты приватного метода _publish_message"""

    def _setup_publisher_mocks(self, publisher):
        """Настраивает моки для publisher"""
        mock_client = AsyncMock()
        mock_js = AsyncMock()
        publisher.nats_client = mock_client
        publisher.js = mock_js
        publisher.jetstream_enabled = True
        return mock_client, mock_js

    @pytest.mark.asyncio
    async def test_publish_message_success(self):
        """Проверяет успешную публикацию сообщения"""
        publisher = NATSPublisher()
        mock_client, mock_js = self._setup_publisher_mocks(publisher)

        test_message = {"test": "data", "value": 123}
        subject = "test.subject"

        await publisher._publish_message(subject, test_message)

        # Проверяем что сообщение было отправлено через JetStream
        mock_js.publish.assert_called_once()
        call_args = mock_js.publish.call_args
        assert call_args[0][0] == subject
        # Проверяем что данные сериализованы в JSON
        sent_data = json.loads(call_args[0][1].decode())
        assert sent_data == test_message

    @pytest.mark.asyncio
    async def test_publish_message_not_connected(self):
        """Проверяет публикацию когда клиент не подключен"""
        publisher = NATSPublisher()
        publisher.nats_client = None

        test_message = {"test": "data"}
        subject = "test.subject"

        # Не должно быть ошибки, только warning в логе
        await publisher._publish_message(subject, test_message)

    @pytest.mark.asyncio
    async def test_publish_message_with_datetime(self):
        """Проверяет сериализацию datetime в JSON"""
        publisher = NATSPublisher()
        mock_client, mock_js = self._setup_publisher_mocks(publisher)

        test_datetime = datetime(2025, 10, 10, 12, 0, 0)
        test_message = {"timestamp": test_datetime}
        subject = "test.subject"

        await publisher._publish_message(subject, test_message)

        # Проверяем что datetime был сериализован как строка
        call_args = mock_js.publish.call_args
        sent_data = json.loads(call_args[0][1].decode())
        assert isinstance(sent_data["timestamp"], str)


@pytest.mark.unit
class TestNATSPublisherMeetingEvents:
    """Тесты публикации событий встречи"""

    def _setup_publisher_mocks(self, publisher):
        """Настраивает моки для publisher"""
        mock_client = AsyncMock()
        mock_js = AsyncMock()
        publisher.nats_client = mock_client
        publisher.js = mock_js
        publisher.jetstream_enabled = True
        return mock_client, mock_js

    @pytest.mark.asyncio
    async def test_publish_meeting_started(self):
        """Проверяет публикацию события начала встречи"""
        publisher = NATSPublisher()
        mock_client, mock_js = self._setup_publisher_mocks(publisher)

        meeting_id = "test-meeting-123"
        bot_id = "test-bot-456"
        timestamp = datetime.now()

        await publisher.publish_meeting_started(meeting_id, bot_id, timestamp)

        mock_js.publish.assert_called_once()
        call_args = mock_js.publish.call_args
        assert call_args[0][0] == "meetings.started"

        sent_data = json.loads(call_args[0][1].decode())
        assert sent_data["meeting_id"] == meeting_id
        assert sent_data["bot_id"] == bot_id
        assert sent_data["event"] == "meetings.started"

    @pytest.mark.asyncio
    async def test_publish_meeting_started_default_timestamp(self):
        """Проверяет публикацию с дефолтным timestamp"""
        publisher = NATSPublisher()
        mock_client, mock_js = self._setup_publisher_mocks(publisher)

        await publisher.publish_meeting_started("meeting-1", "bot-1", None)

        mock_js.publish.assert_called_once()
        call_args = mock_js.publish.call_args
        sent_data = json.loads(call_args[0][1].decode())
        assert "timestamp" in sent_data

    @pytest.mark.asyncio
    async def test_publish_meeting_ended_finished(self):
        """Проверяет публикацию события завершения встречи (finished)"""
        publisher = NATSPublisher()
        mock_client, mock_js = self._setup_publisher_mocks(publisher)

        meeting_id = "test-meeting-123"
        end_time = datetime.now()

        await publisher.publish_meeting_ended(
            meeting_id, end_time, MeetingEndReason.FINISHED.value
        )

        mock_js.publish.assert_called_once()
        call_args = mock_js.publish.call_args
        assert call_args[0][0] == "meetings.ended"

        sent_data = json.loads(call_args[0][1].decode())
        assert sent_data["meeting_id"] == meeting_id
        assert sent_data["reason"] == "finished"
        assert sent_data["event"] == "meetings.ended"

    @pytest.mark.asyncio
    async def test_publish_meeting_ended_interrupted(self):
        """Проверяет публикацию события завершения встречи (interrupted)"""
        publisher = NATSPublisher()
        mock_client, mock_js = self._setup_publisher_mocks(publisher)

        await publisher.publish_meeting_ended(
            "meeting-1", datetime.now(), MeetingEndReason.INTERRUPTED.value
        )

        call_args = mock_js.publish.call_args
        sent_data = json.loads(call_args[0][1].decode())
        assert sent_data["reason"] == "interrupted"

    @pytest.mark.asyncio
    async def test_publish_meeting_ended_timeout(self):
        """Проверяет публикацию события завершения встречи (timeout)"""
        publisher = NATSPublisher()
        mock_client, mock_js = self._setup_publisher_mocks(publisher)

        await publisher.publish_meeting_ended(
            "meeting-1", datetime.now(), MeetingEndReason.TIMEOUT.value
        )

        call_args = mock_js.publish.call_args
        sent_data = json.loads(call_args[0][1].decode())
        assert sent_data["reason"] == "timeout"


@pytest.mark.unit
class TestNATSPublisherAudioEvents:
    """Тесты публикации аудио событий"""

    def _setup_publisher_mocks(self, publisher):
        """Настраивает моки для publisher"""
        mock_client = AsyncMock()
        mock_js = AsyncMock()
        publisher.nats_client = mock_client
        publisher.js = mock_js
        publisher.jetstream_enabled = True
        return mock_client, mock_js

    @pytest.mark.asyncio
    async def test_publish_audio_chunk(self):
        """Проверяет публикацию аудио чанка"""
        publisher = NATSPublisher()
        mock_client, mock_js = self._setup_publisher_mocks(publisher)

        await publisher.publish_audio_chunk(
            meeting_id="meeting-123",
            chunk_id="chunk-001",
            s3_bucket="recordings",
            s3_key="project/meeting.wav",
            start_time=0.0,
            end_time=10.5,
        )

        mock_js.publish.assert_called_once()
        call_args = mock_js.publish.call_args
        assert call_args[0][0] == "audio.chunks"

        sent_data = json.loads(call_args[0][1].decode())
        assert sent_data["meeting_id"] == "meeting-123"
        assert sent_data["chunk_id"] == "chunk-001"
        assert sent_data["s3_bucket"] == "recordings"
        assert sent_data["s3_key"] == "project/meeting.wav"
        assert sent_data["start_time"] == 0.0
        assert sent_data["end_time"] == 10.5
        assert sent_data["event"] == "audio.chunks"

    @pytest.mark.asyncio
    async def test_publish_audio_completed(self):
        """Проверяет публикацию события завершения аудио"""
        publisher = NATSPublisher()
        mock_client, mock_js = self._setup_publisher_mocks(publisher)

        await publisher.publish_audio_completed(
            meeting_id="meeting-123", total_chunks=5, duration_sec=120
        )

        mock_js.publish.assert_called_once()
        call_args = mock_js.publish.call_args
        assert call_args[0][0] == "audio.completed"

        sent_data = json.loads(call_args[0][1].decode())
        assert sent_data["meeting_id"] == "meeting-123"
        assert sent_data["total_chunks"] == 5
        assert sent_data["duration_sec"] == 120
        assert sent_data["event"] == "audio.completed"


@pytest.mark.unit
class TestNATSPublisherTranscribeEvents:
    """Тесты публикации событий транскрипции"""

    def _setup_publisher_mocks(self, publisher):
        """Настраивает моки для publisher"""
        mock_client = AsyncMock()
        mock_js = AsyncMock()
        publisher.nats_client = mock_client
        publisher.js = mock_js
        publisher.jetstream_enabled = True
        return mock_client, mock_js

    @pytest.mark.asyncio
    async def test_publish_transcribe_request(self):
        """Проверяет публикацию запроса на транскрипцию"""
        publisher = NATSPublisher()
        mock_client, mock_js = self._setup_publisher_mocks(publisher)

        config = {
            "model": WhisperModel.MEDIUM,
            "device": Device.CPU,
            "compute_type": ComputeType.INT8,
        }

        await publisher.publish_transcribe_request(
            meeting_id="meeting-123", config=config
        )

        mock_js.publish.assert_called_once()
        call_args = mock_js.publish.call_args
        assert call_args[0][0] == "transcriber.request"

        sent_data = json.loads(call_args[0][1].decode())
        assert sent_data["meeting_id"] == "meeting-123"
        assert sent_data["config"]["model"] == "medium"
        assert sent_data["config"]["device"] == "cpu"
        assert sent_data["config"]["compute_type"] == "int8"
        assert sent_data["event"] == "transcriber.request"


@pytest.mark.unit
class TestNATSPublisherErrorEvents:
    """Тесты публикации событий ошибок"""

    def _setup_publisher_mocks(self, publisher):
        """Настраивает моки для publisher"""
        mock_client = AsyncMock()
        mock_js = AsyncMock()
        publisher.nats_client = mock_client
        publisher.js = mock_js
        publisher.jetstream_enabled = True
        return mock_client, mock_js

    @pytest.mark.asyncio
    async def test_publish_error_with_meeting_id(self):
        """Проверяет публикацию ошибки с meeting_id"""
        publisher = NATSPublisher()
        mock_client, mock_js = self._setup_publisher_mocks(publisher)

        await publisher.publish_error(
            service="meeting_bot",
            meeting_id="meeting-123",
            error_code="UPLOAD_ERROR",
            error_message="Failed to upload file",
        )

        mock_js.publish.assert_called_once()
        call_args = mock_js.publish.call_args
        assert call_args[0][0] == "errors.audio"

        sent_data = json.loads(call_args[0][1].decode())
        assert sent_data["service"] == "meeting_bot"
        assert sent_data["meeting_id"] == "meeting-123"
        assert sent_data["error_code"] == "UPLOAD_ERROR"
        assert sent_data["error_message"] == "Failed to upload file"
        assert "timestamp" in sent_data

    @pytest.mark.asyncio
    async def test_publish_error_without_meeting_id(self):
        """Проверяет публикацию ошибки без meeting_id"""
        publisher = NATSPublisher()
        mock_client, mock_js = self._setup_publisher_mocks(publisher)

        await publisher.publish_error(
            service="meeting_bot",
            meeting_id=None,
            error_code="CONNECTION_ERROR",
            error_message="Failed to connect to NATS",
        )

        call_args = mock_js.publish.call_args
        sent_data = json.loads(call_args[0][1].decode())
        assert sent_data["meeting_id"] is None
        assert sent_data["error_code"] == "CONNECTION_ERROR"


@pytest.mark.unit
class TestNATSPublisherGlobalFunctions:
    """Тесты глобальных функций"""

    @pytest.mark.asyncio
    async def test_get_nats_publisher(self):
        """Проверяет получение глобального экземпляра"""
        # Сбрасываем глобальный экземпляр
        import app.messaging.nats_client as nats_module

        nats_module._nats_publisher = None

        publisher1 = await get_nats_publisher()
        publisher2 = await get_nats_publisher()

        # Должен возвращать один и тот же экземпляр
        assert publisher1 is publisher2
        assert isinstance(publisher1, NATSPublisher)

    @pytest.mark.asyncio
    async def test_init_nats(self):
        """Проверяет инициализацию NATS соединения"""
        import app.messaging.nats_client as nats_module

        nats_module._nats_publisher = None

        with patch("app.messaging.nats_client.nats.connect") as mock_connect:
            mock_client = AsyncMock()
            mock_connect.return_value = mock_client

            publisher = await init_nats()

            assert isinstance(publisher, NATSPublisher)
            assert publisher.nats_client is mock_client
            mock_connect.assert_called_once()
