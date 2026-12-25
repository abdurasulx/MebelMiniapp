from decimal import Decimal

from apps.products.dimension_badge import variant_badge
from django.db import transaction
from rest_framework import serializers

from common.fields import CoordinateField

from apps.products.models import Variant
from apps.products.pricing import line_snapshot
from apps.workflow.serializers import WorkflowStepInstanceSerializer
from apps.workflow.services import create_workflow_instances

from .models import Order, OrderItem


class OrderItemInputSerializer(serializers.Serializer):
    variant = serializers.UUIDField()
    width = serializers.DecimalField(max_digits=6, decimal_places=2, min_value=Decimal("0.1"))
    height = serializers.DecimalField(max_digits=6, decimal_places=2, min_value=Decimal("0.1"))
    depth = serializers.DecimalField(max_digits=6, decimal_places=2, min_value=Decimal("0.1"))
    quantity = serializers.IntegerField(min_value=1, default=1)
    # Mijoz ham (usta bilan bir xil qoidaga bo'ysunib) "narx keyinroq
    # belgilansin" deb belgilashi mumkin — bunday bandning narxi avtomatik
    # hisoblanmaydi, admin keyin `cost_amount` kiritadi (docs §4.1).
    is_custom_size = serializers.BooleanField(default=False)


class OrderItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderItem
        fields = (
            "id", "product", "variant", "product_name", "variant_name",
            "width", "height", "depth", "quantity", "is_custom_size", "dimension_badge",
            "unit_m3_price", "original_unit_m3_price", "discount_amount",
            "cost_amount", "subtotal",
        )


class OrderSerializer(serializers.ModelSerializer):
    items = serializers.SerializerMethodField()
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    order_type_display = serializers.CharField(source="get_order_type_display", read_only=True)
    company_name = serializers.CharField(source="company.name", read_only=True)
    customer_email = serializers.EmailField(source="customer.email", read_only=True)
    customer_name = serializers.CharField(source="customer.first_name", read_only=True)
    workflow_steps = serializers.SerializerMethodField()
    production_cost = serializers.SerializerMethodField()
    progress_percent = serializers.SerializerMethodField()
    sold_by_name = serializers.CharField(source="sold_by.user.first_name", read_only=True, default=None)
    installment = serializers.SerializerMethodField()

    def get_installment(self, obj):
        from apps.installments.services import summary

        request = self.context.get("request")
        return summary(obj, getattr(request, "user", None))

    def get_items(self, obj):
        # `obj.items` — filtrlanmagan teskari FK manager, is_deleted=False
        # bilan filtrlamasak o'chirilgan buyurtma bandlari abadiy ko'rinib
        # qolar edi (xuddi variant/lead-note/filial o'chirish xatolaridagi kabi).
        visible = [i for i in obj.items.all() if not i.is_deleted]
        return OrderItemSerializer(visible, many=True, context=self.context).data

    class Meta:
        model = Order
        fields = (
            "id", "company", "company_name", "customer", "customer_email", "customer_name",
            "order_type", "order_type_display",
            "status", "status_display", "phone", "address", "latitude", "longitude", "note",
            "total_price", "items", "workflow_steps", "production_cost", "progress_percent",
            "sold_by", "sold_by_name", "is_pickup", "source", "customer_confirmed",
            "sale_type", "customer_total", "installment",
            "created_at", "updated_at",
        )
        read_only_fields = fields

    def _steps(self, obj):
        if not hasattr(obj, "_prefetched_workflow_steps"):
            obj._prefetched_workflow_steps = list(
                obj.workflow_steps.filter(is_deleted=False)
                .select_related("employee__user", "completed_by")
                .prefetch_related("depends_on", "updates")
                .order_by("order_index")
            )
        return obj._prefetched_workflow_steps

    def get_workflow_steps(self, obj):
        return WorkflowStepInstanceSerializer(
            self._steps(obj), many=True, context=self.context
        ).data

    def get_production_cost(self, obj):
        total_price = obj.total_price or Decimal("0")

        # XAVFSIZLIK: tannarx/foyda — menejerlik ma'lumoti, oddiy xodim
        # (usta) buyurtmani (endi to'g'ri, faqat o'ziga tegishlisini) ko'ra
        # olsa ham, bu moliyaviy tafsilotni ko'rmasligi kerak. Sotuv narxi
        # esa baribir boshqa joylarda (buyurtma ro'yxati va h.k.) ko'rinadi,
        # shuning uchun uni qoldiramiz — faqat tannarx/foyda yashiriladi.
        request = self.context.get("request")
        user = getattr(request, "user", None)
        is_owner = False
        if user is not None and user.is_authenticated:
            if user.role == "platform_admin":
                is_owner = True
            else:
                from apps.companies.views import is_company_owner, user_company

                company = user_company(user)
                is_owner = (
                    company is not None
                    and company.id == obj.company_id
                    and is_company_owner(user, company)
                )
        if not is_owner:
            return {"selling_price": total_price}

        steps = self._steps(obj)
        labor_cost = sum((s.cost for s in steps), Decimal("0"))
        return {
            "labor_cost": labor_cost,
            "total_cost": labor_cost,
            "selling_price": total_price,
            "profit": total_price - labor_cost,
        }

    def get_progress_percent(self, obj):
        steps = self._steps(obj)
        if not steps:
            return None
        done = sum(1 for s in steps if s.status == "completed")
        return round(done / len(steps) * 100)


