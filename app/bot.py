import logging
import subprocess
import sys
import signal
import time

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
MEET_URL = os.getenv("MEET_URL")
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
                speaker_elements = page.locator('span.notranslate')
                if speaker_elements.count() > 0:
                    speaker_name = speaker_elements.nth(0).inner_text().strip()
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
        _ = wait_for_any_text(page, TEXTS_FOR_MEETING_ENDED, MAX_MEETING_WAIT_SECONDS * 1000)
        logger.info("Meeting ended detected")
    except PlaywrightTimeoutError:
        logger.warning("Timeout reached while waiting for meeting to end")
    except KeyboardInterrupt:
        logger.info("Interrupted by user")

    page.screenshot(path="/app/data/recordings/4.png")
    graceful_shutdown(signal.SIGTERM, None)
