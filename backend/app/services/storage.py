from functools import lru_cache
from pathlib import Path

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.config import settings


class StorageNotConfigured(RuntimeError):
    pass


@lru_cache(maxsize=1)
def _client():
    if not settings.s3_bucket or not settings.s3_access_key_id or not settings.s3_secret_access_key:
        raise StorageNotConfigured("Private S3-compatible storage is not configured.")
    return boto3.client(
        "s3",
        endpoint_url=settings.s3_endpoint_url or None,
        region_name=settings.s3_region,
        aws_access_key_id=settings.s3_access_key_id,
        aws_secret_access_key=settings.s3_secret_access_key,
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    )


def create_upload_form(storage_key: str, content_type: str, max_bytes: int):
    client = _client()
    return client.generate_presigned_post(
        settings.s3_bucket,
        storage_key,
        Fields={"Content-Type": content_type},
        Conditions=[
            {"Content-Type": content_type},
            ["content-length-range", 1, max_bytes],
        ],
        ExpiresIn=settings.s3_presign_expiry_seconds,
    )


def verify_upload(storage_key: str, expected_type: str, maximum_bytes: int) -> int:
    try:
        head = _client().head_object(Bucket=settings.s3_bucket, Key=storage_key)
    except (BotoCoreError, ClientError) as error:
        raise ValueError("Uploaded object could not be verified in private storage.") from error
    size = int(head.get("ContentLength", 0))
    if size <= 0 or size > maximum_bytes:
        raise ValueError("Uploaded file is empty or exceeds the configured upload limit.")
    if head.get("ContentType") != expected_type:
        raise ValueError("Uploaded file content type does not match the authorized upload.")
    return size


def create_download_url(storage_key: str) -> str:
    return _client().generate_presigned_url(
        "get_object",
        Params={"Bucket": settings.s3_bucket, "Key": storage_key},
        ExpiresIn=settings.s3_presign_expiry_seconds,
    )


def delete_object(storage_key: str) -> None:
    _client().delete_object(Bucket=settings.s3_bucket, Key=storage_key)


def read_prefix(storage_key: str, length: int) -> bytes:
    response = _client().get_object(
        Bucket=settings.s3_bucket,
        Key=storage_key,
        Range=f"bytes=0-{max(0, length - 1)}",
    )
    try:
        return response["Body"].read(length)
    finally:
        response["Body"].close()


def download_object(storage_key: str, destination: str) -> None:
    path = Path(destination).resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    response = _client().get_object(Bucket=settings.s3_bucket, Key=storage_key)
    try:
        with path.open("wb") as target:
            for chunk in response["Body"].iter_chunks(chunk_size=1024 * 1024):
                if chunk:
                    target.write(chunk)
    except Exception:
        path.unlink(missing_ok=True)
        raise
    finally:
        response["Body"].close()
