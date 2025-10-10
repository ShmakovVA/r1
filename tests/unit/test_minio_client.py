"""
Unit tests for MinIO client
"""

import os
from io import BytesIO
from unittest.mock import MagicMock, patch

import pytest
from minio.error import S3Error

from app.storage.minio_client import MinIOClient


@pytest.mark.unit
class TestMinIOClientInit:
    """Тесты инициализации MinIO клиента"""

    def test_init_with_default_env(self):
        """Проверяет инициализацию с дефолтными значениями"""
        with patch("app.storage.minio_client.Minio") as mock_minio:
            client = MinIOClient()

            assert client.endpoint == "localhost:9000"  # из conftest
            assert client.access_key == "test_user"  # из conftest
            assert client.secret_key == "test_password"  # из conftest
            assert client.secure is False
            assert client.bucket_name == "recordings"

            # Проверяем что Minio был инициализирован с правильными параметрами
            mock_minio.assert_called_once_with(
                "localhost:9000",
                access_key="test_user",
                secret_key="test_password",
                secure=False,
            )

    def test_init_with_custom_env(self, monkeypatch):
        """Проверяет инициализацию с кастомными env переменными"""
        monkeypatch.setenv("MINIO_ENDPOINT", "custom-minio:9009")
        monkeypatch.setenv("MINIO_ROOT_USER", "custom_user")
        monkeypatch.setenv("MINIO_ROOT_PASSWORD", "custom_pass")
        monkeypatch.setenv("MINIO_SECURE", "true")

        with patch("app.storage.minio_client.Minio") as mock_minio:
            client = MinIOClient()

            assert client.endpoint == "custom-minio:9009"
            assert client.access_key == "custom_user"
            assert client.secret_key == "custom_pass"
            assert client.secure is True

            mock_minio.assert_called_once_with(
                "custom-minio:9009",
                access_key="custom_user",
                secret_key="custom_pass",
                secure=True,
            )

    def test_init_secure_false_variants(self, monkeypatch):
        """Проверяет различные варианты отключения secure режима"""
        for value in ["false", "False", "FALSE", "0", ""]:
            monkeypatch.setenv("MINIO_SECURE", value)

            with patch("app.storage.minio_client.Minio"):
                client = MinIOClient()
                assert client.secure is False


@pytest.mark.unit
class TestMinIOClientGetContentType:
    """Тесты определения MIME типа файла"""

    def test_get_content_type_audio_files(self):
        """Проверяет определение типов аудио файлов"""
        with patch("app.storage.minio_client.Minio"):
            client = MinIOClient()

            assert client._get_content_type("test.wav") == "audio/wav"
            assert client._get_content_type("test.mp3") == "audio/mpeg"
            assert client._get_content_type("/path/to/file.wav") == "audio/wav"

    def test_get_content_type_video_files(self):
        """Проверяет определение типов видео файлов"""
        with patch("app.storage.minio_client.Minio"):
            client = MinIOClient()

            assert client._get_content_type("test.mp4") == "video/mp4"

    def test_get_content_type_image_files(self):
        """Проверяет определение типов изображений"""
        with patch("app.storage.minio_client.Minio"):
            client = MinIOClient()

            assert client._get_content_type("test.png") == "image/png"
            assert client._get_content_type("test.jpg") == "image/jpeg"
            assert client._get_content_type("test.jpeg") == "image/jpeg"

    def test_get_content_type_text_files(self):
        """Проверяет определение типов текстовых файлов"""
        with patch("app.storage.minio_client.Minio"):
            client = MinIOClient()

            assert client._get_content_type("test.log") == "text/plain"
            assert client._get_content_type("test.txt") == "text/plain"

    def test_get_content_type_unknown_extension(self):
        """Проверяет дефолтный тип для неизвестных расширений"""
        with patch("app.storage.minio_client.Minio"):
            client = MinIOClient()

            assert (
                client._get_content_type("test.unknown") == "application/octet-stream"
            )
            assert client._get_content_type("test") == "application/octet-stream"
            assert client._get_content_type("test.xyz") == "application/octet-stream"

    def test_get_content_type_case_insensitive(self):
        """Проверяет что расширения обрабатываются без учета регистра"""
        with patch("app.storage.minio_client.Minio"):
            client = MinIOClient()

            assert client._get_content_type("test.WAV") == "audio/wav"
            assert client._get_content_type("test.Mp3") == "audio/mpeg"
            assert client._get_content_type("test.PNG") == "image/png"


