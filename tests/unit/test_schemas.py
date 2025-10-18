"""
Unit tests for messaging schemas (Pydantic models)
"""

from datetime import datetime

import pytest
from pydantic import ValidationError

from app.messaging.schemas import (
    AudioChunkMessage,
    AudioCompletedMessage,
    ComputeType,
    Device,
    ErrorMessage,
    MeetingEndedMessage,
    MeetingEndReason,
    MeetingStartedMessage,
    ModelConfig,
    TranscribeRequestMessage,
    WhisperModel,
)


@pytest.mark.unit
class TestEnums:
    """Тесты для enum типов"""

    def test_meeting_end_reason_values(self):
        """Проверяет валидные значения MeetingEndReason"""
        assert MeetingEndReason.INTERRUPTED == "interrupted"
        assert MeetingEndReason.TIMEOUT == "timeout"
        assert MeetingEndReason.FINISHED == "finished"

    def test_whisper_model_values(self):
        """Проверяет валидные значения WhisperModel"""
        assert WhisperModel.TINY == "tiny"
        assert WhisperModel.BASE == "base"
        assert WhisperModel.SMALL == "small"
        assert WhisperModel.MEDIUM == "medium"
        assert WhisperModel.LARGE == "large"

    def test_device_values(self):
        """Проверяет валидные значения Device"""
        assert Device.CPU == "cpu"
        assert Device.CUDA == "cuda"

    def test_compute_type_values(self):
        """Проверяет валидные значения ComputeType"""
        assert ComputeType.INT8 == "int8"
        assert ComputeType.FLOAT16 == "float16"
        assert ComputeType.FLOAT32 == "float32"


@pytest.mark.unit
class TestModelConfig:
    """Тесты для ModelConfig"""

    def test_model_config_valid(self):
        """Проверяет создание валидного ModelConfig"""
        config = ModelConfig(
            model=WhisperModel.MEDIUM, device=Device.CPU, compute_type=ComputeType.INT8
        )

        assert config.model == WhisperModel.MEDIUM
        assert config.device == Device.CPU
        assert config.compute_type == ComputeType.INT8


@pytest.mark.unit
class TestMeetingStartedMessage:
    """Тесты для MeetingStartedMessage"""

    def test_meeting_started_message_valid(self):
        """Проверяет создание валидного MeetingStartedMessage"""
        timestamp = datetime.now()
        message = MeetingStartedMessage(
            meeting_id="test-meeting-123", bot_id="test-bot-456", timestamp=timestamp
        )

        assert message.event == "meetings.started"
        assert message.meeting_id == "test-meeting-123"
        assert message.bot_id == "test-bot-456"
        assert message.timestamp == timestamp

    def test_meeting_started_message_to_dict(self):
        """Проверяет сериализацию в dict"""
        timestamp = datetime.now()
        message = MeetingStartedMessage(
            meeting_id="test-meeting-123", bot_id="test-bot-456", timestamp=timestamp
        )

        data = message.model_dump()
        assert data["event"] == "meetings.started"
        assert data["meeting_id"] == "test-meeting-123"


@pytest.mark.unit
class TestMeetingEndedMessage:
    """Тесты для MeetingEndedMessage"""

    def test_meeting_ended_message_valid(self):
        """Проверяет создание валидного MeetingEndedMessage"""
        end_time = datetime.now()
        message = MeetingEndedMessage(
            meeting_id="test-meeting-123",
            end_time=end_time,
            reason=MeetingEndReason.FINISHED,
        )

        assert message.event == "meetings.ended"
        assert message.meeting_id == "test-meeting-123"
        assert message.end_time == end_time
        assert message.reason == MeetingEndReason.FINISHED

    def test_meeting_ended_different_reasons(self):
        """Проверяет различные причины завершения"""
        end_time = datetime.now()

        for reason in [
            MeetingEndReason.INTERRUPTED,
            MeetingEndReason.TIMEOUT,
            MeetingEndReason.FINISHED,
        ]:
            message = MeetingEndedMessage(
                meeting_id="test-meeting-123", end_time=end_time, reason=reason
            )
            assert message.reason == reason


