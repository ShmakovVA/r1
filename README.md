# Conference Bot Google Meet

Бот для автоматической записи Google Meet конференций с использованием Playwright и Chrome.

## Функциональность

- ✅ Автоматическое подключение к Google Meet
- ✅ Запись аудио в реальном времени
- ✅ Разбивка аудио на чанки
- ✅ Загрузка аудио в MinIO
- ✅ Публикация событий через NATS
- ✅ Обработка ошибок и восстановление
- ✅ Структурированное логирование

## Архитектура

### Компоненты

1. **Playwright** - автоматизация браузера для подключения к Google Meet
2. **Chrome/Chromium** - браузер для записи аудио
3. **MinIO Client** - загрузка аудио файлов
4. **NATS Client** - публикация событий
5. **Audio Processing** - обработка и разбивка аудио

### Поток данных

```
Google Meet → Playwright → Chrome → Audio Recording → Chunking → MinIO → NATS
```

## Конфигурация

Основные переменные окружения:

```env
# Bot settings
BOT_NAME=Enji Bot
BOT_ID=bot-123
EVENT_ID=event-456
MEET_URL=https://meet.google.com/abc-def-ghi
MEETING_END_TIME=2025-01-01 15:00
MEETING_TITLE=Team Meeting

# NATS
NATS_HOSTS=nats://nats:4222
NATS_JETSTREAM_AUDIO_STREAM=audio
NATS_AUDIO_SUBJECTS=audio.chunks
NATS_JETSTREAM_MEETINGS_STREAM=meetings
NATS_MEETINGS_SUBJECTS=meetings.events
NATS_JETSTREAM_ERRORS_STREAM=errors
NATS_ERRORS_SUBJECTS=errors.bot

# MinIO
MINIO_ROOT_USER=minioadmin
MINIO_ROOT_PASSWORD=minioadmin
MINIO_ENDPOINT=minio:9009

# Audio settings
AUDIO_CHUNK_SIZE=1024
AUDIO_SAMPLE_RATE=44100
AUDIO_CHANNELS=2
```

## Развертывание

### С Docker Compose

```bash
# Запуск всех сервисов
docker-compose up -d

# Просмотр логов
docker-compose logs -f conference-bot-google-meet
```

### Локальная разработка

```bash
# Установка зависимостей
uv sync

# Запуск в режиме разработки
uv run python app/main.py
```

## Логика работы

### Подключение к Google Meet

1. Запуск Chrome с Playwright
2. Переход на Google Meet URL
3. Ожидание загрузки страницы
4. Ввод имени бота
5. Подключение к встрече
6. Ожидание начала аудио

### Запись аудио

1. Захват аудио потока из браузера
2. Разбивка на чанки по времени
3. Сохранение чанков в MinIO
4. Публикация событий в NATS
5. Обработка ошибок и восстановление

### Завершение работы

1. Остановка записи по времени окончания встречи
2. Загрузка последних чанков
3. Публикация события завершения
4. Закрытие браузера
5. Завершение процесса

## Мониторинг

### Логирование

Сервис использует структурированное логирование с контекстной информацией:

```
timestamp=2025-01-01T12:00:00Z level=INFO logger=conference_bot.google_meet message="Connected to Google Meet" bot_id=bot-123 event_id=event-456 meet_url=https://meet.google.com/abc-def-ghi
```

## Разработка

### Структура проекта

```
app/
├── main.py                    # Точка входа
├── messaging/
│   ├── __init__.py
│   ├── nats_client.py         # NATS клиент
│   └── schemas.py             # Схемы сообщений
└── storage/
    ├── __init__.py
    └── minio_client.py        # MinIO клиент
```