class OrderCreateSerializer(serializers.Serializer):
    """Buyurtma yaratish: variantlar bitta kompaniyaniki bo'lishi shart,
    narx serverda variantning m³ narxidan hisoblanadi (snapshot).

    Telefon/manzil endi mijozdan SO'RALMAYDI — tasdiqlangan profildan
    (`request.user.phone`) va qurilma GPS'idan (`latitude`/`longitude`)
    avtomatik olinadi (qarang `create()`). Faqat tasdiqlanmagan
    foydalanuvchi buyurtma bera olmaydi (qarang OrderViewSet.perform_create)
    — shu bilan telefon har doim ishonchli manbadan kelishi kafolatlanadi."""

    latitude = CoordinateField(required=False, allow_null=True, default=None)
    longitude = CoordinateField(required=False, allow_null=True, default=None)
    items = OrderItemInputSerializer(many=True, allow_empty=False)
    # Mijoz buyurtmani o'zi olib ketadi — xizmat hududi cheklovi qo'llanmaydi.
    pickup = serializers.BooleanField(required=False, default=False)
    # Nasiya: mijoz nasiyani tanlasa buyurtma darhol yuboriladi (docs/NASIYA_UZUM_API.md).
    payment_method = serializers.ChoiceField(choices=("cash", "installment"), required=False, default="cash")
    installment_provider = serializers.ChoiceField(choices=("uzum", "anor"), required=False)
    installment_months = serializers.IntegerField(required=False)

    def _validate_installment(self, data):
        from apps.installments import services as installment_services

        provider, months = data.get("installment_provider"), data.get("installment_months")
        if not provider or months not in installment_services.ALLOWED_MONTHS:
            raise serializers.ValidationError({"detail": "Nasiya uchun xizmat (Uzum/Anor) va muddat (3, 6 yoki 12 oy) tanlang"})
        if any(i.get("is_custom_size") for i in data["items"]):
            raise serializers.ValidationError({"detail": "Maxsus o'lchamli tovar nasiyaga sotilmaydi (narx aniq emas)"})
        # Sotuvchi mijoz nomidan kiritganda nasiya imkoniyati MIJOZNING o'z
        # telefoni bo'yicha provayderda tekshiriladi (sotuvchining emas); shartnomani
        # keyin mijoz o'z ilovasida buyurtmani tasdiqlab, imzolaydi.
        user = self.context["customer"] if self.context.get("source") == "seller" else self.context["request"].user
        data["_buyer"] = installment_services.check_buyer_or_raise(provider, user)

    def validate(self, data):
        variant_ids = [i["variant"] for i in data["items"]]
        variants = {
            str(v.id): v
            for v in Variant.objects.filter(
                id__in=variant_ids, is_deleted=False
            ).select_related("product__company")
        }
        if len(variants) != len(set(map(str, variant_ids))):
            raise serializers.ValidationError("Ba'zi variantlar topilmadi")

        companies = {v.product.company_id for v in variants.values()}
        if len(companies) != 1:
            raise serializers.ValidationError(
                "Bitta buyurtmada faqat bitta kompaniya mahsulotlari bo'ladi"
            )
        for v in variants.values():
            if not v.product.is_published:
                raise serializers.ValidationError(f"{v.product.name_uz} sotuvda emas")

        company_id = companies.pop()
        self._check_service_area(company_id, data)
        if data.get("payment_method") == "installment":
            self._validate_installment(data)
        data["_variants"] = variants
        data["_company_id"] = company_id
        return data

    def _check_service_area(self, company_id, data):
        """Firmaning xizmat hududi (radius/viloyat) buyurtma yaratishda ham
        backendda tekshiriladi — faqat katalog filtriga tayanilmaydi, shunda
        API orqali cheklovni aylanib o'tib bo'lmaydi. Qoida katalog bilan bir
        xil (Company.serves_point). Olib ketish (pickup) buyurtmasida yo'q."""
        if data.get("pickup"):
            return
        from apps.companies.models import Company

        company = Company.objects.get(pk=company_id)
        lat, lng = data.get("latitude"), data.get("longitude")
        if lat is None and lng is None and self.context.get("source") == "seller":
            # Sotuvchi qurilmasining GPS'i mijoz manzili emas: manzil koordinatasi
            # mijozning o'z tasdig'ida olinadi va o'sha paytda hudud tekshiriladi
            # (qarang OrderViewSet.confirm).
            return
        if lat is None or lng is None:
            # Katalog ham joylashuvsiz mijozga radius bilan cheklangan firmani
            # ko'rsatmaydi — buyurtma ham berib bo'lmaydi. Viloyat rejimida
            # joylashuv shart emas (mijoz viloyatni qo'lda tanlaydi).
            if company.is_radius_limited():
                # {"detail": [...]} — mobil ilovalar shu kalitdan xabarni o'qiydi.
                raise serializers.ValidationError(
                    {"detail": "Bu firma radius bo'yicha xizmat qiladi: buyurtma uchun joylashuvingizni yoqing"}
                )
            return
        if not company.serves_point(float(lat), float(lng)):
            raise serializers.ValidationError({"detail": "Bu firma sizning hududingizga yetkazib bermaydi"})

    @transaction.atomic
    def create(self, validated_data):
        variants = validated_data["_variants"]
        # Sotuvchi nomidan yaratilganda mijoz kontekstdan keladi.
        user = self.context.get("customer") or self.context["request"].user
        creator = self.context["request"].user
        source = self.context.get("source", Order.Source.ONLINE)
        lat = validated_data.get("latitude")
        lng = validated_data.get("longitude")
        order = Order.objects.create(
            company_id=validated_data["_company_id"],
            customer=user,
            phone=user.phone or "",
            address=f"{lat}, {lng}" if lat is not None and lng is not None else "",
            latitude=lat,
            longitude=lng,
            is_pickup=validated_data.get("pickup", False),
            source=source,
            created_by=creator,
            customer_confirmed=source != Order.Source.SELLER,
        )
        total = Decimal("0")
        for item in validated_data["items"]:
            v = variants[str(item["variant"])]
            is_custom = item.get("is_custom_size", False)
            snapshot = {"unit_m3_price": None, "original_unit_m3_price": None, "discount_amount": Decimal("0"), "subtotal": Decimal("0")}
            if not is_custom:
                # Narx FAQAT backenddan: mijoz yuborgan narx/chegirma e'tiborga olinmaydi.
                # Joriy faol chegirma bo'yicha hisoblanadi va MUHRLANADI — keyinchalik
                # chegirma tugasa yoki narx o'zgarsa ham bu buyurtma narxi o'zgarmaydi.
                snapshot = line_snapshot(v, item["width"], item["height"], item["depth"], item["quantity"])
            OrderItem.objects.create(
                order=order,
                product=v.product,
                variant=v,
                product_name=v.product.name_uz,
                variant_name=v.name,
                width=item["width"],
                height=item["height"],
                depth=item["depth"],
                quantity=item["quantity"],
                is_custom_size=is_custom,
                dimension_badge=(variant_badge(v) or "") if not is_custom else "",
                unit_m3_price=snapshot["unit_m3_price"],
                original_unit_m3_price=snapshot["original_unit_m3_price"],
                discount_amount=snapshot["discount_amount"],
                subtotal=snapshot["subtotal"],
                created_by=creator,
            )
            total += snapshot["subtotal"]
        order.total_price = total
        order.save(update_fields=["total_price"])

        # Ishlab chiqarish jarayoni birinchi banddagi mahsulotning workflow
        # shablonidan nusxalanadi (Order Workflow — odatda buyurtma bitta mebelga tegishli).
        first_item = validated_data["items"][0]
        first_product = variants[str(first_item["variant"])].product
        create_workflow_instances(order, first_product)

        if validated_data.get("payment_method") == "installment":
            from apps.installments.services import attach_to_order

            attach_to_order(
                order, validated_data["installment_provider"], validated_data["installment_months"], validated_data["_buyer"]
            )
            order.refresh_from_db()

        return order

    def to_representation(self, instance):
        return OrderSerializer(instance, context=self.context).data
