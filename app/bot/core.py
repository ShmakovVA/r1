"""
Google Meet Bot - orchestrates the recording process
"""

import logging
import os
import signal
import subprocess
import sys
from datetime import datetime

from playwright.async_api import Browser, Page, async_playwright

from app.bot.automation import MeetBrowserAutomation
from app.configs import get_settings
from app.messaging.nats_client import NATSPublisher, init_nats
from app.messaging.schemas import ComputeType, Device, MeetingEndReason, WhisperModel
from app.storage import MinIOClient
from app.utils import get_meeting_timeout, upload_files_to_minio

logger = logging.getLogger(__name__)


class GoogleMeetBot:
    """Google Meet Bot - orchestrates the meeting recording process"""

    def __init__(self):
        self.settings = get_settings()
        self.meeting_url = self.settings.meet_url
        self.timeout_seconds = get_meeting_timeout()
        self.bot_name = self.settings.bot_name
        self.meeting_id = self.settings.event_id
        self.bot_id = self.settings.bot_id
        self.meeting_title = self.settings.meeting_title.replace("/", "|")
        self.project = self.settings.project

        # Temporary files
        import tempfile

        self.temp_dir = tempfile.mkdtemp(prefix="meeting_recording_")
        self.output_file = os.path.join(self.temp_dir, "meeting.wav")
        self.speaker_log_file = os.path.join(self.temp_dir, "meeting.log")
        self.screenshots_dir = os.path.join(self.temp_dir, "screenshots")
        os.makedirs(self.screenshots_dir, exist_ok=True)

        # Clients
        self.minio_client = MinIOClient()
        self.nats_publisher: NATSPublisher | None = None

        # State
        self.shutting_down = False
        self.ffmpeg_proc: subprocess.Popen | None = None
        self.page: Page | None = None
        self.browser: Browser | None = None
        self.bot: MeetBrowserAutomation | None = None

    async def graceful_shutdown(self, signum: int, frame=None):
        """Корректное завершение работы"""
        self.shutting_down = True
        logger.info(f"Received signal {signum}, stopping recording...")

        # Останавливаем запись
        if self.ffmpeg_proc and self.ffmpeg_proc.poll() is None:
            self.ffmpeg_proc.send_signal(signal.SIGINT)
            self.ffmpeg_proc.wait()
            logger.info(f"Recording saved to {self.output_file}")

        # Загружаем файлы в MinIO
        await upload_files_to_minio(
            output_file=self.output_file,
            speaker_log_file=self.speaker_log_file,
            screenshots_dir=self.screenshots_dir,
            temp_dir=self.temp_dir,
            minio_client=self.minio_client,
            nats_publisher=self.nats_publisher,
            meeting_id=self.meeting_id,
            project=self.project,
            meeting_title=self.meeting_title,
        )

        # Публикуем запрос на транскрипцию
        await self.nats_publisher.publish_transcribe_request(
            meeting_id=self.meeting_id,
            config={
                "model": WhisperModel.MEDIUM,
                "device": Device.CPU,
                "compute_type": ComputeType.INT8,
            },
        )

        # Определяем причину завершения
        if signum == 100500:
            reason = MeetingEndReason.FINISHED
        elif signum in [signal.SIGTERM, signal.SIGINT]:
            reason = MeetingEndReason.INTERRUPTED
        else:
            reason = MeetingEndReason.TIMEOUT

        # Публикуем событие завершения встречи
        await self.nats_publisher.publish_meeting_ended(
            meeting_id=self.meeting_id, end_time=datetime.now(), reason=reason.value
        )
        logger.info(f"Published meeting ended event: {reason}")

        # Закрываем NATS соединение
        try:
            await self.nats_publisher.disconnect()
            logger.info("NATS connection closed")
        except Exception as e:
            logger.warning(f"Failed to close NATS connection: {e}")

        # Закрываем браузер
        if self.page:
            try:
                await self.page.close()
            except Exception:
                pass
        if self.browser:
            try:
                await self.browser.close()
            except Exception:
                pass

        logger.info("Process finished successfully")
        sys.exit(0)

    def start_record(self):
        """Запускает запись аудио через ffmpeg"""
        self.ffmpeg_proc = subprocess.Popen(
            [
                "ffmpeg",
                "-y",  # перезаписывать файл без вопросов
                "-f",
                "pulse",  # источник PulseAudio
                "-i",
                "vsink.monitor",  # монитор системного звука
                "-ac",
                "1",  # 1 канал (моно)
                "-ar",
                "16000",  # частота дискретизации 16 kHz
                "-sample_fmt",
                "s16",  # 16-bit PCM
                self.output_file,
            ]
        )

    async def run(self):
        """Главная функция записи встречи"""
        # Инициализируем NATS
        self.nats_publisher = await init_nats()

        async with async_playwright() as p:
            try:
                logger.info("Connecting Chrome...")
                self.browser = await p.chromium.connect_over_cdp(
                    "http://localhost:9222"
                )
                context = self.browser.contexts[0]
                self.page = await context.new_page()

                # Создаем browser automation
                self.bot = MeetBrowserAutomation(
                    page=self.page,
                    bot_name=self.bot_name,
                    speaker_log_file=self.speaker_log_file,
                    screenshots_dir=self.screenshots_dir,
                    shutting_down_flag=lambda: self.shutting_down,
                )

                await self.page.goto(self.meeting_url)

                if self.shutting_down:
                    return
                logger.info("Entered to Chrome...")
                await self.page.screenshot(
                    path=os.path.join(self.screenshots_dir, "1.png")
                )

                if self.shutting_down:
                    return
                logger.info("Filling name to join...")
                await self.bot.enter_name()
                await self.page.screenshot(
                    path=os.path.join(self.screenshots_dir, "2.png")
                )

                if self.shutting_down:
                    return
                logger.info("Asking to join...")
                await self.bot.join()
                await self.page.screenshot(
                    path=os.path.join(self.screenshots_dir, "3.png")
                )

                if self.shutting_down:
                    return
                logger.info("Waiting for join approving...")
                await self.bot.wait_for_join_and_captions_on()
                await self.page.screenshot(
                    path=os.path.join(self.screenshots_dir, "4.png")
                )

                if self.shutting_down:
                    return
                logger.info("Recording started...")
                self.start_record()

                if self.shutting_down:
                    return
                logger.info(f"Publishing meeting started event: {self.meeting_id}")
                await self.nats_publisher.publish_meeting_started(
                    meeting_id=self.meeting_id,
                    bot_id=self.bot_id,
                    timestamp=datetime.now(),
                )

                if self.shutting_down:
                    return
                logger.info("Waiting for meeting to end...")
                await self.bot.wait_for_end(self.timeout_seconds)
                if self.shutting_down:
                    return
                await self.page.screenshot(
                    path=os.path.join(self.screenshots_dir, "5.png")
                )

                if self.shutting_down:
                    return
                logger.info("Shutting down gracefully...")
                await self.graceful_shutdown(100500, None)

            except Exception as e:
                logger.error(f"Error in main execution: {e}")
                # Публикуем ошибку
                await self.nats_publisher.publish_error(
                    service="meeting_bot",
                    meeting_id=self.meeting_id,
                    error_code="UNKNOWN_ERROR",
                    error_message=str(e),
                )
                raise e
