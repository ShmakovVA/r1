"""
Utility functions for conference bot
"""

import logging
import os
import shutil
import time
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from messaging.nats_client import NATSPublisher
    from storage.minio_client import MinIOClient

logger = logging.getLogger(__name__)

MAX_MEETING_WAIT_SECONDS = 1 * 60 * 60  # 1 hour
AUDIO_SAMPLE_RATE = 16000
AUDIO_BYTES_PER_SAMPLE = 2


def get_meeting_timeout() -> int:
    """Вычисляет таймаут встречи на основе времени окончания или использует значение по умолчанию"""
    from app.configs import get_settings

    settings = get_settings()
    meeting_end_time = settings.meeting_end_time

    if meeting_end_time:
        try:
            # Поддерживаем форматы: "HH:MM", "YYYY-MM-DD HH:MM", "YYYY-MM-DDTHH:MM"
            now = datetime.now()

            if ":" in meeting_end_time and len(meeting_end_time) <= 5:
                # Формат "HH:MM" - считаем что это сегодня
                end_time = datetime.strptime(
                    f"{now.date()} {meeting_end_time}", "%Y-%m-%d %H:%M"
                )
                # Если время уже прошло сегодня, считаем что это завтра
                if end_time <= now:
                    end_time += timedelta(days=1)
            elif "T" in meeting_end_time:
                # ISO формат "YYYY-MM-DDTHH:MM"
                end_time = datetime.fromisoformat(meeting_end_time.replace("T", " "))
            else:
                # Формат "YYYY-MM-DD HH:MM"
                end_time = datetime.strptime(meeting_end_time, "%Y-%m-%d %H:%M")

            timeout_seconds = max(0, int((end_time - now).total_seconds()))
            logger.info(
                f"Meeting end time: {end_time}, timeout: {timeout_seconds} seconds"
            )
            return timeout_seconds

        except ValueError as e:
            logger.warning(f"Invalid MEETING_END_TIME format '{meeting_end_time}': {e}")
            logger.warning(
                "Supported formats: 'HH:MM', 'YYYY-MM-DD HH:MM', 'YYYY-MM-DDTHH:MM'"
            )

    # Значение по умолчанию - 1 час
    logger.info(f"Using default timeout: {MAX_MEETING_WAIT_SECONDS} seconds")
    return MAX_MEETING_WAIT_SECONDS


def calculate_audio_duration(
    file_size: int,
    sample_rate: int = AUDIO_SAMPLE_RATE,
    bytes_per_sample: int = AUDIO_BYTES_PER_SAMPLE,
) -> float:
    """
    Вычисляет длительность аудио по размеру файла

    Args:
        file_size: Размер файла в байтах
        sample_rate: Частота дискретизации (по умолчанию 16000 Hz)
        bytes_per_sample: Байт на сэмпл (по умолчанию 2 для 16-bit)

    Returns:
        Длительность в секундах
    """
    if file_size <= 0:
        return 0.0
    return file_size / (sample_rate * bytes_per_sample)


async def upload_files_to_minio(
    output_file: str,
    speaker_log_file: str,
    screenshots_dir: str,
    temp_dir: str,
    minio_client: "MinIOClient",
    nats_publisher: "NATSPublisher",
    meeting_id: str,
    project: str,
    meeting_title: str,
) -> tuple[list[str], int]:
    """
    Загружает все созданные файлы в MinIO и публикует события в NATS

    Args:
        output_file: Путь к основному аудиофайлу
        speaker_log_file: Путь к лог файлу спикеров
        screenshots_dir: Директория со скриншотами
        temp_dir: Временная директория для очистки
        minio_client: Клиент MinIO
        nats_publisher: Клиент NATS
        meeting_id: ID встречи
        project: Имя проекта
        meeting_title: Название встречи

    Returns:
        Tuple (список загруженных файлов, количество аудио чанков)
    """
    uploaded_files = []
    audio_chunks_count = 0

    # Добавляем временную метку для уникальности
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    try:
        # Загружаем основной аудиофайл
        if os.path.exists(output_file) and os.path.getsize(output_file) > 0:
            object_name = minio_client.upload_file(
                timestamp,
                output_file,
                f"{project}/{meeting_title}",
                f"{meeting_id}.wav",
            )
            uploaded_files.append(f"Audio: {object_name}")
            logger.info(f"Uploaded audio file: {object_name}")

            # Публикуем событие загруженного аудио чанка
            file_size = os.path.getsize(output_file)
            duration = calculate_audio_duration(file_size)

            await nats_publisher.publish_audio_chunk(
                meeting_id=meeting_id,
                chunk_id=f"{meeting_id}-chunk-{int(time.time())}",
                s3_bucket=minio_client.bucket_name,
                s3_key=object_name,
                start_time=0.0,
                end_time=duration,
            )
            audio_chunks_count += 1
            logger.info(f"Published audio chunk event: {audio_chunks_count}")

            # Публикуем событие завершения загрузки аудио
            await nats_publisher.publish_audio_completed(
                meeting_id=meeting_id,
                total_chunks=audio_chunks_count,
                duration_sec=int(duration),
            )
            logger.info(f"Published audio completed event: {audio_chunks_count} chunks")

        # Загружаем лог спикеров
        if os.path.exists(speaker_log_file) and os.path.getsize(speaker_log_file) > 0:
            object_name = minio_client.upload_file(
                timestamp,
                speaker_log_file,
                f"{project}/{meeting_title}",
                f"{meeting_id}.log",
            )
            uploaded_files.append(f"Speaker log: {object_name}")
            logger.info(f"Uploaded speaker log: {object_name}")

        # Загружаем скриншоты
        for screenshot_file in os.listdir(screenshots_dir):
            screenshot_path = os.path.join(screenshots_dir, screenshot_file)
            if os.path.exists(screenshot_path) and os.path.getsize(screenshot_path) > 0:
                object_name = minio_client.upload_file(
                    timestamp,
                    screenshot_path,
                    f"{project}/{meeting_title}",
                    screenshot_file,
                )
                uploaded_files.append(f"Screenshot: {object_name}")
                logger.info(f"Uploaded screenshot: {object_name}")

    except Exception as e:
        logger.error(f"Error uploading files to MinIO: {e}")
        # Публикуем ошибку
        await nats_publisher.publish_error(
            service="meeting_bot",
            meeting_id=meeting_id,
            error_code="UPLOAD_ERROR",
            error_message=str(e),
        )

    # Очищаем временные файлы
    try:
        shutil.rmtree(temp_dir)
        logger.info(f"Cleaned up temporary directory: {temp_dir}")
    except Exception as e:
        logger.warning(f"Error cleaning up temporary directory: {e}")

    return uploaded_files, audio_chunks_count
