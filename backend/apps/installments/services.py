"""Nasiya oqimi (docs/NASIYA_UZUM_API.md): VIDA firmadan sotib olib, ustama bilan
mijozga Uzum/Anor nasiyasi orqali sotadi.

Tartib: buyurtma (mijoz tasdig'i tekshiriladi) → firma qabul qiladi → shartnoma
yaratiladi → mijoz provayder oynasida imzolaydi → biz tasdiqlaymiz → savdo
boshlandi (ishlab chiqarish) → yetkazilgach firmaga to'lov majburiyati."""

import logging
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.notifications.services import notify_order_message
from apps.orders.models import Order

from .models import FirmPayable, InstallmentContract
from .providers import PROVIDER_CODES, ProviderError, ProviderRefused, ProviderUnavailable, get_provider
from .providers.base import Line

logger = logging.getLogger(__name__)
C = InstallmentContract.Status
ALLOWED_MONTHS = (3, 6, 12, 24)
ACTIVE_PROVIDER_STATUSES = {1, 3, 4, 9}  # faol/muddati o'tgan/yopilgan = shartnoma kuchda


def markup_percent():
    return Decimal(str(getattr(settings, "INSTALLMENT_VIDA_MARKUP_PERCENT", "4")))


def sign_timeout():
    return timedelta(minutes=int(getattr(settings, "INSTALLMENT_SIGN_TIMEOUT_MIN", 30)))


def rate_for(provider, months):
    """(komissiya %, mijoz ustamasi %) — sozlamalardan; yo'q muddat uchun None."""
    t = (getattr(settings, "INSTALLMENT_RATES", {}).get(provider) or {}).get(str(months))
    if not t:
        return None
    return Decimal(str(t["commission"])), Decimal(str(t["markup"]))


def provider_price(firm_price, commission, vida_percent=None):
    """Provayderga yuboriladigan narx (provayder MIJOZ ustamasisiz):

    1) sotuvchi aytgan summa F tegishi uchun provayder komissiyasi qoplanadi: F / (1 - c);
    2) shu summaga VIDA ustamasi qo'shiladi: x (1 + v).
    Komissiya provayder oladigan jami summadan ushlanadi, shuning uchun bo'linadi
    (ko'paytirilsa sotuvchi kam oladi). Natijada komissiyadan keyin VIDA'ga F x (1 + v)
    tushadi: F firmaga, F x v — VIDA daromadi."""
    v = markup_percent() if vida_percent is None else Decimal(str(vida_percent))
    gross = Decimal(firm_price) / (1 - Decimal(str(commission)) / 100)
    return gross * (100 + v) / 100


def phone_digits(user):
    return "".join(ch for ch in (user.phone or "") if ch.isdigit())


# --- narx ----------------------------------------------------------------

def _round_sum(value):
    return int(Decimal(value).quantize(Decimal("1"), ROUND_HALF_UP))


def customer_item_total(subtotal, percent=None, commission=0):
    """Bitta qator: firma narxi -> komissiya qoplanadi -> +VIDA ustamasi, butun so'mga yaxlitlangan."""
    return _round_sum(provider_price(subtotal, commission, percent))


def priced_items(order):
    items = list(order.items.filter(is_deleted=False))
    if not items or any(i.is_custom_size or not i.subtotal or i.subtotal <= 0 for i in items):
        raise ValidationError({"detail": "Nasiya faqat narxi aniq tovarlar uchun mumkin (o'lchami maxsus bo'lsa firma narx qo'ygach)"})
    return items


def customer_total_for(items, percent=None, commission=0):
    return sum(customer_item_total(i.subtotal, percent, commission) for i in items)


def build_lines(order):
    """Provayderga qatorlar: har bir band bo'yicha ustamali jami miqdorga bo'linadi;
    bo'linmasa ikki qatorga (`base` va `base+1`) ajratiladi. Yig'indi `customer_total` ga teng."""
    lines = []
    commission = order.installment.merchant_commission_percent if hasattr(order, "installment") else 0
    for item in priced_items(order):
        total = customer_item_total(item.subtotal, order.vida_markup_percent, commission)
        qty = max(1, item.quantity)
        base, extra = divmod(total, qty)
        pid = None
        if qty - extra > 0:
            lines.append(Line(item.product_name, base, qty - extra, pid))
        if extra:
            lines.append(Line(item.product_name, base + 1, extra, pid))
    return lines


