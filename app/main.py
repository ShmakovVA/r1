import asyncio
import logging
import os
import signal
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta

from messaging.nats_client import init_nats
from messaging.schemas import ComputeType, Device, MeetingEndReason, WhisperModel
from playwright.async_api import TimeoutError as PlaywrightTimeoutError
from playwright.async_api import (
    async_playwright,
)
from storage import MinIOClient

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)

logger = logging.getLogger(__name__)

MAX_MEETING_WAIT_SECONDS = 1 * 60 * 60  # 1 hour
TEXTS_FOR_MEETING_ENDED = [
    "Your host ended the meeting for everyone",
    "Meeting has ended",
]


# Получаем URL встречи из переменной окружения (приоритет) или аргументов командной строки
def get_meeting_url():
    """Получает URL встречи из переменной окружения или аргументов командной строки"""
    # Приоритет у переменной окружения
    url = os.getenv("MEET_URL")
    if url:
        logger.info(f"Using meeting URL from environment variable: {url}")
        return url

    # Если ничего не найдено
    logger.error(
        "No meeting URL provided! Use MEET_URL environment variable or command line argument"
    )
    sys.exit(1)


def get_meeting_timeout():
    """Вычисляет таймаут встречи на основе времени окончания или использует значение по умолчанию"""
    meeting_end_time = os.getenv("MEETING_END_TIME")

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


MEET_URL = get_meeting_url()
MEETING_TIMEOUT_SECONDS = get_meeting_timeout()
BOT_NAME = os.getenv("BOT_NAME", "ConferenceBot")
MEET_ID = os.getenv("EVENT_ID", "meeting-001")
BOT_ID = os.getenv("BOT_ID", "")
MEETING_TITLE = os.getenv("MEETING_TITLE", "test-meeting").replace("/", "|")
PROJECT = os.getenv("PROJECT", "default-project")

# Используем временные файлы для записи, затем загружаем в MinIO
TEMP_DIR = tempfile.mkdtemp(prefix="meeting_recording_")
OUTPUT_FILE = os.path.join(TEMP_DIR, "meeting.wav")
SPEAKER_LOG_FILE = os.path.join(TEMP_DIR, "meeting.log")
SCREENSHOTS_DIR = os.path.join(TEMP_DIR, "screenshots")
os.makedirs(SCREENSHOTS_DIR, exist_ok=True)

# Глобальные переменные
minio_client = MinIOClient()
nats_publisher = None
shutting_down = False

ffmpeg_proc = None
page = None
browser = None


async def upload_files_to_minio():
    """Загружает все созданные файлы в MinIO"""
    uploaded_files = []
    audio_chunks_count = 0

    # Добавляем временную метку для уникальности
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    try:
        # Загружаем основной аудиофайл
        if os.path.exists(OUTPUT_FILE) and os.path.getsize(OUTPUT_FILE) > 0:
            object_name = minio_client.upload_file(
                timestamp,
                OUTPUT_FILE,
                f"{PROJECT}/{MEETING_TITLE}",
                f"{MEET_ID}.wav",
            )
            uploaded_files.append(f"Audio: {object_name}")
            logger.info(f"Uploaded audio file: {object_name}")

            # Публикуем событие загруженного аудио чанка
            await nats_publisher.publish_audio_chunk(
                meeting_id=MEET_ID,
                chunk_id=f"{MEET_ID}-chunk-{int(time.time())}",
                s3_bucket=minio_client.bucket_name,
                s3_key=object_name,
                start_time=0.0,
                end_time=os.path.getsize(OUTPUT_FILE) / (16000 * 2),
            )
            audio_chunks_count += 1
            logger.info(f"Published audio chunk event: {audio_chunks_count}")

            # Публикуем событие завершения загрузки аудио
            await nats_publisher.publish_audio_completed(
                meeting_id=MEET_ID,
                total_chunks=audio_chunks_count,
                duration_sec=int(
                    os.path.getsize(OUTPUT_FILE) / (16000 * 2)
                ),  # 2 bytes per sample
            )
            logger.info(f"Published audio completed event: {audio_chunks_count} chunks")

        # Загружаем лог спикеров
        if os.path.exists(SPEAKER_LOG_FILE) and os.path.getsize(SPEAKER_LOG_FILE) > 0:
            object_name = minio_client.upload_file(
                SPEAKER_LOG_FILE, f"{PROJECT}/{MEETING_TITLE}", f"{MEET_ID}.log"
            )
            uploaded_files.append(f"Speaker log: {object_name}")
            logger.info(f"Uploaded speaker log: {object_name}")

        # Загружаем скриншоты
        for screenshot_file in os.listdir(SCREENSHOTS_DIR):
            screenshot_path = os.path.join(SCREENSHOTS_DIR, screenshot_file)
            if os.path.exists(screenshot_path) and os.path.getsize(screenshot_path) > 0:
                object_name = minio_client.upload_file(
                    timestamp,
                    screenshot_path,
                    f"{PROJECT}/{MEETING_TITLE}",
                    screenshot_file,
                )
                uploaded_files.append(f"Screenshot: {object_name}")
                logger.info(f"Uploaded screenshot: {object_name}")

    except Exception as e:
        logger.error(f"Error uploading files to MinIO: {e}")
        # Публикуем ошибку
        await nats_publisher.publish_error(
            service="meeting_bot",
            meeting_id=MEET_ID,
            error_code="UPLOAD_ERROR",
            error_message=str(e),
        )

    # Очищаем временные файлы
    try:
        import shutil

        shutil.rmtree(TEMP_DIR)
        logger.info(f"Cleaned up temporary directory: {TEMP_DIR}")
    except Exception as e:
        logger.warning(f"Error cleaning up temporary directory: {e}")


