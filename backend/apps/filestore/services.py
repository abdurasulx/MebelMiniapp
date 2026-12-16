"""Hamma faylni yangi omborga nusxalash va saytni unga o'tkazish. Manba o'chirilmaydi."""
import logging
import subprocess
import sys
import tempfile
import time
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from . import locations
from .models import StorageMigration, StorageTarget

log = logging.getLogger("filestore")

GIVE_UP_AFTER = 20

STALE_AFTER = timedelta(minutes=15)   # shuncha vaqt jim turgan ko'chirish o'lgan hisoblanadi


def running_migration():
    job = StorageMigration.objects.filter(status__in=StorageMigration.ACTIVE).first()
    if job and timezone.now() - job.updated_at > STALE_AFTER:
        job.status, job.error = StorageMigration.Status.FAILED, "Jarayon to'xtab qolgan. Qaytadan boshlang."
        job.save()
        return None
    return job


def check_target(store) -> list[str]:
    """Yozish, o'qish va o'chirishni sinaydi. Ogohlantirishlar ro'yxatini qaytaradi."""
    key = "_vida-check.txt"
    with tempfile.TemporaryFile() as tmp:
        tmp.write(b"vida")
        tmp.seek(0)
        store.upload(key, tmp)
    with tempfile.TemporaryFile() as tmp:
        store.download(key, tmp)
        tmp.seek(0)
        if tmp.read() != b"vida":
            raise ValueError("Ombordan o'qilgan ma'lumot mos kelmadi")
    store.delete(key)
    try:
        store.allow_browsers()
    except Exception:  # noqa: BLE001 — obyekt-darajadagi token CORS'ni o'zgartira olmaydi
        return ["CORS qo'yilmadi: R2 → bucket → Settings → CORS'da GET va HEAD uchun \"*\" ga ruxsat bering, "
                "aks holda saytda 3D ko'rinish ochilmaydi."]
    return []


def _copy_pass(job, target) -> int:
    """Targetda yo'q (yoki hajmi boshqa) fayllarni nusxalaydi. Xatolar sonini qaytaradi."""
    items, seen = [], set()
    for source in locations.current_sources():
        if source.kind == "s3" and source.same_place(target):
            continue
        for key, size in source.keys():
            if key not in seen:
                seen.add(key)
                items.append((source, key, size))
    job.total, job.done, job.failed, errors = len(items), 0, 0, []
    saved, in_a_row = 0.0, 0
    for source, key, size in items:
        try:
            if target.size(key) != size:
                with tempfile.SpooledTemporaryFile(max_size=8 * 1024 * 1024) as tmp:
                    source.download(key, tmp)
                    tmp.seek(0)
                    target.upload(key, tmp)
                job.bytes_copied += size
            job.done += 1
            in_a_row = 0
        except Exception as e:  # noqa: BLE001 — bitta fayl qolganlarini to'xtatmasin
            log.warning("copy %s failed", key, exc_info=True)
            job.failed += 1
            errors.append(f"{key}: {type(e).__name__}")
            in_a_row += 1
            if in_a_row >= GIVE_UP_AFTER:        # ombor ishlamayapti: minglab faylni kutib o'tirmaymiz
                errors.insert(0, "Ketma-ket xatolar: ko'chirish to'xtatildi.")
                break
        if time.monotonic() - saved > 1:
            job.save()
            saved = time.monotonic()
    job.error = "\n".join(errors[:10])
    job.save()
    return job.failed


def run(job: StorageMigration, settle_seconds: float = locations.CACHE_SECONDS + 2):
    job.status, job.error = StorageMigration.Status.RUNNING, ""
    job.save()
    try:
        target = locations.from_target(job.target)
        locations.reset_cache()
        failed = _copy_pass(job, target) or _copy_pass(job, target)   # 2-o'tish: shu orada qo'shilganlari
        if failed:
            job.status = StorageMigration.Status.FAILED
            job.save()
            return
        old_sources = locations.current_sources()
        with transaction.atomic():
            StorageTarget.objects.filter(is_active=True).update(is_active=False)
            StorageTarget.objects.filter(pk=job.target_id).update(is_active=True)
        locations.reset_cache()
        time.sleep(settle_seconds)          # boshqa jarayonlar yangi joyga o'tsin
        for source in old_sources:          # o'tish paytida eski joyga tushgan fayllar
            for key, size in source.keys():
                if target.size(key) is None:
                    with tempfile.SpooledTemporaryFile(max_size=8 * 1024 * 1024) as tmp:
                        source.download(key, tmp)
                        tmp.seek(0)
                        target.upload(key, tmp)
                    job.total += 1
                    job.done += 1
                    job.bytes_copied += size
        job.status = StorageMigration.Status.DONE
    except Exception as e:  # noqa: BLE001
        log.exception("migration %s", job.pk)
        job.status, job.error = StorageMigration.Status.FAILED, f"{type(e).__name__}: {e}"[:500]
    job.save()


def start_process(job: StorageMigration):
    """Uzoq ish so'rovdan tashqarida bajariladi (process_model3d kabi)."""
    log_dir = Path(settings.BASE_DIR) / "logs"
    try:
        log_dir.mkdir(exist_ok=True)
        out = open(log_dir / "migrate_storage.log", "ab")  # noqa: SIM115
    except OSError:
        out = subprocess.DEVNULL
    subprocess.Popen([sys.executable, str(Path(settings.BASE_DIR) / "manage.py"), "migrate_storage", str(job.pk)],
                     stdout=out, stderr=out, start_new_session=True)
