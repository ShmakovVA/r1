import logging
import subprocess
import sys
from time import sleep

from playwright.sync_api import sync_playwright
import os
import time

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)

logger = logging.getLogger(__name__)

MEET_URL = os.getenv("MEET_URL")
OUTPUT_FILE = "./data/recordings/meeting.webm"
os.makedirs(os.path.dirname(OUTPUT_FILE), exist_ok=True)

time.sleep(5)  # ждём, пока системный Chrome поднимется

with sync_playwright() as p:
    logger.info("Connecting Chrome")
    browser = p.chromium.connect_over_cdp("http://localhost:9222")
    context = browser.contexts[0]  # существующий профиль
    page = context.new_page()
    page.goto(MEET_URL)
    logger.info("Entered to Chrome")

    page.screenshot(path="/app/data/recordings/1.png")
    sleep(3)
    page.screenshot(path="/app/data/recordings/2.png")

    try:
        page.locator('input[aria-label="Your name"]').type("Vadim")
    except:
        logger.error("Could not find Input")

    page.screenshot(path="/app/data/recordings/3.png")
    sleep(1)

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

    page.screenshot(path="/app/data/recordings/4.png")

    logger.info("recoding has been started")
    # Старт записи через ffmpeg на системный монитор PulseAudio
    ffmpeg_proc = subprocess.Popen([
        "ffmpeg", "-y", "-f", "pulse", "-i", "vsink.monitor",
        "-c:a", "libopus", OUTPUT_FILE
    ])
    page.wait_for_timeout(1000 * 60)  # 60 сек
    logger.info("recoding has been finished")
    # Останавливаем запись
    ffmpeg_proc.terminate()

    logger.info("process finished successfully")
    page.close()
