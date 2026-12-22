from django.contrib.auth import get_user_model
from rest_framework import serializers

from common.serializers import StorageStampMixin, visible_file_url

from .models import (
    Company,
    CompanyDeliverySettings,
    Employee,
    EmployeeInvitation,
    Review,
    TariffPlan,
    Viloyat,
)


class ViloyatListField(serializers.Field):
    """Viloyatlar ro'yxati: JSON massiv yoki (multipart'da) JSON satr / vergul bilan ajratilgan matn."""

    def to_internal_value(self, data):
        import json

        if isinstance(data, str):
            text = data.strip()
            if not text:
                return []
            try:
                data = json.loads(text) if text.startswith("[") else [x.strip() for x in text.split(",")]
            except ValueError as exc:
                raise serializers.ValidationError("Noto'g'ri format.") from exc
        if not isinstance(data, (list, tuple)):
            raise serializers.ValidationError("Ro'yxat kutilgan.")
        valid = {v for v, _ in Viloyat.choices}
        out = []
        for item in data:
            if item not in valid:
                raise serializers.ValidationError(f"Noma'lum viloyat: {item}")
            if item not in out:
                out.append(item)
        return out

    def to_representation(self, value):
        return list(value or [])

User = get_user_model()


class TariffPlanSerializer(serializers.ModelSerializer):
    class Meta:
        model = TariffPlan
        fields = (
            "id", "name", "description", "price_per_employee", "price_per_product",
            "currency", "is_active", "created_at",
        )
        read_only_fields = ("id", "created_at")


