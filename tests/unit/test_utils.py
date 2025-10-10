"""
Unit tests for utility functions from app.utils
"""

from datetime import datetime, timedelta
from unittest.mock import patch

import pytest

from app.utils import (
    AUDIO_BYTES_PER_SAMPLE,
    AUDIO_SAMPLE_RATE,
    MAX_MEETING_WAIT_SECONDS,
    calculate_audio_duration,
    get_meeting_timeout,
    upload_files_to_minio,
)


@pytest.mark.unit
class TestGetMeetingTimeout:
    """Тесты для функции get_meeting_timeout"""

    def test_get_meeting_timeout_default(self, monkeypatch):
        """Проверяет дефолтное значение таймаута"""
        monkeypatch.delenv("MEETING_END_TIME", raising=False)

        result = get_meeting_timeout()
        assert result == MAX_MEETING_WAIT_SECONDS
        assert result == 3600  # 1 hour

    def test_get_meeting_timeout_hh_mm_future(self, monkeypatch):
        """Проверяет формат HH:MM для будущего времени сегодня"""
        future_time = datetime.now() + timedelta(hours=2)
        time_str = future_time.strftime("%H:%M")
        monkeypatch.setenv("MEETING_END_TIME", time_str)

        result = get_meeting_timeout()
        # Должно быть примерно 2 часа (7200 секунд)
        assert 7100 <= result <= 7300

    def test_get_meeting_timeout_hh_mm_past(self, monkeypatch):
        """Проверяет формат HH:MM для прошедшего времени (должен быть завтра)"""
        past_time = datetime.now() - timedelta(hours=2)
        time_str = past_time.strftime("%H:%M")
        monkeypatch.setenv("MEETING_END_TIME", time_str)

        result = get_meeting_timeout()
        # Результат должен быть примерно 22 часа (79200 секунд)
        assert result > 70000

    def test_get_meeting_timeout_full_datetime(self, monkeypatch):
        """Проверяет формат YYYY-MM-DD HH:MM"""
        future_time = datetime.now() + timedelta(hours=3)
        time_str = future_time.strftime("%Y-%m-%d %H:%M")
        monkeypatch.setenv("MEETING_END_TIME", time_str)

        result = get_meeting_timeout()
        # Результат должен быть примерно 3 часа (10800 секунд)
        assert 10700 <= result <= 10900

    def test_get_meeting_timeout_iso_format(self, monkeypatch):
        """Проверяет ISO формат YYYY-MM-DDTHH:MM"""
        future_time = datetime.now() + timedelta(hours=1)
        time_str = future_time.strftime("%Y-%m-%dT%H:%M")
        monkeypatch.setenv("MEETING_END_TIME", time_str)

        result = get_meeting_timeout()
        # Результат должен быть примерно 1 час (3600 секунд)
        assert 3500 <= result <= 3700

    def test_get_meeting_timeout_past_datetime_returns_zero(self, monkeypatch):
        """Проверяет что для прошедшего времени возвращается 0"""
        past_time = datetime.now() - timedelta(hours=2)
        time_str = past_time.strftime("%Y-%m-%d %H:%M")
        monkeypatch.setenv("MEETING_END_TIME", time_str)

        result = get_meeting_timeout()
        assert result == 0

    def test_get_meeting_timeout_invalid_format(self, monkeypatch):
        """Проверяет обработку невалидного формата"""
        monkeypatch.setenv("MEETING_END_TIME", "invalid-time-format")

        result = get_meeting_timeout()
        # Должен вернуться дефолтный таймаут
        assert result == MAX_MEETING_WAIT_SECONDS

    def test_get_meeting_timeout_empty_string(self, monkeypatch):
        """Проверяет обработку пустой строки"""
        monkeypatch.setenv("MEETING_END_TIME", "")

        result = get_meeting_timeout()
        # Должен вернуться дефолтный таймаут
        assert result == MAX_MEETING_WAIT_SECONDS

    def test_get_meeting_timeout_tomorrow(self, monkeypatch):
        """Проверяет корректную работу с завтрашней датой"""
        tomorrow = datetime.now() + timedelta(days=1)
        time_str = tomorrow.strftime("%Y-%m-%d %H:%M")
        monkeypatch.setenv("MEETING_END_TIME", time_str)

        result = get_meeting_timeout()
        # Результат должен быть примерно 24 часа (86400 секунд)
        assert 86300 <= result <= 86500


