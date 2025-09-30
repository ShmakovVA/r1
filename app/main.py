import logging
import subprocess
import sys
import signal
import time
import tempfile
from datetime import datetime, timedelta

from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError
import os

from storage import MinIOClient

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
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
    
    # Fallback на аргумент командной строки
    if len(sys.argv) > 1:
        url = sys.argv[1]
        logger.info(f"Using meeting URL from command line argument: {url}")
        return url
    
    # Если ничего не найдено
    logger.error("No meeting URL provided! Use MEET_URL environment variable or command line argument")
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
                end_time = datetime.strptime(f"{now.date()} {meeting_end_time}", "%Y-%m-%d %H:%M")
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
            logger.info(f"Meeting end time: {end_time}, timeout: {timeout_seconds} seconds")
            return timeout_seconds
            
        except ValueError as e:
            logger.warning(f"Invalid MEETING_END_TIME format '{meeting_end_time}': {e}")
            logger.warning("Supported formats: 'HH:MM', 'YYYY-MM-DD HH:MM', 'YYYY-MM-DDTHH:MM'")
    
    # Значение по умолчанию - 1 час
    logger.info(f"Using default timeout: {MAX_MEETING_WAIT_SECONDS} seconds")
    return MAX_MEETING_WAIT_SECONDS

MEET_URL = get_meeting_url()
MEETING_TIMEOUT_SECONDS = get_meeting_timeout()

# Используем временные файлы для записи, затем загружаем в MinIO
TEMP_DIR = tempfile.mkdtemp(prefix="meeting_recording_")
OUTPUT_FILE = os.path.join(TEMP_DIR, "meeting.wav")
SPEAKER_LOG_FILE = os.path.join(TEMP_DIR, "meeting.log")
SCREENSHOTS_DIR = os.path.join(TEMP_DIR, "screenshots")
os.makedirs(SCREENSHOTS_DIR, exist_ok=True)

# Инициализируем MinIO клиент
minio_client = MinIOClient()

ffmpeg_proc = None
page = None
browser = None

def upload_files_to_minio():
    """Загружает все созданные файлы в MinIO"""
    uploaded_files = []
    
    try:
        # Загружаем основной аудиофайл
        if os.path.exists(OUTPUT_FILE) and os.path.getsize(OUTPUT_FILE) > 0:
            object_name = minio_client.upload_file(OUTPUT_FILE, "meeting.wav")
            uploaded_files.append(f"Audio: {object_name}")
            logger.info(f"Uploaded audio file: {object_name}")
        
        # Загружаем лог спикеров
        if os.path.exists(SPEAKER_LOG_FILE) and os.path.getsize(SPEAKER_LOG_FILE) > 0:
            object_name = minio_client.upload_file(SPEAKER_LOG_FILE, "meeting.log")
            uploaded_files.append(f"Speaker log: {object_name}")
            logger.info(f"Uploaded speaker log: {object_name}")
        
        # Загружаем скриншоты
        for screenshot_file in os.listdir(SCREENSHOTS_DIR):
            screenshot_path = os.path.join(SCREENSHOTS_DIR, screenshot_file)
            if os.path.exists(screenshot_path) and os.path.getsize(screenshot_path) > 0:
                object_name = minio_client.upload_file(screenshot_path, screenshot_file)
                uploaded_files.append(f"Screenshot: {object_name}")
                logger.info(f"Uploaded screenshot: {object_name}")
        
        if uploaded_files:
            logger.info(f"Successfully uploaded {len(uploaded_files)} files to MinIO:")
            for file_info in uploaded_files:
                logger.info(f"  - {file_info}")
        else:
            logger.warning("No files were uploaded to MinIO")
            
    except Exception as e:
        logger.error(f"Error uploading files to MinIO: {e}")
    
    # Очищаем временные файлы
    try:
        import shutil
        shutil.rmtree(TEMP_DIR)
        logger.info(f"Cleaned up temporary directory: {TEMP_DIR}")
    except Exception as e:
        logger.warning(f"Error cleaning up temporary directory: {e}")

