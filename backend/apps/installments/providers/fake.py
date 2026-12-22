"""Sinov provayderi (INSTALLMENT_MODE=fake): haqiqiy Uzum'siz butun oqimni
yurgizish uchun. Mijoz holati telefonning oxirgi raqamidan:

- oxiri 0 — ro'yxatdan o'tmagan (webview bor)
- oxiri 9 — rad etilgan (qora ro'yxat)
- boshqasi — tasdiqlangan

Tariflar SOXTA (haqiqiy ustamalar Uzum `calculate` dan keladi). Imzolash:
`manage.py fake_sign_installment <order_id>`."""

from decimal import ROUND_HALF_UP, Decimal

from ..models import FakeContract
from .base import (
    BuyerStatus,
    CalculatedTariff,
    ContractState,
    CreatedContract,
    Provider,
    ProviderRefused,
)

def _markups(code):
    """Sinov: mijoz ustamalari sozlamalardagi (taxminiy) qiymatlar."""
    from django.conf import settings

    rates = (getattr(settings, "INSTALLMENT_RATES", {}).get(code) or {})
    return {int(m): Decimal(str(v["markup"])) for m, v in rates.items()}


class FakeProvider(Provider):
    def __init__(self, code="uzum"):
        self.code = code
        self.available = code == "uzum"  # Anor hujjati yo'q: sinovda ham o'chiq
        self.title = "Uzum Nasiya (sinov)" if code == "uzum" else "Anorbank (sinov)"

    def check_buyer(self, phone):
        digits = "".join(ch for ch in phone if ch.isdigit())
        last = digits[-1:] or "1"
        buyer_id = int(digits[-7:] or 1)
        if last == "9":
            return BuyerStatus(buyer_id, verified=False, refused=True, refuse_reason="Qora ro'yxatda", raw_status=403)
        if last == "0":
            return BuyerStatus(
                None, verified=False, registration_url=f"https://fake-nasiya.invalid/register?phone={digits}", raw_status=5
            )
        return BuyerStatus(buyer_id, verified=True, balance=Decimal("50000000"), raw_status=4)

    def calculate(self, buyer_id, lines):
        origin = sum(Decimal(l.price) * l.amount for l in lines)
        out = []
        for months, markup in _markups(self.code).items():
            total = (origin * (100 + markup) / 100).quantize(Decimal("1"), ROUND_HALF_UP)
            out.append(
                CalculatedTariff(
                    code=f"{months} Default", months=months, total=total,
                    month=(total / months).quantize(Decimal("1"), ROUND_HALF_UP), markup_percent=markup,
                )
            )
        return out

    def create_contract(self, buyer_id, tariff_code, lines, ext_order_id, callback=""):
        origin = sum(Decimal(l.price) * l.amount for l in lines)
        months = int(tariff_code.split()[0])
        total = (origin * (100 + _markups(self.code)[months]) / 100).quantize(Decimal("1"), ROUND_HALF_UP)
        c = FakeContract.objects.create(buyer_id=buyer_id, ext_order_id=ext_order_id)
        return CreatedContract(
            contract_id=str(c.pk), order_ref=str(c.pk) + "00", webview_url=f"https://fake-nasiya.invalid/sign/{c.pk}",
            month=(total / months).quantize(Decimal("1"), ROUND_HALF_UP), total=total,
        )

    def _get(self, contract_id):
        return FakeContract.objects.get(pk=int(contract_id))

    def contract_state(self, contract_id):
        c = self._get(contract_id)
        return ContractState(contract_status=c.status, is_signed=c.is_signed)

    def confirm(self, contract_id):
        c = self._get(contract_id)
        if c.status == 1:
            return f"https://fake-nasiya.invalid/act/{c.pk}.pdf"
        if not c.is_signed or c.status != 0:
            raise ProviderRefused("Shartnoma holati noto'g'ri", code=4009)
        c.status = 1
        c.save(update_fields=["status"])
        return f"https://fake-nasiya.invalid/act/{c.pk}.pdf"

    def cancel(self, order_ref):
        c = FakeContract.objects.filter(pk=int(str(order_ref)[:-2] or 0)).first()
        if c is None:
            raise ProviderRefused("Shartnoma topilmadi", code=4004)
        if c.status == 1 and c.refuse_cancel:
            raise ProviderRefused("Faol shartnomani bekor qilib bo'lmaydi", code=4009)
        c.status = 5
        c.save(update_fields=["status"])
