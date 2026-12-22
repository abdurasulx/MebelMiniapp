from rest_framework import serializers

from common.serializers import StorageStampMixin, visible_file_url

from .models import (
    SHOWCASE_LANGUAGES,
    Category,
    Product,
    ProductImage,
    ShowcaseImage,
    ShowcaseProduct,
    Variant,
)


class CategorySerializer(StorageStampMixin, serializers.ModelSerializer):
    file_fields = ("image",)
    image = serializers.ImageField(write_only=True, required=False, allow_null=True)
    image_url = serializers.SerializerMethodField()

    class Meta:
        model = Category
        fields = ("id", "parent", "name_uz", "name_ru", "slug", "image", "image_url")
        read_only_fields = ("id", "slug")

    def get_image_url(self, obj):
        return visible_file_url(obj, "image", self.context.get("request"))


class VariantSerializer(StorageStampMixin, serializers.ModelSerializer):
    file_fields = ("texture",)
    texture = serializers.ImageField(write_only=True, required=False, allow_null=True)
    texture_url = serializers.SerializerMethodField()
    model3d = serializers.SerializerMethodField()
    discount_active = serializers.BooleanField(read_only=True)
    effective_base_price = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    available_quantity = serializers.SerializerMethodField()
    # Yagona narx bloki (backend hisoblaydi — frontend chegirmani hisoblamaydi).
    pricing = serializers.SerializerMethodField()
    dimension_badge = serializers.SerializerMethodField()
    dimension_confirmed_at = serializers.SerializerMethodField()
    accuracy_percent = serializers.SerializerMethodField()

    def get_dimension_badge(self, obj):
        from .dimension_badge import variant_badge

        return variant_badge(obj)

    model_is_ai = serializers.SerializerMethodField()

    def get_model_is_ai(self, obj):
        from .dimension_badge import is_ai_model

        return is_ai_model(obj)

    def get_dimension_confirmed_at(self, obj):
        from .dimension_badge import has_valid_confirmation

        return (obj.dims_confirmation or {}).get("at") if has_valid_confirmation(obj) else None

    def get_accuracy_percent(self, obj):
        from .dimension_badge import AI, accuracy_percent, variant_badge

        return accuracy_percent() if variant_badge(obj) == AI else None

    class Meta:
        model = Variant
        fields = (
            "id", "name", "is_primary", "base_price", "width", "height", "depth",
            "dimension_badge", "dimension_confirmed_at", "accuracy_percent", "model_is_ai",
            "color_hex", "texture", "texture_url", "model3d",
            "cost_price", "discount_type", "discount_percent", "discount_fixed_amount",
            "discount_starts_at", "discount_ends_at", "discount_enabled",
            "discount_active", "effective_base_price", "pricing", "available_quantity",
        )
        read_only_fields = ("is_primary", "id",)

    def get_pricing(self, obj):
        return obj.pricing.as_dict()

    def get_texture_url(self, obj):
        return visible_file_url(obj, "texture", self.context.get("request"))

    def get_available_quantity(self, obj):
        # Omborda tayyor turgan dona soni — buyurtma berish bunga bog'liq
        # emas (buyurtma faqat talab), shunchaki mijozga ko'rsatish uchun
        # (qarang "Market buyurtmasi va ombor prinsipi" §1). Bu yerda
        # import qilinishi apps.inventory'ning apps.products'ga bog'liq
        # bo'lib qolmasligi uchun funksiya ichida.
        from apps.inventory.models import ManufacturedUnit

        return ManufacturedUnit.objects.filter(
            variant=obj, status=ManufacturedUnit.Status.IN_STOCK, is_deleted=False
        ).count()

    def validate(self, attrs):
        from .pricing import validate_discount

        def current(name, default=None):
            return attrs.get(name, getattr(self.instance, name, default))

        errors = validate_discount(
            base_price=current("base_price"),
            discount_type=current("discount_type", "percent"),
            percent=current("discount_percent", 0),
            fixed_amount=current("discount_fixed_amount", 0),
            starts_at=current("discount_starts_at"),
            ends_at=current("discount_ends_at"),
            cost_price=current("cost_price"),
        )
        if errors:
            raise serializers.ValidationError(errors)
        return attrs

    def to_representation(self, instance):
        data = super().to_representation(instance)
        # XAVFSIZLIK: tannarx — faqat kompaniya egasi/platforma admini
        # ko'rishi kerak, mijozga bu moliyaviy tafsilot ko'rinmasligi kerak
        # (qarang apps.orders.serializers'dagi bir xil naqsh).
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
                    and company.id == instance.product.company_id
                    and is_company_owner(user, company)
                )
        if not is_owner:
            data.pop("cost_price", None)
        return data

    def get_model3d(self, obj):
        # Ko'p materialli mahsulotlar uchun: variant o'zining alohida 3D
        # faylini olishi mumkin (mahsulotning umumiy modeli o'rniga runtime
        # rang/tekstura tint qo'llash yetarli bo'lmaganda). Yo'q bo'lsa
        # frontend mahsulotning umumiy model3d'iga qaytadi.
        model = getattr(obj, "model3d", None)
        if model is None or model.is_deleted:
            return None
        from apps.assets.serializers import Model3DSerializer

        return Model3DSerializer(model, context=self.context).data