@pytest.mark.unit
class TestMinIOClientUploadFile:
    """Тесты загрузки файлов"""

    def test_upload_file_success(self, temp_audio_file):
        """Проверяет успешную загрузку файла"""
        with patch("app.storage.minio_client.Minio") as mock_minio_class:
            mock_client = MagicMock()
            mock_minio_class.return_value = mock_client

            client = MinIOClient()
            timestamp = "20251010_120000"
            result = client.upload_file(
                timestamp=timestamp,
                local_file_path=str(temp_audio_file),
                folder_name="test-project/meeting",
                object_name="audio.wav",
            )

            expected_object_name = "test-project/meeting/20251010_120000_audio.wav"
            assert result == expected_object_name

            # Проверяем что fput_object был вызван с правильными параметрами
            mock_client.fput_object.assert_called_once_with(
                "recordings",
                expected_object_name,
                str(temp_audio_file),
                content_type="audio/wav",
            )

    def test_upload_file_without_object_name(self, temp_audio_file):
        """Проверяет загрузку файла без указания object_name"""
        with patch("app.storage.minio_client.Minio") as mock_minio_class:
            mock_client = MagicMock()
            mock_minio_class.return_value = mock_client

            client = MinIOClient()
            timestamp = "20251010_120000"
            result = client.upload_file(
                timestamp=timestamp,
                local_file_path=str(temp_audio_file),
                folder_name="test-project",
                object_name=None,
            )

            # Должно использоваться имя файла из пути
            expected_object_name = f"test-project/{timestamp}_{temp_audio_file.name}"
            assert result == expected_object_name

    def test_upload_file_not_found(self):
        """Проверяет обработку ошибки когда файл не найден"""
        with patch("app.storage.minio_client.Minio"):
            client = MinIOClient()

            with pytest.raises(FileNotFoundError, match="File not found"):
                client.upload_file(
                    timestamp="20251010_120000",
                    local_file_path="/nonexistent/file.wav",
                    folder_name="test",
                )

    def test_upload_file_s3_error(self, temp_audio_file):
        """Проверяет обработку ошибки S3 при загрузке"""
        with patch("app.storage.minio_client.Minio") as mock_minio_class:
            mock_client = MagicMock()
            # Патчим S3Error чтобы просто raise любое исключение типа S3Error
            with patch("app.storage.minio_client.S3Error", Exception):
                mock_client.fput_object.side_effect = Exception("Upload failed")
                mock_minio_class.return_value = mock_client

                client = MinIOClient()

                # Проверяем что исключение пробрасывается
                with pytest.raises(Exception, match="Upload failed"):
                    client.upload_file(
                        timestamp="20251010_120000",
                        local_file_path=str(temp_audio_file),
                        folder_name="test",
                    )

    def test_upload_file_determines_content_type(self, temp_log_file):
        """Проверяет что правильно определяется content type"""
        with patch("app.storage.minio_client.Minio") as mock_minio_class:
            mock_client = MagicMock()
            mock_minio_class.return_value = mock_client

            client = MinIOClient()
            client.upload_file(
                timestamp="20251010_120000",
                local_file_path=str(temp_log_file),
                folder_name="test",
                object_name="meeting.log",
            )

            # Проверяем что был определен правильный content type
            call_kwargs = mock_client.fput_object.call_args[1]
            assert call_kwargs["content_type"] == "text/plain"


