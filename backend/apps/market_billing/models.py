"""Vida Market oylik sotuv bo'yicha tarif (docs: VIDA_Market_Tariflar).

Bu bosqichda faqat HISOB-KITOB: pul yechilmaydi, e'lonlar yashirilmaydi (hujjatning o'zi shuni aytadi).
Summalar BUTUN so'mda (BigInteger) — kasrli pul float bilan hisoblanmaydi.
"""

from django.conf import settings
from django.db import models

from common.models import BaseModel


class TariffVersion(BaseModel):
    """Tarif jadvalining versiyasi. Tarixiy hisoblar eski versiyada qoladi."""

    effective_from = models.DateField(unique=True)  # oyning 1-sanasi
    min_fee = models.BigIntegerField(default=50_000)
    trial_days = models.PositiveIntegerField(default=30)
    due_days = models.PositiveIntegerField(default=5)
    note = models.CharField(max_length=255, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ("-effective_from",)


class TariffTier(BaseModel):
    version = models.ForeignKey(TariffVersion, on_delete=models.CASCADE, related_name="tiers")
    upper_limit = models.BigIntegerField()  # shu summagacha (shu summani o'z ichiga oladi)
    total_fee = models.BigIntegerField()  # jami oylik to'lov (minimal qism ichida)

    class Meta:
        ordering = ("upper_limit",)
        unique_together = ("version", "upper_limit")


class MarketInvoice(BaseModel):
    class Status(models.TextChoices):
        TRIAL = "trial", "Sinov davri"
        ZERO = "zero", "Faoliyat yo'q"
        DUE = "due", "To'lovga"
        NEEDS_TARIFF = "needs_tariff", "Tarifni aniqlash kerak"

    company = models.ForeignKey("companies.Company", on_delete=models.CASCADE, related_name="market_invoices")
    period = models.DateField()  # oyning 1-sanasi
    tariff_version = models.ForeignKey(TariffVersion, null=True, on_delete=models.PROTECT, related_name="+")
    status = models.CharField(max_length=14, choices=Status.choices)
    turnover = models.BigIntegerField(default=0)  # tarifga kirgan sof aylanma
    min_part = models.BigIntegerField(default=0)
    extra_part = models.BigIntegerField(default=0)
    total = models.BigIntegerField(default=0)
    active_days = models.PositiveIntegerField(default=0)
    days_in_month = models.PositiveIntegerField(default=30)
    is_partial = models.BooleanField(default=False)
    due_date = models.DateField(null=True, blank=True)
    # Hisobga kirgan satrlar (buyurtma, sana, summa) — "Hisob tafsilotlari" uchun.
    lines = models.JSONField(default=list, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    # Superadmin Click'ni sinash uchun yaratgan SINOV hisobi: haqiqiy oy hisobi, aylanma va tarifga
    # ta'sir qilmaydi. `test_key` bo'sh = haqiqiy hisob (firma+oy bo'yicha yagona), sinovda har safar yangi.
    is_test = models.BooleanField(default=False)
    test_key = models.CharField(max_length=32, blank=True, default="")
    note = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(fields=["company", "period", "test_key"], name="uniq_market_invoice_company_period_key")
        ]


class MarketAdjustment(BaseModel):
    """Qaytarish (aylanmadan ayiriladi). `sale_period` — ASL sotuv oyi: tarif shu oy qoidalari bo'yicha qayta hisoblanadi."""

    company = models.ForeignKey("companies.Company", on_delete=models.CASCADE, related_name="market_adjustments")
    order = models.ForeignKey("orders.Order", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    sale_period = models.DateField()
    amount = models.BigIntegerField()  # musbat: aylanmadan ayiriladi
    reason = models.CharField(max_length=255)
    external_id = models.CharField(max_length=64, null=True, blank=True)  # takroriy qaytarishdan himoya (NULL takrorlanishi mumkin)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        unique_together = ("company", "external_id")


class MarketCredit(BaseModel):
    """Yopilgan oy qaytarish tufayli qayta hisoblanganda tarif farqi (firma balansiga yoziladi)."""

    company = models.ForeignKey("companies.Company", on_delete=models.CASCADE, related_name="market_credits")
    invoice = models.ForeignKey(MarketInvoice, on_delete=models.CASCADE, related_name="credits")
    adjustment = models.OneToOneField(MarketAdjustment, on_delete=models.CASCADE, related_name="credit")
    amount = models.BigIntegerField()  # musbat: firma foydasiga
    reason = models.CharField(max_length=255)


class MarketPayment(BaseModel):
    """Click Shop API orqali to'lov urinishi. `id` — Click'ga `merchant_prepare_id` sifatida beriladi."""

    class Status(models.TextChoices):
        PREPARED = "prepared", "Tayyorlandi"
        PAID = "paid", "To'landi"
        CANCELLED = "cancelled", "Bekor qilindi"

    # Click'ga beriladigan butun ID (merchant_prepare_id / merchant_confirm_id)
    # Butun son ID (UUID emas): service qatlamida max+1 bilan beriladi, unique — to'qnashuvda qayta urinadi.
    seq = models.PositiveBigIntegerField(unique=True)
    invoice = models.ForeignKey(MarketInvoice, on_delete=models.PROTECT, related_name="payments")
    company = models.ForeignKey("companies.Company", on_delete=models.PROTECT, related_name="market_payments")
    amount = models.BigIntegerField()  # so'm
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PREPARED)
    click_trans_id = models.BigIntegerField(unique=True)
    click_paydoc_id = models.BigIntegerField(null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
