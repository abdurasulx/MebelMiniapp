from django.conf import settings
from django.db import models

from common.models import BaseModel

# 7 majburiy rakurs (GPU worker shartnomasi bilan bir xil nomlar)
VIEWS = ("front", "back", "left", "right", "top", "front_left_45", "front_right_45")


class Generation(BaseModel):
    """Rasmlardan 3D model yasash topshirig'i (RunPod Serverless'da bajariladi)."""

    class Status(models.TextChoices):
        QUEUED = "queued", "Navbatda"
        IN_PROGRESS = "in_progress", "Ishlanmoqda"
        COMPLETED = "completed", "Tayyor"
        FAILED = "failed", "Xatolik"

    ACTIVE = (Status.QUEUED, Status.IN_PROGRESS)
    OUTPUTS = ("glb", "lod1", "lod2", "thumbnail")

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="ai3d_generations")
    company = models.ForeignKey("companies.Company", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    product = models.ForeignKey("products.Product", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    variant = models.ForeignKey("products.Variant", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    name = models.CharField(max_length=200)
    # mijoz yuboradigan kalit: bir so'rov ikki marta GPU ishi boshlamasin
    client_request_id = models.CharField(max_length=64, blank=True)

    width_cm = models.DecimalField(max_digits=6, decimal_places=1)
    height_cm = models.DecimalField(max_digits=6, decimal_places=1)
    depth_cm = models.DecimalField(max_digits=6, decimal_places=1)
    quality = models.CharField(max_length=10, default="high")

    status = models.CharField(max_length=20, choices=Status.choices, default=Status.QUEUED)
    progress = models.PositiveSmallIntegerField(default=0)
    stage = models.CharField(max_length=20, blank=True)
    error = models.CharField(max_length=500, blank=True)
    runpod_job_id = models.CharField(max_length=100, blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    submitted_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    gpu_seconds = models.FloatField(default=0)
    cost_usd = models.DecimalField(max_digits=8, decimal_places=4, default=0)  # taxminiy, barcha urinishlar
    result = models.JSONField(default=dict, blank=True)  # worker qaytargan: uchburchaklar, hajm

    class Meta:
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(
                fields=("user", "client_request_id"),
                condition=~models.Q(client_request_id=""),
                name="ai3d_unique_client_request",
            )
        ]
        indexes = [models.Index(fields=("user", "status"))]

    def key(self, name: str) -> str:
        """Fayl kaliti (R2 obyekti yoki lokal papka ichidagi yo'l)."""
        if name in VIEWS:
            return f"ai3d/{self.id}/input/{name}.jpg"
        return f"ai3d/{self.id}/output/{name}.{'png' if name == 'thumbnail' else 'glb'}"


class Warmup(BaseModel):
    """Super admin "Yoqish" tugmasi: GPU worker'ni oldindan uyg'otadigan bo'sh
    topshiriq. Worker undan keyin RunPod idle timeout davomida yoniq turadi."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    runpod_job_id = models.CharField(max_length=100)
    ready_at = models.DateTimeField(null=True, blank=True)     # worker uyg'ongan payt
    finished_at = models.DateTimeField(null=True, blank=True)  # topshiriq tugagan (xato ham)
    error = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ("-created_at",)
