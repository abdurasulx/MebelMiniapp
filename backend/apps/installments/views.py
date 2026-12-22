from django.conf import settings
from rest_framework import permissions, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.companies.views import is_company_owner, user_company
from apps.orders.models import Order

from . import services
from .models import FirmPayable
from .providers import PROVIDER_CODES, ProviderError, ProviderUnavailable, get_provider


class RatesView(APIView):
    """`GET /installments/rates/` — ochiq: mahsulot sahifasida nasiya narxini hisoblash uchun.
    Provayder KOMISSIYASI chiqarilmaydi: faqat tayyor ko'paytirgich (`factor` = VIDA
    ustamasi va komissiya qoplamasi) va mijoz ustamasi (`markup`). `estimated=true` —
    ustama taxminiy, haqiqiysi shartnoma hisobida (calculate) aniq bo'ladi."""

    permission_classes = (permissions.AllowAny,)

    def get(self, request):
        data = {}
        for code in PROVIDER_CODES:
            provider = get_provider(code)
            terms = {}
            for months in sorted(int(m) for m in (getattr(settings, "INSTALLMENT_RATES", {}).get(code) or {})):
                commission, markup = services.rate_for(code, months)
                terms[str(months)] = {
                    "factor": float(services.provider_price(1, commission) ),
                    "markup": float(markup),
                }
            data[code] = {
                "available": bool(provider and provider.available),
                "estimated": True,
                "terms": terms,
            }
        return Response({"vida_markup_percent": float(services.markup_percent()), "providers": data})


class EligibilityView(APIView):
    """`GET /installments/eligibility/?provider=uzum` — mijoz provayderda tasdiqlanganmi
    (mahsulot sahifasida buyurtmadan OLDIN ko'rsatiladi)."""

    permission_classes = (permissions.IsAuthenticated,)

    def get(self, request):
        code = request.query_params.get("provider", "uzum")
        provider = get_provider(code)
        base = {"provider": code, "months": list(services.ALLOWED_MONTHS), "markup_percent": services.markup_percent()}
        if provider is None:
            return Response({**base, "state": "disabled", "detail": "Nasiya hozircha o'chiq"})
        if not provider.available:
            return Response({**base, "state": "coming_soon", "detail": f"{provider.title} tez orada ishga tushadi"})
        if not request.user.phone_verified or not request.user.phone:
            return Response({**base, "state": "phone_required", "detail": "Avval telefon raqamingizni tasdiqlang"})
        try:
            buyer = provider.check_buyer(services.phone_digits(request.user))
        except ProviderUnavailable:
            return Response({**base, "state": "unavailable", "detail": f"{provider.title} hozir javob bermayapti"})
        except ProviderError as e:
            return Response({**base, "state": "unavailable", "detail": str(e)})
        if buyer.refused:
            return Response({**base, "state": "refused", "detail": buyer.refuse_reason or "Xizmatdan foydalanib bo'lmaydi"})
        if buyer.verified:
            return Response({**base, "state": "verified"})
        return Response({**base, "state": "needs_registration", "registration_url": buyer.registration_url})


def _order_for(request, order_id):
    order = Order.objects.filter(pk=order_id, is_deleted=False).select_related("customer", "company__owner").first()
    if order is None or order.sale_type != Order.SaleType.VIDA_RESALE or not hasattr(order, "installment"):
        raise NotFound("Nasiya buyurtmasi topilmadi")
    user = request.user
    company = user_company(user)
    is_owner = company is not None and company.id == order.company_id and is_company_owner(user, company)
    if not (order.customer_id == user.id or is_owner or user.role == "platform_admin"):
        raise NotFound("Nasiya buyurtmasi topilmadi")
    return order


class OrderInstallmentView(APIView):
    """`GET /orders/<id>/installment/` — nasiya holati (havolalar faqat mijozga)."""

    permission_classes = (permissions.IsAuthenticated,)

    def get(self, request, order_id):
        order = _order_for(request, order_id)
        return Response(services.summary(order, request.user))


class OrderInstallmentRefreshView(APIView):
    """`POST /orders/<id>/installment/refresh/` — mijoz sahifani ochganda/imzodan qaytganda holatni yangilaydi."""

    permission_classes = (permissions.IsAuthenticated,)

    def post(self, request, order_id):
        order = _order_for(request, order_id)
        services.sync(order.installment)
        order = Order.objects.get(pk=order.pk)
        return Response(services.summary(order, request.user))


class OrderInstallmentResignView(APIView):
    """`POST /orders/<id>/installment/resign/` — imzo muddati tugagan yoki shartnoma bekor
    bo'lsa, mijoz yangi imzo havolasini so'raydi (firma buyurtmani allaqachon qabul qilgan)."""

    permission_classes = (permissions.IsAuthenticated,)

    def post(self, request, order_id):
        order = _order_for(request, order_id)
        if order.customer_id != request.user.id:
            raise PermissionDenied("Faqat mijoz yangi imzo so'ray oladi")
        if order.status not in (Order.Status.ACCEPTED,):
            raise ValidationError({"detail": "Buyurtma hozir yangi shartnoma yaratishga tayyor emas"})
        contract = services.create_provider_contract(order.installment)
        return Response(services.summary(Order.objects.get(pk=order.pk), request.user))


class FirmPayableSerializer(serializers.ModelSerializer):
    company_name = serializers.CharField(source="company.name", read_only=True)
    order_id = serializers.UUIDField(read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = FirmPayable
        fields = ("id", "order_id", "company", "company_name", "amount", "vida_margin", "status", "status_display", "paid_at", "note", "created_at")
        read_only_fields = fields


class FirmPayableViewSet(viewsets.ReadOnlyModelViewSet):
    """Firmaga to'lov majburiyatlari: firma egasi o'zinikini ko'radi, platforma admini hammasini
    ko'radi va to'langanini belgilaydi."""

    serializer_class = FirmPayableSerializer
    permission_classes = (permissions.IsAuthenticated,)

    def get_queryset(self):
        user = self.request.user
        qs = FirmPayable.objects.filter(is_deleted=False).select_related("company")
        if user.role == "platform_admin":
            return qs
        company = user_company(user)
        if company is not None and is_company_owner(user, company):
            return qs.filter(company=company)
        return qs.none()

    @action(detail=True, methods=["post"])
    def mark_paid(self, request, pk=None):
        from django.utils import timezone

        if request.user.role != "platform_admin":
            raise PermissionDenied("Faqat platforma administratori to'lovni belgilaydi")
        payable = self.get_object()
        if payable.status == FirmPayable.Status.PAID:
            raise ValidationError({"detail": "Allaqachon to'langan"})
        payable.status = FirmPayable.Status.PAID
        payable.paid_at = timezone.now()
        payable.paid_by = request.user
        payable.note = str(request.data.get("note", ""))[:255]
        payable.save()
        return Response(FirmPayableSerializer(payable).data)
