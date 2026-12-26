from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db.models import Q
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.generics import ListAPIView
from rest_framework.response import Response
from rest_framework.views import APIView

from . import billing, services
from .models import ARMaterial, ARPlan, ARProject, ARSession, ARSubscription
from .permissions import HasARPro, IsPlatformAdmin, ProjectsAccess
from .serializers import (
    ARMaterialAdminSerializer,
    ARProjectSerializer,
    ARMaterialSerializer,
    ARPlanAdminSerializer,
    ARPlanPublicSerializer,
    ARSubscriptionAdminSerializer,
)

User = get_user_model()


class EntitlementView(APIView):
    """`GET /ar/entitlements/` — joriy foydalanuvchining PRO huquqi (UI shu javobga qarab PRO vositalarini
    ko'rsatadi yoki umuman ko'rsatmaydi)."""

    permission_classes = (permissions.IsAuthenticated,)

    def get(self, request):
        return Response(services.entitlement(request.user))


class PlansView(APIView):
    """`GET /ar/plans/` — faol tariflar (chegirma hisobga olingan narx bilan). Obuna sahifasi uchun."""

    permission_classes = (permissions.AllowAny,)

    def get(self, request):
        plans = ARPlan.objects.filter(is_active=True, is_deleted=False)
        return Response(ARPlanPublicSerializer(plans, many=True).data)


class MaterialListView(ListAPIView):
    """`GET /ar/materials/` — ruxsat etilgan materiallar katalogi. FAQAT PRO."""

    permission_classes = (HasARPro,)
    serializer_class = ARMaterialSerializer
    pagination_class = None

    def get_queryset(self):
        qs = ARMaterial.objects.filter(is_active=True, is_deleted=False)
        kind = self.request.query_params.get("kind")
        return qs.filter(kind=kind) if kind else qs


class VerifyPurchaseView(APIView):
    """`POST /ar/subscriptions/verify/` — do'kon xaridini serverda tekshirish (Apple IAP / Google Play).
    Birinchi bosqichda yoqilmagan (501); arxitektura tayyor (`billing.py`)."""

    permission_classes = (permissions.IsAuthenticated,)

    def post(self, request):
        provider = request.data.get("provider", "")
        try:
            purchase = billing.get_provider(provider).verify(request.data)
            sub = billing.apply_verified_purchase(request.user, purchase)
        except billing.ProviderNotConfigured as exc:
            return Response({"code": "BILLING_NOT_ENABLED", "detail": str(exc)}, status=status.HTTP_501_NOT_IMPLEMENTED)
        return Response(ARSubscriptionAdminSerializer(sub).data, status=status.HTTP_201_CREATED)


