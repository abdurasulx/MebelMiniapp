"""VIDA AR Studio PRO — MUSTAQIL obuna tizimi (VIDA ERP tarifi, Verified va sotuvchi
rollaridan bog'liq emas: obunani istalgan foydalanuvchi — mijoz, usta, dizayner — oladi).

Arxitektura keyingi Apple In-App Purchase / Google Play Billing uchun tayyor:
`ARPlan.apple_product_id/google_product_id`, `ARSubscription.provider/external_id`
(provider+external_id bo'yicha yagona — webhook/verify idempotent) va `billing.py`.
Birinchi bosqichda obunani faqat superadmin qo'lda (provider="manual"/"promo") beradi.
"""

from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone

from common.models import BaseModel


class ARPlan(BaseModel):
    class Period(models.TextChoices):
        MONTH = "month", "Oylik"
        YEAR = "year", "Yillik"

    code = models.SlugField(max_length=40, unique=True)
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    billing_period = models.CharField(max_length=5, choices=Period.choices, default=Period.MONTH)
    # Narx BUTUN so'mda (kasrli pul float bilan hisoblanmaydi). Boshlang'ich narx tasdiqlanmagan —
    # superadmin belgilaydi.
    price = models.BigIntegerField(default=0)
    currency = models.CharField(max_length=3, default="UZS")
    discount_percent = models.PositiveSmallIntegerField(default=0, validators=[MaxValueValidator(90)])
    discount_ends_at = models.DateTimeField(null=True, blank=True)
    # Funksiya kalitlari (masalan "tile", "wallpaper", "grout", "projects", "estimate") va chegaralar
    # (masalan {"projects": 50, "ai_minutes_month": 120}). Mijoz ilovalari faqat shu kalitlarga qarab
    # PRO vositalarini ko'rsatadi.
    features = models.JSONField(default=list, blank=True)
    limits = models.JSONField(default=dict, blank=True)
    # Do'kon mahsulot identifikatorlari (keyingi bosqich: IAP / Play Billing)
    apple_product_id = models.CharField(max_length=120, blank=True)
    google_product_id = models.CharField(max_length=120, blank=True)
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ("sort_order", "price")

    def __str__(self):
        return self.name

    @property
    def discount_active(self) -> bool:
        if not self.discount_percent:
            return False
        return self.discount_ends_at is None or self.discount_ends_at > timezone.now()

    @property
    def effective_price(self) -> int:
        if not self.discount_active:
            return int(self.price)
        return int((Decimal(self.price) * (100 - self.discount_percent) / 100).quantize(Decimal("1")))


class ARSubscription(BaseModel):
    class Provider(models.TextChoices):
        MANUAL = "manual", "Superadmin (qo'lda)"
        PROMO = "promo", "Promo / bepul davr"
        APPLE = "apple", "Apple In-App Purchase"
        GOOGLE = "google", "Google Play Billing"

    class Status(models.TextChoices):
        ACTIVE = "active", "Faol"
        CANCELED = "canceled", "Bekor qilingan (muddat oxirigacha)"
        REVOKED = "revoked", "Qaytarilgan / bekor"
        EXPIRED = "expired", "Muddati tugagan"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="ar_subscriptions")
    plan = models.ForeignKey(ARPlan, null=True, blank=True, on_delete=models.PROTECT, related_name="subscriptions")
    provider = models.CharField(max_length=10, choices=Provider.choices, default=Provider.MANUAL)
    external_id = models.CharField(max_length=200, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE)
    starts_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField()
    auto_renew = models.BooleanField(default=False)
    is_free = models.BooleanField(default=False)  # superadmin bergan bepul davr
    granted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    note = models.CharField(max_length=255, blank=True)
    canceled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(
                fields=("provider", "external_id"),
                condition=~Q(external_id=""),
                name="ar_sub_unique_provider_external",
            )
        ]
        indexes = [models.Index(fields=("user", "status", "expires_at"))]

    def __str__(self):
        return f"{self.user_id} {self.status} -> {self.expires_at:%Y-%m-%d}"

    def is_current(self, now=None) -> bool:
        now = now or timezone.now()
        # `canceled` — avto-yangilanish o'chirilgan, lekin to'langan muddat oxirigacha PRO ishlaydi.
        return (
            self.status in (self.Status.ACTIVE, self.Status.CANCELED)
            and self.starts_at <= now < self.expires_at
        )


