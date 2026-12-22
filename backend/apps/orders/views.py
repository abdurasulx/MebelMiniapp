from datetime import timedelta

from django.db.models import Avg, Count, DurationField, ExpressionWrapper, F, Sum
from django.db.models.functions import TruncMonth
from django.utils import timezone
from rest_framework import mixins, permissions, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.companies.views import is_company_owner, user_company
from apps.notifications.services import notify_order_status
from apps.workflow.models import StepStatus, WorkflowStepInstance

from .models import Order
from .serializers import OrderCreateSerializer, OrderSerializer
from .services import sell_order_from_stock, stamp_company_response


class OrderViewSet(
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
    mixins.ListModelMixin,
    viewsets.GenericViewSet,
):
    """Mijoz yaratadi va o'zinikini ko'radi; kompaniya (ega/xodim) o'z
    buyurtmalarini ko'radi va statusini boshqaradi; admin hammasini ko'radi."""

    permission_classes = (permissions.IsAuthenticated,)

    def get_serializer_class(self):
        return OrderCreateSerializer if self.action == "create" else OrderSerializer

    def perform_create(self, serializer):
        # Google/Telegram orqali kirgan-u hali telefonini tasdiqlamagan
        # foydalanuvchi buyurtma bera olmaydi — qarang
        # apps/users/views.py: PhoneVerifyRequestView/PhoneVerifyConfirmView.
        if not self.request.user.phone_verified:
            raise PermissionDenied(
                "Buyurtma berish uchun avval telefon raqamingizni SMS-kod bilan tasdiqlang."
            )
        serializer.save()

    def get_queryset(self):
        qs = Order.objects.filter(is_deleted=False).select_related(
            "company", "customer", "installment"
        ).prefetch_related("items")
        user = self.request.user
        if user.role == "platform_admin":
            return qs
        company = user_company(user)
        if company:
            if is_company_owner(user, company):
                return qs.filter(company=company)
            # XAVFSIZLIK: oddiy xodim (usta) butun kompaniyaning barcha
            # buyurtmalarini ko'rmasligi kerak — mobil ilovadagi
            # `_isActiveForMe` bilan BIR XIL mezon: faqat hozir o'zi uchun
            # FAOL (in_progress) yoki BOSHLASH MUMKIN (pending + barcha
            # bog'liqlar tugagan) bosqichi bor buyurtmalar (qarang
            # worker_orders_screen.dart::_isActiveForMe,
            # WorkflowStepInstance.is_available). Shunchaki "unga qachondir
            # tayinlangan" (masalan allaqachon tasdiqlangan/eski) bosqichlar
            # yetarli emas — aks holda mobil va web'da ko'rinadigan
            # buyurtmalar soni mos kelmay qolardi.
            from apps.companies.models import Employee
            from apps.workflow.models import StepStatus, WorkflowStepInstance

            employee = Employee.objects.filter(
                company=company, user=user, is_active=True, is_deleted=False
            ).first()
            if employee is None:
                return qs.none()
            candidate_steps = WorkflowStepInstance.objects.filter(
                company=company,
                employee=employee,
                is_deleted=False,
                status__in=[StepStatus.IN_PROGRESS, StepStatus.PENDING],
                order__isnull=False,
            ).prefetch_related("depends_on")
            active_order_ids = {
                s.order_id
                for s in candidate_steps
                if s.status == StepStatus.IN_PROGRESS or s.is_available
            }
            return qs.filter(company=company, id__in=active_order_ids)
        return qs.filter(customer=user)

    @action(detail=True, methods=["post"])
    def set_status(self, request, pk=None):
        order = self.get_object()
        new_status = request.data.get("status")
        if new_status not in Order.Status.values:
            raise ValidationError("Noto'g'ri status")

        user = request.user
        company = user_company(user)
        # XAVFSIZLIK: `user_company()` egasi VA faol xodimni bir xil deb
        # hisoblaydi, lekin buyurtmani QABUL QILISH/BEKOR QILISH — menejerlik
        # qarori — faqat firma egasiga tegishli bo'lishi kerak (xuddi
        # `set_sold_by`dagi kabi). Aks holda har qanday oddiy usta o'ziga
        # umuman aloqasi yo'q har qanday mijoz buyurtmasini qabul/bekor
        # qila olardi.
        is_company_side = (
            company is not None
            and company.id == order.company_id
            and is_company_owner(user, company)
        )

        if is_company_side or user.role == "platform_admin":
            allowed = Order.TRANSITIONS.get(order.status, [])
        elif order.customer_id == user.id:
            # mijoz faqat yangi buyurtmasini bekor qila oladi
            allowed = [Order.Status.CANCELLED] if order.status == Order.Status.NEW else []
        else:
            raise PermissionDenied("Bu buyurtma sizniki emas")

        if new_status not in allowed:
            raise ValidationError(
                f"'{order.get_status_display()}' holatidan '{new_status}' ga o'tib bo'lmaydi"
            )
        # DESIGNING faqat CUSTOM_PROJECT uchun ma'noli (READY_PRODUCT hech
        # qachon dizayn bosqichidan o'tmaydi — qarang Order.TRANSITIONS).
        if new_status == Order.Status.DESIGNING and order.order_type != Order.OrderType.CUSTOM_PROJECT:
            raise ValidationError("Faqat individual loyiha buyurtmalari loyihalashtirish bosqichiga o'tadi")
        # CUSTOM_PROJECT ishlab chiqarishga faqat dizayn versiyasi
        # tasdiqlangandan keyin o'tishi mumkin (docs §5.2 — mijoz emas,
        # faqat admin/menejer tasdiqlaydi).
        if new_status == Order.Status.IN_PRODUCTION and order.order_type == Order.OrderType.CUSTOM_PROJECT:
            from apps.custom_orders.models import Design

            design = Design.objects.filter(order=order).first()
            if design is None or design.approved_version_id is None:
                raise ValidationError("Ishlab chiqarish faqat dizayn versiyasi tasdiqlangach boshlanadi")
        if new_status == Order.Status.DELIVERING and not order.is_pickup:
            # Faol haydovchi va manzil koordinatasisiz yo'lga chiqish taqiqlanadi
            # (firma admini ham shu tekshiruvdan o'tadi).
            from apps.deliveries.services import active_delivery, ensure_delivery_for_order, has_destination

            delivery = active_delivery(order) or ensure_delivery_for_order(order)
            if delivery is None or delivery.courier_id is None:
                raise ValidationError("Avval yetkazib beruvchi (haydovchi) biriktirilishi kerak")
            if not has_destination(order):
                raise ValidationError("Buyurtma manzili (koordinata) yo'q — yetkazishga chiqib bo'lmaydi")
        if (
            new_status == Order.Status.ACCEPTED
            and not order.customer_confirmed
            and (is_company_side or user.role == "platform_admin")
        ):
            raise ValidationError("Mijoz bu buyurtmani hali tasdiqlamagan")
        if order.sale_type == Order.SaleType.VIDA_RESALE:
            from apps.installments import services as installment_services

            company_side = is_company_side or user.role == "platform_admin"
            if new_status == Order.Status.ACCEPTED and company_side:
                # Qabul qilish = VIDA'ga ulgurji sotishga rozilik: shartnoma yaratiladi,
                # mijoz imzolaydi. Mijoz hali provayderda tasdiqlanmagan bo'lsa qabul qilib bo'lmaydi.
                contract = installment_services.refresh_identity(order.installment)
                if contract.status != contract.Status.IDENTITY_OK:
                    raise ValidationError(
                        f"Mijoz hali {contract.get_provider_display()}da tasdiqlanmagan. "
                        "Tasdiqlangach qabul qilishingiz mumkin"
                    )
                installment_services.create_provider_contract(contract)
            if new_status == Order.Status.IN_PRODUCTION and not installment_services.sale_released(order):
                raise ValidationError("Nasiya shartnomasi hali tasdiqlanmagan: ishlab chiqarish boshlanmaydi")
            if new_status == Order.Status.CANCELLED:
                installment_services.cancel_for_order(order)
        update_fields = ["status", "updated_at"]
        # Mijozning o'zi bekor qilishi firma javobi hisoblanmaydi.
        if (is_company_side or user.role == "platform_admin") and stamp_company_response(order, order.status):
            update_fields.append("responded_at")
        order.status = new_status
        order.save(update_fields=update_fields)
        if new_status == Order.Status.IN_PRODUCTION and order.order_type == Order.OrderType.CUSTOM_PROJECT:
            from apps.custom_orders.services import create_workflow_instances_from_design

            create_workflow_instances_from_design(order, design)
        if new_status == Order.Status.CANCELLED:
            # Bekor qilingan buyurtma ustida ishlab chiqarish to'xtaydi:
            # tugallanmagan bosqichlar bekor qilinadi (ishlatilgan material
            # ombor holatiga qaytariladi).
            from apps.workflow.services import cancel_open_steps_for_order

            cancel_open_steps_for_order(order, user)
        if new_status == Order.Status.READY:
            from apps.deliveries.services import ensure_delivery_for_order

            ensure_delivery_for_order(order)
        if new_status == Order.Status.COMPLETED:
            from apps.deliveries.services import cancel_active_deliveries

            cancel_active_deliveries(order, user)
            from apps.installments.services import on_order_completed

            on_order_completed(order)
        notify_order_status(order)
        return Response(OrderSerializer(order, context={"request": request}).data)

    @action(detail=True, methods=["post"])
    def confirm(self, request, pk=None):
        """Mijoz sotuvchi kiritgan buyurtmani tasdiqlaydi (faqat o'zi).
        Yetkazish bo'lsa mijoz o'z manzil koordinatasini yuboradi — firma
        xizmat hududi shu paytda tekshiriladi."""
        order = self.get_object()
        if order.customer_id != request.user.id:
            raise PermissionDenied("Bu buyurtma sizniki emas")
        if order.status != Order.Status.NEW:
            raise ValidationError("Bu buyurtmani endi tasdiqlab bo'lmaydi")
        if order.customer_confirmed:
            return Response(OrderSerializer(order, context={"request": request}).data)
        update_fields = ["customer_confirmed", "updated_at"]
        if "pickup" in request.data:
            order.is_pickup = bool(request.data.get("pickup"))
            update_fields.append("is_pickup")
        if not order.is_pickup:
            from common.fields import CoordinateField

            try:
                lat = CoordinateField().run_validation(request.data.get("latitude"))
                lng = CoordinateField().run_validation(request.data.get("longitude"))
            except Exception:
                raise ValidationError("Yetkazish uchun manzil joylashuvini yuboring")
            if lat is None or lng is None:
                raise ValidationError("Yetkazish uchun manzil joylashuvini yuboring")
            if not order.company.serves_point(float(lat), float(lng)):
                raise ValidationError("Bu firma sizning hududingizga yetkazib bermaydi")
            order.latitude, order.longitude = lat, lng
            order.address = f"{lat}, {lng}"
            update_fields += ["latitude", "longitude", "address"]
        order.customer_confirmed = True
        order.save(update_fields=update_fields)
        return Response(OrderSerializer(order, context={"request": request}).data)

    @action(detail=True, methods=["get"])
    def tracking(self, request, pk=None):
        """Buyurtma yetkazilishining joriy ko'rinishi (mijoz/firma): holat,
        manzil nuqtasi va — haydovchi yo'lda bo'lsa — oxirgi joylashuv."""
        from apps.deliveries.services import can_view_tracking, tracking_snapshot

        order = self.get_object()
        if not can_view_tracking(request.user, order):
            raise PermissionDenied("Bu buyurtma sizniki emas")
        return Response(tracking_snapshot(order))

    @action(detail=True, methods=["get"])
    def stock_availability(self, request, pk=None):
        """Buyurtma bandlari uchun omborda yetarli tayyor dona bor-yo'qligi —
        firma paneli "Sotildi (ombordan)" tugmasini ko'rsatish/yashirish
        yoki oldindan ko'rsatish uchun (docs "Market buyurtmasi va ombor
        prinsipi" §0-4)."""
        from apps.inventory.services import check_order_stock_availability

        order = self.get_object()
        return Response(check_order_stock_availability(order))

    @action(detail=True, methods=["post"])
    def confirm_sold_from_stock(self, request, pk=None):
        """Firma "Sotildi/berildi" deb tasdiqlaydi — FAQAT shu paytda ombor
        real kamayadi (ManufacturedUnit + ProductStock + ProductMovement,
        qarang apps/inventory/services.fulfill_order_from_stock). Buyurtma
        berilishining o'zi hech qachon ombor qoldig'iga tegmaydi — bu
        tamoyil "Market buyurtmasi va ombor prinsipi" hujjatining asosiy
        qoidasi (§0): buyurtma = talab, chiqim = faqat tasdiqlangan sotuv.

        Omborda yetarli bo'lmasa xatolik qaytadi — bunday holda firma
        buyurtmani odatdagi `set_status(in_production)` orqali ishlab
        chiqarishga yuborishi kerak (mavjud yo'l, o'zgarishsiz)."""
        order = self.get_object()
        user = request.user
        company = user_company(user)
        is_company_side = (
            company is not None
            and company.id == order.company_id
            and is_company_owner(user, company)
        )
        if not (is_company_side or user.role == "platform_admin"):
            raise PermissionDenied("Faqat firma egasi buyurtmani ombordan sotilgan deb tasdiqlay oladi")
        if order.order_type != Order.OrderType.READY_PRODUCT:
            raise ValidationError("Bu amal faqat tayyor mahsulot buyurtmalari uchun")
        if order.status not in (Order.Status.NEW, Order.Status.ACCEPTED):
            raise ValidationError(
                f"'{order.get_status_display()}' holatidagi buyurtmani ombordan sotilgan deb bo'lmaydi"
            )

        order = sell_order_from_stock(order, user)
        notify_order_status(order)
        return Response(OrderSerializer(order, context={"request": request}).data)

    @action(detail=True, methods=["post"])
    def set_sold_by(self, request, pk=None):
        """Komissiyali xodim (sotuvchi/menejer) uchun — shu buyurtmani kim
        yopgani belgilanadi, oylik komissiya shu bo'yicha hisoblanadi
        (qarang apps/production/models.py Payslip.recompute)."""
        from apps.companies.models import Employee

        order = self.get_object()
        company = user_company(request.user)
        if company is None or company.id != order.company_id or not is_company_owner(request.user, company):
            raise PermissionDenied("Faqat firma egasi buyurtmani xodimga bog'lay oladi")

        employee_id = request.data.get("employee")
        if employee_id:
            employee = Employee.objects.filter(
                id=employee_id, company=company, is_deleted=False
            ).first()
            if employee is None:
                raise ValidationError("Bu xodim topilmadi")
            order.sold_by = employee
        else:
            order.sold_by = None
        order.save(update_fields=["sold_by", "updated_at"])
        return Response(OrderSerializer(order, context={"request": request}).data)

    @action(detail=True, methods=["get"])
    def prediction(self, request, pk=None):
        """Taxminiy tugash sanasi — tarixiy bosqich davomiyligi + xodimlar
        bandligi (quvvat) asosida. Faqat shu buyurtmaning ish hajmini emas,
        balki tayinlangan xodimlarning BOSHQA buyurtmalardagi navbatini ham
        hisobga oladi — aks holda "band" ustaning ETA'si sun'iy erta chiqib
        qolardi (docs: Delivery Prediction — statistik taxmin, AI emas)."""
        order = self.get_object()
        pending = order.workflow_steps.filter(
            is_deleted=False, status__in=[StepStatus.PENDING, StepStatus.IN_PROGRESS]
        )
        if not pending.exists():
            if order.workflow_steps.filter(is_deleted=False).exists():
                return Response({"estimated_finish": None, "confidence": None, "detail": "Barcha bosqichlar yakunlangan"})
            return Response({"estimated_finish": None, "confidence": None, "detail": "Workflow mavjud emas"})

        history = WorkflowStepInstance.objects.filter(
            is_deleted=False, order__company_id=order.company_id, status=StepStatus.COMPLETED,
            started_at__isnull=False, completed_at__isnull=False,
        ).annotate(
            duration=ExpressionWrapper(F("completed_at") - F("started_at"), output_field=DurationField())
        )

        def _estimate_hours(step_name, fallback_hours):
            stats = history.filter(name=step_name).aggregate(avg=Avg("duration"), n=Count("id"))
            if stats["avg"] is not None:
                return stats["avg"].total_seconds() / 3600, stats["n"]
            return float(fallback_hours), 0

        own_hours = 0.0
        sample_count = 0
        employee_ids = set()
        for step in pending:
            hours, n = _estimate_hours(step.name, step.estimated_hours)
            own_hours += hours
            sample_count += n
            if step.employee_id:
                employee_ids.add(step.employee_id)

        # Tayinlangan xodimlarning BOSHQA buyurtmalardagi navbati — bir xil
        # ustaga tayinlangan boshqa ishlar tugamaguncha bu buyurtma ham
        # kuta turadi.
        queue_hours = 0.0
        for emp_id in employee_ids:
            backlog = WorkflowStepInstance.objects.filter(
                is_deleted=False, employee_id=emp_id,
                status__in=[StepStatus.PENDING, StepStatus.IN_PROGRESS],
            ).exclude(order=order)
            for other_step in backlog:
                hours, _ = _estimate_hours(other_step.name, other_step.estimated_hours)
                queue_hours += hours

        total_hours = own_hours + queue_hours
        estimated_finish = timezone.now() + timedelta(hours=total_hours)
        confidence = round(min(0.95, 0.5 + 0.05 * min(sample_count, 9)), 2)
        return Response({
            "estimated_finish": estimated_finish,
            "confidence": confidence,
            "remaining_hours": round(total_hours, 1),
            "own_hours": round(own_hours, 1),
            "queue_hours": round(queue_hours, 1),
        })


