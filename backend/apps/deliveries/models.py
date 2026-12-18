from django.conf import settings
from django.db import models

from common.models import BaseModel


class Delivery(BaseModel):
    """Buyurtmani yetkazish topshirig'i (bitta urinish). Order.Status'dan
    ALOHIDA yuritiladi; haydovchi amallari buyurtma holatiga faqat ruxsat
    etilgan o'tishlar orqali ta'sir qiladi (qarang services.py).

    Bir buyurtmada bir vaqtda bitta FAOL topshiriq bo'ladi. Muvaffaqiyatsiz
    urinish (`failed`) yopiladi, firma qayta rejalashtirganda yangi urinish
    (`attempt_no + 1`) yaratiladi — tarix saqlanadi, buyurtma orqaga qaytmaydi."""

    class Status(models.TextChoices):
        UNASSIGNED = "unassigned", "Haydovchi biriktirilmagan"
        ASSIGNED = "assigned", "Biriktirildi"
        ACCEPTED = "accepted", "Qabul qilindi"
        PICKED_UP = "picked_up", "Yuk olindi"
        IN_TRANSIT = "in_transit", "Yo'lda"
        ARRIVED = "arrived", "Yetib keldi"
        DELIVERED = "delivered", "Topshirildi"
        FAILED = "failed", "Topshirilmadi"
        CANCELLED = "cancelled", "Bekor qilindi"

    ACTIVE_STATUSES = (
        Status.UNASSIGNED, Status.ASSIGNED, Status.ACCEPTED,
        Status.PICKED_UP, Status.IN_TRANSIT, Status.ARRIVED,
    )

    order = models.ForeignKey("orders.Order", on_delete=models.CASCADE, related_name="deliveries")
    company = models.ForeignKey("companies.Company", on_delete=models.CASCADE, related_name="deliveries")
    courier = models.ForeignKey(
        "companies.Employee", on_delete=models.SET_NULL, null=True, blank=True, related_name="deliveries"
    )
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.UNASSIGNED)
    attempt_no = models.PositiveSmallIntegerField(default=1)
    failure_reason = models.CharField(max_length=255, blank=True)
    assigned_at = models.DateTimeField(null=True, blank=True)
    picked_up_at = models.DateTimeField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    # Haydovchining OXIRGI joylashuvi — faqat "yo'lda" (in_transit) paytida
    # saqlanadi va holat o'zgargach tozalanadi. Tarix (trek) yig'ilmaydi.
    last_latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    last_longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    last_accuracy_m = models.FloatField(null=True, blank=True)
    last_location_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [models.Index(fields=["order", "status"])]

    @property
    def is_active(self):
        return self.status in self.ACTIVE_STATUSES

    def __str__(self):
        return f"Delivery {str(self.id)[:8]} ({self.status})"


class DeliveryEvent(BaseModel):
    """Topshiriq tarixi: har o'tish, kim qilgani, izoh (masalan rad sababi
    yoki mas'ul almashganda yuk kimga topshirilgani)."""

    delivery = models.ForeignKey(Delivery, on_delete=models.CASCADE, related_name="events")
    status = models.CharField(max_length=15, choices=Delivery.Status.choices)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    courier = models.ForeignKey(
        "companies.Employee", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    note = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ("created_at",)
