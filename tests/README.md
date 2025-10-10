# Testing Guide

## Структура тестов

```
tests/
├── conftest.py              # Общие фикстуры для всех тестов
├── unit/                    # Unit тесты
│   ├── test_schemas.py      # ✅ Тесты pydantic моделей
│   ├── test_minio_client.py # TODO: Тесты MinIO клиента
│   ├── test_nats_client.py  # TODO: Тесты NATS клиента
│   └── test_utils.py        # TODO: Тесты утилит из main.py
└── integration/             # Integration тесты
    ├── test_nats_integration.py  # TODO: Тесты с реальным NATS
    └── test_minio_integration.py # TODO: Тесты с реальным MinIO
```

## Запуск тестов

### Все тесты
```bash
make test
```

### Только unit тесты
```bash
make test-unit
```

### Только integration тесты
```bash
make test-integration
```

### С coverage отчетом
```bash
make test-cov
```

### Генерация HTML coverage отчета
```bash
make test-html
# Открыть: htmlcov/index.html
```

### Watch mode (авто-перезапуск при изменениях)
```bash
make test-watch
```

## Маркеры тестов

- `@pytest.mark.unit` - unit тесты (быстрые, изолированные)
- `@pytest.mark.integration` - integration тесты (требуют внешние сервисы)
- `@pytest.mark.e2e` - end-to-end тесты (полный flow)
- `@pytest.mark.slow` - медленные тесты

## Фикстуры

### В conftest.py

- `mock_nats_client` - мок NATS клиента
- `mock_minio_client` - мок MinIO клиента
- `mock_playwright_page` - мок Playwright page
- `sample_meeting_data` - тестовые данные встречи
- `sample_audio_chunk_data` - тестовые данные аудио чанка
- `temp_audio_file` - временный аудио файл
- `temp_log_file` - временный лог файл

## Текущий Coverage

```
Total Coverage: 17%
```

### Детали:
- ✅ `app/messaging/schemas.py`: 100%
- ✅ `app/messaging/__init__.py`: 100%
- ⚠️ `app/messaging/nats_client.py`: 28%
- ❌ `app/storage/minio_client.py`: 0%
- ❌ `app/main.py`: 0%

## Цели

- [ ] Достичь 75% coverage (минимум)
- [ ] Достичь 85% coverage (рекомендуется)
- [ ] Покрыть тестами все критичные компоненты

## Примеры

### Простой unit тест
```python
import pytest

@pytest.mark.unit
def test_example():
    assert 1 + 1 == 2
```

### Async unit тест
```python
import pytest

@pytest.mark.unit
async def test_async_example():
    result = await some_async_function()
    assert result is not None
```

### Тест с моками
```python
import pytest
from unittest.mock import AsyncMock, MagicMock

@pytest.mark.unit
async def test_with_mock(mock_nats_client):
    mock_nats_client.publish = AsyncMock()
    await some_function_using_nats(mock_nats_client)
    mock_nats_client.publish.assert_called_once()
```

### Integration тест
```python
import pytest

@pytest.mark.integration
async def test_real_nats_connection():
    # Требует реальный NATS сервер
    client = NATSPublisher()
    await client.connect()
    assert client.nats_client is not None
    await client.disconnect()
```

## Полезные команды pytest

```bash
# Запустить конкретный тест
uv run pytest tests/unit/test_schemas.py::TestEnums::test_device_values

# Запустить тесты с выводом print
uv run pytest -s

# Остановиться на первой ошибке
uv run pytest -x

# Показать локальные переменные при ошибке
uv run pytest -l

# Запустить последние упавшие тесты
uv run pytest --lf

# Запустить только новые и измененные тесты
uv run pytest --nf
```

## CI/CD

Тесты автоматически запускаются в CI/CD pipeline при каждом push/PR.

Минимальный coverage для прохождения: 75%

