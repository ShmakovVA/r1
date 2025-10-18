"""
Configuration management using pydantic-settings
"""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Main application settings"""

    # ==================== Meeting Settings ====================
    meet_url: str = Field(description="Google Meet URL")
    meeting_end_time: str | None = Field(
        default=None,
        description="Meeting end time (formats: HH:MM, YYYY-MM-DD HH:MM, YYYY-MM-DDTHH:MM)",
    )
    bot_name: str = Field(default="ConferenceBot", description="Bot display name")
    event_id: str = Field(default="meeting-001", description="Event/Meeting ID")
    bot_id: str = Field(default="", description="Bot ID")
    meeting_title: str = Field(default="test-meeting", description="Meeting title")
    project: str = Field(default="default-project", description="Project name")

    # ==================== NATS Settings ====================
    nats_hosts: str = Field(
        default="nats://localhost:4222", description="NATS server URL"
    )
    nats_jetstream_enabled: bool = Field(default=True, description="Enable JetStream")
    nats_max_reconnect_attempts: int = Field(
        default=-1, description="Max reconnect attempts"
    )

    # JetStream streams
    nats_jetstream_audio_stream: str = Field(
        default="audio", description="Audio stream name"
    )
    nats_jetstream_meetings_stream: str = Field(
        default="meetings", description="Meetings stream name"
    )
    nats_jetstream_transcriber_stream: str = Field(
        default="transcriber", description="Transcriber stream name"
    )
    nats_jetstream_errors_stream: str = Field(
        default="errors", description="Errors stream name"
    )

    # JetStream settings
    nats_jetstream_max_age: int = Field(
        default=86400, description="Max age in seconds (24h)"
    )
    nats_jetstream_max_bytes: int = Field(
        default=3579139410, description="Max bytes (~3.3GB)"
    )
    nats_jetstream_max_messages: int = Field(default=-1, description="-1 for unlimited")
    nats_jetstream_storage_type: str = Field(
        default="file", description="Storage: file or memory"
    )

    # ==================== MinIO Settings ====================
    minio_endpoint: str = Field(default="minio:9009", description="MinIO endpoint")
    minio_root_user: str = Field(default="user", description="MinIO access key")
    minio_root_password: str = Field(default="password", description="MinIO secret key")
    minio_secure: bool = Field(default=False, description="Use HTTPS")
    minio_bucket_name: str = Field(default="recordings", description="bucket")

    # ==================== Testing ====================
    testing: bool = Field(default=False, description="Testing mode flag")

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    """Получить настройки приложения (cached singleton)"""
    return Settings()
