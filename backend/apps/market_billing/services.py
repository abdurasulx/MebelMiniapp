"""Market oylik tarif hisobi. Barcha summalar butun so'mda."""

import calendar
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.orders.models import Order, OrderItem

from .models import MarketAdjustment, MarketCredit, MarketInvoice, TariffTier, TariffVersion

DEFAULT_TIERS = [
    (1_000_000, 50_000), (2_000_000, 80_000), (3_000_000, 110_000), (5_000_000, 150_000),
    (10_000_000, 250_000), (20_000_000, 400_000), (30_000_000, 550_000), (50_000_000, 750_000),
    (100_000_000, 1_200_000), (200_000_000, 2_000_000), (500_000_000, 4_000_000), (1_000_000_000, 6_000_000),
]


def month_bounds(period):
    """[boshi, oxiri) — Toshkent vaqti bilan (kalendar oyi; keyingi oy 00:00 kirmaydi)."""
    start = timezone.make_aware(datetime(period.year, period.month, 1))
    ny, nm = (period.year + 1, 1) if period.month == 12 else (period.year, period.month + 1)
    return start, timezone.make_aware(datetime(ny, nm, 1))


def first_of_month(d):
    return date(d.year, d.month, 1)


def version_for(period):
    return TariffVersion.objects.filter(effective_from__lte=period, is_deleted=False).order_by("-effective_from").first()


def tier_for(version, turnover):
    """Sof sotuvdan katta yoki teng ENG KICHIK yuqori chegara; 1 mlrd dan yuqori — None (tarif aniqlanmagan)."""
    return version.tiers.filter(upper_limit__gte=turnover).order_by("upper_limit").first()


def first_listing_at(company):
    from apps.products.models import Product

    p = Product.objects.filter(company=company, is_published=True, is_deleted=False).order_by("created_at").first()
    return p.created_at if p else None


def has_listing(company):
    from apps.products.models import Product

    return Product.objects.filter(company=company, is_published=True, is_deleted=False).exists()


def sales_lines(company, start, end):
    """Oyda YAKUNLANGAN buyurtmalar: chegirmadan keyingi mahsulot summasi (nasiya ustamasi, yetkazish kirmaydi)."""
    orders = Order.objects.filter(company=company, status=Order.Status.COMPLETED, is_deleted=False,
                                  completed_at__gte=start, completed_at__lt=end)
    lines = []
    for o in orders:
        amount = OrderItem.objects.filter(order=o, is_deleted=False).aggregate(s=Sum("subtotal"))["s"] or Decimal("0")
        lines.append({"order": str(o.id), "date": timezone.localtime(o.completed_at).date().isoformat(),
                      "amount": int(Decimal(amount).quantize(Decimal("1"), rounding=ROUND_HALF_UP)),
                      "sale_type": o.sale_type})
    return lines


def adjustments_total(company, period):
    return MarketAdjustment.objects.filter(company=company, sale_period=period, is_deleted=False).aggregate(s=Sum("amount"))["s"] or 0


