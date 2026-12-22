"""Yetkazish topshirig'i servislari: yaratish, haydovchi biriktirish, haydovchi
amallari. Barcha o'tishlar shu yerdan o'tadi (haydovchi ham, firma admini ham)."""

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.notifications.services import (
    notify_delivery_assigned,
    notify_delivery_needs_courier,
    notify_order_status,
)
from apps.orders.models import Order

from .models import Delivery, DeliveryEvent

S = Delivery.Status

# Haydovchi amali -> (qaysi holatlardan, qaysi holatga)
COURIER_ACTIONS = {
    "accept": ({S.ASSIGNED}, S.ACCEPTED),
    "pickup": ({S.ACCEPTED}, S.PICKED_UP),
    "depart": ({S.PICKED_UP}, S.IN_TRANSIT),
    "arrive": ({S.IN_TRANSIT}, S.ARRIVED),
    "deliver": ({S.ARRIVED, S.IN_TRANSIT}, S.DELIVERED),
    "fail": ({S.IN_TRANSIT, S.ARRIVED}, S.FAILED),
    "decline": ({S.ASSIGNED, S.ACCEPTED}, S.UNASSIGNED),
}


def _event(delivery, actor, note=""):
    DeliveryEvent.objects.create(
        delivery=delivery, status=delivery.status, actor=actor, courier=delivery.courier, note=note[:255]
    )


def active_delivery(order):
    return order.deliveries.filter(status__in=Delivery.ACTIVE_STATUSES).first()


def has_destination(order):
    return order.latitude is not None and order.longitude is not None


@transaction.atomic
def ensure_delivery_for_order(order):
    """Buyurtma READY bo'lganda (va yetkazish talab qilinsa) bitta faol
    topshiriq yaratadi. Takroriy chaqiruv yangisini yaratmaydi. Olib ketish
    (`is_pickup`) buyurtmasiga haydovchi topshirig'i ochilmaydi."""
    if order.is_pickup or order.status != Order.Status.READY:
        return None
    order = Order.objects.select_for_update().get(pk=order.pk)
    existing = active_delivery(order)
    if existing:
        return existing
    last = order.deliveries.order_by("-attempt_no").first()
    delivery = Delivery.objects.create(
        order=order, company=order.company, attempt_no=(last.attempt_no + 1) if last else 1
    )
    _event(delivery, None, "Yetkazish topshirig'i ochildi")
    notify_delivery_needs_courier(delivery)
    return delivery


def _check_courier(employee, company):
    if employee is None or employee.company_id != company.id or not employee.is_active or employee.is_deleted:
        raise ValidationError("Bu xodim topilmadi")
    if "haydovchi" not in (employee.positions or []):
        raise ValidationError("Bu xodim yetkazib beruvchi lavozimida emas")


@transaction.atomic
def assign_courier(delivery, employee, actor, handover_note=""):
    """Firma admini haydovchi biriktiradi/almashtiradi. Yuk olingandan keyin
    almashtirilsa, yukni kimga topshirgani (`handover_note`) majburiy."""
    delivery = Delivery.objects.select_for_update().get(pk=delivery.pk)
    if not delivery.is_active:
        raise ValidationError("Bu topshiriq yakunlangan")
    _check_courier(employee, delivery.company)
    cargo_taken = delivery.status in (S.PICKED_UP, S.IN_TRANSIT, S.ARRIVED)
    if cargo_taken and delivery.courier_id and delivery.courier_id != employee.id and not handover_note.strip():
        raise ValidationError("Yuk olingan: yukni kimga topshirilganini yozing")
    if delivery.courier_id != employee.id:
        clear_location(delivery)  # oldingi haydovchining nuqtasi qolmasin
    delivery.courier = employee
    if not cargo_taken:
        delivery.status = S.ASSIGNED
    delivery.assigned_at = timezone.now()
    delivery.save(update_fields=[
        "courier", "status", "assigned_at", "updated_at",
        "last_latitude", "last_longitude", "last_accuracy_m", "last_location_at",
    ])
    _event(delivery, actor, handover_note or "Haydovchi biriktirildi")
    notify_delivery_assigned(delivery)
    return delivery