async def graceful_shutdown(signum, frame):
    global ffmpeg_proc, page, browser, shutting_down
    shutting_down = True
    logger.info(f"Received signal {signum}, stopping recording...")
    if ffmpeg_proc and ffmpeg_proc.poll() is None:
        ffmpeg_proc.send_signal(signal.SIGINT)
        ffmpeg_proc.wait()
        logger.info(f"Recording saved to {OUTPUT_FILE}")

    # Загружаем файлы в MinIO
    await upload_files_to_minio()

    await nats_publisher.publish_transcribe_request(
        meeting_id=MEET_ID,
        config={
            "model": WhisperModel.MEDIUM,
            "device": Device.CPU,
            "compute_type": ComputeType.INT8,
        },
    )

    # Публикуем событие завершения встречи
    if signum == 100500:
        reason = MeetingEndReason.FINISHED
    elif signum in [signal.SIGTERM, signal.SIGINT]:
        reason = MeetingEndReason.INTERRUPTED
    else:
        reason = MeetingEndReason.TIMEOUT

    await nats_publisher.publish_meeting_ended(
        meeting_id=MEET_ID, end_time=datetime.now(), reason=reason.value
    )
    logger.info(f"Published meeting ended event: {reason}")

    # Закрываем NATS соединение
    try:
        await nats_publisher.disconnect()
        logger.info("NATS connection closed")
    except Exception as e:
        logger.warning(f"Failed to close NATS connection: {e}")

    if page:
        try:
            await page.close()
        except Exception:
            pass
    if browser:
        try:
            await browser.close()
        except Exception:
            pass
    logger.info("Process finished successfully")
    sys.exit(0)