@pytest.mark.unit
class TestAudioChunkMessage:
    """Тесты для AudioChunkMessage"""

    def test_audio_chunk_message_valid(self):
        """Проверяет создание валидного AudioChunkMessage"""
        message = AudioChunkMessage(
            meeting_id="test-meeting-123",
            chunk_id="chunk-001",
            s3_bucket="recordings",
            s3_key="test-project/meeting.wav",
            start_time=0.0,
            end_time=10.5,
        )

        assert message.event == "audio.chunks"
        assert message.meeting_id == "test-meeting-123"
        assert message.chunk_id == "chunk-001"
        assert message.s3_bucket == "recordings"
        assert message.s3_key == "test-project/meeting.wav"
        assert message.start_time == 0.0
        assert message.end_time == 10.5

    def test_audio_chunk_negative_time_fails(self):
        """Проверяет что отрицательное время вызывает ошибку"""
        with pytest.raises(ValidationError):
            AudioChunkMessage(
                meeting_id="test-meeting-123",
                chunk_id="chunk-001",
                s3_bucket="recordings",
                s3_key="test.wav",
                start_time=-1.0,  # Отрицательное время
                end_time=10.5,
            )


@pytest.mark.unit
class TestAudioCompletedMessage:
    """Тесты для AudioCompletedMessage"""

    def test_audio_completed_message_valid(self):
        """Проверяет создание валидного AudioCompletedMessage"""
        message = AudioCompletedMessage(
            meeting_id="test-meeting-123", total_chunks=5, duration_sec=120
        )

        assert message.event == "audio.completed"
        assert message.meeting_id == "test-meeting-123"
        assert message.total_chunks == 5
        assert message.duration_sec == 120

    def test_audio_completed_zero_chunks_fails(self):
        """Проверяет что 0 чанков вызывает ошибку"""
        with pytest.raises(ValidationError):
            AudioCompletedMessage(
                meeting_id="test-meeting-123",
                total_chunks=0,  # Должно быть >= 1
                duration_sec=120,
            )

    def test_audio_completed_zero_duration_fails(self):
        """Проверяет что 0 длительность вызывает ошибку"""
        with pytest.raises(ValidationError):
            AudioCompletedMessage(
                meeting_id="test-meeting-123",
                total_chunks=5,
                duration_sec=0,  # Должно быть >= 1
            )


@pytest.mark.unit
class TestTranscribeRequestMessage:
    """Тесты для TranscribeRequestMessage"""

    def test_transcribe_request_message_valid(self):
        """Проверяет создание валидного TranscribeRequestMessage"""
        config = ModelConfig(
            model=WhisperModel.MEDIUM, device=Device.CPU, compute_type=ComputeType.INT8
        )

        message = TranscribeRequestMessage(meeting_id="test-meeting-123", config=config)

        assert message.event == "transcriber.request"
        assert message.meeting_id == "test-meeting-123"
        assert message.config.model == WhisperModel.MEDIUM
        assert message.config.device == Device.CPU
        assert message.config.compute_type == ComputeType.INT8


@pytest.mark.unit
class TestErrorMessage:
    """Тесты для ErrorMessage"""

    def test_error_message_valid(self):
        """Проверяет создание валидного ErrorMessage"""
        timestamp = datetime.now()
        message = ErrorMessage(
            event="errors.audio",
            service="meeting_bot",
            meeting_id="test-meeting-123",
            error_code="UPLOAD_ERROR",
            error_message="Failed to upload file",
            timestamp=timestamp,
        )

        assert message.event == "errors.audio"
        assert message.service == "meeting_bot"
        assert message.meeting_id == "test-meeting-123"
        assert message.error_code == "UPLOAD_ERROR"
        assert message.error_message == "Failed to upload file"
        assert message.timestamp == timestamp

    def test_error_message_without_meeting_id(self):
        """Проверяет создание ErrorMessage без meeting_id"""
        timestamp = datetime.now()
        message = ErrorMessage(
            event="errors.audio",
            service="meeting_bot",
            meeting_id=None,  # Может быть None
            error_code="CONNECTION_ERROR",
            error_message="Failed to connect",
            timestamp=timestamp,
        )

        assert message.meeting_id is None