@pytest.mark.unit
class TestCalculateAudioDuration:
    """Тесты для функции calculate_audio_duration"""

    def test_calculate_audio_duration_standard(self):
        """Проверяет расчет длительности с дефолтными параметрами"""
        # 32000 байт = 1 секунда при 16000 Hz, 2 bytes/sample
        file_size = 32000
        duration = calculate_audio_duration(file_size)

        assert duration == 1.0

    def test_calculate_audio_duration_custom_rate(self):
        """Проверяет расчет с кастомной частотой дискретизации"""
        file_size = 44100 * 2  # 1 секунда при 44100 Hz
        duration = calculate_audio_duration(file_size, sample_rate=44100)

        assert duration == 1.0

    def test_calculate_audio_duration_zero_size(self):
        """Проверяет расчет для пустого файла"""
        duration = calculate_audio_duration(0)

        assert duration == 0.0

    def test_calculate_audio_duration_negative_size(self):
        """Проверяет расчет для отрицательного размера"""
        duration = calculate_audio_duration(-100)

        assert duration == 0.0

    def test_calculate_audio_duration_large_file(self):
        """Проверяет расчет для большого файла"""
        # 1 час аудио = 3600 секунд
        file_size = 16000 * 2 * 3600  # 3600 секунд
        duration = calculate_audio_duration(file_size)

        assert duration == 3600.0

    def test_calculate_audio_duration_fractional(self):
        """Проверяет что возвращаются дробные секунды"""
        file_size = 16000  # 0.5 секунды
        duration = calculate_audio_duration(file_size)

        assert duration == 0.5


