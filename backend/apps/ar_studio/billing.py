"""Do'kon billing integratsiyasi uchun TAYYOR abstraksiya (Apple IAP / Google Play Billing).

Birinchi bosqichda faqat `manual` (superadmin) ishlaydi. Apple/Google provayderlari keyingi bosqichda
`BaseProvider.verify` ni amalga oshiradi; qolgan tizim (entitlement, idempotentlik, webhook marshruti)
o'zgarmaydi. Har bir haqiqiy xarid `apply_verified_purchase` orqali o'tadi — (provider, external_id)
bo'yicha IDEMPOTENT: webhook takrorlansa ikkinchi obuna yaratilmaydi, refund/revoke obunani yopadi.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from django.db import IntegrityError, transaction

from .models import ARPlan, ARSubscription
from . import services


class ProviderNotConfigured(Exception):
    pass


@dataclass
class VerifiedPurchase:
    provider: str
    external_id: str  # original transaction id / purchase token
    plan_code: str
    expires_at: datetime
    auto_renew: bool = True
    revoked: bool = False  # refund / revoke hodisasi


class BaseProvider:
    code = ""

    def verify(self, payload: dict) -> VerifiedPurchase:  # pragma: no cover - interfeys
        raise NotImplementedError

    def parse_webhook(self, headers: dict, body: bytes) -> Optional[VerifiedPurchase]:  # pragma: no cover
        raise NotImplementedError


class UnconfiguredProvider(BaseProvider):
    def __init__(self, code):
        self.code = code

    def verify(self, payload):
        raise ProviderNotConfigured(f"{self.code} billing hali yoqilmagan")

    def parse_webhook(self, headers, body):
        raise ProviderNotConfigured(f"{self.code} billing hali yoqilmagan")


PROVIDERS = {
    ARSubscription.Provider.APPLE: UnconfiguredProvider("apple"),
    ARSubscription.Provider.GOOGLE: UnconfiguredProvider("google"),
}


def get_provider(code) -> BaseProvider:
    provider = PROVIDERS.get(code)
    if provider is None:
        raise ProviderNotConfigured(f"Noma'lum billing provayder: {code}")
    return provider


@transaction.atomic
def apply_verified_purchase(user, purchase: VerifiedPurchase) -> ARSubscription:
    """Tekshirilgan xaridni obunaga aylantiradi (idempotent)."""
    existing = ARSubscription.objects.filter(provider=purchase.provider, external_id=purchase.external_id).first()
    if purchase.revoked:
        if existing:
            services.cancel(existing, immediately=True)
        return existing
    plan = ARPlan.objects.filter(code=purchase.plan_code).first()
    if existing:
        existing.expires_at = purchase.expires_at
        existing.auto_renew = purchase.auto_renew
        existing.status = ARSubscription.Status.ACTIVE
        existing.plan = plan or existing.plan
        existing.save(update_fields=["expires_at", "auto_renew", "status", "plan", "updated_at"])
        return existing
    try:
        return services.grant(
            user, plan=plan, expires_at=purchase.expires_at, provider=purchase.provider,
            external_id=purchase.external_id, is_free=False, auto_renew=purchase.auto_renew,
        )
    except IntegrityError:  # poyga holati: parallel webhook
        return ARSubscription.objects.get(provider=purchase.provider, external_id=purchase.external_id)
