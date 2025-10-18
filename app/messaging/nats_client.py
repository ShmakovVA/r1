"""
Нативный асинхронный NATS клиент для использования в asyncio приложениях.
"""

import json
import logging
from datetime import datetime

import nats
from nats.aio.client import Client as NATSClient
from nats.js.api import RetentionPolicy, StorageType, StreamConfig

from app.messaging.schemas import (
    AudioChunkMessage,
    AudioCompletedMessage,
    ErrorMessage,
    MeetingEndedMessage,
    MeetingEndReason,
    MeetingStartedMessage,
    ModelConfig,
    TranscribeRequestMessage,
)

logger = logging.getLogger(__name__)


class NATSPublisher:
    """Нативный асинхронный NATS издатель"""

    def __init__(self):
        from app.configs import get_settings

        settings = get_settings()
        self.nats_url = settings.nats_hosts
        self.nats_client: NATSClient | None = None
        self.max_reconnect_attempts = settings.nats_max_reconnect_attempts

        # JetStream настройки
        self.jetstream_enabled = settings.nats_jetstream_enabled
        self.js = None

    async def connect(self) -> None:
        """Подключается к NATS серверу асинхронно"""
        try:
            # Подключаемся с поддерживаемыми настройками
            self.nats_client = await nats.connect(
                self.nats_url,
                name="conference-bot-google-meet",
                verbose=False,
                allow_reconnect=True,
                max_reconnect_attempts=self.max_reconnect_attempts,
                reconnect_time_wait=2,
            )

            # Если JetStream включен, настраиваем его
            if self.jetstream_enabled:
                js = self.nats_client.jetstream()
                await self._setup_jetstream_streams(js)

            logger.info(
                f"Connected to NATS server at {self.nats_url} (JetStream: {self.jetstream_enabled})"
            )

        except Exception as e:
            logger.error(f"Failed to connect to NATS server: {e}")
            raise

    async def _setup_jetstream_streams(self, js):
        """Настраивает JetStream streams согласно конфигурации"""
        from app.configs import get_settings

        settings = get_settings()
        try:
            # Настройки из pydantic settings
            max_age = settings.nats_jetstream_max_age
            max_bytes = settings.nats_jetstream_max_bytes
            max_messages = settings.nats_jetstream_max_messages
            storage_type = settings.nats_jetstream_storage_type

            # Создаем streams
            streams_config = [
                {
                    "name": settings.nats_jetstream_audio_stream,
                    "description": "Audio processing stream",
                    "retention_policy": RetentionPolicy.WORK_QUEUE,
                },
                {
                    "name": settings.nats_jetstream_meetings_stream,
                    "description": "Meeting lifecycle stream",
                    "retention_policy": RetentionPolicy.LIMITS,
                },
                {
                    "name": settings.nats_jetstream_transcriber_stream,
                    "description": "Transcription processing stream",
                    "retention_policy": RetentionPolicy.LIMITS,
                },
                {
                    "name": settings.nats_jetstream_errors_stream,
                    "description": "Error reporting stream",
                    "retention_policy": RetentionPolicy.LIMITS,
                },
            ]

            for stream_config in streams_config:
                try:
                    await js.add_stream(
                        StreamConfig(
                            name=stream_config["name"],
                            subjects=[f"{stream_config['name']}.*"],
                            description=stream_config["description"],
                            max_age=max_age,
                            max_bytes=max_bytes if max_bytes > 0 else None,
                            max_msgs=max_messages if max_messages > 0 else None,
                            storage=(
                                StorageType.FILE
                                if storage_type == "file"
                                else StorageType.MEMORY
                            ),
                            retention=stream_config["retention_policy"],
                        )
                    )
                    logger.info(
                        f"Created/verified JetStream stream: {stream_config['name']}"
                    )
                except Exception as e:
                    logger.debug(
                        f"Stream {stream_config['name']} might already exist: {e}"
                    )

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
        try:
            message_json = json.dumps(message, default=str)
            logger.info(f"Publishing message to {subject}: {message_json}")

            if self.jetstream_enabled:
                await self.js.publish(subject, message_json.encode())
            else:
                await self.nats_client.publish(subject, message_json.encode())
                await self.nats_client.flush()  # гарантия доставки

            logger.debug(f"Published message to {subject}: {message}")
        except Exception as _:
            try:
                await self.connect()
                self.js = self.nats_client.jetstream()
                await self.js.publish(
                    subject, json.dumps(message, default=str).encode()
                )
            except Exception as e:
                logger.error(f"Failed to publish message to {subject}: {e}")

    async def publish_meeting_started(
        self, meeting_id: str, bot_id: str, timestamp: datetime = None
    ):
        """Публикует событие начала встречи"""
        if timestamp is None:
            timestamp = datetime.now()

        message = MeetingStartedMessage(
            meeting_id=meeting_id,
            bot_id=bot_id,
            timestamp=timestamp,
        )
        await self._publish_message("meetings.started", message.model_dump())

    async def publish_meeting_ended(
        self, meeting_id: str, end_time: datetime = None, reason: str = "interrupted"
    ):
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

    async def publish_audio_completed(
        self, meeting_id: str, total_chunks: int, duration_sec: int
    ):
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
        await self._publish_message("transcriber.request", message.model_dump())

    async def publish_error(
        self,
        service: str,
        meeting_id: str | None,
        error_code: str,
        error_message: str,
    ):
        """Публикует сообщение об ошибке"""
        message = ErrorMessage(
            event="errors.audio",
            service=service,
            meeting_id=meeting_id,
            error_code=error_code,
            error_message=error_message,
            timestamp=datetime.now(),
        )
        await self._publish_message("errors.audio", message.model_dump())


# Глобальный экземпляр для использования в asyncio коде
_nats_publisher: NATSPublisher | None = None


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
