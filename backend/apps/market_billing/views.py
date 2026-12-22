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
                  "active_days", "days_in_month", "is_partial", "due_date", "paid_at", "due_amount", "paid_amount",
                  "is_test", "note")

    due_amount = serializers.SerializerMethodField()
    paid_amount = serializers.SerializerMethodField()

    def get_due_amount(self, obj):
        return payments.due_amount(obj)

    def get_paid_amount(self, obj):
        return payments.paid_amount(obj)


def build_summary(company, period, now=None):
    """Tanlangan davr xulosasi (hamma summa serverda). Yopilgan oyda hisob (invoice) qiymatlari ishlatiladi."""
    from django.utils import timezone as tz

    now = now or tz.now()
    current_period = services.first_of_month(tz.localtime(now).date())
    invoice = MarketInvoice.objects.filter(company=company, period=period, is_deleted=False, is_test=False).first()
    r = services.compute(company, period, now=now)
    version = (invoice.tariff_version if invoice and invoice.tariff_version_id else None) or r["version"]
    tiers = [{"upper_limit": t.upper_limit, "total_fee": t.total_fee} for t in version.tiers.all()] if version else []
    if invoice:
        net, fee, minimum, status = invoice.turnover, invoice.total, invoice.min_part, invoice.status
        extra = invoice.extra_part
    else:
        net, fee, minimum, status = r["turnover"], r["total"], r["min_part"], r["status"]
        extra = r["extra_part"]
    cur_tier = nxt = None
    if version and status == MarketInvoice.Status.DUE:
        cur_tier = services.tier_for(version, net)
        if cur_tier:
            nxt = version.tiers.filter(upper_limit__gt=cur_tier.upper_limit).order_by("upper_limit").first()
    closed = bool(invoice) or period < current_period
    due = payments.due_amount(invoice) if invoice else None
    return {
        "period": period.strftime("%Y-%m"),
        "mode": "live" if payments.configured() else "simulation",
        "period_status": "closed" if closed else "open",
        "status": status,
        "is_free_trial": status == MarketInvoice.Status.TRIAL,
        "tariff_version": version.effective_from.isoformat() if version else None,
        "net_sales_uzs": net,
        "estimated_fee_uzs": fee if status == MarketInvoice.Status.DUE else None,
        "minimum_component_uzs": minimum,
        "extra_component_uzs": extra,
        "is_partial": invoice.is_partial if invoice else r["is_partial"],
        "active_days": invoice.active_days if invoice else r["active_days"],
        "days_in_month": invoice.days_in_month if invoice else r["days_in_month"],
        "min_fee_uzs": version.min_fee if version else None,
        "current_tier_max_uzs": cur_tier.upper_limit if cur_tier else None,
        "next_tier_start_uzs": (cur_tier.upper_limit + 1) if (cur_tier and nxt) else None,
        "next_fee_uzs": nxt.total_fee if nxt else None,
        "next_difference_uzs": (nxt.total_fee - cur_tier.total_fee) if (nxt and cur_tier) else None,
        "until_next_uzs": (cur_tier.upper_limit - net) if (cur_tier and nxt) else None,
        "max_tier_reached": bool(cur_tier and not nxt),
        "amount_due_uzs": due,
        "can_pay": bool(invoice and due and due > 0 and payments.configured()),
        "invoice_id": str(invoice.id) if invoice else None,
        "balance_uzs": services.balance(company),
        "tiers": tiers,
        "lines": invoice.lines if invoice else r["lines"],
    }


