"""Cloud storage abstraction layer for dashcam footage.

Provides a unified interface for S3/Azure Blob storage with
encryption at rest using Fernet symmetric encryption.
"""

import hashlib
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Optional

from cryptography.fernet import Fernet

from shared.utils.logging import get_logger

logger = get_logger(__name__)


class FootageEncryption:
    """Handles footage encryption and decryption using Fernet."""

    @staticmethod
    def generate_key() -> str:
        """Generate a new Fernet encryption key."""
        return Fernet.generate_key().decode()

    @staticmethod
    def encrypt(data: bytes, key: str) -> bytes:
        """Encrypt footage data."""
        f = Fernet(key.encode())
        return f.encrypt(data)

    @staticmethod
    def decrypt(encrypted_data: bytes, key: str) -> bytes:
        """Decrypt footage data."""
        f = Fernet(key.encode())
        return f.decrypt(encrypted_data)

    @staticmethod
    def generate_key_id(trip_id: str, camera_type: str) -> str:
        """Generate a unique key ID for key management lookup."""
        timestamp = datetime.utcnow().isoformat()
        data = f"{trip_id}:{camera_type}:{timestamp}"
        return hashlib.sha256(data.encode()).hexdigest()


class StorageBackend(ABC):
    """Abstract storage backend interface."""

    @abstractmethod
    async def upload(self, path: str, data: bytes, metadata: Optional[dict] = None) -> str:
        """Upload footage to storage. Returns storage URL/path."""
        pass

    @abstractmethod
    async def download(self, path: str) -> bytes:
        """Download footage from storage."""
        pass

    @abstractmethod
    async def delete(self, path: str) -> bool:
        """Delete footage from storage."""
        pass

    @abstractmethod
    async def exists(self, path: str) -> bool:
        """Check if footage exists in storage."""
        pass


class S3StorageBackend(StorageBackend):
    """AWS S3 storage backend (abstraction - no actual AWS integration)."""

    def __init__(self, bucket_name: str = "dashcam-footage"):
        self.bucket_name = bucket_name
        self._store: dict[str, tuple[bytes, Optional[dict]]] = {}

    async def upload(self, path: str, data: bytes, metadata: Optional[dict] = None) -> str:
        """Upload footage to S3 (simulated)."""
        full_path = f"s3://{self.bucket_name}/{path}"
        self._store[full_path] = (data, metadata)
        logger.info("Footage uploaded to S3", path=full_path, size=len(data))
        return full_path

    async def download(self, path: str) -> bytes:
        """Download footage from S3 (simulated)."""
        full_path = path if path.startswith("s3://") else f"s3://{self.bucket_name}/{path}"
        if full_path not in self._store:
            raise FileNotFoundError(f"Footage not found: {full_path}")
        return self._store[full_path][0]

    async def delete(self, path: str) -> bool:
        """Delete footage from S3 (simulated)."""
        full_path = path if path.startswith("s3://") else f"s3://{self.bucket_name}/{path}"
        if full_path in self._store:
            del self._store[full_path]
            logger.info("Footage deleted from S3", path=full_path)
            return True
        return False

    async def exists(self, path: str) -> bool:
        """Check if footage exists in S3 (simulated)."""
        full_path = path if path.startswith("s3://") else f"s3://{self.bucket_name}/{path}"
        return full_path in self._store


class AzureBlobStorageBackend(StorageBackend):
    """Azure Blob storage backend (abstraction - no actual Azure integration)."""

    def __init__(self, container_name: str = "dashcam-footage"):
        self.container_name = container_name
        self._store: dict[str, tuple[bytes, Optional[dict]]] = {}

    async def upload(self, path: str, data: bytes, metadata: Optional[dict] = None) -> str:
        """Upload footage to Azure Blob (simulated)."""
        full_path = f"azure://{self.container_name}/{path}"
        self._store[full_path] = (data, metadata)
        logger.info("Footage uploaded to Azure Blob", path=full_path, size=len(data))
        return full_path

    async def download(self, path: str) -> bytes:
        """Download footage from Azure Blob (simulated)."""
        full_path = path if path.startswith("azure://") else f"azure://{self.container_name}/{path}"
        if full_path not in self._store:
            raise FileNotFoundError(f"Footage not found: {full_path}")
        return self._store[full_path][0]

    async def delete(self, path: str) -> bool:
        """Delete footage from Azure Blob (simulated)."""
        full_path = path if path.startswith("azure://") else f"azure://{self.container_name}/{path}"
        if full_path in self._store:
            del self._store[full_path]
            logger.info("Footage deleted from Azure Blob", path=full_path)
            return True
        return False

    async def exists(self, path: str) -> bool:
        """Check if footage exists in Azure Blob (simulated)."""
        full_path = path if path.startswith("azure://") else f"azure://{self.container_name}/{path}"
        return full_path in self._store


def get_storage_backend(provider: str = "s3") -> StorageBackend:
    """Factory function to get the appropriate storage backend."""
    backends = {
        "s3": S3StorageBackend,
        "azure": AzureBlobStorageBackend,
    }
    backend_class = backends.get(provider)
    if not backend_class:
        raise ValueError(f"Unknown storage provider: {provider}. Supported: {list(backends.keys())}")
    return backend_class()
