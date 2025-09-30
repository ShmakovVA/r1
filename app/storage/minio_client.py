import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Optional

from minio import Minio
from minio.error import S3Error

logger = logging.getLogger(__name__)


class MinIOClient:
    """Клиент для работы с MinIO S3-совместимым хранилищем"""
    
    def __init__(self):
        # Получаем настройки из переменных окружения
        self.endpoint = os.getenv("MINIO_ENDPOINT", "minio:9009")
        self.access_key = os.getenv("MINIO_ROOT_USER", "user")
        self.secret_key = os.getenv("MINIO_ROOT_PASSWORD", "password")
        self.secure = os.getenv("MINIO_SECURE", "false").lower() == "true"
        self.bucket_name = "recordings"
        
        # Создаем клиент MinIO
        self.client = Minio(
            self.endpoint,
            access_key=self.access_key,
            secret_key=self.secret_key,
            secure=self.secure
        )
        
        # Создаем бакет если его нет
        self._ensure_bucket_exists()
    
    def _ensure_bucket_exists(self):
        """Создает бакет если его не существует"""
        try:
            if not self.client.bucket_exists(self.bucket_name):
                self.client.make_bucket(self.bucket_name)
                logger.info(f"Created bucket: {self.bucket_name}")
            else:
                logger.info(f"Bucket {self.bucket_name} already exists")
        except S3Error as e:
            logger.error(f"Error creating bucket {self.bucket_name}: {e}")
            raise
    
    def upload_file(self, local_file_path: str, object_name: Optional[str] = None) -> str:
        """
        Загружает файл в MinIO
        
        Args:
            local_file_path: Путь к локальному файлу
            object_name: Имя объекта в MinIO (если не указано, используется имя файла)
            
        Returns:
            Имя загруженного объекта
        """
        if not os.path.exists(local_file_path):
            raise FileNotFoundError(f"File not found: {local_file_path}")
        
        if object_name is None:
            object_name = os.path.basename(local_file_path)
        
        # Добавляем временную метку для уникальности
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        file_extension = Path(local_file_path).suffix
        object_name = f"{timestamp}_{object_name}"
        
        try:
            # Определяем content type
            content_type = self._get_content_type(local_file_path)
            
            # Загружаем файл
            self.client.fput_object(
                self.bucket_name,
                object_name,
                local_file_path,
                content_type=content_type
            )
            
            logger.info(f"Successfully uploaded {local_file_path} as {object_name}")
            return object_name
            
        except S3Error as e:
            logger.error(f"Error uploading file {local_file_path}: {e}")
            raise
    
    def upload_data(self, data: bytes, object_name: str, content_type: str = "application/octet-stream") -> str:
        """
        Загружает данные в MinIO
        
        Args:
            data: Данные для загрузки
            object_name: Имя объекта в MinIO
            content_type: MIME тип содержимого
            
        Returns:
            Имя загруженного объекта
        """
        # Добавляем временную метку для уникальности
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        object_name = f"{timestamp}_{object_name}"
        
        try:
            from io import BytesIO
            
            # Загружаем данные
            self.client.put_object(
                self.bucket_name,
                object_name,
                BytesIO(data),
                length=len(data),
                content_type=content_type
            )
            
            logger.info(f"Successfully uploaded data as {object_name}")
            return object_name
            
        except S3Error as e:
            logger.error(f"Error uploading data as {object_name}: {e}")
            raise
    
    def _get_content_type(self, file_path: str) -> str:
        """Определяет MIME тип файла по расширению"""
        extension = Path(file_path).suffix.lower()
        
        content_types = {
            '.wav': 'audio/wav',
            '.mp3': 'audio/mpeg',
            '.mp4': 'video/mp4',
            '.png': 'image/png',
            '.jpg': 'image/jpeg',
            '.jpeg': 'image/jpeg',
            '.log': 'text/plain',
            '.txt': 'text/plain',
        }
        
        return content_types.get(extension, 'application/octet-stream')
    
    def get_object_url(self, object_name: str) -> str:
        """Возвращает URL для доступа к объекту"""
        protocol = "https" if self.secure else "http"
        return f"{protocol}://{self.endpoint}/{self.bucket_name}/{object_name}"
    
    def list_objects(self, prefix: str = "") -> list:
        """Возвращает список объектов в бакете"""
        try:
            objects = self.client.list_objects(self.bucket_name, prefix=prefix)
            return [obj.object_name for obj in objects]
        except S3Error as e:
            logger.error(f"Error listing objects: {e}")
            return []