class FinanceSummaryView(APIView):
    """`/finance/summary/` — "Moliya" bo'limi uchun: daromad (yakunlangan
    buyurtmalar), tannarx/foyda (ishlab chiqarilgan donalar) va ish haqi
    fondi — hammasi mavjud ma'lumotlardan hisoblanadi, tashqi to'lov/hisobot
    xizmatiga muhtoj emas.

    Platforma admini — butun bozor (barcha kompaniyalar) bo'yicha, firma
    ega/xodimi — faqat o'z kompaniyasi bo'yicha ko'radi."""

    permission_classes = (permissions.IsAuthenticated,)

    def get(self, request):
        from apps.companies.models import Company
        from apps.inventory.models import ManufacturedUnit
        from apps.production.models import Payslip

        is_platform_admin = request.user.role == "platform_admin"
        company = None if is_platform_admin else user_company(request.user)
        if not is_platform_admin:
            if company is None or not is_company_owner(request.user, company):
                raise PermissionDenied("Faqat firma egasi moliya bo'limini ko'radi")

        orders = Order.objects.filter(is_deleted=False)
        units = ManufacturedUnit.objects.filter(is_deleted=False)
        payslips = Payslip.objects.filter(is_deleted=False)
        if company is not None:
            orders = orders.filter(company=company)
            units = units.filter(product__company=company)
            payslips = payslips.filter(company=company)

        completed_orders = orders.filter(status=Order.Status.COMPLETED)
        revenue_total = completed_orders.aggregate(total=Sum("total_price"))["total"] or 0

        sold_units = units.filter(status=ManufacturedUnit.Status.SOLD)
        material_cost_total = sold_units.aggregate(total=Sum("material_cost"))["total"] or 0
        labor_cost_total = sold_units.aggregate(total=Sum("labor_cost"))["total"] or 0
        sales_total = sold_units.aggregate(total=Sum("sale_price"))["total"] or 0
        profit_total = sales_total - material_cost_total - labor_cost_total

        payroll_total = payslips.aggregate(total=Sum("total_amount"))["total"] or 0
        payroll_unpaid = payslips.filter(is_paid=False).aggregate(total=Sum("total_amount"))["total"] or 0

        monthly = list(
            completed_orders.annotate(month=TruncMonth("updated_at"))
            .values("month")
            .annotate(revenue=Sum("total_price"))
            .order_by("-month")[:6]
        )
        monthly.reverse()

        data = {
            "scope": "platform" if is_platform_admin else "company",
            "revenue_total": revenue_total,
            "orders_count": orders.count(),
            "completed_orders_count": completed_orders.count(),
            "material_cost_total": material_cost_total,
            "labor_cost_total": labor_cost_total,
            "unit_sales_total": sales_total,
            "unit_profit_total": profit_total,
            "payroll_total": payroll_total,
            "payroll_unpaid": payroll_unpaid,
            "net_profit": profit_total - payroll_total,
            "monthly_revenue": [
                {"month": row["month"].strftime("%Y-%m"), "revenue": row["revenue"] or 0}
                for row in monthly
            ],
        }

        if is_platform_admin:
            data["companies_count"] = Company.objects.filter(is_deleted=False).count()
            top_companies = list(
                completed_orders.values("company__name")
                .annotate(revenue=Sum("total_price"))
                .order_by("-revenue")[:5]
            )
            data["top_companies"] = [
                {"name": row["company__name"], "revenue": row["revenue"] or 0}
                for row in top_companies
            ]

        return Response(data)