class CompanySerializer(StorageStampMixin, serializers.ModelSerializer):
    file_fields = ("logo",)
    logo = serializers.ImageField(write_only=True, required=False, allow_null=True)
    logo_url = serializers.SerializerMethodField()
    tier = serializers.SerializerMethodField()
    viloyat_display = serializers.CharField(source="get_viloyat_display", read_only=True, default=None)
    tariff_plan = serializers.PrimaryKeyRelatedField(
        queryset=TariffPlan.objects.filter(is_deleted=False, is_active=True), required=False, allow_null=True
    )
    tariff_plan_name = serializers.CharField(source="tariff_plan.name", read_only=True, default=None)
    billing_summary = serializers.SerializerMethodField()
    can_review = serializers.SerializerMethodField()
    # Faqat o'qish uchun: tasdiqlashni platforma admini maxsus action orqali belgilaydi.
    service_viloyatlar = ViloyatListField(required=False)
    is_verified = serializers.BooleanField(read_only=True)
    verified_at = serializers.DateTimeField(read_only=True)
    delivery = serializers.SerializerMethodField()
    product_count = serializers.SerializerMethodField()
    joined_year = serializers.SerializerMethodField()
    is_new_seller = serializers.SerializerMethodField()
    public_address = serializers.SerializerMethodField()
    service_areas = serializers.SerializerMethodField()
    owner_display_name = serializers.CharField(source="owner.display_name", read_only=True)
    owner_email_display = serializers.EmailField(source="owner.email", read_only=True)
    # Faqat platforma admini yangi kompaniya yaratishda, uning egasini ham
    # SHU FORMADA birga yaratishi uchun (qarang CompanyViewSet.perform_create
    # va quyidagi create()) — oddiy firma egasi o'zi kompaniya ochganda bu
    # maydonlar yuborilmaydi, `owner` avvalgidek `request.user` bo'lib qoladi.
    owner_email = serializers.EmailField(write_only=True, required=False)
    owner_password = serializers.CharField(write_only=True, required=False, min_length=6)
    owner_first_name = serializers.CharField(write_only=True, required=False, allow_blank=True)
    owner_last_name = serializers.CharField(write_only=True, required=False, allow_blank=True)
    owner_phone = serializers.CharField(write_only=True, required=False, allow_blank=True)

    def get_logo_url(self, obj):
        return visible_file_url(obj, "logo", self.context.get("request"))

    def get_tier(self, obj):
        return obj.tier

    def get_billing_summary(self, obj):
        return obj.billing_summary

    def get_delivery(self, obj):
        settings = getattr(obj, "delivery_settings", None)
        return settings.as_api_dict() if settings is not None and not settings.is_deleted else None

    # Do'kon sahifasi uchun ommaviy, hisoblanadigan maydonlar (klient o'zi to'qimaydi).
    def get_product_count(self, obj):
        # Xaridor ko'ra oladigan NOYOB mahsulotlar (variantlar sonni oshirmaydi).
        from apps.products.models import Product

        return Product.objects.filter(company=obj, is_deleted=False, is_published=True).count()

    def get_joined_year(self, obj):
        return obj.created_at.year if obj.created_at else None

    def get_is_new_seller(self, obj):
        # Hali sharh yo'q — reytingga 0 qo'yilmaydi, "Yangi sotuvchi" chiqadi.
        return not obj.review_count

    def get_public_address(self, obj):
        raw = " ".join((obj.address or "").split())
        coords = None
        if obj.map_public and obj.latitude is not None and obj.longitude is not None:
            # ~110 m aniqlik: do'kon joyi ko'rinadi, aniq nuqta emas
            coords = {"lat": round(float(obj.latitude), 3), "lng": round(float(obj.longitude), 3)}
        if not raw and not coords:
            return None
        region = obj.get_viloyat_display() if obj.viloyat else ""
        full = raw if (not region or region.lower() in raw.lower()) else f"{raw}, {region}"
        short = raw if len(raw) <= 90 else raw[:89].rstrip(", ") + "\u2026"
        return {"short": short, "full": full, "coordinates": coords}

    def get_service_areas(self, obj):
        """Xizmat hududi (ommaviy): viloyat rejimida barcha xizmat viloyatlari, radius rejimida firma viloyati."""
        from .models import Viloyat

        labels = dict(Viloyat.choices)
        if obj.service_mode == obj.ServiceMode.VILOYAT:
            keys = sorted(obj.served_viloyatlar(), key=lambda k: labels.get(k, k))
        else:
            keys = [obj.viloyat] if obj.viloyat else []
        return [labels.get(k, k) for k in keys]

    def get_can_review(self, obj):
        # Do'kon sahifasida "Baho qoldirish" formasi FAQAT shu kompaniyadan
        # yakunlangan buyurtmasi bor mijozga ko'rsatilishi kerak (aks holda
        # forma ko'rinib-u, yuborilganda baribir rad etiladi — chalkash UX).
        # Mezon `ReviewSerializer.validate_company` bilan bir xil.
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user is None or not user.is_authenticated:
            return False
        from apps.orders.models import Order

        return Order.objects.filter(
            company=obj, customer=user, status=Order.Status.COMPLETED, is_deleted=False
        ).exists()

    class Meta:
        model = Company
        fields = (
            "id",
            "owner",
            "owner_display_name",
            "owner_email_display",
            "owner_email",
            "owner_password",
            "owner_first_name",
            "owner_last_name",
            "owner_phone",
            "name",
            "slug",
            "description",
            "phone",
            "address",
            "viloyat",
            "viloyat_display",
            "latitude",
            "longitude",
            "service_radius_km",
            "service_mode",
            "service_viloyatlar",
            "logo",
            "logo_url",
            "instagram_url",
            "telegram_url",
            "facebook_url",
            "website_url",
            "is_active",
            "tier",
            "tariff_plan",
            "tariff_plan_name",
            "billing_summary",
            "can_review",
            "is_verified",
            "verified_at",
            "delivery",
            "product_count",
            "joined_year",
            "is_new_seller",
            "public_address",
            "service_areas",
            "map_public",
            "employment_contract_template",
            "created_at",
        )
        read_only_fields = ("id", "owner", "slug", "created_at", "is_verified", "verified_at")

    # Firma joylashuvi va xizmat radiusi — ichki ma'lumot: ommaviy API
    # (anonim yoki boshqa foydalanuvchi) buni ko'rmaydi, faqat firma egasi va
    # platforma admini (sozlamalar sahifasi uchun). Mahsulotlarni hududga
    # qarab filtrlash serverning o'zida bajariladi (apps/products/views.py).
    _SERVICE_AREA_FIELDS = (
        "latitude", "longitude", "service_radius_km", "service_mode", "service_viloyatlar",
    )

    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get("request")
        user = getattr(request, "user", None)
        allowed = bool(
            user
            and user.is_authenticated
            and (user.role == User.Role.PLATFORM_ADMIN or instance.owner_id == user.id)
        )
        if not allowed:
            for field in self._SERVICE_AREA_FIELDS:
                data.pop(field, None)
        return data

    def validate(self, attrs):
        owner_email = attrs.get("owner_email")
        if owner_email:
            request = self.context.get("request")
            is_platform_admin = (
                request and request.user.is_authenticated and request.user.role == User.Role.PLATFORM_ADMIN
            )
            if not is_platform_admin:
                raise serializers.ValidationError(
                    "Faqat platforma admini kompaniya egasini shu yerda yarata oladi"
                )
            if not attrs.get("owner_password"):
                raise serializers.ValidationError({"owner_password": "Bu maydon majburiy"})
            if User.objects.filter(email=owner_email).exists():
                raise serializers.ValidationError({"owner_email": "Bu email allaqachon ro'yxatdan o'tgan"})
        return attrs

    def create(self, validated_data):
        owner_email = validated_data.pop("owner_email", None)
        owner_password = validated_data.pop("owner_password", None)
        owner_first_name = validated_data.pop("owner_first_name", "")
        owner_last_name = validated_data.pop("owner_last_name", "")
        owner_phone = validated_data.pop("owner_phone", "")
        if owner_email:
            validated_data["owner"] = User.objects.create_user(
                email=owner_email,
                password=owner_password,
                first_name=owner_first_name,
                last_name=owner_last_name,
                phone=owner_phone,
                role=User.Role.COMPANY_OWNER,
            )
        return super().create(validated_data)