class ARMaterial(BaseModel):
    """Ruxsat etilgan material katalogi (faqat PRO). Fizik o'lchamlar mm da."""

    class Kind(models.TextChoices):
        TILE = "tile", "Plitka"
        WALLPAPER = "wallpaper", "Oboy"
        LAMINATE = "laminate", "Laminat"
        PARQUET = "parquet", "Parket"
        PAINT = "paint", "Bo'yoq"
        PANEL = "decorative_panel", "Dekorativ panel"

    class Match(models.TextChoices):
        NONE = "", "—"
        STRAIGHT = "straight", "Straight match"
        OFFSET = "offset", "Offset match"
        FREE = "free", "Free match"

    kind = models.CharField(max_length=20, choices=Kind.choices)
    name = models.CharField(max_length=150)
    brand = models.CharField(max_length=100, blank=True)
    sku = models.CharField(max_length=60, blank=True)
    # Qayerdan: "test" — sinov katalogi (umumiy o'lchamlar, protsedurali tekstura); "market" — VIDA Market mahsuloti;
    # "catalog" — superadmin qo'shgan haqiqiy material.
    source = models.CharField(max_length=20, default="test")
    # Protsedurali ko'rinish (tekstura fayli yo'q paytda ikkala platforma bir xil chizadi):
    # {"pattern": "marble|wood|concrete|solid|brick|geometric|stripes|damask|diamond|clouds|leaves|speckle",
    #  "base": "#RRGGBB", "accent": "#RRGGBB", "seed": 1, "scale": 1.0}. Haqiqiy `texture_urls` bo'lsa ustuvor.
    style = models.JSONField(default=dict, blank=True)
    product = models.ForeignKey("products.Product", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    width_mm = models.PositiveIntegerField(default=0)
    height_mm = models.PositiveIntegerField(default=0)  # plitka uzunligi / taxta uzunligi
    roll_length_mm = models.PositiveIntegerField(default=0)
    pattern_repeat_mm = models.PositiveIntegerField(default=0)
    pattern_offset_mm = models.PositiveIntegerField(default=0)
    match_type = models.CharField(max_length=10, choices=Match.choices, blank=True, default="")
    grout_default_mm = models.PositiveSmallIntegerField(default=2)
    texture_urls = models.JSONField(default=dict, blank=True)  # {"base_color": url, "normal": url, "roughness": url}
    finish = models.CharField(max_length=20, blank=True)  # mat / glossy
    pack_qty = models.PositiveIntegerField(default=1)
    price_unit = models.BigIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("kind", "name")

    def __str__(self):
        return self.name


class ARSession(BaseModel):
    """AR Studio PRO sessiyasi (hisob: kadrlar, GPU vaqti). Server har kadrni render QILMAYDI — faqat yordamchi
    segmentatsiya/depth uchun tanlangan keyframe'lar (rozilik bilan, saqlanmaydi)."""

    class Status(models.TextChoices):
        ACTIVE = "active", "Faol"
        ENDED = "ended", "Tugagan"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="ar_sessions")
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.ACTIVE)
    started_at = models.DateTimeField(default=timezone.now)
    ended_at = models.DateTimeField(null=True, blank=True)
    frames = models.PositiveIntegerField(default=0)
    gpu_ms = models.PositiveBigIntegerField(default=0)

    class Meta:
        ordering = ("-started_at",)


class ARProject(BaseModel):
    """Saqlangan AR Studio loyihasi (plitka/oboy sozlamalari + smeta snapshot'i). Faqat egasi ko'radi.
    `data` — mijoz sozlamalari (material, o'lchamlar, teshiklar, yuza poligoni mm da); `estimate` — hisob natijasi snapshot'i.
    Server hisoblamaydi: engine mijozda (ikkala platformada bir xil), server faqat saqlaydi va hajmini cheklaydi."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="ar_projects")
    name = models.CharField(max_length=120)
    kind = models.CharField(max_length=20, default="tile")  # tile | wallpaper
    material = models.ForeignKey(ARMaterial, null=True, blank=True, on_delete=models.SET_NULL, related_name="projects")
    data = models.JSONField(default=dict)
    estimate = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ("-updated_at",)