# --- yaratish (buyurtma bilan birga) -------------------------------------

def check_buyer_or_raise(provider_code, user):
    """Buyurtma yaratishdan oldin: provayder mavjudmi va mijoz rad etilmaganmi."""
    provider = get_provider(provider_code)
    if provider is None:
        raise ValidationError({"detail": "Nasiya hozircha o'chiq"})
    if not provider.available:
        raise ValidationError({"detail": f"{provider.title} tez orada ishga tushadi"})
    try:
        buyer = provider.check_buyer(phone_digits(user))
    except ProviderUnavailable:
        raise ValidationError({"detail": f"{provider.title} hozir javob bermayapti. Birozdan so'ng urinib ko'ring"})
    except ProviderError as e:
        raise ValidationError({"detail": str(e)})
    if buyer.refused:
        raise ValidationError({"detail": f"{provider.title}: {buyer.refuse_reason or 'xizmatdan foydalanib bo‘lmaydi'}"})
    return buyer


def attach_to_order(order, provider_code, months, buyer):
    """Buyurtmani VIDA qayta sotuvi sifatida belgilaydi va shartnoma yozuvini ochadi."""
    items = priced_items(order)
    rate = rate_for(provider_code, months)
    if rate is None:
        raise ValidationError({"detail": f"{months} oylik muddat bu xizmatda mavjud emas"})
    commission = rate[0]
    order.sale_type = Order.SaleType.VIDA_RESALE
    order.vida_markup_percent = markup_percent()
    order.customer_total = Decimal(customer_total_for(items, order.vida_markup_percent, commission))
    order.save(update_fields=["sale_type", "vida_markup_percent", "customer_total", "updated_at"])
    return InstallmentContract.objects.create(
        order=order, provider=provider_code, months=months, merchant_commission_percent=commission,
        status=C.IDENTITY_OK if buyer.verified else C.IDENTITY_NEEDED,
        buyer_id=buyer.buyer_id, registration_url=buyer.registration_url,
    )


# --- mijoz tasdig'i ---------------------------------------------------------

def refresh_identity(contract):
    """Mijoz provayderda tasdiqlandimi (ro'yxatdan o'tish soatlar olishi mumkin)."""
    if contract.status not in (C.IDENTITY_NEEDED, C.IDENTITY_OK):
        return contract
    provider = get_provider(contract.provider)
    if provider is None:
        return contract
    try:
        buyer = provider.check_buyer(phone_digits(contract.order.customer))
    except ProviderError:
        return contract  # keyingi safar
    contract.buyer_id = buyer.buyer_id or contract.buyer_id
    contract.registration_url = buyer.registration_url
    contract.last_checked_at = timezone.now()
    if buyer.refused:
        contract.note = buyer.refuse_reason[:255]
        contract.status = C.IDENTITY_NEEDED
    elif buyer.verified:
        contract.status = C.IDENTITY_OK
        contract.note = ""
    contract.save()
    return contract


# --- shartnoma (firma qabul qilganda) -------------------------------------