class DashboardMetricsView(APIView):
    """Bosh sahifa (Dashboard) uchun bugungi/oylik moliyaviy ko'rsatkichlar —
    faqat mavjud ma'lumotlardan (ManufacturedUnit'ning haqiqiy dona-tannarxi,
    xuddi FinanceSummaryView'dagi kabi) hisoblanadi, qo'lda kiritiladigan
    xarajat/nasiya kuzatuvi hali yo'q (kelajakda alohida qo'shilishi mumkin).
    Faqat firma egasi ko'radi."""

    permission_classes = (permissions.IsAuthenticated,)

    def get(self, request):
        from apps.inventory.models import ManufacturedUnit

        company = user_company(request.user)
        if company is None or not is_company_owner(request.user, company):
            raise PermissionDenied("Faqat firma egasi bu ma'lumotlarni ko'radi")

        now = timezone.localtime()
        today = now.date()
        month_start = today.replace(day=1)

        units = ManufacturedUnit.objects.filter(is_deleted=False, product__company=company)
        sold = units.filter(status=ManufacturedUnit.Status.SOLD)

        sold_today = sold.filter(sold_at__date=today)
        today_agg = sold_today.aggregate(revenue=Sum("sale_price"), count=Count("id"))

        sold_month = sold.filter(sold_at__date__gte=month_start)
        month_agg = sold_month.aggregate(
            revenue=Sum("sale_price"),
            material_cost=Sum("material_cost"),
            labor_cost=Sum("labor_cost"),
        )
        month_revenue = month_agg["revenue"] or 0
        month_material_cost = month_agg["material_cost"] or 0
        month_labor_cost = month_agg["labor_cost"] or 0
        month_net_profit = month_revenue - month_material_cost - month_labor_cost
        month_margin_percent = round(month_net_profit / month_revenue * 100, 1) if month_revenue else 0

        # Faqat tayyor (ishlab chiqarilgan, hali sotilmagan) mahsulotlar
        # qiymati — xom ashyo zaxirasi bu yerga kirmaydi (alohida ko'rsatkich
        # bo'lishi mumkin, hozircha "Mahsulotlar" nomiga mos toraytirilgan).
        in_stock_value = units.filter(status=ManufacturedUnit.Status.IN_STOCK).aggregate(
            material=Sum("material_cost"), labor=Sum("labor_cost")
        )
        inventory_value = (in_stock_value["material"] or 0) + (in_stock_value["labor"] or 0)

        return Response({
            "today_sales_count": today_agg["count"] or 0,
            "today_revenue": today_agg["revenue"] or 0,
            "month_revenue": month_revenue,
            "month_material_cost": month_material_cost,
            "month_net_profit": month_net_profit,
            "month_margin_percent": month_margin_percent,
            "inventory_value": inventory_value,
        })