def can_act(user, delivery):
    """Haydovchining o'zi, firma egasi yoki platforma admini."""
    if user.role == "platform_admin" or delivery.company.owner_id == user.id:
        return True
    return bool(delivery.courier_id and delivery.courier.user_id == user.id)


@transaction.atomic
def courier_action(delivery, action, actor, reason=""):
    if action not in COURIER_ACTIONS:
        raise ValidationError("Noma'lum amal")
    delivery = Delivery.objects.select_for_update().get(pk=delivery.pk)
    if not can_act(actor, delivery):
        raise PermissionDenied("Bu topshiriq sizga biriktirilmagan")
    allowed_from, new_status = COURIER_ACTIONS[action]
    if delivery.status not in allowed_from:
        raise ValidationError(
            f"'{delivery.get_status_display()}' holatida bu amalni bajarib bo'lmaydi"
        )
    if delivery.courier_id is None:
        raise ValidationError("Avval haydovchi biriktirilishi kerak")
    order = Order.objects.select_for_update().get(pk=delivery.order_id)
    note = ""

    if action == "fail":
        if not reason.strip():
            raise ValidationError("Topshira olmagan sababini yozing")
        delivery.failure_reason = reason.strip()[:255]
        note = delivery.failure_reason
    if action == "decline":
        note = reason.strip()
        if not note:
            raise ValidationError("Rad etish sababini yozing")
    if action == "depart":
        if not has_destination(order):
            raise ValidationError("Buyurtma manzili (koordinata) yo'q — yo'lga chiqib bo'lmaydi")
        if order.status == Order.Status.READY:
            order.status = Order.Status.DELIVERING
            order.save(update_fields=["status", "updated_at"])
            notify_order_status(order)
        elif order.status != Order.Status.DELIVERING:
            raise ValidationError("Buyurtma yetkazishga tayyor emas")
    if action == "pickup" and order.status not in (Order.Status.READY, Order.Status.DELIVERING):
        raise ValidationError("Buyurtma yetkazishga tayyor emas")
    if action == "deliver":
        if order.status != Order.Status.DELIVERING:
            raise ValidationError("Buyurtma yetkazish holatida emas")
        order.status = Order.Status.COMPLETED
        order.save(update_fields=["status", "updated_at"])
        delivery.delivered_at = timezone.now()
        notify_order_status(order)
        from apps.installments.services import on_order_completed

        on_order_completed(order)

    delivery.status = new_status
    fields = ["status", "failure_reason", "delivered_at", "picked_up_at", "courier", "updated_at"]
    if action == "pickup":
        delivery.picked_up_at = timezone.now()
    if action == "decline":
        # Yuk olinmagan: topshiriq qayta biriktirishga tushadi.
        _event(delivery, actor, f"Rad etildi: {note}")
        delivery.courier = None
        delivery.status = S.UNASSIGNED
        clear_location(delivery)
        delivery.save(update_fields=fields + ["last_latitude", "last_longitude", "last_accuracy_m", "last_location_at"])
        notify_delivery_needs_courier(delivery)
        return delivery
    if delivery.status != S.IN_TRANSIT:
        clear_location(delivery)
    delivery.save(update_fields=fields + ["last_latitude", "last_longitude", "last_accuracy_m", "last_location_at"])
    _event(delivery, actor, note)
    transaction.on_commit(lambda: _broadcast(order.id, tracking_snapshot(order)))
    return delivery


@transaction.atomic
def retry_delivery(order, actor):
    """Muvaffaqiyatsiz urinishdan keyin firma qayta yetkazishni rejalashtiradi:
    yangi urinish ochiladi, eski tarix saqlanadi, buyurtma orqaga qaytmaydi."""
    order = Order.objects.select_for_update().get(pk=order.pk)
    if active_delivery(order):
        raise ValidationError("Faol yetkazish topshirig'i allaqachon bor")
    last = order.deliveries.order_by("-attempt_no").first()
    if last is None or last.status != S.FAILED:
        raise ValidationError("Qayta urinish faqat muvaffaqiyatsiz yetkazishdan keyin mumkin")
    if order.status != Order.Status.DELIVERING:
        raise ValidationError("Buyurtma yetkazish holatida emas")
    delivery = Delivery.objects.create(order=order, company=order.company, attempt_no=last.attempt_no + 1)
    _event(delivery, actor, "Qayta urinish")
    notify_delivery_needs_courier(delivery)
    return delivery


