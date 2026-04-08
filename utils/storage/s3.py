import logging
from typing import Any

import aioboto3
from botocore.exceptions import ClientError

from utils.config import Settings
from utils.storage.base import ObjectStorage

logger = logging.getLogger(__name__)


class S3ObjectStorage(ObjectStorage):
    """AWS S3 (or S3-compatible endpoint via `s3_endpoint_url`, e.g. LocalStack)."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._session = aioboto3.Session()

    def _client_kwargs(self) -> dict[str, Any]:
        kwargs: dict[str, Any] = {"region_name": self._settings.aws_region}
        if self._settings.aws_access_key_id and self._settings.aws_secret_access_key:
            kwargs["aws_access_key_id"] = self._settings.aws_access_key_id
            kwargs["aws_secret_access_key"] = self._settings.aws_secret_access_key
        if self._settings.s3_endpoint_url:
            kwargs["endpoint_url"] = self._settings.s3_endpoint_url
        return kwargs

    async def ensure_bucket(self) -> None:
        bucket = self._settings.aws_bucket
        async with self._session.client("s3", **self._client_kwargs()) as client:
            try:
                await client.head_bucket(Bucket=bucket)
                return
            except ClientError as e:
                code = e.response.get("Error", {}).get("Code", "")
                if code not in ("404", "NoSuchBucket", "NotFound"):
                    logger.warning("Could not verify S3 bucket %s: %s", bucket, e)
                    return
            try:
                region = self._settings.aws_region
                if region == "us-east-1":
                    await client.create_bucket(Bucket=bucket)
                else:
                    await client.create_bucket(
                        Bucket=bucket,
                        CreateBucketConfiguration={"LocationConstraint": region},
                    )
            except ClientError as e:
                logger.warning(
                    "S3 bucket %s may need to be created in the console/IAM: %s",
                    bucket,
                    e,
                )

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        async with self._session.client("s3", **self._client_kwargs()) as client:
            await client.put_object(
                Bucket=self._settings.aws_bucket,
                Key=key,
                Body=data,
                ContentType=content_type,
            )

    async def get(self, key: str) -> bytes:
        async with self._session.client("s3", **self._client_kwargs()) as client:
            resp = await client.get_object(Bucket=self._settings.aws_bucket, Key=key)
            body = await resp["Body"].read()
            return body

    async def delete(self, key: str) -> None:
        async with self._session.client("s3", **self._client_kwargs()) as client:
            await client.delete_object(Bucket=self._settings.aws_bucket, Key=key)

    async def exists(self, key: str) -> bool:
        async with self._session.client("s3", **self._client_kwargs()) as client:
            try:
                await client.head_object(Bucket=self._settings.aws_bucket, Key=key)
                return True
            except ClientError:
                return False
