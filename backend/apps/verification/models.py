import uuid

from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.db import models

from common.models import BaseModel


def private_storage():
    """Hujjatlar HECH QACHON ommaviy URL bilan berilmaydi: alohida papka,
    `base_url` yo'q. Faqat huquq tekshiriladigan yuklab olish endpointi orqali."""
    return FileSystemStorage(location=settings.PRIVATE_MEDIA_ROOT, base_url=None)


def document_path(instance, filename):
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "bin"
    return f"verification/{instance.application_id}/{uuid.uuid4().hex}.{ext}"


class VerificationApplication(BaseModel):
    """Firmaning "Verified" belgisi uchun arizasi: firma egasi hujjat yuboradi,
    platforma administratori qabul qiladi yoki rad etadi (docs/VIDA_Verified)."""

    class Kind(models.TextChoices):
        YTT = "ytt", "YaTT"
        MCHJ = "mchj", "MChJ"

    class Status(models.TextChoices):
        SUBMITTED = "submitted", "Tekshirilmoqda"
        APPROVED = "approved", "Tasdiqlangan"
        REJECTED = "rejected", "Rad etilgan"
        REVOKED = "revoked", "Tasdiq bekor qilingan"

    company = models.ForeignKey("companies.Company", on_delete=models.CASCADE, related_name="verification_applications")
    applicant = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    kind = models.CharField(max_length=4, choices=Kind.choices)
    legal_name = models.CharField(max_length=255)         # YaTT: tadbirkor F.I.Sh., MChJ: to'liq yuridik nom
    identifier = models.CharField(max_length=32)          # STIR / JSHSHIR (ommaviy API'ga chiqmaydi)
    representative_name = models.CharField(max_length=255, blank=True)  # MChJ vakili
    consent = models.BooleanField(default=False)          # ma'lumotlardan foydalanishga rozilik va vakolat tasdig'i
    version = models.PositiveIntegerField(default=1)      # firma bo'yicha ketma-ket
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.SUBMITTED)
    submitted_at = models.DateTimeField(auto_now_add=True)
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    reason = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ("-submitted_at",)
        unique_together = ("company", "version")

    def __str__(self):
        return f"{self.company_id} v{self.version} {self.status}"


class VerificationDocument(BaseModel):
    class DocType(models.TextChoices):
        CERTIFICATE = "certificate", "Guvohnoma"
        AUTHORITY = "authority", "Vakolat hujjati"
        OTHER = "other", "Boshqa"

    application = models.ForeignKey(VerificationApplication, on_delete=models.CASCADE, related_name="documents")
    doc_type = models.CharField(max_length=12, choices=DocType.choices, default=DocType.CERTIFICATE)
    file = models.FileField(upload_to=document_path, storage=private_storage, max_length=300)
    original_name = models.CharField(max_length=200)
    content_type = models.CharField(max_length=60)
    size = models.PositiveIntegerField()


class VerificationEvent(BaseModel):
    """Audit: kim, qachon, nima qildi. Fayl mazmuni va identifikator logga YOZILMAYDI."""

    application = models.ForeignKey(VerificationApplication, on_delete=models.CASCADE, related_name="events")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    action = models.CharField(max_length=30)
    old_status = models.CharField(max_length=10, blank=True)
    new_status = models.CharField(max_length=10, blank=True)
    reason = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ("created_at",)
