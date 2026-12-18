from rest_framework import mixins, permissions, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from apps.companies.models import Employee
from apps.companies.views import is_company_owner, user_company

from . import services
from .models import Delivery
from .serializers import DeliverySerializer


class DeliveryViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Yetkazish topshiriqlari. Haydovchi FAQAT o'ziga biriktirilganini ko'radi
    (boshqasiniki — 404); firma egasi o'z firmasining hammasini; platforma
    admini barchasini. Qayta biriktirilgan haydovchi oldingi topshiriqqa (va
    undagi manzilga) endi kira olmaydi — querysetdan chiqib ketadi."""

    serializer_class = DeliverySerializer
    permission_classes = (permissions.IsAuthenticated,)

    def get_queryset(self):
        user = self.request.user
        qs = (
            Delivery.objects.filter(is_deleted=False)
            .select_related("order", "company", "courier__user")
            .prefetch_related("events", "order__items")
        )
        if user.role == "platform_admin":
            pass
        else:
            company = user_company(user)
            if company is not None and is_company_owner(user, company):
                qs = qs.filter(company=company)
            else:
                qs = qs.filter(courier__user=user, courier__is_active=True)
        status_param = self.request.query_params.get("status")
        if status_param == "active":
            qs = qs.filter(status__in=Delivery.ACTIVE_STATUSES)
        elif status_param:
            qs = qs.filter(status=status_param)
        return qs

    def _owner_only(self, delivery):
        user = self.request.user
        if user.role != "platform_admin" and delivery.company.owner_id != user.id:
            raise PermissionDenied("Faqat firma egasi bajaradi")

    @action(detail=True, methods=["post"])
    def assign(self, request, pk=None):
        delivery = self.get_object()
        self._owner_only(delivery)
        employee = Employee.objects.filter(
            pk=request.data.get("courier"), company=delivery.company
        ).first()
        if employee is None:
            raise ValidationError("Haydovchi topilmadi")
        services.assign_courier(delivery, employee, request.user, request.data.get("handover_note", ""))
        return Response(DeliverySerializer(self.get_queryset().get(pk=delivery.pk)).data)

    @action(detail=True, methods=["post"])
    def retry(self, request, pk=None):
        delivery = self.get_object()
        self._owner_only(delivery)
        new = services.retry_delivery(delivery.order, request.user)
        return Response(DeliverySerializer(new).data, status=201)

    def _do(self, request, name):
        delivery = self.get_object()
        updated = services.courier_action(delivery, name, request.user, request.data.get("reason", ""))
        # Rad etgan haydovchi topshiriqdan chiqib ketadi — querysetdan emas, to'g'ridan-to'g'ri.
        return Response(DeliverySerializer(updated).data)

    @action(detail=True, methods=["post"])
    def location(self, request, pk=None):
        """WebSocket uzilganda zaxira yo'li: haydovchi joriy nuqtasini HTTP bilan yuboradi."""
        delivery = self.get_object()
        services.record_location(
            delivery, request.user, request.data.get("lat"), request.data.get("lng"), request.data.get("accuracy_m")
        )
        return Response({"ok": True})

    @action(detail=True, methods=["post"])
    def accept(self, request, pk=None):
        return self._do(request, "accept")

    @action(detail=True, methods=["post"])
    def decline(self, request, pk=None):
        return self._do(request, "decline")

    @action(detail=True, methods=["post"])
    def pickup(self, request, pk=None):
        return self._do(request, "pickup")

    @action(detail=True, methods=["post"])
    def depart(self, request, pk=None):
        return self._do(request, "depart")

    @action(detail=True, methods=["post"])
    def arrive(self, request, pk=None):
        return self._do(request, "arrive")

    @action(detail=True, methods=["post"])
    def deliver(self, request, pk=None):
        return self._do(request, "deliver")

    @action(detail=True, methods=["post"])
    def fail(self, request, pk=None):
        return self._do(request, "fail")
