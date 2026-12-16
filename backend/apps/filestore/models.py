import base64
import hashlib

from django.conf import settings
from django.db import models

from common.models import BaseModel


def _fernet():
    from cryptography.fernet import Fernet

    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(("filestore:" + settings.SECRET_KEY).encode()).digest()))


class StorageTarget(BaseModel):
    """S3-mos bulut ombori (Cloudflare R2). `is_active` bo'lmasa fayllar server diskida."""

    endpoint = models.URLField(max_length=300)
    bucket = models.CharField(max_length=100)
    access_key = models.CharField(max_length=200)
    secret_encrypted = models.TextField()  # SECRET_KEY'dan olingan kalit bilan shifrlangan
    public_url = models.URLField(max_length=300, blank=True)
    is_active = models.BooleanField(default=False)

    class Meta:
        ordering = ("-created_at",)

    def set_secret(self, value: str):
        self.secret_encrypted = _fernet().encrypt(value.encode()).decode()

    def secret(self) -> str:
        return _fernet().decrypt(self.secret_encrypted.encode()).decode()


class StorageMigration(BaseModel):
    class Status(models.TextChoices):
        PENDING = "pending", "Navbatda"
        RUNNING = "running", "Ko'chirilmoqda"
        DONE = "done", "Tugadi"
        FAILED = "failed", "Xatolik"

    ACTIVE = (Status.PENDING, Status.RUNNING)

    target = models.ForeignKey(StorageTarget, on_delete=models.CASCADE, related_name="migrations")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    total = models.PositiveIntegerField(default=0)
    done = models.PositiveIntegerField(default=0)
    failed = models.PositiveIntegerField(default=0)
    bytes_copied = models.BigIntegerField(default=0)
    error = models.TextField(blank=True)

    class Meta:
        ordering = ("-created_at",)