async def speaker_detection():
    global speaker_found
    if shutting_down:
        return
    speaker_found = False

    speaker_selectors = [
        # Ищем в области субтитров по aria-label
        'div[aria-label="Captions"]',
        'div[role="region"][aria-label*="aptions"]',
    ]
    strange_words = [
        "hello",
        "привет",
        "субтитр",
        "caption",
        "arrow",
        "down",
        "перейти",
        "go to",
        ".",
        "!",
        "?",
        "вниз",
        "downward",
    ]
    try:
        ts = datetime.now() - timedelta(seconds=1)  # текущее время минус 1 секунда
        # Ищем имя говорящего в субтитрах используя стабильные селекторы
        speaker_found = False
        for selector in speaker_selectors:
            try:
                captions_container = page.locator(selector).first
                count = await captions_container.count()
                if count > 0:
                    # Внутри контейнера субтитров ищем span с именами
                    name_spans = await captions_container.locator("span").all()

                    for span in reversed(name_spans):  # Берем с конца (последние)
                        logger.info(f"{span=}")
                        speaker_name = (await span.inner_text()).strip()
                        # Фильтруем: имя должно быть коротким и не содержать речь
                        is_good_length = 2 <= len(speaker_name) <= 30
                        any_strange_word = any(
                            word in speaker_name.lower() for word in strange_words
                        )
                        logger.info(
                            f"{is_good_length=} {speaker_name=} {any_strange_word=}"
                        )
                        if speaker_name and is_good_length and not any_strange_word:
                            logger.info(
                                f"Speaker detected from captions ({selector}): '{speaker_name}'"
                            )
                            with open(SPEAKER_LOG_FILE, "a", encoding="utf-8") as f:
                                f.write(
                                    f"{ts.strftime('%Y-%m-%d %H:%M:%S')} - {speaker_name}\n"
                                )
                            speaker_found = True
                            break

                    if speaker_found:
                        break

            except Exception as e:
                logger.debug(f"Selector {selector} failed: {e}")
                continue

        if not speaker_found:
            with open(SPEAKER_LOG_FILE, "a", encoding="utf-8") as f:
                f.write(f"{ts.strftime('%Y-%m-%d %H:%M:%S')} - None\n")

    except Exception as e:
        logger.warning(f"Error speaker determining: {e}")


async def wait_for_ending_text(page, texts, timeout_ms, check_interval=500):
    """
    Ждёт появления любого текста из списка texts на странице.
    timeout_ms — общий таймаут в миллисекундах.
    check_interval — интервал проверки в миллисекундах.
    """
    start_time: float = time.time()
    timeout_s: float = timeout_ms / 1000
    interval_s: float = check_interval / 1000
    last_speaker_log_time: float = time.time()  # Инициализируем текущим временем

    try:
        while (time.time() - start_time) < timeout_s and not shutting_down:
            current_time = time.time()
            if current_time - last_speaker_log_time >= 1:
                await speaker_detection()
                last_speaker_log_time = current_time

            for t in texts:
                count = await page.locator(f"text={t}").count()
                if count > 0:
                    return t

            await asyncio.sleep(interval_s)

        if shutting_down:
            logger.info("Shutdown requested, exiting wait loop")
            return None

        raise PlaywrightTimeoutError(
            f"None of the texts appeared within {timeout_s} seconds"
        )
    except Exception as e:
        # Если страница закрыта (например, при graceful_shutdown), это нормально
        if "Target page, context or browser has been closed" in str(e):
            logger.info("Page closed during wait - assuming meeting ended")
            return None
        raise


async def enter_name():
    try:
        await page.wait_for_selector(
            'input[aria-label="Your name"]', timeout=1000 * 60 * 5
        )
        await page.locator('input[aria-label="Your name"]').type(BOT_NAME)
    except Exception:
        logger.error("Could not find Input")


async def join():
    try:
        await page.locator("text=Join now").click()
        logger.info("Found Join now")
    except Exception:
        try:
            await page.locator("text=Ask to join").click()
            logger.info("Found Ask to join")
        except Exception:
            logger.info("Can't find Join button")


async def close_popup():
    try:
        await page.wait_for_selector("text=Got it", timeout=1000 * 5)
        got_it = page.locator("text=Got it").first
        visible = await got_it.is_visible(timeout=1000 * 2)
        logger.info(f"Попап виден? {visible}")

        if visible:
            await got_it.click()
            logger.info("✅ Окошко закрылось")
        else:
            logger.info("❌ Попап не найден или не виден")
    except Exception as e:
        logger.warning(f"Ошибка при попытке закрыть попап: {e}")