def compute(company, period, *, now=None):
    """Firma va oy uchun hisob (saqlamaydi). Qaytaradi dict."""
    now = now or timezone.now()
    start, end = month_bounds(period)
    days_in_month = calendar.monthrange(period.year, period.month)[1]
    version = version_for(period)
    out = {"period": period, "version": version, "turnover": 0, "min_part": 0, "extra_part": 0, "total": 0,
           "active_days": 0, "days_in_month": days_in_month, "is_partial": False, "status": MarketInvoice.Status.ZERO, "lines": []}
    if version is None:
        out["status"] = MarketInvoice.Status.NEEDS_TARIFF
        return out

    first = first_listing_at(company)
    trial_end = (first + timedelta(days=version.trial_days)) if first else None
    lines = sales_lines(company, start, end)
    # Sinov davridagi savdo hisobotda ko'rinadi, lekin pullik davrga o'tmaydi.
    paid_start = start if (trial_end is None or trial_end <= start) else trial_end
    if trial_end is not None and trial_end >= end:
        out.update(status=MarketInvoice.Status.TRIAL, lines=lines, turnover=sum(l["amount"] for l in lines))
        return out
    paid_day = timezone.localtime(paid_start).date()
    paid_lines = [l for l in lines if date.fromisoformat(l["date"]) >= paid_day]
    turnover = sum(l["amount"] for l in paid_lines) - adjustments_total(company, period)
    turnover = max(turnover, 0)

    # Faol kunlar: sotuv yakunlangan sana yoki e'lon bor kun (e'lon bor bo'lsa — pullik davrning barcha kunlari).
    last_day = date(period.year, period.month, days_in_month)
    if has_listing(company):
        active = (last_day - paid_day).days + 1
    else:
        active = len({l["date"] for l in paid_lines})
    out.update(lines=paid_lines, turnover=turnover, active_days=active, days_in_month=days_in_month)
    if active == 0 and turnover == 0:
        return out  # oy davomida e'lon ham, savdo ham yo'q: 0 so'm

    tier = tier_for(version, turnover)
    if tier is None:
        out["status"] = MarketInvoice.Status.NEEDS_TARIFF
        return out
    extra = tier.total_fee - version.min_fee
    partial = paid_day != date(period.year, period.month, 1)
    if partial:
        min_part = int((Decimal(version.min_fee) * active / days_in_month).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    else:
        min_part = version.min_fee
    out.update(status=MarketInvoice.Status.DUE, min_part=min_part, extra_part=extra, total=min_part + extra, is_partial=partial)
    return out


@transaction.atomic
def close_period(company, period, *, now=None):
    """Oy hisobini yopadi. IDEMPOTENT: (firma, oy) uchun bitta hisob; qayta chaqirilsa mavjudi qaytadi."""
    existing = MarketInvoice.objects.filter(company=company, period=period, is_test=False).first()
    if existing:
        return existing, False
    r = compute(company, period, now=now)
    due = None
    if r["status"] == MarketInvoice.Status.DUE and r["version"]:
        _, end = month_bounds(period)
        due = timezone.localtime(end).date() + timedelta(days=r["version"].due_days)
    invoice = MarketInvoice.objects.create(
        company=company, period=period, tariff_version=r["version"], status=r["status"], turnover=r["turnover"],
        min_part=r["min_part"], extra_part=r["extra_part"], total=r["total"], active_days=r["active_days"],
        days_in_month=r["days_in_month"], is_partial=r["is_partial"], due_date=due, lines=r["lines"],
    )
    return invoice, True


@transaction.atomic
def add_return(company, order, amount, reason, user=None, external_id=None):
    """Qaytarish: aylanmadan ayiriladi. Oy allaqachon yopilgan bo'lsa tarif asl oy qoidalari bo'yicha qayta
    hisoblanadi; farq `MarketCredit` bilan firma balansiga yoziladi, eski hisob o'zgarmaydi."""
    if not order.completed_at:
        raise ValueError("Buyurtma yakunlanmagan")
    period = first_of_month(timezone.localtime(order.completed_at).date())
    line_total = int(OrderItem.objects.filter(order=order, is_deleted=False).aggregate(s=Sum("subtotal"))["s"] or 0)
    already = MarketAdjustment.objects.filter(order=order, is_deleted=False).aggregate(s=Sum("amount"))["s"] or 0
    if amount <= 0 or already + amount > line_total:
        raise ValueError("Qaytarish summasi sotuv qiymatidan oshmasin")
    if external_id and MarketAdjustment.objects.filter(company=company, external_id=external_id).exists():
        raise ValueError("Bu qaytarish allaqachon qayd etilgan")
    adj = MarketAdjustment.objects.create(company=company, order=order, sale_period=period, amount=amount,
                                          reason=reason, external_id=external_id or None, created_by=user)
    invoice = MarketInvoice.objects.filter(company=company, period=period, is_test=False).first()
    if invoice and invoice.status == MarketInvoice.Status.DUE:
        r = compute(company, period)
        diff = invoice.total - r["total"]
        if diff > 0:
            MarketCredit.objects.create(company=company, invoice=invoice, adjustment=adj, amount=diff, reason=reason)
    return adj


def estimate_current(company, *, now=None):
    """Kabinet uchun: shu oy hozir tugasa jami to'lov, keyingi chegara va farq."""
    now = now or timezone.now()
    period = first_of_month(timezone.localtime(now).date())
    r = compute(company, period, now=now)
    version = r["version"]
    nxt = None
    if version and r["status"] == MarketInvoice.Status.DUE:
        t = tier_for(version, r["turnover"])
        higher = version.tiers.filter(upper_limit__gt=t.upper_limit).order_by("upper_limit").first() if t else None
        if higher:
            nxt = {"until": t.upper_limit - r["turnover"] + 1, "over_limit": t.upper_limit, "total_if_over": higher.total_fee,
                   "difference": higher.total_fee - t.total_fee}
    return {**r, "next": nxt, "balance": balance(company)}


def balance(company):
    return MarketCredit.objects.filter(company=company, is_deleted=False).aggregate(s=Sum("amount"))["s"] or 0


def seed_default_tariff(effective_from=date(2026, 1, 1)):
    v, created = TariffVersion.objects.get_or_create(effective_from=effective_from, defaults={"note": "Boshlang'ich tarif jadvali"})
    if created:
        for limit, total in DEFAULT_TIERS:
            TariffTier.objects.create(version=v, upper_limit=limit, total_fee=total)
    return v


MIN_TEST_AMOUNT = 1_000  # so'm
MAX_TEST_AMOUNT = 5_000_000


@transaction.atomic
def create_test_invoice(company, amount, admin, note=""):
    """Superadmin: Click to'lovini sinash uchun firma nomiga SINOV hisobi. Haqiqiy oy hisobiga ta'sir qilmaydi."""
    import uuid

    amount = int(amount)
    if not (MIN_TEST_AMOUNT <= amount <= MAX_TEST_AMOUNT):
        raise ValueError(f"Summa {MIN_TEST_AMOUNT} dan {MAX_TEST_AMOUNT} so'mgacha bo'lsin")
    today = timezone.localtime(timezone.now()).date()
    version = version_for(first_of_month(today))
    return MarketInvoice.objects.create(
        company=company, period=first_of_month(today), tariff_version=version, status=MarketInvoice.Status.DUE,
        turnover=0, min_part=amount, extra_part=0, total=amount, active_days=0,
        days_in_month=calendar.monthrange(today.year, today.month)[1], is_partial=False,
        due_date=today + timedelta(days=7), lines=[], is_test=True, test_key=uuid.uuid4().hex,
        note=(note or "Click sinov to'lovi")[:200],
    )
