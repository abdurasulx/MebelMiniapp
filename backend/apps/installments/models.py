from django.conf import settings
from django.db import models

from common.models import BaseModel


class InstallmentContract(BaseModel):
    """Buyurtma bo'yicha nasiya (bo'lib to'lash) shartnomasi. Savdogar — VIDA:
    VIDA firmadan sotib oladi va ustama bilan mijozga nasiyaga sotadi.
    Mijoz telefoni saqlanmaydi (profilidan olinadi)."""

    class Provider(models.TextChoices):
        UZUM = "uzum", "Uzum Nasiya"
        ANOR = "anor", "Anorbank"

    class Status(models.TextChoices):
        IDENTITY_NEEDED = "identity_needed", "Mijoz provayderda tasdiqlanishi kerak"
        IDENTITY_OK = "identity_ok", "Mijoz tasdiqlangan"
        AWAITING_SIGNATURE = "awaiting_signature", "Imzo kutilmoqda"
        MODERATION = "moderation", "Provayder ko'rib chiqmoqda"
        CONFIRMED = "confirmed", "Tasdiqlangan (savdo boshlandi)"
        EXPIRED = "expired", "Imzo muddati tugadi"
        CANCELLED = "cancelled", "Bekor qilindi"
        MANUAL = "manual", "Qo'lda hal qilinadi"

    order = models.OneToOneField("orders.Order", on_delete=models.CASCADE, related_name="installment")
    provider = models.CharField(max_length=10, choices=Provider.choices)
    months = models.PositiveSmallIntegerField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.IDENTITY_NEEDED)

    buyer_id = models.BigIntegerField(null=True, blank=True)
    registration_url = models.URLField(max_length=500, blank=True)

    # Buyurtma vaqtidagi provayder komissiyasi (%): narxga qo'shilgan, keyin stavka o'zgarsa ham eski buyurtma o'zgarmaydi.
    merchant_commission_percent = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    tariff_code = models.CharField(max_length=40, blank=True)
    external_contract_id = models.CharField(max_length=40, blank=True)
    external_order_ref = models.CharField(max_length=40, blank=True)  # bekor qilish uchun
    webview_url = models.URLField(max_length=1000, blank=True)  # faqat mijozga ko'rsatiladi
    act_url = models.URLField(max_length=1000, blank=True)

    # Provayder ustamasi bilan: mijoz provayderga jami qaytaradi va oylik to'lov.
    monthly_amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    total_with_markup = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)

    sign_deadline = models.DateTimeField(null=True, blank=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    last_checked_at = models.DateTimeField(null=True, blank=True)
    # Yaratish so'rovi yuborilgan-u javob yo'qolgan bo'lsa: yetim shartnoma bo'lishi mumkin.
    create_unknown_at = models.DateTimeField(null=True, blank=True)
    note = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ("-created_at",)

    @property
    def is_confirmed(self):
        return self.status == self.Status.CONFIRMED

    def __str__(self):
        return f"{self.provider} {self.months}oy {self.status}"


class FirmPayable(BaseModel):
    """VIDA'ning firmaga to'lov majburiyati: tovar mijozga yetkazilgach
    (buyurtma `completed`) ochiladi, to'lovni admin belgilaydi."""

    class Status(models.TextChoices):
        PENDING = "pending", "To'lanishi kerak"
        PAID = "paid", "To'langan"

    order = models.OneToOneField("orders.Order", on_delete=models.CASCADE, related_name="firm_payable")
    company = models.ForeignKey("companies.Company", on_delete=models.PROTECT, related_name="payables")
    amount = models.DecimalField(max_digits=14, decimal_places=2)  # firma narxi (VIDA ustamasisiz)
    vida_margin = models.DecimalField(max_digits=14, decimal_places=2, default=0)  # VIDA daromadi (hisobot uchun)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    paid_at = models.DateTimeField(null=True, blank=True)
    paid_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    note = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ("-created_at",)


class FakeContract(models.Model):
    """Faqat INSTALLMENT_MODE=fake uchun: soxta provayderdagi shartnoma holati."""

    buyer_id = models.BigIntegerField(null=True)
    ext_order_id = models.CharField(max_length=80, blank=True)
    status = models.IntegerField(default=0)  # Uzum shartnoma holatlari bilan bir xil
    is_signed = models.BooleanField(default=False)
    refuse_cancel = models.BooleanField(default=False)
