from abc import ABC, abstractmethod


class ObjectStorage(ABC):
    """Replaceable blob storage — local disk, MinIO, AWS S3, etc."""

    @abstractmethod
    async def put(self, key: str, data: bytes, content_type: str) -> None:
        """Store bytes at key."""

    @abstractmethod
    async def get(self, key: str) -> bytes:
        """Read object."""

    @abstractmethod
    async def delete(self, key: str) -> None:
        """Remove object."""

    @abstractmethod
    async def exists(self, key: str) -> bool:
        """Whether key exists."""

    async def ensure_bucket(self) -> None:
        """For object stores that must ensure a bucket exists before use (no-op for local)."""
        return
