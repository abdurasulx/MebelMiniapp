"""Fayl saqlash: Cloudflare R2 (env sozlangan bo'lsa), aks holda maxfiy lokal papka.

Ikkala holatda ham tashqariga faqat muddati cheklangan (signed) havolalar
beriladi; GPU worker'ga hech qanday saqlash kaliti yuborilmaydi.
"""
import io
from pathlib import Path

from django.conf import settings
from django.core import signing
from django.urls import reverse

from apps.filestore import locations
from apps.filestore.backends import Local

SALT = "ai3d.blob"
URL_TTL = 2 * 3600


def uses_r2() -> bool:
    return locations.ai3d().kind == "s3"


def local_path(key: str) -> Path:
    return Local([("ai3d/", settings.AI3D_LOCAL_DIR)]).path(key)


def put(key: str, data: bytes, content_type: str):
    locations.ai3d().upload(key, io.BytesIO(data))


def get(key: str) -> bytes:
    buf = io.BytesIO()
    locations.ai3d().download(key, buf)
    return buf.getvalue()


def exists(key: str) -> bool:
    return locations.ai3d().size(key) is not None


def delete(key: str):
    locations.ai3d().delete(key)


def signed_url(key: str, method: str = "get") -> str:
    store = locations.ai3d()
    if store.kind == "s3":
        return store.url(key, method, URL_TTL)
    token = signing.dumps({"k": key, "m": method}, salt=SALT, compress=True)
    return settings.BACKEND_URL.rstrip("/") + reverse("ai3d-blob", args=[token])