class EmployeeSerializer(serializers.ModelSerializer):
    """Mavjud xodimni ko'rish/tahrirlash uchun — yangi xodim bu orqali
    yaratilmaydi (qarang: `EmployeeInvitationSerializer`, worker_id bilan
    taklif + qabul qilish oqimi)."""

    user_id = serializers.UUIDField(source="user.id", read_only=True)
    user_email = serializers.EmailField(source="user.email", read_only=True)
    user_name = serializers.CharField(source="user.display_name", read_only=True)
    user_worker_id = serializers.CharField(source="user.worker_id", read_only=True)
    positions = serializers.ListField(
        child=serializers.ChoiceField(choices=Employee.Position.choices),
        allow_empty=False,
    )

    pay_type_display = serializers.CharField(source="get_pay_type_display", read_only=True)

    class Meta:
        model = Employee
        fields = (
            "id", "user_id", "user_email", "user_name", "user_worker_id",
            "positions", "is_active", "pay_type", "pay_type_display",
            "base_salary", "bonus_per_task", "commission_percent", "hourly_rate",
            "shift_start", "shift_end", "lunch_start", "lunch_end", "work_days", "created_at",
        )
        read_only_fields = ("id", "created_at")


class ReviewSerializer(serializers.ModelSerializer):
    customer_name = serializers.CharField(source="customer.first_name", read_only=True)
    author_id = serializers.UUIDField(source="customer_id", read_only=True)

    class Meta:
        model = Review
        fields = ("id", "company", "customer_name", "author_id", "rating", "comment", "created_at")
        read_only_fields = ("id", "customer_name", "author_id", "created_at")

    def validate_comment(self, value):
        from .moderation import contains_objectionable, looks_like_spam

        if contains_objectionable(value):
            raise serializers.ValidationError("Izohda nomaqbul so'zlar bor. Iltimos, tahrir qiling")
        if looks_like_spam(value):
            raise serializers.ValidationError("Izohda havola yoki telefon raqam bo'lishi mumkin emas")
        return value

    def validate_rating(self, value):
        if not 1 <= value <= 5:
            raise serializers.ValidationError("Baho 1 dan 5 gacha bo'lishi kerak")
        return value

    def validate_company(self, company):
        from apps.orders.models import Order

        request = self.context["request"]
        has_completed = Order.objects.filter(
            company=company, customer=request.user, status=Order.Status.COMPLETED, is_deleted=False
        ).exists()
        if not has_completed:
            raise serializers.ValidationError(
                "Faqat shu kompaniyadan yakunlangan buyurtmangiz bo'lsa, baho qoldira olasiz"
            )
        return company

    def create(self, validated_data):
        customer = self.context["request"].user
        company = validated_data["company"]
        existing = Review.objects.filter(company=company, customer=customer).first()
        if existing:
            existing.rating = validated_data["rating"]
            existing.comment = validated_data.get("comment", existing.comment)
            existing.save()
            return existing
        return Review.objects.create(customer=customer, **validated_data)