class ProductImageSerializer(StorageStampMixin, serializers.ModelSerializer):
    file_fields = ("image",)
    image = serializers.ImageField(write_only=True)
    image_url = serializers.SerializerMethodField()

    class Meta:
        model = ProductImage
        fields = ("id", "image", "image_url", "sort_order")
        read_only_fields = ("id",)

    def get_image_url(self, obj):
        return visible_file_url(obj, "image", self.context.get("request"))


class ProductSerializer(StorageStampMixin, serializers.ModelSerializer):
    file_fields = ("image",)
    variants = serializers.SerializerMethodField()
    dimension_badge = serializers.SerializerMethodField()
    accuracy_percent = serializers.SerializerMethodField()
    images = serializers.SerializerMethodField()
    image = serializers.ImageField(write_only=True, required=False, allow_null=True)
    image_url = serializers.SerializerMethodField()
    company_name = serializers.CharField(source="company.name", read_only=True)
    company_slug = serializers.CharField(source="company.slug", read_only=True)
    company_viloyat = serializers.CharField(source="company.viloyat", read_only=True, default=None)
    company_viloyat_display = serializers.CharField(
        source="company.get_viloyat_display", read_only=True, default=None
    )
    company_address = serializers.CharField(source="company.address", read_only=True, default=None)
    category_slug = serializers.CharField(source="category.slug", read_only=True)
    category_name = serializers.CharField(source="category.name_uz", read_only=True)
    is_liked = serializers.SerializerMethodField()
    model3d = serializers.SerializerMethodField()
    available_quantity = serializers.SerializerMethodField()
    # Yangi (orqaga mos, faqat qo'shimcha kalitlar):
    pricing = serializers.SerializerMethodField()
    company_is_verified = serializers.BooleanField(source="company.is_verified", read_only=True)
    delivery = serializers.SerializerMethodField()
    category_image_url = serializers.SerializerMethodField()
    renders = serializers.SerializerMethodField()
    render_stale = serializers.SerializerMethodField()
    model_dims_cm = serializers.JSONField(read_only=True)

    class Meta:
        model = Product
        fields = (
            "id",
            "company",
            "company_name",
            "company_slug",
            "company_viloyat",
            "company_viloyat_display",
            "company_address",
            "category",
            "category_slug",
            "category_name",
            "name_uz",
            "slug",
            "description",
            "image",
            "image_url",
            "color_tag",
            "is_published",
            "variants",
            "dimension_badge",
            "accuracy_percent",
            "images",
            "is_liked",
            "model3d",
            "model_source",
            "available_quantity",
            "pricing",
            "company_is_verified",
            "delivery",
            "category_image_url",
            "render_status",
            "render_error",
            "model_dims_cm",
            "needs_moderation",
            "moderation_note",
            "renders",
            "render_stale",
            "created_at",
        )
        read_only_fields = (
            "id", "company", "slug", "created_at",
            "render_status", "render_error", "needs_moderation", "moderation_note",
        )

    def get_render_stale(self, obj):
        """GLB fayllar render'dan keyin o'zgargan (yoki hali render qilinmagan) bo'lsa True —
        sotuvchi brauzeri rasmlarni avtomatik yangilaydi."""
        from .rendering.store import is_stale

        return is_stale(obj)

    def get_renders(self, obj):
        """Server render qilgan rasmlar variantlar bo'yicha guruhlangan:
        [{"variant": nom, "slug": ..., "variant_id": ..., "shots": [{"key", "urls"}]}].
        Faqat render tayyor bo'lganda to'ldiriladi."""
        if obj.render_status != Product.RenderStatus.READY:
            return []
        request = self.context.get("request")

        def absolutize(urls):
            # Saqlangan URL'lar nisbiy (`/media/...`) — frontend/mobil boshqa domenda, shuning uchun absolut.
            if request is None:
                return urls
            return {
                size: {fmt: (request.build_absolute_uri(u) if isinstance(u, str) and u.startswith("/") else u)
                       for fmt, u in fmts.items()}
                for size, fmts in urls.items()
            }

        groups = {}
        for r in obj.renders.all():
            if r.is_deleted:
                continue
            g = groups.setdefault(
                r.variant_slug,
                {"variant": r.variant_name, "slug": r.variant_slug,
                 "variant_id": str(r.variant_id) if r.variant_id else None, "shots": []},
            )
            g["shots"].append({"key": r.shot, "urls": absolutize(r.urls)})
        return list(groups.values())

    def get_pricing(self, obj):
        """Mahsulot narxi = eng arzon (yakuniy narx bo'yicha) variant narxi — "dan"
        narx. Variantlari yo'q mahsulotda `None`. Barcha endpointlarda (ro'yxat,
        qidiruv, sevimlilar, tafsilot) bir xil `apps.products.pricing` xizmatidan."""
        best = None
        for variant in obj.variants.all():
            if variant.is_deleted:
                continue
            p = variant.pricing
            if best is None or p.final_price < best.final_price:
                best = p
        return best.as_dict() if best else None

    def get_delivery(self, obj):
        settings = getattr(obj.company, "delivery_settings", None) if obj.company_id else None
        return settings.as_api_dict() if settings is not None and not settings.is_deleted else None

    def get_category_image_url(self, obj):
        if not obj.category_id:
            return None
        return visible_file_url(obj.category, "image", self.context.get("request"))

    def get_image_url(self, obj):
        return visible_file_url(obj, "image", self.context.get("request"))

    def get_available_quantity(self, obj):
        # Variant darajasidagi hisobdan (VariantSerializer.get_available_quantity)
        # farqli — bu yerda BUTUN mahsulot bo'yicha (variantga bog'lanmagan
        # ManufacturedUnit'lar ham hisobga olingan holda) tayyor dona soni,
        # mahsulot ro'yxati kartasida bitta umumiy son ko'rsatish uchun.
        from apps.inventory.models import ManufacturedUnit

        return ManufacturedUnit.objects.filter(
            product=obj, status=ManufacturedUnit.Status.IN_STOCK, is_deleted=False
        ).count()

    def validate_is_published(self, value):
        product = self.instance
        turning_on = value and not (product and product.is_published)
        if turning_on and not (product and product.variants.filter(is_deleted=False).exists()):
            raise serializers.ValidationError("Sotuvga chiqarish uchun kamida bitta variant qo'shing.")
        return value

    def validate_model_source(self, value):
        product = self.instance
        if product and value != product.model_source and product.has_3d_model():
            raise serializers.ValidationError(
                "3D fayllar allaqachon bor. Turini o'zgartirish uchun avval barcha variantlarni o'chiring."
            )
        return value

    def get_model3d(self, obj):
        from apps.assets.serializers import Model3DSerializer

        m = getattr(obj, "model3d", None)
        if m is None or m.is_deleted:
            return None
        return Model3DSerializer(m, context=self.context).data

    def get_is_liked(self, obj):
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user is None or not user.is_authenticated:
            return False
        from apps.likes.models import Like

        return Like.objects.filter(user=user, product=obj, is_deleted=False).exists()

    def get_images(self, obj):
        # joriy storage rejimiga mos bo'lmagan galereya rasmlari chiqarilmaydi
        visible = [img for img in obj.images.all() if not img.is_deleted and img.file_visible()]
        return ProductImageSerializer(visible, many=True, context=self.context).data

    def get_dimension_badge(self, obj):
        from .dimension_badge import product_badge

        return product_badge(obj, list(obj.variants.all()))

    def get_accuracy_percent(self, obj):
        from .dimension_badge import AI, accuracy_percent

        return accuracy_percent() if self.get_dimension_badge(obj) == AI else None

    def get_variants(self, obj):
        # `obj.variants` — filtrlanmagan teskari FK manager (BaseModel'da
        # soft-delete'ni avtomatik chiqarib tashlaydigan custom manager yo'q),
        # shuning uchun o'chirilgan variantlar filtrlamasak abadiy ko'rinib
        # qolar edi (masalan variant o'chirilgandan keyin ham ro'yxatda turadi).
        # asosiy variant birinchi: sayt va ilovalar ro'yxatdagi birinchisini ko'rsatadi
        visible = sorted((v for v in obj.variants.all() if not v.is_deleted),
                         key=lambda v: (not v.is_primary, v.created_at))
        return VariantSerializer(visible, many=True, context=self.context).data