@pytest.mark.unit
class TestMinIOClientUploadData:
    """Тесты загрузки данных (bytes)"""

    def test_upload_data_success(self):
        """Проверяет успешную загрузку байтов"""
        with patch("app.storage.minio_client.Minio") as mock_minio_class:
            mock_client = MagicMock()
            mock_minio_class.return_value = mock_client

            client = MinIOClient()
            test_data = b"test audio data"

            with patch("app.storage.minio_client.datetime") as mock_datetime:
                mock_datetime.now.return_value.strftime.return_value = "20251010_120000"

                result = client.upload_data(
                    data=test_data,
                    object_name="audio.wav",
                    content_type="audio/wav",
                )

                expected_object_name = "20251010_120000_audio.wav"
                assert result == expected_object_name

                # Проверяем что put_object был вызван правильно
                mock_client.put_object.assert_called_once()
                call_args = mock_client.put_object.call_args

                assert call_args[0][0] == "recordings"
                assert call_args[0][1] == expected_object_name
                assert isinstance(call_args[0][2], BytesIO)
                assert call_args[1]["length"] == len(test_data)
                assert call_args[1]["content_type"] == "audio/wav"

    def test_upload_data_default_content_type(self):
        """Проверяет загрузку с дефолтным content_type"""
        with patch("app.storage.minio_client.Minio") as mock_minio_class:
            mock_client = MagicMock()
            mock_minio_class.return_value = mock_client

            client = MinIOClient()

            with patch("app.storage.minio_client.datetime") as mock_datetime:
                mock_datetime.now.return_value.strftime.return_value = "20251010_120000"

                client.upload_data(data=b"data", object_name="test.bin")

                call_kwargs = mock_client.put_object.call_args[1]
                assert call_kwargs["content_type"] == "application/octet-stream"

    def test_upload_data_s3_error(self):
        """Проверяет обработку ошибки S3 при загрузке данных"""
        with patch("app.storage.minio_client.Minio") as mock_minio_class:
            mock_client = MagicMock()
            with patch("app.storage.minio_client.S3Error", Exception):
                mock_client.put_object.side_effect = Exception("Upload failed")
                mock_minio_class.return_value = mock_client

                client = MinIOClient()

                # Проверяем что исключение пробрасывается
                with pytest.raises(Exception, match="Upload failed"):
                    client.upload_data(data=b"test data", object_name="test.dat")

    def test_upload_data_empty_bytes(self):
        """Проверяет загрузку пустых данных"""
        with patch("app.storage.minio_client.Minio") as mock_minio_class:
            mock_client = MagicMock()
            mock_minio_class.return_value = mock_client

            client = MinIOClient()

            with patch("app.storage.minio_client.datetime") as mock_datetime:
                mock_datetime.now.return_value.strftime.return_value = "20251010_120000"

                result = client.upload_data(data=b"", object_name="empty.dat")

                assert result == "20251010_120000_empty.dat"
                call_args = mock_client.put_object.call_args
                assert call_args[1]["length"] == 0


@pytest.mark.unit
class TestMinIOClientGetObjectUrl:
    """Тесты генерации URL объектов"""

    def test_get_object_url_http(self):
        """Проверяет генерацию HTTP URL"""
        with patch("app.storage.minio_client.Minio"):
            client = MinIOClient()
            client.secure = False
            client.endpoint = "localhost:9000"
            client.bucket_name = "recordings"

            url = client.get_object_url("test-project/audio.wav")

            assert url == "http://localhost:9000/recordings/test-project/audio.wav"

    def test_get_object_url_https(self, monkeypatch):
        """Проверяет генерацию HTTPS URL"""
        monkeypatch.setenv("MINIO_SECURE", "true")

        with patch("app.storage.minio_client.Minio"):
            client = MinIOClient()
            client.endpoint = "s3.amazonaws.com"
            client.bucket_name = "my-bucket"

            url = client.get_object_url("folder/file.mp3")

            assert url == "https://s3.amazonaws.com/my-bucket/folder/file.mp3"

    def test_get_object_url_with_special_characters(self):
        """Проверяет URL с специальными символами в имени"""
        with patch("app.storage.minio_client.Minio"):
            client = MinIOClient()
            client.secure = False
            client.endpoint = "localhost:9000"

            url = client.get_object_url("test project/file name.wav")

            assert url == "http://localhost:9000/recordings/test project/file name.wav"