async def wait_for_join_and_captions_on():
    # Включаем субтитры для лучшего отслеживания говорящих
    captions_selector = 'button[aria-label="Turn on captions"]'
    captions_button = None
    selected_selector = None

    try:
        # Ждем появления кнопки субтитров (любой из вариантов)
        logger.info("Waiting for captions button to appear...")

        # Ждем появления любого из селекторов (максимум 5 min)
        try:
            await page.wait_for_selector(captions_selector, timeout=1000 * 60 * 5)
            await close_popup()
            captions_button = page.locator(captions_selector).first
            selected_selector = captions_selector
            logger.info(f"Found captions button with selector: {captions_selector}")
        except PlaywrightTimeoutError:
            logger.warning("Could not find Captions button or can't join")
        except Exception as e:
            logger.debug(f"Selector {captions_selector} not found: {e}")

        if captions_button and selected_selector:
            try:
                await captions_button.click()
                logger.info(f"Captions enabled using selector: {selected_selector}")
            except Exception as e:
                logger.warning(f"Failed to click captions button: {e}")
        else:
            logger.warning("Could not find captions button within timeout")

    except Exception as e:
        logger.warning(f"Error enabling captions: {e}")


def start_record():
    global ffmpeg_proc
    # Старт записи через ffmpeg на системный монитор PulseAudio
    ffmpeg_proc = subprocess.Popen(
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
            "16000",  # частота дискретизации 16 kHz — стандарт для распознавания речи
            "-sample_fmt",
            "s16",  # 16-bit PCM
            OUTPUT_FILE,
        ]
    )


async def wait_for_end():
    try:
        _ = await wait_for_ending_text(
            page, TEXTS_FOR_MEETING_ENDED, MEETING_TIMEOUT_SECONDS * 1000
        )
        logger.info("Meeting ended detected")
    except PlaywrightTimeoutError:
        logger.warning("Timeout reached while waiting for meeting to end")
    except KeyboardInterrupt:
        logger.info("Interrupted by user")


async def main():
    """Асинхронная главная функция"""
    global nats_publisher, browser, page, shutting_down

    # Инициализируем NATS
    nats_publisher = await init_nats()

    async with async_playwright() as p:
        try:
            logger.info("Connecting Chrome...")
            browser = await p.chromium.connect_over_cdp("http://localhost:9222")
            context = browser.contexts[0]
            page = await context.new_page()
            await page.goto(MEET_URL)

            if shutting_down:
                return
            logger.info("Entered to Chrome...")
            await page.screenshot(path=os.path.join(SCREENSHOTS_DIR, "1.png"))

            if shutting_down:
                return
            logger.info("Filling name to join...")
            await enter_name()
            await page.screenshot(path=os.path.join(SCREENSHOTS_DIR, "2.png"))

            if shutting_down:
                return
            logger.info("Asking to join...")
            await join()
            await page.screenshot(path=os.path.join(SCREENSHOTS_DIR, "3.png"))

            if shutting_down:
                return
            logger.info("Waiting for join approving...")
            await wait_for_join_and_captions_on()
            await page.screenshot(path=os.path.join(SCREENSHOTS_DIR, "4.png"))

            if shutting_down:
                return
            logger.info("Recording started...")
            start_record()

            if shutting_down:
                return
            logger.info(f"Publising meeting started event: {MEET_ID}")
            await nats_publisher.publish_meeting_started(
                meeting_id=MEET_ID, bot_id=BOT_ID, timestamp=datetime.now()
            )

            if shutting_down:
                return
            logger.info("Waiting for meeting to end...")
            await wait_for_end()
            if shutting_down:
                return
            await page.screenshot(path=os.path.join(SCREENSHOTS_DIR, "5.png"))

            if shutting_down:
                return
            logger.info("Shutting down gracefully...")
            await graceful_shutdown(100500, None)

        except Exception as e:
            logger.error(f"Error in main execution: {e}")
            # Публикуем ошибку
            await nats_publisher.publish_error(
                service="meeting_bot",
                meeting_id=MEET_ID,
                error_code="UNKNOWN_ERROR",
                error_message=str(e),
            )
            raise e


if __name__ == "__main__":
    # Настройка обработчиков сигналов для asyncio
    def signal_handler(signum, frame):
        logger.info(f"Received signal {signum}")
        # Создаем задачу для graceful_shutdown
        loop = asyncio.get_event_loop()
        if loop.is_running():
            loop.create_task(graceful_shutdown(signum, frame))

    # Подписываемся на сигналы контейнера
    signal.signal(signal.SIGTERM, signal_handler)
    signal.signal(signal.SIGINT, signal_handler)

    # Запускаем асинхронную main функцию
    asyncio.run(main())