class ImageSearchSerializer(serializers.Serializer):
    """`/products/search-by-image/` uchun kirish ma'lumoti. Ochiq endpoint:
    hajm va piksel soni cheklangan (buzuq/katta fayl so'rovni sekinlashtirmasin)."""

    MAX_BYTES = 10 * 1024 * 1024
    MAX_PIXELS = 50_000_000

    image = serializers.ImageField()

    def validate_image(self, value):
        if value.size > self.MAX_BYTES:
            raise serializers.ValidationError("Rasm hajmi 10 MB dan oshmasligi kerak")
        from PIL import Image

        try:
            value.seek(0)
            with Image.open(value) as img:
                if img.width * img.height > self.MAX_PIXELS:
                    raise serializers.ValidationError("Rasm o'lchami juda katta")
        finally:
            value.seek(0)
        return value


class ShowcaseImageSerializer(StorageStampMixin, serializers.ModelSerializer):
    file_fields = ("image",)
    image = serializers.ImageField(write_only=True)
    image_url = serializers.SerializerMethodField()

    class Meta:
        model = ShowcaseImage
        fields = ("id", "product", "image", "image_url", "sort_order")
        read_only_fields = ("id",)

    def get_image_url(self, obj):
        return visible_file_url(obj, "image", self.context.get("request"))


