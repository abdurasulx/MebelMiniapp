"""Sotuvchi (Employee, lavozim `sotuvchi`) uchun API: bozordagi katalogni
ko'rish va tasdiqlangan mijoz nomidan buyurtma kiritish. Buyurtma oddiy
`Order` bo'lib, mijoz o'z ilovasida tasdiqlagach firma qabul qiladi — ombor
chiqimi alohida firma amali, sotuvchi uni qila olmaydi."""

import re

from django.contrib.auth import get_user_model
from django.db.models import Count, Q
from rest_framework import permissions
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.companies.models import Employee
from apps.notifications.services import notify_order_needs_confirmation
from apps.products.models import Product
from apps.products.pricing import line_snapshot
from common.serializers import visible_file_url

from .models import Order
from .serializers import OrderCreateSerializer, OrderSerializer

User = get_user_model()


def seller_employee(user):
    """Foydalanuvchining faol sotuvchi a'zoligi (aks holda PermissionDenied)."""
    emp = (
        Employee.objects.filter(user=user, is_active=True, is_deleted=False, positions__contains=["sotuvchi"])
        .select_related("company")
        .first()
    )
    if emp is None:
        raise PermissionDenied("Siz sotuvchi emassiz")
    return emp


def _phone_variants(raw):
    digits = re.sub(r"\D", "", raw or "")
    if len(digits) == 9:
        digits = "998" + digits
    if len(digits) != 12 or not digits.startswith("998"):
        return None
    return [f"+{digits}", digits]


class SellerCatalogView(APIView):
    """Sotuvdagi (nashr etilgan) barcha mahsulotlar. Ichki tannarx, boshqa
    firmaning mijozlari va xodimlari bu yerda KO'RINMAYDI."""

    permission_classes = (permissions.IsAuthenticated,)

    def get(self, request):
        seller_employee(request.user)
        qs = Product.objects.filter(is_published=True, is_deleted=False, company__is_active=True).select_related("company")
        search = request.query_params.get("search")
        if search:
            qs = qs.filter(Q(name_uz__icontains=search) | Q(company__name__icontains=search))
        company = request.query_params.get("company")
        if company:
            qs = qs.filter(company_id=company)
        only_in_stock = request.query_params.get("in_stock") in ("1", "true", "True")
        out = []
        for p in qs.order_by("name_uz")[:200]:
            # Asosiy rasm (Product.image) birinchi o'rinda — galereya bo'sh bo'lgan
            # (render/skrindan olingan) mahsulotlarda ham rasm ko'rinsin; URL esa
            # mijoz ilovalari ishlatadigan helper bilan (https, saqlash rejimi).
            image_url = visible_file_url(p, "image", request)
            if not image_url:
                first_image = p.images.filter(is_deleted=False).first()
                image_url = visible_file_url(first_image, "image", request) if first_image else None
            out.append({
                "id": str(p.id),
                "name": p.name_uz,
                "company_id": str(p.company_id),
                "company_name": p.company.name,
                "image": image_url,
                "variants": [
                    {
                        "id": str(v.id), "name": v.name, "base_price": str(v.base_price),
                        "width": str(v.width), "height": str(v.height), "depth": str(v.depth),
                        # Standart o'lchamdagi 1 dona narxi (chegirma hisobga olingan) — buyurtma
                        # jami shu bilan bir xil formulada: narx(m³) x en x bo'y x chuqurlik.
                        "unit_price": str(line_snapshot(v, v.width, v.height, v.depth, 1)["subtotal"]),
                        "in_stock": v.manufactured_units.filter(status="in_stock", is_deleted=False).count()
                        if hasattr(v, "manufactured_units") else 0,
                    }
                    for v in p.variants.filter(is_deleted=False)
                ],
            })
            out[-1]["in_stock_total"] = sum(v["in_stock"] for v in out[-1]["variants"])
            if only_in_stock and out[-1]["in_stock_total"] <= 0:
                out.pop()
        return Response(out)


class SellerOrdersView(APIView):
    """GET — sotuvchi o'zi kiritgan buyurtmalar; POST — mijoz nomidan buyurtma."""

    permission_classes = (permissions.IsAuthenticated,)

    def get(self, request):
        seller_employee(request.user)
        qs = (
            Order.objects.filter(created_by=request.user, source=Order.Source.SELLER, is_deleted=False)
            .select_related("company", "customer")
            .prefetch_related("items")
        )
        return Response(OrderSerializer(qs[:100], many=True, context={"request": request}).data)

    def post(self, request):
        employee = seller_employee(request.user)
        variants = _phone_variants(request.data.get("customer_phone"))
        if variants is None:
            raise ValidationError("Mijoz telefon raqamini to'g'ri kiriting (+998...)")
        customer = (
            User.objects.filter(phone__in=variants, phone_verified=True, is_active=True)
            .exclude(email__endswith="@guest.local")
            .first()
        )
        if customer is None:
            raise ValidationError("Bu raqam bo'yicha tasdiqlangan mijoz topilmadi. Mijoz avval ilovada ro'yxatdan o'tsin.")
        if customer.id == request.user.id:
            raise ValidationError("O'zingiz uchun buyurtma kirita olmaysiz")
        serializer = OrderCreateSerializer(
            data=request.data,
            context={"request": request, "customer": customer, "source": Order.Source.SELLER},
        )
        serializer.is_valid(raise_exception=True)
        order = serializer.save()
        # Komissiya faqat o'z firmasi buyurtmasida sotuvchiga yoziladi.
        if order.company_id == employee.company_id:
            order.sold_by = employee
            order.save(update_fields=["sold_by", "updated_at"])
        notify_order_needs_confirmation(order)
        return Response(OrderSerializer(order, context={"request": request}).data, status=201)
