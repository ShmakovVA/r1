"""
Messaging модуль для работы с NATS
"""

from app.messaging.nats_client import (
    NATSPublisher,
    cleanup_nats,
    get_nats_publisher,
    init_nats,
)
from app.messaging.schemas import (
    AudioChunkMessage,
    AudioCompletedMessage,
    Device,
    ErrorMessage,
    MeetingEndedMessage,
    MeetingEndReason,
    MeetingStartedMessage,
    ModelConfig,
    TranscribeRequestMessage,
    WhisperModel,
)

__all__ = [
    # Native Async NATS Client
    "NATSPublisher",
    "get_nats_publisher",
    "init_nats",
    "cleanup_nats",
    # Schemas
    "MeetingStartedMessage",
    "MeetingEndedMessage",
    "AudioChunkMessage",
    "AudioCompletedMessage",
    "TranscribeRequestMessage",
    "ErrorMessage",
    "ModelConfig",
    "MeetingEndReason",
    "WhisperModel",
    "Device",
]