class ShowcaseProductSerializer(StorageStampMixin, serializers.ModelSerializer):
    """Ommaviy o'qish: `lang` bo'yicha tayyor `name`/`description` + to'liq
    tarjimalar (`name_translations`) — admin tahrirlashi uchun."""

    file_fields = ("image",)
    image = serializers.ImageField(write_only=True, required=False, allow_null=True)
    image_url = serializers.SerializerMethodField()
    images = serializers.SerializerMethodField()
    gallery = serializers.SerializerMethodField()
    name_translations = serializers.JSONField(source="name")
    description_translations = serializers.JSONField(source="description", required=False)
    name = serializers.SerializerMethodField()
    description = serializers.SerializerMethodField()
    category_name = serializers.SerializerMethodField()

    class Meta:
        model = ShowcaseProduct
        fields = (
            "id", "category", "category_name", "name", "description",
            "name_translations", "description_translations",
            "image", "image_url", "images", "gallery", "price_from", "sort_order", "is_published",
        )
        read_only_fields = ("id",)

    def _lang(self):
        request = self.context.get("request")
        lang = (request.query_params.get("lang") if request else None) or "uz"
        return lang if lang in SHOWCASE_LANGUAGES else "uz"

    def get_name(self, obj):
        return obj.text("name", self._lang())

    def get_description(self, obj):
        return obj.text("description", self._lang())

    def get_category_name(self, obj):
        if not obj.category:
            return None
        return (obj.category.name_ru if self._lang() == "ru" and obj.category.name_ru else obj.category.name_uz)

    def get_image_url(self, obj):
        return visible_file_url(obj, "image", self.context.get("request"))

    def get_images(self, obj):
        request = self.context.get("request")
        return [u for u in (visible_file_url(i, "image", request) for i in obj.images.all()) if u]

    @staticmethod
    def _check_languages(value):
        if not isinstance(value, dict):
            raise serializers.ValidationError("Tarjimalar {til: matn} ko'rinishida bo'lishi kerak.")
        for lang, text in value.items():
            if lang not in SHOWCASE_LANGUAGES:
                raise serializers.ValidationError(f"Noma'lum til kodi: {lang}")
            if not isinstance(text, str):
                raise serializers.ValidationError("Tarjima matn bo'lishi kerak.")
        return value

    def get_gallery(self, obj):
        request = self.context.get("request")
        rows = [{"id": str(i.id), "url": visible_file_url(i, "image", request)} for i in obj.images.all()]
        return [r for r in rows if r["url"]]

    def validate_name_translations(self, value):
        self._check_languages(value)
        if not (value.get("uz") or "").strip():
            raise serializers.ValidationError("O'zbekcha nom majburiy.")
        return value

    def validate_description_translations(self, value):
        return self._check_languages(value)
