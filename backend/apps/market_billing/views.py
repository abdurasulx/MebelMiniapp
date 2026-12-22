from datetime import date

from rest_framework import permissions, serializers, status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.companies.models import Company

from . import payments, services
from .models import MarketInvoice, TariffTier, TariffVersion


def _own_company(user):
    """Firma egasi o'z firmasi hisobini ko'radi (xodim emas)."""
    company = Company.objects.filter(owner=user, is_deleted=False).first()
    if company is None:
        raise PermissionDenied("Firma topilmadi")
    return company


class InvoiceSerializer(serializers.ModelSerializer):
    status_display = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = MarketInvoice
        fields = ("id", "period", "status", "status_display", "turnover", "min_part", "extra_part", "total",
                  "active_days", "days_in_month", "is_partial", "due_date", "paid_at", "due_amount", "paid_amount")

    due_amount = serializers.SerializerMethodField()
    paid_amount = serializers.SerializerMethodField()

    def get_due_amount(self, obj):
        return payments.due_amount(obj)

    def get_paid_amount(self, obj):
        return payments.paid_amount(obj)


class CurrentBillingView(APIView):
    """`GET /market/billing/current/` — shu oy taxminiy hisob (server hisoblaydi, klientga ishonilmaydi)."""

    permission_classes = (permissions.IsAuthenticated,)

    def get(self, request):
        r = services.estimate_current(_own_company(request.user))
        return Response({
            "period": r["period"], "status": r["status"], "turnover": r["turnover"], "min_part": r["min_part"],
            "extra_part": r["extra_part"], "total": r["total"], "active_days": r["active_days"],
            "is_partial": r["is_partial"], "next": r["next"], "balance": r["balance"], "lines": r["lines"],
        })


class InvoiceListView(APIView):
    permission_classes = (permissions.IsAuthenticated,)

    def get(self, request):
        qs = MarketInvoice.objects.filter(company=_own_company(request.user), is_deleted=False)
        return Response(InvoiceSerializer(qs[:60], many=True).data)


class InvoiceDetailView(APIView):
    permission_classes = (permissions.IsAuthenticated,)

    def get(self, request, pk):
        inv = MarketInvoice.objects.filter(pk=pk, company=_own_company(request.user), is_deleted=False).first()
        if inv is None:
            raise PermissionDenied("Hisob topilmadi")
        return Response({**InvoiceSerializer(inv).data, "lines": inv.lines,
                         "credits": [{"amount": c.amount, "reason": c.reason} for c in inv.credits.all()]})


class TariffVersionsView(APIView):
    """`GET/POST /admin/market/tariff-versions/` — faqat platforma admini. Yangi versiya KELGUSI oy boshidan."""

    permission_classes = (permissions.IsAuthenticated,)

    def _admin(self, request):
        if request.user.role != "platform_admin":
            raise PermissionDenied("Faqat platforma administratori")

    def get(self, request):
        self._admin(request)
        return Response([{"id": v.id, "effective_from": v.effective_from, "min_fee": v.min_fee, "trial_days": v.trial_days,
                          "due_days": v.due_days, "tiers": [{"upper_limit": t.upper_limit, "total_fee": t.total_fee} for t in v.tiers.all()]}
                         for v in TariffVersion.objects.filter(is_deleted=False)])

    def post(self, request):
        self._admin(request)
        d = request.data
        try:
            eff = date.fromisoformat(d.get("effective_from"))
        except (TypeError, ValueError):
            raise ValidationError({"effective_from": "YYYY-MM-DD"})
        today = date.today()
        nxt = date(today.year + (today.month == 12), today.month % 12 + 1, 1)
        if eff.day != 1 or eff < nxt:
            raise ValidationError({"effective_from": "Kuchga kirish sanasi kelgusi oy(lar) 1-sanasi bo'lsin"})
        tiers = d.get("tiers") or []
        min_fee = int(d.get("min_fee", 50_000))
        last_limit = last_total = 0
        for t in tiers:
            lim, tot = int(t["upper_limit"]), int(t["total_fee"])
            if lim <= last_limit or tot < last_total or tot < min_fee:
                raise ValidationError({"tiers": "Chegaralar o'sishi va jami to'lov kamaymasligi shart, jami minimaldan kam bo'lmasin"})
            last_limit, last_total = lim, tot
        if not tiers:
            raise ValidationError({"tiers": "Oraliqlar kerak"})
        if TariffVersion.objects.filter(effective_from=eff).exists():
            return Response({"detail": "Bu sana uchun versiya bor"}, status=status.HTTP_409_CONFLICT)
        v = TariffVersion.objects.create(effective_from=eff, min_fee=min_fee, trial_days=int(d.get("trial_days", 30)),
                                         due_days=int(d.get("due_days", 5)), created_by=request.user, note=(d.get("note") or "")[:255])
        for t in tiers:
            TariffTier.objects.create(version=v, upper_limit=int(t["upper_limit"]), total_fee=int(t["total_fee"]))
        return Response({"id": v.id}, status=status.HTTP_201_CREATED)


class InvoicePaymentView(APIView):
    """`POST /market/billing/invoices/<id>/payments/` — Click to'lov havolasini beradi. Summa serverda
    hisoblanadi (klient yuborgan summaga ishonilmaydi); to'lovni Click callback tasdiqlaydi."""

    permission_classes = (permissions.IsAuthenticated,)

    def post(self, request, pk):
        inv = MarketInvoice.objects.filter(pk=pk, company=_own_company(request.user), is_deleted=False).first()
        if inv is None:
            raise PermissionDenied("Hisob topilmadi")
        if not payments.configured():
            return Response({"detail": "Onlayn to'lov hali ulanmagan"}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        due = payments.due_amount(inv)
        if due <= 0:
            raise ValidationError("Bu hisob bo'yicha to'lanadigan qoldiq yo'q")
        return Response({"amount": due, "payment_url": payments.payment_url(inv, due)})


class ClickCallbackView(APIView):
    """Click Shop API: Prepare (action=0) va Complete (action=1). Ochiq endpoint — himoya imzo (MD5, SECRET_KEY)."""

    permission_classes = (permissions.AllowAny,)
    authentication_classes = ()
    throttle_classes = ()

    def post(self, request):
        return Response(payments.handle(request.data))
