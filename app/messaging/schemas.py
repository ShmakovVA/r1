"""
Pydantic модели для сообщений NATS в соответствии с AsyncAPI спецификацией
"""

from datetime import datetime
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


class MeetingEndReason(str, Enum):
    """Причины завершения встречи"""

    INTERRUPTED = "interrupted"
    TIMEOUT = "timeout"
    FINISHED = "finished"


class WhisperModel(str, Enum):
    """Модели Whisper для транскрипции"""

    TINY = "tiny"
    BASE = "base"
    SMALL = "small"
    MEDIUM = "medium"
    LARGE = "large"


class Device(str, Enum):
    """Устройства для вычислений"""

    CPU = "cpu"
    CUDA = "cuda"


class ComputeType(str, Enum):
    """Типы вычислений"""

    INT8 = "int8"
    FLOAT16 = "float16"
    FLOAT32 = "float32"


class ModelConfig(BaseModel):
    """Конфигурация модели для транскрипции"""

    model: WhisperModel
    device: Device
    compute_type: ComputeType


class MeetingStartedMessage(BaseModel):
    """Сообщение о начале встречи"""

    event: Literal["meetings.started"] = "meetings.started"
    meeting_id: str
    bot_id: str
    timestamp: datetime


class MeetingEndedMessage(BaseModel):
    """Сообщение о завершении встречи"""

    event: Literal["meetings.ended"] = "meetings.ended"
    meeting_id: str
    end_time: datetime
    reason: MeetingEndReason


class AudioChunkMessage(BaseModel):
    """Сообщение о загруженном аудио чанке"""

    event: Literal["audio.chunks"] = "audio.chunks"
    meeting_id: str
    chunk_id: str
    s3_bucket: str
    s3_key: str
    start_time: float = Field(ge=0)
    end_time: float = Field(ge=0)


class AudioCompletedMessage(BaseModel):
    """Сообщение о завершении загрузки всех аудио чанков"""

    event: Literal["audio.completed"] = "audio.completed"
    meeting_id: str
    total_chunks: int = Field(ge=1)
    duration_sec: int = Field(ge=1)


class TranscribeRequestMessage(BaseModel):
    """Запрос на транскрипцию встречи"""

    event: Literal["transcriber.request"] = "transcriber.request"
    meeting_id: str
    config: ModelConfig


class ErrorMessage(BaseModel):
    """Сообщение об ошибке"""

    event: Literal["errors.audio", "errors.transcriber"]
    service: str
    meeting_id: str | None
    error_code: str
    error_message: str
    timestamp: datetime
