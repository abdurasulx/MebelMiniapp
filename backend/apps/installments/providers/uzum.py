"""Uzum Nasiya Partner API 1.0.2 (https://merchants-api.uzumnasiya.uz) — jonli adapter.

Spetsifikatsiya: docs/NASIYA_UZUM_API.md. Sandbox va token yo'qligi uchun bu
adapter HAQIQIY serverga qarshi sinalmagan, faqat hujjat namunalari bilan
(tests). Quyidagi `TODO(Uzum)` joylar menejerdan tasdiqlanishi shart."""

from decimal import Decimal

import requests
from django.conf import settings

from .base import (
    BuyerStatus,
    CalculatedTariff,
    ContractState,
    CreatedContract,
    Provider,
    ProviderError,
    ProviderRefused,
    ProviderUnavailable,
)

# TODO(Uzum): mijoz holat kodlari jadvali spetsifikatsiyada yo'q. Boshqa jamoa
# kuzatuvi: 4 — tasdiqlangan (faqat shu holat xarid qila oladi), 403 — rad.
VERIFIED_STATUS = 4
REFUSED_STATUSES = {403}

ACTIVATED_OK = {0, 4010}  # confirm: muvaffaqiyat yoki allaqachon faol


class UzumNasiyaProvider(Provider):
    code = "uzum"
    title = "Uzum Nasiya"

    def __init__(self):
        self.base = getattr(settings, "UZUM_NASIYA_BASE_URL", "https://merchants-api.uzumnasiya.uz").rstrip("/")
        self.token = getattr(settings, "UZUM_NASIYA_TOKEN", "")
        # TODO(Uzum): mebel uchun kategoriya va birlik ID'lari (bitta juftlik hamma qatorga).
        self.category = int(getattr(settings, "UZUM_NASIYA_CATEGORY_ID", 0) or 0)
        self.unit = int(getattr(settings, "UZUM_NASIYA_UNIT_ID", 0) or 0)
        self.available = bool(self.token and self.category > 0 and self.unit > 0)

    # --- transport ----------------------------------------------------------
    def _post(self, path, payload):
        if not self.available:
            raise ProviderUnavailable("Uzum Nasiya sozlanmagan (token/kategoriya/birlik)", sent=False)
        try:
            resp = requests.post(
                self.base + path,
                json=payload,
                headers={"Authorization": f"Bearer {self.token}"},
                timeout=(5, 20),
            )
        except requests.ConnectTimeout as e:
            raise ProviderUnavailable(str(e), sent=False)
        except requests.ConnectionError as e:
            raise ProviderUnavailable(str(e), sent=False)
        except requests.RequestException as e:  # o'qish vaqti tugadi — so'rov ketgan bo'lishi mumkin
            raise ProviderUnavailable(str(e), sent=True)
        if resp.status_code in (401, 403):
            raise ProviderError("Uzum Nasiya tokeni qabul qilinmadi", code=resp.status_code)
        if resp.status_code >= 500:
            raise ProviderUnavailable(f"Uzum Nasiya xatosi {resp.status_code}", sent=True)
        try:
            body = resp.json()
        except ValueError:
            raise ProviderUnavailable("Uzum Nasiya javobi o'qilmadi", sent=True)
        return resp.status_code, body

    @staticmethod
    def _errors(body):
        errs = body.get("error") or []
        return "; ".join(str(e.get("text", e)) if isinstance(e, dict) else str(e) for e in errs)

    def _ok(self, status, body):
        """HTTP 200 ham xato bo'lishi mumkin: `status` va `response_code` o'qiladi."""
        if status >= 400 or body.get("status") == "error":
            raise ProviderError(self._errors(body) or f"Uzum Nasiya xatosi {status}", code=body.get("response_code"))
        return body.get("data") or {}

    # --- operatsiyalar ------------------------------------------------------
    def check_buyer(self, phone):
        digits = "".join(ch for ch in phone if ch.isdigit())
        status, body = self._post("/api/v1/buyers/check-status", {"phone": int(digits)})
        data = self._ok(status, body)
        raw = data.get("status")
        refused = bool(data.get("is_in_black_list")) or raw in REFUSED_STATUSES or bool(data.get("has_overdue_contracts"))
        reason = ""
        if data.get("is_in_black_list"):
            reason = "Qora ro'yxatda"
        elif data.get("has_overdue_contracts"):
            reason = "Muddati o'tgan shartnoma bor"
        elif raw in REFUSED_STATUSES:
            reason = "Uzum Nasiya xizmatdan foydalanishga ruxsat bermadi"
        return BuyerStatus(
            buyer_id=data.get("buyer_id"),
            verified=(raw == VERIFIED_STATUS and not refused),
            refused=refused,
            refuse_reason=reason,
            registration_url=data.get("webview") or "",
            balance=Decimal(str(data.get("balance") or "0")),
            raw_status=raw,
        )

    def calculate(self, buyer_id, lines):
        payload = {
            "user_id": int(buyer_id),
            "products": [{"product_id": l.product_id or i + 1, "price": l.price, "amount": l.amount} for i, l in enumerate(lines)],
        }
        status, body = self._post("/api/v1/orders/calculate", payload)
        data = body.get("data") if status < 400 and body.get("status") != "error" else self._ok(status, body)
        out = []
        for t in data or []:
            out.append(
                CalculatedTariff(
                    code=t["tariff"], months=int(t["period_months"]), total=Decimal(str(t["total"])),
                    month=Decimal(str(t["month"])), available=bool(t.get("is_available", True)) and t.get("status", 0) == 0,
                    error=t.get("error_message") or "",
                )
            )
        return out

    def create_contract(self, buyer_id, tariff_code, lines, ext_order_id, callback=""):
        payload = {
            "user_id": int(buyer_id),
            "period": tariff_code,
            "ext_order_id": ext_order_id,
            "products": [
                {
                    "amount": l.amount, "name": l.name, "price": l.price,
                    "category": self.category, "unit_id": self.unit, "product_id": l.product_id or i + 1,
                }
                for i, l in enumerate(lines)
            ],
        }
        if callback:
            payload["callback"] = callback
        status, body = self._post("/api/v1/orders", payload)
        data = self._ok(status, body)
        client = data.get("paymart_client") or {}
        # TODO(Uzum): `paymart_client` tavsifi yo'q: contract_id va order maydonlari taxmin.
        if not client.get("contract_id") or not data.get("webview_path"):
            raise ProviderUnavailable("Uzum Nasiya shartnoma ma'lumotini to'liq qaytarmadi", sent=True)
        return CreatedContract(
            contract_id=str(client["contract_id"]), order_ref=str(client.get("order") or ""),
            webview_url=data["webview_path"], month=Decimal(str(client.get("price_month") or "0")),
            total=Decimal(str(client.get("total") or "0")), act_url=data.get("client_act_pdf") or "",
        )

    def contract_state(self, contract_id):
        status, body = self._post("/api/v1/contracts/check-status", {"contract_id": int(contract_id)})
        data = self._ok(status, body)
        return ContractState(contract_status=int(data.get("contract_status", 0)), is_signed=bool(data.get("is_signed")))

    def confirm(self, contract_id):
        status, body = self._post("/api/v1/contracts/confirm", {"contract_id": int(contract_id)})
        code = body.get("response_code", 0)
        if code in ACTIVATED_OK and (status < 400 or code == 4010):
            return (body.get("data") or {}).get("client_act_pdf", "") if isinstance(body.get("data"), dict) else ""
        if code in (1000,) or status >= 500:
            raise ProviderUnavailable("Uzum Nasiya texnik xatosi", sent=True)
        raise ProviderRefused(self._errors(body) or f"Tasdiqlab bo'lmadi ({code})", code=code)

    def cancel(self, order_ref):
        status, body = self._post("/api/v1/contracts/cancel", {"contract_id": int(order_ref)})
        code = body.get("response_code", 0)
        if code == 0 and status < 400:
            return
        if code in (1000, 6001) or status >= 500:
            raise ProviderUnavailable("Uzum Nasiya vaqtincha javob bermadi (qayta uriniladi)", sent=True)
        raise ProviderRefused(self._errors(body) or f"Bekor qilib bo'lmadi ({code})", code=code)