class BillingWebhookView(APIView):
    """`POST /ar/billing/webhooks/<provider>/` — imzolangan, idempotent billing hodisalari (keyingi bosqich)."""

    authentication_classes = ()
    permission_classes = (permissions.AllowAny,)

    def post(self, request, provider):
        try:
            billing.get_provider(provider).parse_webhook(dict(request.headers), request.body)
        except billing.ProviderNotConfigured as exc:
            return Response({"code": "BILLING_NOT_ENABLED", "detail": str(exc)}, status=status.HTTP_501_NOT_IMPLEMENTED)
        return Response(status=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------- superadmin


class ARPlanAdminViewSet(viewsets.ModelViewSet):
    """Superadmin: tarif narxi, davri, chegirma, funksiyalar va limitlar."""

    permission_classes = (IsPlatformAdmin,)
    serializer_class = ARPlanAdminSerializer
    pagination_class = None
    http_method_names = ("get", "post", "patch", "put", "delete", "head", "options")

    def get_queryset(self):
        return ARPlan.objects.filter(is_deleted=False)

    def perform_destroy(self, instance):
        if instance.subscriptions.filter(is_deleted=False).exists():
            raise ValidationError("Obunalari bor tarifni o'chirib bo'lmaydi — uni nofaol qiling")
        instance.is_deleted = True
        instance.is_active = False
        instance.save(update_fields=["is_deleted", "is_active", "updated_at"])


def _resolve_user(value):
    value = (value or "").strip()
    if not value:
        raise ValidationError({"user": "Foydalanuvchi (id, email yoki telefon) kerak"})
    qs = User.objects.filter(Q(email__iexact=value) | Q(phone=value))
    try:
        qs = qs | User.objects.filter(pk=value)
    except Exception:  # noto'g'ri UUID
        pass
    user = qs.first()
    if user is None:
        raise ValidationError({"user": "Foydalanuvchi topilmadi"})
    return user


class ARSubscriptionAdminViewSet(viewsets.ReadOnlyModelViewSet):
    """Superadmin: obunalar ro'yxati; qo'lda berish (`grant`), bekor qilish (`cancel`), statistika."""

    permission_classes = (IsPlatformAdmin,)
    serializer_class = ARSubscriptionAdminSerializer

    def get_queryset(self):
        qs = ARSubscription.objects.filter(is_deleted=False).select_related("user", "plan")
        p = self.request.query_params
        if p.get("status") == "current":
            now = timezone.now()
            qs = qs.filter(status__in=("active", "canceled"), starts_at__lte=now, expires_at__gt=now)
        elif p.get("status"):
            qs = qs.filter(status=p["status"])
        if p.get("provider"):
            qs = qs.filter(provider=p["provider"])
        q = (p.get("q") or "").strip()
        if q:
            qs = qs.filter(
                Q(user__email__icontains=q) | Q(user__phone__icontains=q)
                | Q(user__first_name__icontains=q) | Q(user__last_name__icontains=q)
            )
        return qs

    @action(detail=False, methods=["post"])
    def grant(self, request):
        """Body: user (id/email/telefon), plan (id yoki code) YOKI days, note, free (default true).
        Faol obuna bo'lsa muddat UNING USTIGA qo'shiladi."""
        d = request.data
        user = _resolve_user(d.get("user"))
        plan = None
        if d.get("plan"):
            plan = ARPlan.objects.filter(Q(code=d["plan"]) | Q(pk=d["plan"]) if _is_uuid(d["plan"]) else Q(code=d["plan"])).first()
            if plan is None:
                raise ValidationError({"plan": "Tarif topilmadi"})
        days = d.get("days")
        expires_at = None
        if d.get("expires_at"):
            expires_at = parse_datetime(str(d["expires_at"]))
            if expires_at is None:
                raise ValidationError({"expires_at": "Sana formati noto'g'ri (ISO 8601)"})
            if timezone.is_naive(expires_at):
                expires_at = timezone.make_aware(expires_at)
        if days is not None:
            try:
                days = int(days)
            except (TypeError, ValueError):
                raise ValidationError({"days": "Kunlar butun son bo'lishi kerak"})
            if not 1 <= days <= 3650:
                raise ValidationError({"days": "1 dan 3650 kungacha"})
        if plan is None and days is None and expires_at is None:
            raise ValidationError("Tarif yoki kunlar soni kerak")
        is_free = str(d.get("free", True)).lower() not in ("false", "0", "no")
        try:
            sub = services.grant(
                user, plan=plan, days=days, expires_at=expires_at,
                provider=ARSubscription.Provider.PROMO if is_free else ARSubscription.Provider.MANUAL,
                note=str(d.get("note", "")), granted_by=request.user, is_free=is_free,
            )
        except ValueError as exc:
            raise ValidationError(str(exc))
        return Response(self.get_serializer(sub).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        """Body: immediately (default true) — darhol yoki muddat oxirigacha."""
        sub = self.get_object()
        immediately = str(request.data.get("immediately", True)).lower() not in ("false", "0", "no")
        services.cancel(sub, immediately=immediately)
        return Response(self.get_serializer(sub).data)

    @action(detail=False, methods=["get"])
    def stats(self, request):
        now = timezone.now()
        current = ARSubscription.objects.filter(
            is_deleted=False, status__in=("active", "canceled"), starts_at__lte=now, expires_at__gt=now
        )
        soon = current.filter(expires_at__lte=now + timedelta(days=7)).count()
        return Response(
            {
                "active": current.values("user").distinct().count(),
                "free": current.filter(is_free=True).values("user").distinct().count(),
                "paid": current.filter(is_free=False).values("user").distinct().count(),
                "expiring_7d": soon,
                "projects": ARProject.objects.filter(is_deleted=False).count(),
                "sessions_24h": ARSession.objects.filter(started_at__gte=now - timedelta(days=1)).count(),
                "ai_gpu_ms_24h": sum(ARSession.objects.filter(started_at__gte=now - timedelta(days=1)).values_list("gpu_ms", flat=True)),
            }
        )


def _is_uuid(value):
    import uuid

    try:
        uuid.UUID(str(value))
        return True
    except ValueError:
        return False


class ARMaterialAdminViewSet(viewsets.ModelViewSet):
    """Superadmin: material katalogi (plitka/oboy...) — keyin VIDA Market mahsulotlari shu yerga qo'shiladi."""

    permission_classes = (IsPlatformAdmin,)
    serializer_class = ARMaterialAdminSerializer
    pagination_class = None

    def get_queryset(self):
        qs = ARMaterial.objects.filter(is_deleted=False)
        kind = self.request.query_params.get("kind")
        return qs.filter(kind=kind) if kind else qs

    def perform_destroy(self, instance):
        instance.is_deleted = True
        instance.is_active = False
        instance.save(update_fields=["is_deleted", "is_active", "updated_at"])


class SessionCreateView(APIView):
    """`POST /ar/sessions/` — PRO sessiya yaratish (entitlement tekshiriladi). AI WebSocket shu sessiyaga ulanadi.
    Cheklov: bir foydalanuvchida bir vaqtda faol sessiyalar va kunlik sessiyalar soni tarif limitiga ko'ra."""

    permission_classes = (HasARPro,)

    def post(self, request):
        ent = services.entitlement(request.user)
        limits = ent.get("limits", {})
        max_active = int(limits.get("max_active_sessions", 2))
        per_day = int(limits.get("sessions_per_day", 50))
        now = timezone.now()
        # Eskirgan faol sessiyalarni yopamiz (WS uzilib qolgan bo'lishi mumkin).
        ARSession.objects.filter(user=request.user, status="active", started_at__lt=now - timedelta(hours=2)).update(
            status="ended", ended_at=now
        )
        if ARSession.objects.filter(user=request.user, status="active").count() >= max_active:
            return Response({"code": "AR_SESSION_LIMIT", "detail": "Faol sessiyalar soni chegaraga yetdi"}, status=429)
        if ARSession.objects.filter(user=request.user, started_at__gte=now - timedelta(days=1)).count() >= per_day:
            return Response({"code": "AR_DAILY_LIMIT", "detail": "Kunlik sessiya limiti"}, status=429)
        session = ARSession.objects.create(user=request.user)
        return Response({"id": str(session.id), "ws_path": f"/ws/ar/sessions/{session.id}/"}, status=status.HTTP_201_CREATED)


class ARProjectViewSet(viewsets.ModelViewSet):
    """`/ar/projects/` — foydalanuvchining o'z loyihalari (PRO). Soni tarif limitiga (`limits.projects`, default 50) ko'ra."""

    permission_classes = (ProjectsAccess,)
    serializer_class = ARProjectSerializer
    pagination_class = None

    def get_queryset(self):
        return ARProject.objects.filter(user=self.request.user, is_deleted=False).select_related("material")

    def perform_create(self, serializer):
        limit = int(services.entitlement(self.request.user).get("limits", {}).get("projects", 50))
        if self.get_queryset().count() >= limit:
            raise ValidationError({"code": "AR_PROJECT_LIMIT", "detail": f"Loyihalar limiti: {limit}"})
        serializer.save(user=self.request.user)

    def perform_destroy(self, instance):
        instance.is_deleted = True
        instance.save(update_fields=["is_deleted", "updated_at"])

    @action(detail=True, methods=["post"], url_path="add-to-cart")
    def add_to_cart(self, request, pk=None):
        """Smetadagi VIDA Market mahsulotlarini savatga qo'shadi (qatlam materiali `product` ga bog'langan bo'lsa).
        Sinov katalogi materiallari mahsulotga bog'lanmagan — ular `skipped` ro'yxatida qaytadi."""
        from decimal import Decimal

        from apps.cart.models import CartItem

        project = self.get_object()
        layers = (project.data or {}).get("layers", [])
        lines = (project.estimate or {}).get("lines", [])
        added, skipped = [], []
        for i, layer in enumerate(layers):
            line = lines[i] if i < len(lines) else {}
            title = line.get("title") or layer.get("material_id") or f"#{i + 1}"
            qty = int(line.get("qty") or 0)
            mat = ARMaterial.objects.filter(pk=layer.get("material_id")).select_related("product").first() \
                if _is_uuid(layer.get("material_id")) else None
            product = mat.product if mat else None
            variant = None
            if product and product.is_published and not product.is_deleted:
                variant = product.variants.filter(is_deleted=False).order_by("-is_primary", "created_at").first()
            if qty <= 0 or variant is None:
                skipped.append(title)
                continue
            item = CartItem.objects.filter(
                user=request.user, is_deleted=False, product=product, variant=variant,
                width=variant.width, height=variant.height, depth=variant.depth,
            ).first()
            if item:
                item.quantity += qty
                item.save(update_fields=["quantity"])
            else:
                CartItem.objects.create(user=request.user, product=product, variant=variant, width=variant.width,
                                        height=variant.height, depth=variant.depth, quantity=qty)
            added.append({"title": title, "quantity": qty, "product": str(product.id)})
        return Response({"added": added, "skipped": skipped})
