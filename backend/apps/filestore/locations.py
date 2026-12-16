"""Hozir fayllar qayerda: bazadagi faol ombor, bo'lmasa server diski."""
import logging
import time

from django.conf import settings

from .backends import S3, Local

log = logging.getLogger("filestore")

CACHE_SECONDS = 5          # boshqa jarayonlar (uvicorn worker'lari) shu vaqt ichida o'tadi
_cache = {"at": 0.0, "value": None}


def reset_cache():
    _cache["at"] = 0.0


def from_target(target) -> S3:
    return S3(target.endpoint, target.access_key, target.secret(), target.bucket, target.public_url)


def active_cloud():
    """Faol bulut ombori yoki None."""
    if time.monotonic() - _cache["at"] > CACHE_SECONDS:
        from .models import StorageTarget

        try:
            target = StorageTarget.objects.filter(is_active=True, is_deleted=False).first()
            _cache["value"] = from_target(target) if target else None
            _cache["at"] = time.monotonic()
        except Exception:  # noqa: BLE001 — migratsiyadan oldin jadval yo'q bo'lishi mumkin
            log.warning("storage config unavailable", exc_info=True)
            return _cache["value"]
    return _cache["value"]


def env_r2():
    """Faqat AI 3D uchun .env orqali berilgan eski R2 sozlamasi."""
    if settings.R2_ACCOUNT_ID and settings.R2_ACCESS_KEY_ID and settings.R2_SECRET_ACCESS_KEY and settings.R2_BUCKET:
        return S3(f"https://{settings.R2_ACCOUNT_ID}.r2.cloudflarestorage.com",
                  settings.R2_ACCESS_KEY_ID, settings.R2_SECRET_ACCESS_KEY, settings.R2_BUCKET)
    return None


def media():
    """Sayt fayllari (rasmlar, 3D modellar) turadigan joy."""
    return active_cloud() or Local([("", settings.MEDIA_ROOT)])


def ai3d():
    """AI 3D oraliq fayllari (`ai3d/...` kalitlari): tashqariga faqat signed havola bilan."""
    return active_cloud() or env_r2() or Local([("ai3d/", settings.AI3D_LOCAL_DIR)])


def current_sources():
    """Ko'chirishda o'qiladigan joylar."""
    cloud = active_cloud()
    if cloud:
        return [cloud]
    sources = [Local([("ai3d/", settings.AI3D_LOCAL_DIR), ("", settings.MEDIA_ROOT)])]
    if env_r2():
        sources.append(env_r2())
    return sources
