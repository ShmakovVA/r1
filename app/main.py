import logging
import subprocess
import sys
import signal
import time
from datetime import datetime, timedelta

from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError
import os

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
OUTPUT_FILE = "./data/recordings/meeting.wav"
SPEAKER_LOG_FILE = OUTPUT_FILE.replace(".wav", ".log")
os.makedirs(os.path.dirname(OUTPUT_FILE), exist_ok=True)

ffmpeg_proc = None
page = None
browser = None

def graceful_shutdown(signum, frame):
    global ffmpeg_proc, page, browser
    logger.info(f"Received signal {signum}, stopping recording...")
    if ffmpeg_proc and ffmpeg_proc.poll() is None:
        ffmpeg_proc.send_signal(signal.SIGINT)
        ffmpeg_proc.wait()
        logger.info(f"Recording saved to {OUTPUT_FILE}")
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

    page.screenshot(path="/app/data/recordings/1.png")

    try:
        page.locator('input[aria-label="Your name"]').type("Vadim")
    except:
        logger.error("Could not find Input")

    page.screenshot(path="/app/data/recordings/2.png")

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

    page.screenshot(path="/app/data/recordings/3.png")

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

    page.screenshot(path="/app/data/recordings/4.png")
    graceful_shutdown(signal.SIGTERM, None)
