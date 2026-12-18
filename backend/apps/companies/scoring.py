"""Firma ishonchlilik bali: buyurtmaga o'z vaqtida javob berish qoidasi.

Qoida: yangi (NEW) buyurtmaga ish vaqtida `ORDER_RESPONSE_HOURS` (yuqori
reytingli firmalar uchun `ORDER_RESPONSE_HOURS_TOP`) ichida qabul/rad bilan
javob berilmasa `LATE_RESPONSE_PENALTY` ball ayiriladi. O'z vaqtida javobga
`ON_TIME_BONUS` qaytadi (100 dan oshmaydi). Mijoz o'zi bekor qilgan
buyurtma uchun jarima yo'q."""
from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from common.business_time import add_business_hours

from .models import Company, ScoreEvent


def is_top_company(company: Company) -> bool:
    rating = company.average_rating
    return (
        rating is not None
        and rating >= settings.TOP_COMPANY_MIN_RATING
        and company.review_count >= settings.TOP_COMPANY_MIN_REVIEWS
    )


def response_hours(company: Company) -> float:
    return settings.ORDER_RESPONSE_HOURS_TOP if is_top_company(company) else settings.ORDER_RESPONSE_HOURS


def response_deadline(order):
    return add_business_hours(order.created_at, response_hours(order.company))


def _apply(company, order, kind, points, note=""):
    """Hodisani yozadi va balni 0..100 oralig'ida yangilaydi. Takror bo'lsa False."""
    try:
        with transaction.atomic():
            ScoreEvent.objects.create(company=company, order=order, kind=kind, points=points, note=note)
            company.refresh_from_db(fields=["platform_score"])
            company.platform_score = max(0, min(100, company.platform_score + points))
            company.save(update_fields=["platform_score", "updated_at"])
    except IntegrityError:
        return False
    return True


def evaluate_order(order, now=None) -> str | None:
    """Bitta buyurtmani baholaydi. 'late' / 'on_time' / None (hali hukm yo'q yoki chetlatilgan)."""
    from apps.orders.models import Order

    now = now or timezone.now()
    if order.responded_at is None:
        if order.status != Order.Status.NEW:
            return None  # mijoz bekor qilgan yoki firma o'zi yaratgan (javob talab qilinmagan)
        if now <= response_deadline(order):
            return None  # muddat hali tugamagan
        outcome = "late"
    else:
        outcome = "late" if order.responded_at > response_deadline(order) else "on_time"

    if outcome == "late":
        done = _apply(
            order.company, order, ScoreEvent.Kind.LATE_RESPONSE, -settings.LATE_RESPONSE_PENALTY,
            note="Buyurtmaga muddatida javob berilmadi",
        )
    else:
        done = _apply(order.company, order, ScoreEvent.Kind.ON_TIME_RESPONSE, settings.ON_TIME_BONUS)
    return outcome if done else None


def evaluate_pending_orders(now=None) -> dict:
    """Hali baholanmagan buyurtmalarni ko'rib chiqadi (cron buyrug'i shu funksiyani chaqiradi)."""
    from apps.orders.models import Order

    now = now or timezone.now()
    qs = (
        Order.objects.filter(is_deleted=False)
        .exclude(score_events__isnull=False)
        .exclude(status=Order.Status.CANCELLED, responded_at__isnull=True)
        .select_related("company")
    )
    qs = qs.filter(responded_at__isnull=False) | qs.filter(status=Order.Status.NEW)
    stats = {"late": 0, "on_time": 0}
    for order in qs.distinct():
        result = evaluate_order(order, now)
        if result:
            stats[result] += 1
    return stats
