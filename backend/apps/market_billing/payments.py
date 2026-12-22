"""Click Shop API (Prepare/Complete) va to'lov havolasi.

Spetsifikatsiya: docs.click.uz/shop-api/requests va /errors. Click so'rovni
application/x-www-form-urlencoded bilan POST qiladi, javob JSON.
"""

import hashlib
import hmac
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode
from uuid import UUID

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Max, Sum
from django.utils import timezone

from .models import MarketCredit, MarketInvoice, MarketPayment

SUCCESS, E_SIGN, E_AMOUNT, E_ACTION, E_PAID, E_NOUSER, E_NOTRANS, E_UPDATE, E_REQUEST, E_CANCELLED = 0, -1, -2, -3, -4, -5, -6, -7, -8, -9
NOTES = {
    SUCCESS: "Success", E_SIGN: "SIGN CHECK FAILED!", E_AMOUNT: "Incorrect parameter amount", E_ACTION: "Action not found",
    E_PAID: "Already paid", E_NOUSER: "User does not exist", E_NOTRANS: "Transaction does not exist",
    E_UPDATE: "Failed to update user", E_REQUEST: "Error in request from click", E_CANCELLED: "Transaction cancelled",
}


def configured():
    return all(getattr(settings, k, "") for k in ("CLICK_SERVICE_ID", "CLICK_MERCHANT_ID", "CLICK_SECRET_KEY"))


def paid_amount(invoice):
    return MarketPayment.objects.filter(invoice=invoice, status=MarketPayment.Status.PAID).aggregate(s=Sum("amount"))["s"] or 0


def due_amount(invoice):
    """To'lanadigan qoldiq: jami − shu hisobga yozilgan kreditlar − to'langan. Hech qachon manfiy emas."""
    if invoice.status != MarketInvoice.Status.DUE:
        return 0
    credits = MarketCredit.objects.filter(invoice=invoice, is_deleted=False).aggregate(s=Sum("amount"))["s"] or 0
    return max(invoice.total - credits - paid_amount(invoice), 0)


def sign(*parts):
    return hashlib.md5("".join(str(p) for p in parts).encode()).hexdigest()


def verify_sign(data, action):
    secret = settings.CLICK_SECRET_KEY
    if action == 0:
        expected = sign(data.get("click_trans_id"), data.get("service_id"), secret, data.get("merchant_trans_id"),
                        data.get("amount"), data.get("action"), data.get("sign_time"))
    else:
        expected = sign(data.get("click_trans_id"), data.get("service_id"), secret, data.get("merchant_trans_id"),
                        data.get("merchant_prepare_id"), data.get("amount"), data.get("action"), data.get("sign_time"))
    return hmac.compare_digest(expected, str(data.get("sign_string") or "").lower())


def _resp(code, data, **extra):
    out = {"click_trans_id": data.get("click_trans_id"), "merchant_trans_id": data.get("merchant_trans_id"),
           "error": code, "error_note": NOTES.get(code, "")}
    out.update(extra)
    return out


def _amount_matches(raw, expected):
    try:
        return abs(Decimal(str(raw)) - Decimal(expected)) < Decimal("0.01")
    except (InvalidOperation, TypeError):
        return False


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def handle(data):
    """Click so'rovini qayta ishlaydi; (JSON javob) qaytaradi. Har holatda HTTP 200 + JSON (Click shuni kutadi)."""
    if not configured():
        return _resp(E_REQUEST, data)
    action = _int(data.get("action"))
    if action not in (0, 1):
        return _resp(E_ACTION, data)
    if str(data.get("service_id")) != str(settings.CLICK_SERVICE_ID):
        return _resp(E_REQUEST, data)
    if not verify_sign(data, action):
        return _resp(E_SIGN, data)
    if _int(data.get("click_trans_id")) is None:
        return _resp(E_REQUEST, data)
    return prepare(data) if action == 0 else complete(data)


@transaction.atomic
def prepare(data):
    try:
        invoice = MarketInvoice.objects.select_for_update().get(pk=UUID(str(data.get("merchant_trans_id"))))
    except (ValueError, MarketInvoice.DoesNotExist):
        return _resp(E_NOUSER, data)
    trans_id = int(data["click_trans_id"])
    existing = MarketPayment.objects.filter(click_trans_id=trans_id).first()
    if existing:  # Click qayta yuborsa: bir xil merchant_prepare_id (idempotent)
        if existing.status == MarketPayment.Status.PAID:
            return _resp(E_PAID, data)
        if existing.status == MarketPayment.Status.CANCELLED:
            return _resp(E_CANCELLED, data)
        return _resp(SUCCESS, data, merchant_prepare_id=existing.seq)
    due = due_amount(invoice)
    if due <= 0:
        return _resp(E_PAID, data)
    if not _amount_matches(data.get("amount"), due):
        return _resp(E_AMOUNT, data)
    for _ in range(5):
        seq = (MarketPayment.objects.aggregate(m=Max("seq"))["m"] or 0) + 1
        try:
            with transaction.atomic():
                p = MarketPayment.objects.create(
                    seq=seq, invoice=invoice, company=invoice.company, amount=due, click_trans_id=trans_id,
                    click_paydoc_id=_int(data.get("click_paydoc_id")))
            return _resp(SUCCESS, data, merchant_prepare_id=p.seq)
        except IntegrityError:
            if MarketPayment.objects.filter(click_trans_id=trans_id).exists():
                return prepare(data)
    return _resp(E_UPDATE, data)


@transaction.atomic
def complete(data):
    seq = _int(data.get("merchant_prepare_id"))
    payment = (MarketPayment.objects.select_for_update().select_related("invoice")
               .filter(seq=seq, click_trans_id=_int(data.get("click_trans_id"))).first()) if seq is not None else None
    if payment is None or str(payment.invoice_id) != str(data.get("merchant_trans_id")):
        return _resp(E_NOTRANS, data)
    if payment.status == MarketPayment.Status.PAID:
        return _resp(E_PAID, data)
    if payment.status == MarketPayment.Status.CANCELLED:
        return _resp(E_CANCELLED, data)
    err = _int(data.get("error"))
    if err is not None and err < 0:  # Click xato bilan yakunlagan: to'lovni bekor qilamiz
        payment.status = MarketPayment.Status.CANCELLED
        payment.save(update_fields=["status", "updated_at"])
        return _resp(E_CANCELLED, data)
    if not _amount_matches(data.get("amount"), payment.amount):
        return _resp(E_AMOUNT, data)
    now = timezone.now()
    payment.status = MarketPayment.Status.PAID
    payment.paid_at = now
    payment.save(update_fields=["status", "paid_at", "updated_at"])
    invoice = payment.invoice
    if due_amount(invoice) <= 0:
        invoice.paid_at = now
        invoice.save(update_fields=["paid_at", "updated_at"])
    return _resp(SUCCESS, data, merchant_confirm_id=payment.seq)


def payment_url(invoice, amount):
    """Click to'lov tugmasi havolasi (docs.click.uz/click-button). Summa N.NN formatida."""
    params = {
        "service_id": settings.CLICK_SERVICE_ID, "merchant_id": settings.CLICK_MERCHANT_ID,
        "amount": f"{Decimal(amount):.2f}", "transaction_param": str(invoice.id),
    }
    if getattr(settings, "CLICK_RETURN_URL", ""):
        params["return_url"] = settings.CLICK_RETURN_URL
    return "https://my.click.uz/services/pay?" + urlencode(params)
