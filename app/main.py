"""
Conference Bot Google Meet - Main entry point
"""

import asyncio
import logging
import signal
import sys

from app.bot import GoogleMeetBot

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)

logger = logging.getLogger(__name__)


def main():
    """Точка входа приложения"""
    bot = GoogleMeetBot()

    # Настройка обработчиков сигналов для asyncio
    def signal_handler(signum, frame):
        logger.info(f"Received signal {signum}")
        # Создаем задачу для graceful_shutdown
        loop = asyncio.get_event_loop()
        if loop.is_running():
            loop.create_task(bot.graceful_shutdown(signum, frame))

    # Подписываемся на сигналы контейнера
    signal.signal(signal.SIGTERM, signal_handler)
    signal.signal(signal.SIGINT, signal_handler)

    # Запускаем бота
    asyncio.run(bot.run())


if __name__ == "__main__":
    main()
