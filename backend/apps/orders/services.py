"""Buyurtma holati bilan bog'liq umumiy servislar.

`responded_at` va "ombordan sotildi" amali bir joyda — views.py va workflow
shu yerdan foydalanadi, shunda qoidalar oqimlar bo'yicha farqlanib ketmaydi.
"""

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from .models import Order


def stamp_company_response(order, previous_status):
    """Firma (yoki platforma admini) NEW buyurtmaga birinchi marta javob
    bergan paytni `order.responded_at`ga yozadi (saqlamaydi). True qaytarsa,
    chaqiruvchi "responded_at"ni update_fields'ga qo'shishi kerak.

    - faqat NEW'dan chiqishda va faqat BIR marta yoziladi;
    - mijozning o'zi bekor qilishi javob emas — chaqiruvchi uni chaqirmaydi;
    - eski (tarixi noma'lum) buyurtmalarga taxminiy vaqt YOZILMAYDI.
    """
    if previous_status != Order.Status.NEW or order.responded_at is not None:
        return False
    order.responded_at = timezone.now()
    return True


@transaction.atomic
def sell_order_from_stock(order, user):
    """"Ombordan sotildi": bitta tranzaksiyada firma javobi (responded_at),
    FIFO chiqim, READY holati va audit yozuvi. Yetarli tayyor mahsulot
    bo'lmasa hech narsa o'zgarmaydi (ValidationError). Takroriy chaqiruv
    (buyurtma allaqachon READY) qayta chiqim qilmaydi."""
    from apps.custom_orders.models import AuditEntityType, AuditLogEntry
    from apps.inventory.services import fulfill_order_from_stock

    # Parallel bosishdan himoya: qatorni qulflab, holatni qayta o'qiymiz.
    order = Order.objects.select_for_update().get(pk=order.pk)
    if order.order_type != Order.OrderType.READY_PRODUCT:
        raise ValidationError("Bu amal faqat tayyor mahsulot buyurtmalari uchun")
    if order.status not in (Order.Status.NEW, Order.Status.ACCEPTED):
        raise ValidationError(
            f"'{order.get_status_display()}' holatidagi buyurtmani ombordan sotilgan deb bo'lmaydi"
        )

    from apps.installments.services import sale_released

    if not sale_released(order):
        raise ValidationError("Nasiya shartnomasi hali tasdiqlanmagan: ombordan sotib bo'lmaydi")
    previous = order.status
    fulfill_order_from_stock(order, user)
    update_fields = ["status", "updated_at"]
    if stamp_company_response(order, previous):
        update_fields.append("responded_at")
    order.status = Order.Status.READY
    order.save(update_fields=update_fields)
    AuditLogEntry.objects.create(
        entity_type=AuditEntityType.ORDER_STATUS,
        entity_id=order.id,
        action="sold_from_stock",
        changed_by=user,
        old_value={"status": previous},
        new_value={"status": order.status, "responded_at": order.responded_at.isoformat() if order.responded_at else None},
    )
    from apps.deliveries.services import ensure_delivery_for_order

    ensure_delivery_for_order(order)
    return order