def create_provider_contract(contract):
    """Firma buyurtmani qabul qilganda (yoki mijoz yangi imzo so'raganda):
    tariflar hisoblanadi va shartnoma yaratiladi. Xato bo'lsa ValidationError."""
    error = None
    with transaction.atomic():
        c = InstallmentContract.objects.select_for_update().select_related("order", "order__customer").get(pk=contract.pk)
        if c.status not in (C.IDENTITY_OK, C.EXPIRED, C.CANCELLED):
            raise ValidationError({"detail": "Shartnoma yaratib bo'lmaydi: mijoz hali provayderda tasdiqlanmagan yoki shartnoma allaqachon bor"})
        provider = get_provider(c.provider)
        if provider is None or not provider.available:
            raise ValidationError({"detail": "Nasiya provayderi hozir mavjud emas"})
        if c.buyer_id is None:
            raise ValidationError({"detail": "Mijoz provayderda tasdiqlanmagan"})
        lines = build_lines(c.order)
        try:
            tariffs = provider.calculate(c.buyer_id, lines)
        except ProviderUnavailable:
            raise ValidationError({"detail": f"{provider.title} bilan bog'lanib bo'lmadi, qayta urining"})
        except ProviderError as e:
            raise ValidationError({"detail": str(e)})
        tariff = next((t for t in tariffs if t.months == c.months), None)
        if tariff is None or not tariff.available:
            raise ValidationError({"detail": (tariff.error if tariff and tariff.error else f"{c.months} oylik muddat mijozga mavjud emas")})
        attempt = (c.note or "").count("#") + 1
        ext_id = f"{getattr(settings, 'INSTALLMENT_ORDER_PREFIX', 'vida')}-{c.order_id.hex[:12]}-{attempt}"
        try:
            created = provider.create_contract(c.buyer_id, tariff.code, lines, ext_id, callback=getattr(settings, "INSTALLMENT_RETURN_URL", ""))
        except ProviderUnavailable as e:
            if e.sent:
                # So'rov ketgan: yetim shartnoma bo'lishi mumkin, QAYTA YUBORMAYMIZ.
                c.status = C.MANUAL
                c.create_unknown_at = timezone.now()
                c.note = "Yaratish javobi kelmadi: provayder kabinetida tekshiring"
                c.save()
                logger.error("Nasiya: yaratish javobi yo'qoldi, order=%s", c.order_id)
                error = "Provayder javob bermadi. Shartnoma yaratilgan bo'lishi mumkin, administrator qo'lda tekshiradi"
            else:
                error = f"{provider.title} bilan bog'lanib bo'lmadi, qayta urining"
        except ProviderError as e:
            error = str(e)
        else:
            c.tariff_code = tariff.code
            c.external_contract_id = created.contract_id
            c.external_order_ref = created.order_ref
            c.webview_url = created.webview_url
            c.act_url = created.act_url
            c.monthly_amount = created.month or tariff.month
            c.total_with_markup = created.total or tariff.total
            c.sign_deadline = timezone.now() + sign_timeout()
            c.status = C.AWAITING_SIGNATURE
            c.note = (c.note or "") + "#"
            c.save()
    if error:
        raise ValidationError({"detail": error})
    notify_order_message(
        c.order, "Nasiya shartnomasini imzolang",
        f"{c.get_provider_display()}: shartnomani {int(sign_timeout().total_seconds() // 60)} daqiqa ichida imzolang",
    )
    return c


# --- holatni so'rab turish (polling) --------------------------------------

def _confirmed(c, act_url=""):
    c.status = C.CONFIRMED
    c.confirmed_at = timezone.now()
    if act_url:
        c.act_url = act_url
    c.webview_url = ""
    c.save()
    notify_order_message(c.order, "Nasiya tasdiqlandi", "Shartnoma faollashdi, buyurtmangiz ishlab chiqarishga tayyorlanadi")
    owner = c.order.company.owner
    notify_order_message(c.order, "Nasiya tasdiqlandi", "Mijoz shartnomani imzoladi, ishlab chiqarishni boshlashingiz mumkin", recipient=owner)


def sync(contract):
    """Bitta shartnomani yangilaydi (fon vazifa yoki mijoz so'rovi). Xatoda keyingi safar."""
    c = InstallmentContract.objects.select_related("order", "order__company__owner", "order__customer").get(pk=contract.pk)
    if c.status in (C.IDENTITY_NEEDED, C.IDENTITY_OK):
        return refresh_identity(c)
    if c.status not in (C.AWAITING_SIGNATURE, C.MODERATION) or not c.external_contract_id:
        return c
    provider = get_provider(c.provider)
    if provider is None:
        return c
    try:
        state = provider.contract_state(c.external_contract_id)
        c.last_checked_at = timezone.now()
        if state.contract_status in ACTIVE_PROVIDER_STATUSES:
            _confirmed(c)
        elif state.contract_status == 5:
            c.status = C.CANCELLED
            c.note = "Provayder shartnomani bekor qildi"
            c.save()
            notify_order_message(c.order, "Nasiya bekor qilindi", "Provayder shartnomani bekor qildi")
        elif state.contract_status == 2:
            c.status = C.MODERATION
            c.save()
        elif state.is_signed and state.contract_status == 0:
            act = provider.confirm(c.external_contract_id)
            _confirmed(c, act)
        elif c.sign_deadline and timezone.now() >= c.sign_deadline and not state.is_signed:
            provider.cancel(c.external_order_ref)
            c.status = C.EXPIRED
            c.webview_url = ""
            c.save()
            notify_order_message(c.order, "Imzo muddati tugadi", "Shartnoma imzolanmadi. Yangi imzo havolasini so'rang")
        else:
            c.save(update_fields=["last_checked_at", "updated_at"])
    except ProviderUnavailable:
        logger.warning("Nasiya sync: provayder javob bermadi, order=%s", c.order_id)
    except ProviderRefused as e:
        c.note = str(e)[:255]
        c.save(update_fields=["note", "updated_at"])
    except ProviderError as e:
        logger.error("Nasiya sync xatosi order=%s: %s", c.order_id, e)
    return c


