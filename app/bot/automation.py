"""
Google Meet Bot - Playwright automation
"""

import asyncio
import logging
import time
from datetime import datetime, timedelta

from playwright.async_api import Page
from playwright.async_api import TimeoutError as PlaywrightTimeoutError

logger = logging.getLogger(__name__)

# Константы для определения окончания встречи
TEXTS_FOR_MEETING_ENDED = [
    "Your host ended the meeting for everyone",
    "Meeting has ended",
]

# Селекторы для субтитров
SPEAKER_SELECTORS = [
    'div[aria-label="Captions"]',
    'div[role="region"][aria-label*="aptions"]',
]

# Слова для фильтрации имен спикеров
STRANGE_WORDS = [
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


class MeetBrowserAutomation:
    """Browser automation для Google Meet через Playwright"""

    def __init__(
        self,
        page: Page,
        bot_name: str,
        speaker_log_file: str,
        screenshots_dir: str,
        shutting_down_flag: callable = None,
    ):
        """
        Args:
            page: Playwright page объект
            bot_name: Имя бота для отображения в Meet
            speaker_log_file: Путь к файлу логов спикеров
            screenshots_dir: Директория для скриншотов
            shutting_down_flag: Функция для проверки статуса shutdown
        """
        self.page = page
        self.bot_name = bot_name
        self.speaker_log_file = speaker_log_file
        self.screenshots_dir = screenshots_dir
        self._shutting_down_flag = shutting_down_flag or (lambda: False)

    def is_shutting_down(self) -> bool:
        """Проверка флага остановки"""
        return self._shutting_down_flag()

    async def detect_speaker(self) -> None:
        """Детектирует активного спикера из субтитров и записывает в лог"""
        if self.is_shutting_down():
            return

        try:
            ts = datetime.now() - timedelta(seconds=1)
            speaker_found = False

            for selector in SPEAKER_SELECTORS:
                try:
                    captions_container = self.page.locator(selector).first
                    count = await captions_container.count()
                    if count > 0:
                        name_spans = await captions_container.locator("span").all()

                        for span in reversed(name_spans):
                            logger.info(f"{span=}")
                            speaker_name = (await span.inner_text()).strip()

                            # Фильтруем: имя должно быть коротким и не содержать речь
                            is_good_length = 2 <= len(speaker_name) <= 30
                            any_strange_word = any(
                                word in speaker_name.lower() for word in STRANGE_WORDS
                            )
                            logger.info(
                                f"{is_good_length=} {speaker_name=} {any_strange_word=}"
                            )

                            if speaker_name and is_good_length and not any_strange_word:
                                logger.info(
                                    f"Speaker detected from captions ({selector}): '{speaker_name}'"
                                )
                                with open(
                                    self.speaker_log_file, "a", encoding="utf-8"
                                ) as f:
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
                with open(self.speaker_log_file, "a", encoding="utf-8") as f:
                    f.write(f"{ts.strftime('%Y-%m-%d %H:%M:%S')} - None\n")

        except Exception as e:
            logger.warning(f"Error speaker determining: {e}")

    async def wait_for_ending_text(
        self, texts: list[str], timeout_ms: int, check_interval: int = 500
    ) -> str | None:
        """
        Ждёт появления любого текста из списка texts на странице

        Args:
            texts: Список текстов для поиска
            timeout_ms: Таймаут в миллисекундах
            check_interval: Интервал проверки в миллисекундах

        Returns:
            Найденный текст или None
        """
        start_time = time.time()
        timeout_s = timeout_ms / 1000
        interval_s = check_interval / 1000
        last_speaker_log_time = time.time()

        try:
            while (
                time.time() - start_time
            ) < timeout_s and not self.is_shutting_down():
                current_time = time.time()
                if current_time - last_speaker_log_time >= 1:
                    await self.detect_speaker()
                    last_speaker_log_time = current_time

                for text in texts:
                    count = await self.page.locator(f"text={text}").count()
                    if count > 0:
                        return text

                await asyncio.sleep(interval_s)

            if self.is_shutting_down():
                logger.info("Shutdown requested, exiting wait loop")
                return None

            raise PlaywrightTimeoutError(
                f"None of the texts appeared within {timeout_s} seconds"
            )
        except Exception as e:
            if "Target page, context or browser has been closed" in str(e):
                logger.info("Page closed during wait - assuming meeting ended")
                return None
            raise

    async def enter_name(self) -> None:
        """Вводит имя бота в форму"""
        try:
            await self.page.wait_for_selector(
                'input[aria-label="Your name"]', timeout=1000 * 60 * 5
            )
            await self.page.locator('input[aria-label="Your name"]').type(self.bot_name)
        except Exception:
            logger.error("Could not find Input")

    async def join(self) -> None:
        """Присоединяется к встрече (Join now / Ask to join)"""
        try:
            await self.page.locator("text=Join now").click()
            logger.info("Found Join now")
        except Exception:
            try:
                await self.page.locator("text=Ask to join").click()
                logger.info("Found Ask to join")
            except Exception:
                logger.info("Can't find Join button")

    async def close_popup(self) -> None:
        """Закрывает попап окно если оно появилось"""
        try:
            await self.page.wait_for_selector("text=Got it", timeout=1000 * 5)
            got_it = self.page.locator("text=Got it").first
            visible = await got_it.is_visible(timeout=1000 * 2)
            logger.info(f"Попап виден? {visible}")

            if visible:
                await got_it.click()
                logger.info("✅ Окошко закрылось")
            else:
                logger.info("❌ Попап не найден или не виден")
        except Exception as e:
            logger.warning(f"Ошибка при попытке закрыть попап: {e}")

    async def wait_for_join_and_captions_on(self) -> None:
        """Ждет присоединения и включает субтитры"""
        captions_selector = 'button[aria-label="Turn on captions"]'

        try:
            logger.info("Waiting for captions button to appear...")

            try:
                await self.page.wait_for_selector(
                    captions_selector, timeout=1000 * 60 * 5
                )
                await self.close_popup()
                captions_button = self.page.locator(captions_selector).first
                logger.info(f"Found captions button with selector: {captions_selector}")
            except PlaywrightTimeoutError:
                logger.warning("Could not find Captions button or can't join")
                return
            except Exception as e:
                logger.debug(f"Selector {captions_selector} not found: {e}")
                return

            if captions_button:
                try:
                    await captions_button.click()
                    logger.info(f"Captions enabled using selector: {captions_selector}")
                except Exception as e:
                    logger.warning(f"Failed to click captions button: {e}")
            else:
                logger.warning("Could not find captions button within timeout")

        except Exception as e:
            logger.warning(f"Error enabling captions: {e}")

    async def wait_for_end(self, timeout_seconds: int) -> None:
        """Ждет завершения встречи"""
        try:
            _ = await self.wait_for_ending_text(
                TEXTS_FOR_MEETING_ENDED, timeout_seconds * 1000
            )
            logger.info("Meeting ended detected")
        except PlaywrightTimeoutError:
            logger.warning("Timeout reached while waiting for meeting to end")
        except KeyboardInterrupt:
            logger.info("Interrupted by user")