@pytest.mark.unit
class TestUploadFilesToMinio:
    """Тесты для функции upload_files_to_minio"""

    @pytest.mark.asyncio
    async def test_upload_audio_file_success(
        self, tmp_path, mock_minio_client, mock_nats_client
    ):
        """Проверяет успешную загрузку аудио файла"""
        # Создаем временные файлы
        output_file = tmp_path / "meeting.wav"
        output_file.write_bytes(b"RIFF" + b"\x00" * 32000)  # 1 сек аудио

        speaker_log = tmp_path / "meeting.log"
        speaker_log.write_text("")

        screenshots_dir = tmp_path / "screenshots"
        screenshots_dir.mkdir()

        # Мокируем upload_file
        mock_minio_client.upload_file.return_value = (
            "test-project/meeting/20251010_120000_meeting-001.wav"
        )

        uploaded, count = await upload_files_to_minio(
            output_file=str(output_file),
            speaker_log_file=str(speaker_log),
            screenshots_dir=str(screenshots_dir),
            temp_dir=str(tmp_path),
            minio_client=mock_minio_client,
            nats_publisher=mock_nats_client,
            meeting_id="meeting-001",
            project="test-project",
            meeting_title="Test Meeting",
        )

        # Проверяем что файл был загружен
        assert len(uploaded) == 1
        assert "Audio:" in uploaded[0]
        assert count == 1

        # Проверяем вызовы MinIO
        mock_minio_client.upload_file.assert_called_once()

        # Проверяем вызовы NATS
        mock_nats_client.publish_audio_chunk.assert_called_once()
        mock_nats_client.publish_audio_completed.assert_called_once()

    @pytest.mark.asyncio
    async def test_upload_speaker_log_success(
        self, tmp_path, mock_minio_client, mock_nats_client
    ):
        """Проверяет успешную загрузку лог файла спикеров"""
        output_file = tmp_path / "meeting.wav"
        output_file.write_bytes(b"\x00" * 100)

        speaker_log = tmp_path / "meeting.log"
        speaker_log.write_text("2025-10-10 12:00:00 - John Doe\n")

        screenshots_dir = tmp_path / "screenshots"
        screenshots_dir.mkdir()

        mock_minio_client.upload_file.return_value = "test-project/meeting/log.txt"

        uploaded, count = await upload_files_to_minio(
            output_file=str(output_file),
            speaker_log_file=str(speaker_log),
            screenshots_dir=str(screenshots_dir),
            temp_dir=str(tmp_path),
            minio_client=mock_minio_client,
            nats_publisher=mock_nats_client,
            meeting_id="meeting-001",
            project="test-project",
            meeting_title="Test Meeting",
        )

        # Должно быть 2 файла: аудио + лог
        assert len(uploaded) == 2
        assert any("Speaker log:" in u for u in uploaded)

        # upload_file должен быть вызван дважды
        assert mock_minio_client.upload_file.call_count == 2

    @pytest.mark.asyncio
    async def test_upload_screenshots_success(
        self, tmp_path, mock_minio_client, mock_nats_client
    ):
        """Проверяет успешную загрузку скриншотов"""
        output_file = tmp_path / "meeting.wav"
        output_file.write_bytes(b"\x00" * 100)

        speaker_log = tmp_path / "meeting.log"
        speaker_log.write_text("")

        screenshots_dir = tmp_path / "screenshots"
        screenshots_dir.mkdir()
        (screenshots_dir / "1.png").write_bytes(b"PNG" + b"\x00" * 100)
        (screenshots_dir / "2.png").write_bytes(b"PNG" + b"\x00" * 100)

        mock_minio_client.upload_file.return_value = "test-screenshot"

        uploaded, count = await upload_files_to_minio(
            output_file=str(output_file),
            speaker_log_file=str(speaker_log),
            screenshots_dir=str(screenshots_dir),
            temp_dir=str(tmp_path),
            minio_client=mock_minio_client,
            nats_publisher=mock_nats_client,
            meeting_id="meeting-001",
            project="test-project",
            meeting_title="Test Meeting",
        )

        # Должно быть 3 файла: аудио + 2 скриншота
        assert len(uploaded) == 3
        screenshot_uploads = [u for u in uploaded if "Screenshot:" in u]
        assert len(screenshot_uploads) == 2

        # upload_file должен быть вызван 3 раза
        assert mock_minio_client.upload_file.call_count == 3

    @pytest.mark.asyncio
    async def test_upload_no_files_exist(
        self, tmp_path, mock_minio_client, mock_nats_client
    ):
        """Проверяет случай когда файлы не существуют"""
        output_file = tmp_path / "nonexistent.wav"
        speaker_log = tmp_path / "nonexistent.log"
        screenshots_dir = tmp_path / "screenshots"
        screenshots_dir.mkdir()

        uploaded, count = await upload_files_to_minio(
            output_file=str(output_file),
            speaker_log_file=str(speaker_log),
            screenshots_dir=str(screenshots_dir),
            temp_dir=str(tmp_path),
            minio_client=mock_minio_client,
            nats_publisher=mock_nats_client,
            meeting_id="meeting-001",
            project="test-project",
            meeting_title="Test Meeting",
        )

        # Ничего не загружено
        assert len(uploaded) == 0
        assert count == 0

        # upload_file не должен быть вызван
        mock_minio_client.upload_file.assert_not_called()
        mock_nats_client.publish_audio_chunk.assert_not_called()

    @pytest.mark.asyncio
    async def test_upload_empty_files_skipped(
        self, tmp_path, mock_minio_client, mock_nats_client
    ):
        """Проверяет что пустые файлы пропускаются"""
        output_file = tmp_path / "meeting.wav"
        output_file.write_bytes(b"")  # Пустой файл

        speaker_log = tmp_path / "meeting.log"
        speaker_log.write_text("")  # Пустой файл

        screenshots_dir = tmp_path / "screenshots"
        screenshots_dir.mkdir()

        uploaded, count = await upload_files_to_minio(
            output_file=str(output_file),
            speaker_log_file=str(speaker_log),
            screenshots_dir=str(screenshots_dir),
            temp_dir=str(tmp_path),
            minio_client=mock_minio_client,
            nats_publisher=mock_nats_client,
            meeting_id="meeting-001",
            project="test-project",
            meeting_title="Test Meeting",
        )

        # Пустые файлы не загружаются
        assert len(uploaded) == 0
        assert count == 0

    @pytest.mark.asyncio
    async def test_upload_error_publishes_error_event(
        self, tmp_path, mock_minio_client, mock_nats_client
    ):
        """Проверяет публикацию события ошибки при сбое загрузки"""
        output_file = tmp_path / "meeting.wav"
        output_file.write_bytes(b"\x00" * 1000)

        speaker_log = tmp_path / "meeting.log"
        screenshots_dir = tmp_path / "screenshots"
        screenshots_dir.mkdir()

        # Мокируем ошибку при загрузке
        mock_minio_client.upload_file.side_effect = Exception("Upload failed")

        uploaded, count = await upload_files_to_minio(
            output_file=str(output_file),
            speaker_log_file=str(speaker_log),
            screenshots_dir=str(screenshots_dir),
            temp_dir=str(tmp_path),
            minio_client=mock_minio_client,
            nats_publisher=mock_nats_client,
            meeting_id="meeting-001",
            project="test-project",
            meeting_title="Test Meeting",
        )

        # Проверяем что была опубликована ошибка
        mock_nats_client.publish_error.assert_called_once_with(
            service="meeting_bot",
            meeting_id="meeting-001",
            error_code="UPLOAD_ERROR",
            error_message="Upload failed",
        )

    @pytest.mark.asyncio
    async def test_upload_cleans_temp_dir(
        self, tmp_path, mock_minio_client, mock_nats_client
    ):
        """Проверяет что временная директория очищается"""
        temp_dir = tmp_path / "temp"
        temp_dir.mkdir()

        output_file = temp_dir / "meeting.wav"
        output_file.write_bytes(b"")

        speaker_log = temp_dir / "meeting.log"
        screenshots_dir = temp_dir / "screenshots"
        screenshots_dir.mkdir()

        uploaded, count = await upload_files_to_minio(
            output_file=str(output_file),
            speaker_log_file=str(speaker_log),
            screenshots_dir=str(screenshots_dir),
            temp_dir=str(temp_dir),
            minio_client=mock_minio_client,
            nats_publisher=mock_nats_client,
            meeting_id="meeting-001",
            project="test-project",
            meeting_title="Test Meeting",
        )

        # Проверяем что temp_dir была удалена
        assert not temp_dir.exists()

    @pytest.mark.asyncio
    async def test_upload_cleanup_error_handled(
        self, tmp_path, mock_minio_client, mock_nats_client
    ):
        """Проверяет обработку ошибки при очистке временной директории"""
        output_file = tmp_path / "meeting.wav"
        output_file.write_bytes(b"")

        speaker_log = tmp_path / "meeting.log"
        screenshots_dir = tmp_path / "screenshots"
        screenshots_dir.mkdir()

        # Мокируем ошибку при удалении директории
        with patch("app.utils.shutil.rmtree") as mock_rmtree:
            mock_rmtree.side_effect = PermissionError("Access denied")

            # Не должно быть исключения, только warning в логе
            uploaded, count = await upload_files_to_minio(
                output_file=str(output_file),
                speaker_log_file=str(speaker_log),
                screenshots_dir=str(screenshots_dir),
                temp_dir=str(tmp_path),
                minio_client=mock_minio_client,
                nats_publisher=mock_nats_client,
                meeting_id="meeting-001",
                project="test-project",
                meeting_title="Test Meeting",
            )

            # Функция должна завершиться успешно несмотря на ошибку очистки
            assert isinstance(uploaded, list)
            assert isinstance(count, int)


@pytest.mark.unit
class TestGlobalVariables:
    """Тесты для глобальных переменных инициализированных из утилит"""

    def test_max_meeting_wait_seconds_constant(self):
        """Проверяет значение константы MAX_MEETING_WAIT_SECONDS"""
        assert MAX_MEETING_WAIT_SECONDS == 3600  # 1 hour
        assert isinstance(MAX_MEETING_WAIT_SECONDS, int)

    def test_audio_constants(self):
        """Проверяет константы для аудио"""
        assert AUDIO_SAMPLE_RATE == 16000
        assert AUDIO_BYTES_PER_SAMPLE == 2