def sync_all():
    qs = InstallmentContract.objects.filter(
        status__in=[C.IDENTITY_NEEDED, C.AWAITING_SIGNATURE, C.MODERATION]
    ).select_related("order")
    n = 0
    for c in qs:
        sync(c)
        n += 1
    return n


# --- bekor qilish ----------------------------------------------------------

def cancel_for_order(order):
    """Buyurtma bekor qilinganda shartnoma ham bekor. Faollashgan shartnomani
    provayder bekor qilmasa ValidationError: buyurtma bekor bo'lmaydi."""
    c = getattr(order, "installment", None)
    if c is None or c.status in (C.CANCELLED, C.EXPIRED):
        return
    if c.status in (C.IDENTITY_NEEDED, C.IDENTITY_OK) or not c.external_order_ref:
        c.status = C.CANCELLED
        c.save(update_fields=["status", "updated_at"])
        return
    provider = get_provider(c.provider)
    if provider is None:
        raise ValidationError({"detail": "Nasiya provayderi hozir mavjud emas, bekor qilib bo'lmaydi"})
    try:
        provider.cancel(c.external_order_ref)
    except ProviderUnavailable:
        raise ValidationError({"detail": "Provayder javob bermadi, shartnoma bekor qilinmadi. Qayta urining"})
    except ProviderRefused as e:
        if c.status == C.CONFIRMED:
            c.status = C.MANUAL
            c.note = f"Faol shartnoma bekor qilinmadi: {e}"[:255]
            c.save(update_fields=["status", "note", "updated_at"])
            raise ValidationError({"detail": "Provayder faollashgan shartnomani bekor qilishga ruxsat bermadi. Administrator qo'lda hal qiladi"})
        raise ValidationError({"detail": f"Shartnomani bekor qilib bo'lmadi: {e}. Holatni yangilab qayta urining"})
    c.status = C.CANCELLED
    c.webview_url = ""
    c.save(update_fields=["status", "webview_url", "updated_at"])


# --- ishlab chiqarish bloki va firmaga to'lov -----------------------------

def sale_released(order):
    """Savdo boshlandimi: nasiya buyurtmasida faqat shartnoma TASDIQLANGACH
    ishlab chiqarish va ombor chiqimi mumkin."""
    if order.sale_type != Order.SaleType.VIDA_RESALE:
        return True
    c = getattr(order, "installment", None)
    return bool(c and c.is_confirmed)


def on_order_completed(order):
    """Tovar mijozga yetkazilgach firmaga to'lov majburiyati ochiladi (bir marta)."""
    if order.sale_type != Order.SaleType.VIDA_RESALE or not sale_released(order):
        return None
    margin = (order.customer_total or order.total_price) - order.total_price
    payable, _ = FirmPayable.objects.get_or_create(
        order=order,
        defaults={"company": order.company, "amount": order.total_price, "vida_margin": margin},
    )
    return payable


# --- ko'rinish ---------------------------------------------------------------

def summary(order, viewer):
    """Buyurtmaning nasiya ma'lumoti. Imzo/ro'yxatdan o'tish havolalari FAQAT mijozga."""
    c = getattr(order, "installment", None)
    if c is None:
        return None
    is_customer = viewer is not None and viewer.is_authenticated and order.customer_id == viewer.id
    data = {
        "provider": c.provider,
        "provider_display": c.get_provider_display(),
        "months": c.months,
        "status": c.status,
        "status_display": c.get_status_display(),
        "monthly_amount": c.monthly_amount,
        "total_with_markup": c.total_with_markup,
        "customer_total": order.customer_total,
        "sign_deadline": c.sign_deadline,
        "note": c.note.replace("#", ""),
        "act_url": c.act_url if is_customer else "",
        "sign_url": c.webview_url if is_customer and c.status == C.AWAITING_SIGNATURE else "",
        "identity_url": c.registration_url if is_customer and c.status == C.IDENTITY_NEEDED else "",
    }
    return data