def graceful_shutdown(signum, frame):
    global ffmpeg_proc, page, browser
    logger.info(f"Received signal {signum}, stopping recording...")
    if ffmpeg_proc and ffmpeg_proc.poll() is None:
        ffmpeg_proc.send_signal(signal.SIGINT)
        ffmpeg_proc.wait()
        logger.info(f"Recording saved to {OUTPUT_FILE}")
    
    # Загружаем файлы в MinIO
    upload_files_to_minio()
    
    if page:
        try:
            page.close()
        except Exception:
            pass
    if browser:
        try:
            browser.close()
        except Exception:
            pass
    logger.info("Process finished successfully")
    sys.exit(0)

# Подписываемся на сигналы контейнера
signal.signal(signal.SIGTERM, graceful_shutdown)
signal.signal(signal.SIGINT, graceful_shutdown)

def wait_for_any_text(page, texts, timeout_ms, check_interval=500):
    """
    Ждёт появления любого текста из списка texts на странице.
    timeout_ms — общий таймаут в миллисекундах.
    check_interval — интервал проверки в миллисекундах.
    """
    start_time: float = time.time()
    timeout_s: float = timeout_ms / 1000
    interval_s: float = check_interval / 1000
    last_speaker_log_time: float = 0.0

    while (time.time() - start_time) < timeout_s:
        for t in texts:
            if page.locator(f"text={t}").count() > 0:
                return t

        # Каждые 2 секунды логируем текущего спикера
        if time.time() - last_speaker_log_time >= 1:
            try:
                # Здесь укажите правильный селектор для текущего говорящего
                speaker_element = page.locator("div:has(i:text('frame_person'))")
                if speaker_element.count() > 0:
                    speaker_name = speaker_element.locator("span.notranslate").first.inner_text().strip()
                    logger.info(f"frame_person found and {speaker_name=}")
                    with open(SPEAKER_LOG_FILE, "a", encoding="utf-8") as f:
                        f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} - {speaker_name}\n")
            except Exception as e:
                logger.warning(f"Error speaker determining: {e}")
            last_speaker_log_time = time.time()

        time.sleep(interval_s)
    raise PlaywrightTimeoutError(f"None of the texts appeared within {timeout_s} seconds")


with sync_playwright() as p:
    logger.info("Connecting Chrome")
    browser = p.chromium.connect_over_cdp("http://localhost:9222")
    context = browser.contexts[0]  # существующий профиль
    page = context.new_page()
    page.goto(MEET_URL)
    logger.info("Entered to Chrome")

    page.screenshot(path=os.path.join(SCREENSHOTS_DIR, "1.png"))

    try:
        page.locator('input[aria-label="Your name"]').type("Vadim")
    except:
        logger.error("Could not find Input")

    page.screenshot(path=os.path.join(SCREENSHOTS_DIR, "2.png"))

    # Join
    try:
        page.locator("text=Join now").click()
        logger.info("Found Join now")
    except:
        try:
            page.locator("text=Ask to join").click()
            logger.info("Found Ask to join")
        except:
            logger.info("Can't find Join button")

    page.screenshot(path=os.path.join(SCREENSHOTS_DIR, "3.png"))

    # Старт записи через ffmpeg на системный монитор PulseAudio
    ffmpeg_proc = subprocess.Popen([
        "ffmpeg",
        "-y",                  # перезаписывать файл без вопросов
        "-f", "pulse",         # источник PulseAudio
        "-i", "vsink.monitor", # монитор системного звука
        "-ac", "1",            # 1 канал (моно)
        "-ar", "16000",        # частота дискретизации 16 kHz — стандарт для распознавания речи
        "-sample_fmt", "s16",  # 16-bit PCM
        OUTPUT_FILE
    ])
    logger.info("Recoding has been started")
    logger.info("Waiting for meeting to end...")

    try:
        _ = wait_for_any_text(page, TEXTS_FOR_MEETING_ENDED, MEETING_TIMEOUT_SECONDS * 1000)
        logger.info("Meeting ended detected")
    except PlaywrightTimeoutError:
        logger.warning("Timeout reached while waiting for meeting to end")
    except KeyboardInterrupt:
        logger.info("Interrupted by user")

    page.screenshot(path=os.path.join(SCREENSHOTS_DIR, "4.png"))
    graceful_shutdown(signal.SIGTERM, None)
