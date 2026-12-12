"""Fayl saqlash: Cloudflare R2 (env sozlangan bo'lsa), aks holda maxfiy lokal papka.

Ikkala holatda ham tashqariga faqat muddati cheklangan (signed) havolalar
beriladi; GPU worker'ga hech qanday saqlash kaliti yuborilmaydi.
"""
from functools import lru_cache
from pathlib import Path

from django.conf import settings
from django.core import signing
from django.urls import reverse

SALT = "ai3d.blob"
URL_TTL = 2 * 3600


def uses_r2() -> bool:
    return bool(settings.R2_ACCOUNT_ID and settings.R2_ACCESS_KEY_ID
                and settings.R2_SECRET_ACCESS_KEY and settings.R2_BUCKET)


@lru_cache(maxsize=4)
def _client(account: str, key: str, secret: str):
    import boto3
    from botocore.config import Config

    return boto3.client("s3", endpoint_url=f"https://{account}.r2.cloudflarestorage.com",
                        aws_access_key_id=key, aws_secret_access_key=secret, region_name="auto",
                        config=Config(signature_version="s3v4"))


def _r2():
    return _client(settings.R2_ACCOUNT_ID, settings.R2_ACCESS_KEY_ID, settings.R2_SECRET_ACCESS_KEY)


def local_path(key: str) -> Path:
    root = Path(settings.AI3D_LOCAL_DIR).resolve()
    path = (root / key).resolve()
    if root not in path.parents:
        raise ValueError("bad storage key")
    return path


def put(key: str, data: bytes, content_type: str):
    if uses_r2():
        _r2().put_object(Bucket=settings.R2_BUCKET, Key=key, Body=data, ContentType=content_type)
        return
    path = local_path(key)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def get(key: str) -> bytes:
    if uses_r2():
        return _r2().get_object(Bucket=settings.R2_BUCKET, Key=key)["Body"].read()
    return local_path(key).read_bytes()


def exists(key: str) -> bool:
    if not uses_r2():
        return local_path(key).is_file()
    from botocore.exceptions import ClientError

    try:
        _r2().head_object(Bucket=settings.R2_BUCKET, Key=key)
        return True
    except ClientError as e:
        if e.response["Error"]["Code"] in ("404", "NoSuchKey", "NotFound"):
            return False
        raise


def delete(key: str):
    if uses_r2():
        _r2().delete_object(Bucket=settings.R2_BUCKET, Key=key)
    else:
        local_path(key).unlink(missing_ok=True)


def signed_url(key: str, method: str = "get") -> str:
    if uses_r2():
        operation = "put_object" if method == "put" else "get_object"
        return _r2().generate_presigned_url(operation, Params={"Bucket": settings.R2_BUCKET, "Key": key},
                                            ExpiresIn=URL_TTL)
    token = signing.dumps({"k": key, "m": method}, salt=SALT, compress=True)
    return settings.BACKEND_URL.rstrip("/") + reverse("ai3d-blob", args=[token])
