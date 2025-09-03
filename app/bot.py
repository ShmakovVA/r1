import logging
import subprocess
import sys
import signal
from playwright.sync_api import sync_playwright, TimeoutError
import os

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)

logger = logging.getLogger(__name__)

MEET_URL = os.getenv("MEET_URL")
OUTPUT_FILE = "./data/recordings/meeting.webm"
os.makedirs(os.path.dirname(OUTPUT_FILE), exist_ok=True)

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
        "ffmpeg", "-y", "-f", "pulse", "-i", "vsink.monitor",
        "-c:a", "libopus", OUTPUT_FILE
    ])
    logger.info("Recoding has been started")
    logger.info("Waiting for meeting to end...")

    try:
        page.locator("text=Leave call, text=Meeting ended").wait_for(timeout=2 * 60 * 60 * 1000)
        logger.info("Meeting ended detected")
    except TimeoutError:
        logger.warning("Timeout reached while waiting for meeting to end")
    except KeyboardInterrupt:
        logger.info("Interrupted by user")

    # Грейсфул останов записи
    logger.info("Stopping recording...")
    ffmpeg_proc.send_signal(signal.SIGINT)
    ffmpeg_proc.wait()
    logger.info(f"Recording saved to {OUTPUT_FILE}")

    logger.info("Process finished successfully")
    page.close()
