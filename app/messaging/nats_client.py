"""
Нативный асинхронный NATS клиент для использования в asyncio приложениях.
"""

import asyncio
import json
import logging
import os
from datetime import datetime
from typing import Optional

import nats
from nats.aio.client import Client as NATSClient

from .schemas import (
    AudioChunkMessage,
    AudioCompletedMessage,
    ErrorMessage,
    MeetingEndedMessage,
    MeetingStartedMessage,
    TranscribeRequestMessage,
    ModelConfig,
    MeetingEndReason,
)

logger = logging.getLogger(__name__)


class NATSPublisher:
    """Нативный асинхронный NATS издатель"""

    def __init__(self):
        self.nats_url = os.getenv("NATS_HOSTS", "nats://localhost:4222")
        self.nats_client: Optional[NATSClient] = None
        
        # JetStream настройки
        self.jetstream_enabled = os.getenv("NATS_JETSTREAM_ENABLED", "true").lower() == "true"

    async def connect(self) -> None:
        """Подключается к NATS серверу асинхронно"""
        try:
            # Подключаемся с поддерживаемыми настройками
            self.nats_client = await nats.connect(
                self.nats_url,
                name="conference-bot-google-meet",
                verbose=False,
                allow_reconnect=True,
                max_reconnect_attempts=10,
                reconnect_time_wait=2
            )
            
            # Если JetStream включен, настраиваем его
            if self.jetstream_enabled:
                js = self.nats_client.jetstream()
                await self._setup_jetstream_streams(js)
            
            logger.info(f"Connected to NATS server at {self.nats_url} (JetStream: {self.jetstream_enabled})")
            
        except Exception as e:
            logger.error(f"Failed to connect to NATS server: {e}")
            raise

    async def _setup_jetstream_streams(self, js):
        """Настраивает JetStream streams согласно конфигурации"""
        try:
            # Настройки из переменных окружения
            max_age = int(os.getenv("NATS_JETSTREAM_MAX_AGE", "86400"))  # 24 hours
            max_bytes = int(os.getenv("NATS_JETSTREAM_MAX_BYTES", "3579139410"))
            max_messages = int(os.getenv("NATS_JETSTREAM_MAX_MESSAGES", "-1"))
            storage_type = os.getenv("NATS_JETSTREAM_STORAGE_TYPE", "file")
            retention_policy = os.getenv("NATS_JETSTREAM_RETENTION_POLICY", "limits")
            
            # Audio stream
            audio_stream = os.getenv("NATS_JETSTREAM_AUDIO_STREAM", "audio_stream")
            audio_subjects = os.getenv("NATS_AUDIO_SUBJECTS", "audio.chunks,audio.completed").split(",")
            
            # Meetings stream  
            meetings_stream = os.getenv("NATS_JETSTREAM_MEETINGS_STREAM", "meetings_stream")
            meetings_subjects = os.getenv("NATS_MEETINGS_SUBJECTS", "meetings.schedule,meetings.started,meetings.ended").split(",")
            
            # Transcribers stream
            transcriber_stream = os.getenv("NATS_JETSTREAM_TRANSCRIBER_STREAM", "transcriber_stream")
            transcriber_subjects = os.getenv("NATS_TRANSCRIBER_SUBJECTS", "transcriber.request,transcriber.response").split(",")
            
            # Errors stream
            errors_stream = os.getenv("NATS_JETSTREAM_ERRORS_STREAM", "error_stream")
            errors_subjects = ["errors", "errors.audio", "errors.transcriber"]
            
            # Создаем streams
            streams_config = [
                {
                    "name": audio_stream,
                    "subjects": audio_subjects,
                    "description": "Audio processing stream"
                },
                {
                    "name": meetings_stream, 
                    "subjects": meetings_subjects,
                    "description": "Meeting lifecycle stream"
                },
                {
                    "name": transcriber_stream,
                    "subjects": transcriber_subjects,
                    "description": "Transcription processing stream"
                },
                {
                    "name": errors_stream,
                    "subjects": errors_subjects,
                    "description": "Error reporting stream"
                }
            ]
            
            for stream_config in streams_config:
                try:
                    await js.add_stream(nats.js.api.StreamConfig(
                        name=stream_config["name"],
                        subjects=stream_config["subjects"],
                        description=stream_config["description"],
                        max_age=max_age,
                        max_bytes=max_bytes if max_bytes > 0 else None,
                        max_msgs=max_messages if max_messages > 0 else None,
                        storage=nats.js.api.StorageType.FILE if storage_type == "file" else nats.js.api.StorageType.MEMORY,
                        retention=nats.js.api.RetentionPolicy.LIMITS if retention_policy == "limits" else nats.js.api.RetentionPolicy.INTEREST
                    ))
                    logger.info(f"Created/verified JetStream stream: {stream_config['name']}")
                except Exception as e:
                    logger.debug(f"Stream {stream_config['name']} might already exist: {e}")
                    
        except Exception as e:
            logger.warning(f"Failed to setup JetStream streams: {e}")

    async def disconnect(self) -> None:
        """Отключается от NATS сервера"""
        if self.nats_client:
            await self.nats_client.close()
            self.nats_client = None
            logger.info("Disconnected from NATS server")

    async def _publish_message(self, subject: str, message: dict) -> None:
        """Публикует сообщение в NATS"""
        if not self.nats_client:
            logger.warning(f"NATS client not connected, skipping message publication to {subject}")
            return

        try:
            message_json = json.dumps(message, default=str)
            await self.nats_client.publish(subject, message_json.encode())
            logger.debug(f"Published message to {subject}: {message}")
        except Exception as e:
            logger.error(f"Failed to publish message to {subject}: {e}")

    async def publish_meeting_started(self, meeting_id: str, bot_id: str, timestamp: datetime = None):
        """Публикует событие начала встречи"""
        if timestamp is None:
            timestamp = datetime.now()
        
        message = MeetingStartedMessage(
            meeting_id=meeting_id,
            bot_id=bot_id,
            timestamp=timestamp,
        )
        await self._publish_message("meetings.started", message.model_dump())

    async def publish_meeting_ended(self, meeting_id: str, end_time: datetime = None, reason: str = "user_left"):
        """Публикует событие завершения встречи"""
        if end_time is None:
            end_time = datetime.now()
        
        message = MeetingEndedMessage(
            meeting_id=meeting_id,
            end_time=end_time,
            reason=MeetingEndReason(reason),
        )
        await self._publish_message("meetings.ended", message.model_dump())

    async def publish_audio_chunk(
        self,
        meeting_id: str,
        chunk_id: str,
        s3_bucket: str,
        s3_key: str,
        start_time: float,
        end_time: float,
    ):
        """Публикует событие загруженного аудио чанка"""
        message = AudioChunkMessage(
            meeting_id=meeting_id,
            chunk_id=chunk_id,
            s3_bucket=s3_bucket,
            s3_key=s3_key,
            start_time=start_time,
            end_time=end_time,
        )
        await self._publish_message("audio.chunks", message.model_dump())

    async def publish_audio_completed(self, meeting_id: str, total_chunks: int, duration_sec: int):
        """Публикует событие завершения загрузки всех аудио чанков"""
        message = AudioCompletedMessage(
            meeting_id=meeting_id,
            total_chunks=total_chunks,
            duration_sec=duration_sec,
        )
        await self._publish_message("audio.completed", message.model_dump())

    async def publish_transcribe_request(self, meeting_id: str, config: dict):
        """Публикует запрос на транскрипцию"""
        message = TranscribeRequestMessage(
            meeting_id=meeting_id,
            config=ModelConfig(**config),
        )
        await self._publish_message("transcribe.request", message.model_dump())

    async def publish_error(
        self,
        service: str,
        meeting_id: Optional[str],
        error_code: str,
        error_message: str,
    ):
        """Публикует сообщение об ошибке"""
        message = ErrorMessage(
            service=service,
            meeting_id=meeting_id,
            error_code=error_code,
            error_message=error_message,
            timestamp=datetime.now(),
        )
        await self._publish_message("errors", message.model_dump())


# Глобальный экземпляр для использования в asyncio коде
_nats_publisher: Optional[NATSPublisher] = None


async def get_nats_publisher() -> NATSPublisher:
    """Получает глобальный экземпляр NATS издателя"""
    global _nats_publisher
    if _nats_publisher is None:
        _nats_publisher = NATSPublisher()
    return _nats_publisher


async def init_nats() -> NATSPublisher:
    """Инициализирует NATS соединение"""
    publisher = await get_nats_publisher()
    await publisher.connect()
    return publisher


async def cleanup_nats() -> None:
    """Закрывает NATS соединение"""
    global _nats_publisher
    if _nats_publisher:
        await _nats_publisher.disconnect()
        _nats_publisher = None