def cancel_active_deliveries(order, actor):
    """Firma buyurtmani qo'lda yakunlasa/bekor qilsa ochiq topshiriq yopiladi."""
    for d in order.deliveries.filter(status__in=Delivery.ACTIVE_STATUSES):
        d.status = S.CANCELLED
        d.save(update_fields=["status", "updated_at"])
        _event(d, actor, "Buyurtma qo'lda yopildi")


# --- Jonli joylashuv (WebSocket) -------------------------------------------

MIN_LOCATION_INTERVAL_S = 3  # tez-tez kelgan nuqtalar tashlab yuboriladi


def track_group(order_id):
    return f"order_track_{order_id}"


def _broadcast(order_id, payload):
    layer = get_channel_layer()
    if layer is None:
        return
    try:
        async_to_sync(layer.group_send)(track_group(order_id), {"type": "track", "data": payload})
    except Exception:  # kanal qatlami ishlamasa ham yetkazish oqimi buzilmasin
        import logging

        logging.getLogger(__name__).exception("Tracking broadcast failed: order=%s", order_id)


def tracking_snapshot(order):
    """Mijoz/firma uchun joriy yetkazish ko'rinishi. Joylashuv FAQAT haydovchi
    'yo'lda' bo'lganda beriladi."""
    d = order.deliveries.order_by("-attempt_no").first()
    snap = {
        "type": "snapshot",
        "order_id": str(order.id),
        "order_status": order.status,
        "destination": (
            {"lat": float(order.latitude), "lng": float(order.longitude)} if has_destination(order) else None
        ),
        "delivery_status": d.status if d else None,
        "delivery_status_display": d.get_status_display() if d else None,
        "location": None,
    }
    if d and d.status == S.IN_TRANSIT and d.last_latitude is not None:
        snap["location"] = {
            "lat": float(d.last_latitude),
            "lng": float(d.last_longitude),
            "accuracy_m": d.last_accuracy_m,
            "at": d.last_location_at.isoformat(),
        }
    return snap


def record_location(delivery, user, lat, lng, accuracy=None):
    """Haydovchining joriy nuqtasini saqlaydi va tinglovchilarga yuboradi.
    FAQAT biriktirilgan haydovchining o'zi, FAQAT 'yo'lda' holatida (firma
    egasi ham nomidan yubora olmaydi — soxta joylashuvdan himoya)."""
    try:
        lat, lng = float(lat), float(lng)
        accuracy = float(accuracy) if accuracy is not None else None
    except (TypeError, ValueError):
        raise ValidationError("Koordinata noto'g'ri")
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        raise ValidationError("Koordinata noto'g'ri")
    with transaction.atomic():
        delivery = Delivery.objects.select_for_update().select_related("courier__user", "order").get(pk=delivery.pk)
        if not delivery.courier_id or delivery.courier.user_id != user.id:
            raise PermissionDenied("Bu topshiriq sizga biriktirilmagan")
        if delivery.status != S.IN_TRANSIT:
            raise ValidationError("Joylashuv faqat yo'lda paytida yuboriladi")
        now = timezone.now()
        if delivery.last_location_at and (now - delivery.last_location_at).total_seconds() < MIN_LOCATION_INTERVAL_S:
            return False
        delivery.last_latitude, delivery.last_longitude = round(lat, 6), round(lng, 6)
        delivery.last_accuracy_m = accuracy
        delivery.last_location_at = now
        delivery.save(update_fields=["last_latitude", "last_longitude", "last_accuracy_m", "last_location_at", "updated_at"])
    _broadcast(delivery.order_id, {
        "type": "location", "lat": lat, "lng": lng, "accuracy_m": accuracy, "at": now.isoformat(),
    })
    return True


def clear_location(delivery):
    delivery.last_latitude = delivery.last_longitude = delivery.last_accuracy_m = delivery.last_location_at = None


def can_view_tracking(user, order):
    """Mijoz, firma egasi, platforma admini yoki shu buyurtmadagi faol topshiriq haydovchisi."""
    if not user or not user.is_authenticated:
        return False
    if user.role == "platform_admin" or order.customer_id == user.id or order.company.owner_id == user.id:
        return True
    d = active_delivery(order)
    return bool(d and d.courier_id and d.courier.user_id == user.id)