class EmployeeInvitationSerializer(serializers.ModelSerializer):
    worker_id = serializers.CharField(write_only=True)
    invited_user_name = serializers.CharField(source="invited_user.first_name", read_only=True)
    invited_worker_id = serializers.CharField(source="invited_user.worker_id", read_only=True)
    company_name = serializers.CharField(source="company.name", read_only=True)
    company_contract = serializers.CharField(source="company.employment_contract_template", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    positions = serializers.ListField(
        child=serializers.ChoiceField(choices=Employee.Position.choices),
        allow_empty=False,
    )

    class Meta:
        model = EmployeeInvitation
        fields = (
            "id", "company", "company_name", "company_contract", "worker_id",
            "invited_user_name", "invited_worker_id",
            "positions", "pay_type", "base_salary", "bonus_per_task",
            "commission_percent", "hourly_rate",
            "shift_start", "shift_end", "lunch_start", "lunch_end", "work_days",
            "status", "status_display",
            "responded_at", "created_at",
        )
        read_only_fields = (
            "id", "company", "company_name", "company_contract", "invited_user_name", "invited_worker_id",
            "status", "status_display", "responded_at", "created_at",
        )

    def validate_worker_id(self, value):
        try:
            self._invited_user = User.objects.get(worker_id=value)
        except User.DoesNotExist:
            raise serializers.ValidationError("Bu ID bilan foydalanuvchi topilmadi")
        return value

    def create(self, validated_data):
        validated_data.pop("worker_id")
        company = validated_data["company"]
        if self._invited_user.id == company.owner_id:
            raise serializers.ValidationError("Kompaniya egasini taklif qilib bo'lmaydi")
        # Bekor qilingan (soft-delete) taklif "mavjud" hisoblanmaydi — aks holda
        # qayta taklif qilinganda ko'rinmas (o'chirilgan) yozuv qaytib, foydalanuvchi
        # bildirishnomani oladi-yu, ro'yxatda taklifni ko'ra olmasdi.
        existing = EmployeeInvitation.objects.filter(
            company=company, invited_user=self._invited_user,
            status=EmployeeInvitation.Status.PENDING, is_deleted=False,
        ).first()
        self.created_new = existing is None
        if existing:
            return existing
        return EmployeeInvitation.objects.create(invited_user=self._invited_user, **validated_data)


class CompanyDeliverySettingsSerializer(serializers.ModelSerializer):
    """Yetkazib berish sozlamalarini yozish uchun (egasi/platforma admini); o'qish
    javobi `as_api_dict()` formatida (free/price/min_days/max_days)."""

    free = serializers.BooleanField(source="free_delivery", required=False)
    price = serializers.DecimalField(
        source="delivery_price", max_digits=12, decimal_places=2, required=False, min_value=0
    )
    min_days = serializers.IntegerField(source="delivery_min_days", required=False, min_value=0, max_value=365)
    max_days = serializers.IntegerField(source="delivery_max_days", required=False, min_value=0, max_value=365)

    class Meta:
        model = CompanyDeliverySettings
        fields = ("free", "price", "min_days", "max_days")

    def validate(self, attrs):
        inst = self.instance
        min_days = attrs.get("delivery_min_days", inst.delivery_min_days if inst else 1)
        max_days = attrs.get("delivery_max_days", inst.delivery_max_days if inst else 3)
        if min_days > max_days:
            raise serializers.ValidationError(
                "Minimal muddat maksimal muddatdan katta bo'lmasligi kerak"
            )
        return attrs

    def to_representation(self, instance):
        return instance.as_api_dict()