class CurrentBillingView(APIView):
    """`GET /market/billing/current/?period=YYYY-MM` — tanlangan davr xulosasi (standart: joriy oy, Toshkent vaqti).
    Kelgusi oylar rad etiladi. Server firma va rolni tekshiradi."""

    permission_classes = (permissions.IsAuthenticated,)

    def get(self, request):
        from datetime import date as _date

        from django.utils import timezone as tz

        company = _own_company(request.user)
        today = tz.localtime(tz.now()).date()
        raw = request.query_params.get("period")
        if raw:
            try:
                y, m = (int(x) for x in raw.split("-"))
                period = _date(y, m, 1)
            except ValueError:
                raise ValidationError({"period": "YYYY-MM"})
            if period > _date(today.year, today.month, 1):
                raise ValidationError({"period": "Kelgusi oyni tanlab bo'lmaydi"})
        else:
            period = _date(today.year, today.month, 1)
        return Response(build_summary(company, period))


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

    def get(self, request):
        """Brauzerda ochib tekshirish uchun: manzil to'g'ri backend'ga yetib kelganini ko'rsatadi."""
        return Response({"ok": True, "service": "click-callback", "configured": payments.configured()})

    def post(self, request):
        import logging

        data = request.data
        result = payments.handle(data)
        # Sinash/nosozlikni topish uchun: imzo/kalitlar logga YOZILMAYDI.
        logging.getLogger(__name__).info(
            "click action=%s trans=%s order=%s amount=%s -> error=%s",
            data.get("action"), data.get("click_trans_id"), data.get("merchant_trans_id"), data.get("amount"), result.get("error"),
        )
        return Response(result)


class AdminTestInvoicesView(APIView):
    """`GET/POST /admin/market/test-invoices/` — FAQAT platforma admini. Click'ni sinash uchun firma nomiga
    kichik summali SINOV hisobi yaratadi; firma uni "Market tarifi" sahifasida to'laydi. Haqiqiy oy hisobi,
    aylanma va tarifga ta'sir qilmaydi."""

    permission_classes = (permissions.IsAuthenticated,)

    def _admin(self, request):
        if request.user.role != "platform_admin":
            raise PermissionDenied("Faqat platforma administratori")

    @staticmethod
    def _row(inv):
        pays = [
            {"status": p.status, "amount": p.amount, "click_trans_id": p.click_trans_id,
             "paid_at": p.paid_at, "created_at": p.created_at}
            for p in inv.payments.all().order_by("created_at")
        ]
        return {
            "id": str(inv.id), "company": inv.company.name, "company_slug": inv.company.slug, "amount": inv.total,
            "note": inv.note, "created_at": inv.created_at, "paid_at": inv.paid_at,
            "due_amount": payments.due_amount(inv), "payments": pays,
        }

    def get(self, request):
        self._admin(request)
        qs = MarketInvoice.objects.filter(is_test=True, is_deleted=False).select_related("company").prefetch_related("payments")[:50]
        return Response({
            "click_configured": payments.configured(),
            # Click kabinetiga (Prepare va Complete) kiritiladigan manzil: aynan shu API domeni.
            "callback_url": f"https://{request.get_host()}/api/v1/payments/click/",
            "items": [self._row(i) for i in qs],
        })

    def post(self, request):
        self._admin(request)
        slug = request.data.get("company")
        company = Company.objects.filter(slug=slug, is_deleted=False).first()
        if company is None:
            raise ValidationError({"company": "Firma topilmadi"})
        try:
            inv = services.create_test_invoice(company, request.data.get("amount"), request.user, request.data.get("note", ""))
        except (TypeError, ValueError) as e:
            raise ValidationError({"amount": str(e)})
        return Response(self._row(inv), status=status.HTTP_201_CREATED)

    def delete(self, request):
        """Hali to'lanmagan sinov hisobini bekor qiladi (`?id=`)."""
        self._admin(request)
        inv = MarketInvoice.objects.filter(pk=request.query_params.get("id"), is_test=True, is_deleted=False).first()
        if inv is None:
            raise ValidationError({"id": "Sinov hisobi topilmadi"})
        if inv.payments.exists():
            raise ValidationError({"id": "To'lov urinishi bo'lgan hisobni o'chirib bo'lmaydi"})
        inv.is_deleted = True
        inv.save(update_fields=["is_deleted", "updated_at"])
        return Response(status=status.HTTP_204_NO_CONTENT)
