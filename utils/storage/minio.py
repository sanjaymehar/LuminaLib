import aioboto3
from botocore.exceptions import ClientError

from utils.config import Settings
from utils.storage.base import ObjectStorage


class MinioObjectStorage(ObjectStorage):
    """S3-compatible storage (MinIO)."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._session = aioboto3.Session()

    def _client_kwargs(self) -> dict:
        return {
            "endpoint_url": self._settings.minio_endpoint_url,
            "aws_access_key_id": self._settings.minio_access_key,
            "aws_secret_access_key": self._settings.minio_secret_key,
            "region_name": self._settings.minio_region,
        }

    async def ensure_bucket(self) -> None:
        async with self._session.client("s3", **self._client_kwargs()) as client:
            try:
                await client.head_bucket(Bucket=self._settings.minio_bucket)
            except ClientError:
                await client.create_bucket(Bucket=self._settings.minio_bucket)

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        async with self._session.client("s3", **self._client_kwargs()) as client:
            await client.put_object(
                Bucket=self._settings.minio_bucket,
                Key=key,
                Body=data,
                ContentType=content_type,
            )

    async def get(self, key: str) -> bytes:
        async with self._session.client("s3", **self._client_kwargs()) as client:
            resp = await client.get_object(Bucket=self._settings.minio_bucket, Key=key)
            body = await resp["Body"].read()
            return body

    async def delete(self, key: str) -> None:
        async with self._session.client("s3", **self._client_kwargs()) as client:
            await client.delete_object(Bucket=self._settings.minio_bucket, Key=key)

    async def exists(self, key: str) -> bool:
        async with self._session.client("s3", **self._client_kwargs()) as client:
            try:
                await client.head_object(Bucket=self._settings.minio_bucket, Key=key)
                return True
            except ClientError:
                return False
