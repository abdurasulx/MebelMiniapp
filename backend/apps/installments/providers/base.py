"""Nasiya (bo'lib to'lash) provayderlari uchun umumiy interfeys.

VIDA firmadan tovar sotib olib, 4% ustama bilan mijozga nasiyaga sotadi
(qarang docs/NASIYA_UZUM_API.md §12): provayder oldida savdogar — VIDA."""

from dataclasses import dataclass, field
from decimal import Decimal


class ProviderError(Exception):
    """Provayder so'rovni aniq rad etdi (noto'g'ri holat, limit va h.k.)."""

    def __init__(self, message, code=None):
        super().__init__(message)
        self.code = code


class ProviderUnavailable(ProviderError):
    """Provayderga ulanib bo'lmadi yoki javob kelmadi. `sent=True` — so'rov
    ketgan bo'lishi mumkin (javob yo'qolgan): shartnoma yaratilgan bo'lishi
    ehtimoli bor, **qayta yuborib bo'lmaydi** (idempotency kaliti yo'q)."""

    def __init__(self, message, sent=False):
        super().__init__(message)
        self.sent = sent


class ProviderRefused(ProviderError):
    """Bekor qilish/tasdiqlash holat sababli rad etildi (masalan 4009)."""


@dataclass
class BuyerStatus:
    buyer_id: int | None
    verified: bool            # shartnoma tuza oladi
    refused: bool = False     # bloklangan, qora ro'yxat, qarzdor
    refuse_reason: str = ""
    registration_url: str = ""  # ro'yxatdan o'tmagan mijoz uchun
    balance: Decimal = Decimal("0")
    raw_status: int | None = None


@dataclass
class Line:
    """Provayderga yuboriladigan qator (narx — provayder ustamasisiz, butun so'm)."""

    name: str
    price: int
    amount: int
    product_id: int | None = None


@dataclass
class CalculatedTariff:
    code: str            # shartnoma yaratishda `period` sifatida yuboriladi
    months: int
    total: Decimal       # mijoz jami to'laydigan (provayder ustamasi bilan)
    month: Decimal       # oylik to'lov
    markup_percent: Decimal | None = None
    available: bool = True
    error: str = ""


@dataclass
class CreatedContract:
    contract_id: str     # holat/tasdiq uchun
    order_ref: str       # bekor qilish uchun (Uzum: paymart_client.order)
    webview_url: str     # mijoz shu yerda imzolaydi
    month: Decimal = Decimal("0")
    total: Decimal = Decimal("0")
    act_url: str = ""


@dataclass
class ContractState:
    contract_status: int  # 0 tasdiqlanmagan, 1 faol, 2 moderatsiya, 3/4 muddati o'tgan, 5 bekor, 9 yopilgan
    is_signed: bool
    extra: dict = field(default_factory=dict)


class Provider:
    code = ""
    title = ""
    available = True

    def check_buyer(self, phone: str) -> BuyerStatus: ...

    def calculate(self, buyer_id, lines: list[Line]) -> list[CalculatedTariff]: ...

    def create_contract(self, buyer_id, tariff_code, lines, ext_order_id, callback="") -> CreatedContract: ...

    def contract_state(self, contract_id) -> ContractState: ...

    def confirm(self, contract_id) -> str:
        """Faollashtiradi, imzolangan akt havolasini qaytaradi."""

    def cancel(self, order_ref) -> None: ...
