"""Entitlement (PRO huquqi) va obunani boshqarish — YAGONA haqiqat manbai.
Mijoz ilovalari, WebSocket va PRO API'lar hammasi shu yerdan o'qiydi."""

from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import ARPlan, ARSubscription

DEFAULT_PRO_FEATURES = ["tile", "wallpaper", "grout", "pattern", "projects", "calculator", "estimate"]


def current_subscription(user, now=None):
    """Foydalanuvchining hozir amal qilayotgan obunasi (eng kech tugaydigani) yoki None."""
    if user is None or not getattr(user, "is_authenticated", False):
        return None
    now = now or timezone.now()
    subs = (
        ARSubscription.objects.filter(
            user=user,
            is_deleted=False,
            status__in=(ARSubscription.Status.ACTIVE, ARSubscription.Status.CANCELED),
            starts_at__lte=now,
            expires_at__gt=now,
        )
        .select_related("plan")
        .order_by("-expires_at")
    )
    return subs.first()


def access_until(sub, now=None):
    """Ketma-ket (uzilishsiz) obunalar zanjiri tugaydigan vaqt: muddat qo'shilganda foydalanuvchi
    umumiy tugash sanasini ko'radi."""
    end = sub.expires_at
    while True:
        nxt = (
            ARSubscription.objects.filter(
                user=sub.user, is_deleted=False,
                status__in=(ARSubscription.Status.ACTIVE, ARSubscription.Status.CANCELED),
                starts_at__lte=end, expires_at__gt=end,
            )
            .order_by("-expires_at")
            .first()
        )
        if nxt is None:
            return end
        end = nxt.expires_at


def entitlement(user, now=None) -> dict:
    """`GET /ar/entitlements/` javobi. PRO bo'lmasa features bo'sh — mijoz hech narsa ko'rsatmaydi."""
    now = now or timezone.now()
    sub = current_subscription(user, now)
    if sub is None and _free_for_all(user):
        return {
            "active": True, "plan": None, "expires_at": None, "features": list(DEFAULT_PRO_FEATURES),
            "limits": {}, "source": "free_test", "auto_renew": False, "server_time": now.isoformat(),
        }
    if sub is None:
        return {
            "active": False,
            "plan": None,
            "expires_at": None,
            "features": [],
            "limits": {},
            "source": None,
            "auto_renew": False,
            "server_time": now.isoformat(),
        }
    plan = sub.plan
    return {
        "active": True,
        "plan": plan.code if plan else None,
        "expires_at": access_until(sub, now).isoformat(),
        "features": list(plan.features) if plan and plan.features else list(DEFAULT_PRO_FEATURES),
        "limits": dict(plan.limits) if plan and plan.limits else {},
        "source": sub.provider,
        "auto_renew": sub.auto_renew,
        "canceled": sub.status == ARSubscription.Status.CANCELED,
        "server_time": now.isoformat(),
    }


def _free_for_all(user) -> bool:
    return bool(getattr(settings, "AR_PRO_FREE_FOR_ALL", False)) and getattr(user, "is_authenticated", False)


def has_pro(user) -> bool:
    return current_subscription(user) is not None or _free_for_all(user)


def period_delta(plan: ARPlan) -> timedelta:
    return timedelta(days=365 if plan.billing_period == ARPlan.Period.YEAR else 30)


@transaction.atomic
def grant(user, *, plan=None, days=None, expires_at=None, provider=ARSubscription.Provider.MANUAL,
          external_id="", note="", granted_by=None, is_free=True, auto_renew=False, now=None):
    """Obuna berish. Faol obuna bo'lsa yangisi UNING TUGASHIDAN boshlanadi (muddat qo'shiladi —
    foydalanuvchi to'langan kunlarini yo'qotmaydi)."""
    now = now or timezone.now()
    if expires_at is None and days is None and plan is None:
        raise ValueError("plan, days yoki expires_at kerak")
    existing = current_subscription(user, now)
    starts = existing.expires_at if existing and existing.expires_at > now else now
    if expires_at is None:
        expires_at = starts + (timedelta(days=int(days)) if days is not None else period_delta(plan))
    if expires_at <= starts:
        raise ValueError("Tugash vaqti boshlanishdan keyin bo'lishi kerak")
    return ARSubscription.objects.create(
        user=user, plan=plan, provider=provider, external_id=external_id, status=ARSubscription.Status.ACTIVE,
        starts_at=starts if existing else now, expires_at=expires_at, auto_renew=auto_renew, is_free=is_free,
        granted_by=granted_by, note=note[:255],
    )


@transaction.atomic
def cancel(subscription: ARSubscription, *, immediately=True, now=None):
    """immediately=True — darhol bekor (PRO huquqi shu zahoti yo'qoladi); False — avto-yangilanish
    to'xtaydi, to'langan muddat oxirigacha ishlaydi."""
    now = now or timezone.now()
    subscription.canceled_at = now
    subscription.auto_renew = False
    if immediately:
        subscription.status = ARSubscription.Status.REVOKED
        subscription.expires_at = min(subscription.expires_at, now)
    else:
        subscription.status = ARSubscription.Status.CANCELED
    subscription.save(update_fields=["status", "expires_at", "auto_renew", "canceled_at", "updated_at"])
    return subscription


def expire_due(now=None) -> int:
    """Muddati tugaganlarni 'expired' qilib belgilaydi (huquq baribir expires_at bo'yicha hisoblanadi)."""
    now = now or timezone.now()
    return ARSubscription.objects.filter(
        status__in=(ARSubscription.Status.ACTIVE, ARSubscription.Status.CANCELED), expires_at__lte=now
    ).update(status=ARSubscription.Status.EXPIRED)
