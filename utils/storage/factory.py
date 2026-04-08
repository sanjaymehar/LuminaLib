from utils.config import Settings
from utils.storage.base import ObjectStorage
from utils.storage.local import LocalObjectStorage
from utils.storage.minio import MinioObjectStorage
from utils.storage.s3 import S3ObjectStorage


def create_storage_backend(settings: Settings) -> ObjectStorage:
    """
    Factory: build the configured storage implementation.
    Set `STORAGE_BACKEND` to `local`, `minio`, or `s3`.
    """
    name = settings.storage_backend.strip().lower()
    if name == "local":
        return LocalObjectStorage(settings)
    if name == "minio":
        return MinioObjectStorage(settings)
    if name in ("s3", "aws", "aws_s3"):
        return S3ObjectStorage(settings)
    raise ValueError(
        f"Unknown storage_backend {settings.storage_backend!r}; "
        "expected local, minio, or s3",
    )