@pytest.mark.unit
class TestMinIOClientListObjects:
    """Тесты получения списка объектов"""

    def test_list_objects_success(self):
        """Проверяет успешное получение списка объектов"""
        with patch("app.storage.minio_client.Minio") as mock_minio_class:
            mock_client = MagicMock()

            # Создаем моки объектов
            mock_obj1 = MagicMock()
            mock_obj1.object_name = "folder/file1.wav"
            mock_obj2 = MagicMock()
            mock_obj2.object_name = "folder/file2.wav"

            mock_client.list_objects.return_value = [mock_obj1, mock_obj2]
            mock_minio_class.return_value = mock_client

            client = MinIOClient()
            result = client.list_objects(prefix="folder/")

            assert result == ["folder/file1.wav", "folder/file2.wav"]
            mock_client.list_objects.assert_called_once_with(
                "recordings", prefix="folder/"
            )

    def test_list_objects_empty(self):
        """Проверяет получение пустого списка"""
        with patch("app.storage.minio_client.Minio") as mock_minio_class:
            mock_client = MagicMock()
            mock_client.list_objects.return_value = []
            mock_minio_class.return_value = mock_client

            client = MinIOClient()
            result = client.list_objects()

            assert result == []

    def test_list_objects_without_prefix(self):
        """Проверяет получение списка без префикса"""
        with patch("app.storage.minio_client.Minio") as mock_minio_class:
            mock_client = MagicMock()
            mock_client.list_objects.return_value = []
            mock_minio_class.return_value = mock_client

            client = MinIOClient()
            client.list_objects()

            mock_client.list_objects.assert_called_once_with("recordings", prefix="")

    def test_list_objects_s3_error(self):
        """Проверяет обработку ошибки S3 при получении списка"""
        with patch("app.storage.minio_client.Minio") as mock_minio_class:
            mock_client = MagicMock()
            with patch("app.storage.minio_client.S3Error", Exception):
                mock_client.list_objects.side_effect = Exception("List failed")
                mock_minio_class.return_value = mock_client

                client = MinIOClient()
                result = client.list_objects()

                # Должен вернуть пустой список при ошибке
                assert result == []


@pytest.mark.unit
class TestMinIOClientEnsureBucketExists:
    """Тесты создания бакета"""

    def test_ensure_bucket_exists_creates_bucket(self):
        """Проверяет создание нового бакета"""
        with patch("app.storage.minio_client.Minio") as mock_minio_class:
            mock_client = MagicMock()
            mock_client.bucket_exists.return_value = False
            mock_minio_class.return_value = mock_client

            client = MinIOClient()
            client._ensure_bucket_exists()

            mock_client.bucket_exists.assert_called_once_with("recordings")
            mock_client.make_bucket.assert_called_once_with("recordings")

    def test_ensure_bucket_exists_already_exists(self):
        """Проверяет случай когда бакет уже существует"""
        with patch("app.storage.minio_client.Minio") as mock_minio_class:
            mock_client = MagicMock()
            mock_client.bucket_exists.return_value = True
            mock_minio_class.return_value = mock_client

            client = MinIOClient()
            client._ensure_bucket_exists()

            mock_client.bucket_exists.assert_called_once_with("recordings")
            # make_bucket НЕ должен быть вызван
            mock_client.make_bucket.assert_not_called()

    def test_ensure_bucket_exists_s3_error(self):
        """Проверяет обработку ошибки S3 при создании бакета"""
        with patch("app.storage.minio_client.Minio") as mock_minio_class:
            mock_client = MagicMock()
            mock_client.bucket_exists.return_value = False
            with patch("app.storage.minio_client.S3Error", Exception):
                mock_client.make_bucket.side_effect = Exception("Access denied")
                mock_minio_class.return_value = mock_client

                client = MinIOClient()

                # Проверяем что исключение пробрасывается
                with pytest.raises(Exception, match="Access denied"):
                    client._ensure_bucket_exists()
