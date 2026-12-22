from django.core.files.base import ContentFile
from django.db.models import Case, Count, F, IntegerField, OuterRef, Q, Subquery, Sum, Value, When
from django.db.models.functions import Coalesce
from rest_framework import permissions, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import MultiPartParser
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.cart.models import CartItem
from apps.companies.models import Company
from apps.companies.views import user_company
from apps.likes.models import Like
from apps.orders.models import OrderItem
from common.geo import haversine_km

from . import embedding
from .models import Category, Product, ProductImage, ShowcaseImage, ShowcaseProduct, Variant
from .serializers import (
    CategorySerializer,
    ImageSearchSerializer,
    ProductImageSerializer,
    ProductSerializer,
    ShowcaseImageSerializer,
    ShowcaseProductSerializer,
    VariantSerializer,
)


class IsPlatformAdminOrReadOnly(permissions.BasePermission):
    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True
        return request.user.is_authenticated and request.user.role == "platform_admin"


class CategoryViewSet(viewsets.ModelViewSet):
    serializer_class = CategorySerializer
    permission_classes = (IsPlatformAdminOrReadOnly,)
    lookup_field = "slug"

    def get_queryset(self):
        return Category.objects.filter(is_deleted=False)


def _parse_coords(lat, lng):
    """So'rovdagi `lat`/`lng` satrlarini float'ga o'giradi; yo'q yoki
    yaroqsiz bo'lsa (None, None) — ya'ni "joylashuv noma'lum"."""
    try:
        lat_f, lng_f = float(lat), float(lng)
    except (TypeError, ValueError):
        return None, None
    if not (-90 <= lat_f <= 90 and -180 <= lng_f <= 180):
        return None, None
    return lat_f, lng_f


def _radius_limited_q(own_company=None, user=None):
    """Xizmat radiusi (lat+lng+radius) to'liq sozlangan firmalar sharti —
    joylashuvsiz so'rovda shularning mahsulotlari chiqarib tashlanadi."""
    q = Q(
        company__latitude__isnull=False,
        company__longitude__isnull=False,
        company__service_radius_km__isnull=False,
        # Viloyat bo'yicha xizmat qiladigan firmalar joylashuvsiz ham (viloyat tanlansa)
        # ko'rinadi — faqat radius rejimidagilar cheklanadi.
        company__service_mode="radius",
    )
    if own_company is not None:
        q &= ~Q(company=own_company)
    if user is not None and user.is_authenticated:
        q &= ~Q(company__owner=user)
    return q


def _companies_within_radius(lat, lng):
    """Foydalanuvchi nuqtasidan (`lat`, `lng`) firma o'zi sozlagan xizmat
    radiusi ichida bo'lgan (yoki lokatsiya/radius umuman sozlanmagan —
    ya'ni hammaga ochiq) kompaniyalar ID'lari. `viloyat` rejimidagi firmalar —
    foydalanuvchi eng yaqin viloyati firma viloyati bilan bir xil bo'lsa
    (yoki firma viloyati ko'rsatilmagan bo'lsa)."""
    from common.geo import nearest_viloyat

    user_viloyat = nearest_viloyat(lat, lng)
    ids = []
    for c in Company.objects.filter(is_active=True).only(
        "id", "latitude", "longitude", "service_radius_km", "service_mode", "viloyat",
        "service_viloyatlar",
    ):
        if c.service_mode == "viloyat":
            # Chet eldagi foydalanuvchi (user_viloyat None) — viloyat rejimi qo'llanmaydi.
            served = c.served_viloyatlar()
            if user_viloyat is not None and (not served or user_viloyat in served):
                ids.append(c.id)
        elif c.latitude is None or c.longitude is None or c.service_radius_km is None:
            ids.append(c.id)
        elif haversine_km(lat, lng, float(c.latitude), float(c.longitude)) <= c.service_radius_km:
            ids.append(c.id)
    return ids


def _companies_for_viloyat(viloyat):
    """Foydalanuvchi qo'lda viloyat tanlaganda (GPS yo'q) ko'rinadigan firmalar:
    `viloyat` rejimidagilar — xizmat viloyatlari ichida bo'lsa (yoki cheklanmagan);
    radius rejimidagilar — eski qoida (firma viloyati mos yoki bo'sh)."""
    ids = []
    for c in Company.objects.filter(is_active=True).only(
        "id", "service_mode", "viloyat", "service_viloyatlar"
    ):
        served = c.served_viloyatlar()
        if not served or viloyat in served:
            ids.append(c.id)
    return ids


def _with_sales_and_cart_counts(qs):
    """Har mahsulotga (bekor qilinmagan buyurtmalardagi) sotilgan dona soni
    va hozir savatlarda turgan qatorlar sonini qo'shadi — qidiruv natijalari
    shular bo'yicha tartiblanadi (qarang get_queryset). Subquery orqali,
    Count/Sum'ni to'g'ridan-to'g'ri annotate qilish variants/images kabi
    boshqa reverse relationlar bilan JOIN fan-out hosil qilib, noto'g'ri
    sonlarga olib kelishi mumkin edi."""
    sales_subquery = (
        OrderItem.objects.filter(product=OuterRef("pk"))
        .exclude(order__status="cancelled")
        .values("product")
        .annotate(total=Sum("quantity"))
        .values("total")
    )
    cart_subquery = (
        CartItem.objects.filter(product=OuterRef("pk"), is_deleted=False)
        .values("product")
        .annotate(total=Count("id"))
        .values("total")
    )
    return qs.annotate(
        sales_count=Coalesce(Subquery(sales_subquery, output_field=IntegerField()), Value(0)),
        cart_count=Coalesce(Subquery(cart_subquery, output_field=IntegerField()), Value(0)),
    )


def _personalization_score_case(user):
    """Foydalanuvchining sevimlilar/buyurtma tarixi/savatidan kelib chiqib
    har kategoriya va rang uchun "qiziqish og'irligi" hisoblanadi (buyurtma
    eng ishonchli signal — og'irligi eng katta, keyin savat, keyin like).
    Signal umuman bo'lmasa `None` qaytaradi — chaqiruvchi bu holda oddiy
    xronologik tartibga tushadi."""
    category_weights = {}
    color_weights = {}

    def bump(weights, key, amount):
        if key:
            weights[key] = weights.get(key, 0) + amount

    for category_id, color_tag in Like.objects.filter(user=user).values_list(
        "product__category_id", "product__color_tag"
    ):
        bump(category_weights, category_id, 2)
        bump(color_weights, color_tag, 2)
    for category_id, color_tag in OrderItem.objects.filter(order__customer=user).values_list(
        "product__category_id", "product__color_tag"
    ):
        bump(category_weights, category_id, 3)
        bump(color_weights, color_tag, 3)
    for category_id, color_tag in CartItem.objects.filter(user=user, is_deleted=False).values_list(
        "product__category_id", "product__color_tag"
    ):
        bump(category_weights, category_id, 1)
        bump(color_weights, color_tag, 1)

    if not category_weights and not color_weights:
        return None

    category_case = Case(
        *[When(category_id=k, then=Value(v)) for k, v in category_weights.items()],
        default=Value(0),
        output_field=IntegerField(),
    )
    color_case = Case(
        *[When(color_tag=k, then=Value(v)) for k, v in color_weights.items()],
        default=Value(0),
        output_field=IntegerField(),
    )
    return category_case, color_case


def can_manage(user, company):
    """Mahsulotni boshqarish huquqi: platforma admini, kompaniya egasi yoki faol xodimi."""
    if not user.is_authenticated:
        return False
    if user.role == "platform_admin":
        return True
    own = user_company(user)
    return own is not None and own.id == company.id


class IsProductManagerOrReadOnly(permissions.BasePermission):
    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        return can_manage(request.user, obj.company)


class ProductViewSet(viewsets.ModelViewSet):
    """Marketplace: hamma published mahsulotlarni ko'radi; ega/xodim o'zinikini boshqaradi."""

    serializer_class = ProductSerializer
    permission_classes = (permissions.IsAuthenticatedOrReadOnly, IsProductManagerOrReadOnly)

    def get_queryset(self):
        qs = Product.objects.filter(is_deleted=False).select_related(
            "company", "company__delivery_settings", "category"
        ).prefetch_related("variants", "images", "renders")
        user = self.request.user
        if user.is_authenticated:
            if user.role == "platform_admin":
                return qs
            company = user_company(user)
            if company:
                qs = qs.filter(Q(is_published=True) | Q(company=company))
            else:
                qs = qs.filter(is_published=True)
        else:
            qs = qs.filter(is_published=True)
        company_slug = self.request.query_params.get("company")
        if company_slug:
            qs = qs.filter(company__slug=company_slug)
        category_slug = self.request.query_params.get("category")
        if category_slug:
            qs = qs.filter(category__slug=category_slug)
        # Mahsulot sahifasidagi "Sizga yoqishi mumkin" bo'limi uchun —
        # ko'rilayotgan mahsulotning o'zi tavsiyalar orasida chiqmasin.
        exclude_id = self.request.query_params.get("exclude")
        if exclude_id:
            qs = qs.exclude(pk=exclude_id)
        search = self.request.query_params.get("search")
        if search:
            # Pastda `ordering=top` bilan Count() annotatsiyasi ham ishlatiladi —
            # model3d/variants orqali qo'shimcha JOIN qo'shsak, fan-out sabab
            # like_count noto'g'ri (bir necha marta) hisoblanib qolishi mumkin,
            # shuning uchun moslikni alohida subquery orqali topamiz.
            matching_ids = Product.objects.filter(
                Q(name_uz__icontains=search)
                | Q(company__name__icontains=search)
                | Q(color_tag__icontains=search)
                | Q(model3d__shape_tag__icontains=search)
                | Q(variants__model3d__shape_tag__icontains=search)
            ).values_list("pk", flat=True)
            qs = qs.filter(pk__in=matching_ids)
        # Foydalanuvchi lokatsiyasi (`lat`/`lng`) berilgan bo'lsa — firma
        # o'zi sozlagan xizmat radiusi (Company.service_radius_km) bo'yicha
        # filtrlanadi, ma'muriy viloyat chegarasidan qat'iy nazar (masalan
        # viloyat chegarasiga yaqin firma qo'shni viloyat mijozlariga ham
        # xizmat qilishi mumkin). Lokatsiya/radius sozlanmagan firmalar
        # avvalgidek hammaga ko'rinadi. Eski klientlar uchun `viloyat`
        # parametri hali ham qo'llab-quvvatlanadi (lat/lng bo'lmasa).
        lat, lng = _parse_coords(self.request.query_params.get("lat"), self.request.query_params.get("lng"))
        if lat is not None:
            qs = qs.filter(company_id__in=_companies_within_radius(lat, lng))
        else:
            viloyat = self.request.query_params.get("viloyat")
            if viloyat:
                qs = qs.filter(company_id__in=_companies_for_viloyat(viloyat))
            # Joylashuv yuborilmagan bo'lsa — xizmat radiusi sozlangan firmalar
            # mahsulotlari qaytarilmaydi (foydalanuvchi o'zining hududida
            # ekanini bilib bo'lmaydi). Radiussiz firmalar hammaga ochiq;
            # firma xodimlari o'z firmasi mahsulotini ko'rishda davom etadi.
            if self.action == "list" and not (user.is_authenticated and user.role == "platform_admin"):
                own = user_company(user) if user.is_authenticated else None
                qs = qs.exclude(_radius_limited_q(own, user))
        ordering = self.request.query_params.get("ordering")
        if ordering == "top":
            qs = qs.annotate(like_count=Count("liked_by")).order_by("-like_count", "-created_at")
        elif search:
            # Qidiruv natijalari — eng ko'p sotilgan, keyin hozir eng ko'p
            # savatda turgan mahsulot birinchi (sof matn moslikdan ko'ra
            # "haqiqatan xarid qilinadigan" narsa yuqorida bo'lishi kerak).
            qs = _with_sales_and_cart_counts(qs).order_by("-sales_count", "-cart_count", "-created_at")
        elif user.is_authenticated and not company_slug:
            # Asosiy sahifa (filtrsiz ko'rinish) — foydalanuvchining
            # sevimlilar/buyurtma/savat tarixidan kelib chiqib kategoriya va
            # rang moslashuvi asosiy rol o'ynaydi. Signal umuman bo'lmasa
            # (yangi foydalanuvchi) — oddiy xronologik tartib qoladi.
            personalization = _personalization_score_case(user)
            if personalization is not None:
                category_case, color_case = personalization
                qs = qs.annotate(
                    _category_score=category_case, _color_score=color_case
                ).annotate(
                    personal_score=F("_category_score") + F("_color_score")
                ).order_by("-personal_score", "-created_at")
        return qs

    def perform_create(self, serializer):
        company = user_company(self.request.user)
        if company is None:
            raise PermissionDenied("Avval kompaniya yarating yoki kompaniyaga xodim bo'ling")
        serializer.save(company=company)

    def perform_update(self, serializer):
        extra = {}
        if "image" in serializer.validated_data:
            # Sotuvchi o'z rasmini yuklasa — render uni endi avtomatik almashtirmaydi.
            extra["image_from_render"] = False
        serializer.save(**extra)

    @action(detail=True, methods=["post"], url_path="render-image", parser_classes=[MultiPartParser])
    def render_image(self, request, pk=None):
        """Sotuvchi brauzeri 3D ko'rinishdan olgan skrinni qabul qiladi (bitta rakurs).
        Maydonlar: image (PNG), shot (hero|front|side|back|top), variant (ixtiyoriy id), variant_name."""
        from .rendering import store

        product = self.get_object()
        if not can_manage(request.user, product.company):
            raise PermissionDenied("Bu mahsulot sizniki emas")
        upload = request.FILES.get("image")
        if upload is None:
            raise ValidationError("Rasm yuborilmadi.")
        variant = None
        variant_id = request.data.get("variant")
        if variant_id:
            variant = product.variants.filter(pk=variant_id, is_deleted=False).first()
            if variant is None:
                raise ValidationError("Variant topilmadi.")
        name = (request.data.get("variant_name") or (variant.name if variant else "")).strip() or "default"
        try:
            obj = store.store_shot(
                product, variant=variant, variant_name=name, shot=request.data.get("shot", ""), upload=upload
            )
        except store.RenderUploadError as exc:
            raise ValidationError(str(exc))
        hero_png = getattr(obj, "_hero_png", None)
        main = product.primary_variant()
        is_primary = variant is None or main is None or variant.pk == main.pk
        if hero_png and is_primary:
            # Birinchi variant (yoki umumiy model) hero'si — asosiy rasm: katalog kartochkasi,
            # rasm bo'yicha qidiruv va mobil ilovalar shuni ishlatadi.
            from django.core.files.base import ContentFile

            product.image.save(f"render-{product.id}.png", ContentFile(hero_png), save=False)
            product.image_from_render = True
            product.save(update_fields=["image", "image_from_render", "updated_at"])
        return Response({"id": str(obj.id), "variant": obj.variant_name, "shot": obj.shot})

    @action(detail=True, methods=["post"], url_path="render-complete")
    def render_complete(self, request, pk=None):
        """Skrinlar yuklab bo'lingach: holat `ready`, o'lcham tekshiruvi, hero -> asosiy rasm,
        eski galereya/asosiy rasm almashtiriladi (fayllar o'chirilmaydi, faqat bazada yashiriladi)."""
        from .rendering import store

        product = self.get_object()
        if not can_manage(request.user, product.company):
            raise PermissionDenied("Bu mahsulot sizniki emas")
        renders = list(product.renders.filter(is_deleted=False).order_by("sort_order"))
        if not renders:
            raise ValidationError("Hali rasm yuborilmagan.")

        dims = request.data.get("dimensions_cm") or {}
        try:
            dims = {k: round(float(dims[k]), 1) for k in ("w", "h", "d")}
        except (KeyError, TypeError, ValueError):
            dims = None
        product.model_dims_cm = dims
        product.render_status = Product.RenderStatus.READY
        product.render_error = ""
        product.render_source = store.source_key(product)
        update = ["model_dims_cm", "render_status", "render_error", "render_source",
                  "needs_moderation", "moderation_note"]
        if dims:
            _flag_dimension_mismatch(product, dims)
        else:
            product.needs_moderation = False
            product.moderation_note = ""

        product.save(update_fields=update + ["updated_at"])
        product.images.filter(is_deleted=False).update(is_deleted=True)
        return Response(ProductSerializer(product, context={"request": request}).data)

    @action(detail=True, methods=["post"], url_path="render-failed")
    def render_failed(self, request, pk=None):
        product = self.get_object()
        if not can_manage(request.user, product.company):
            raise PermissionDenied("Bu mahsulot sizniki emas")
        product.render_status = Product.RenderStatus.FAILED
        product.render_error = str(request.data.get("error") or "Brauzerda rasm olib bo'lmadi.")[:300]
        product.save(update_fields=["render_status", "render_error", "updated_at"])
        return Response({"ok": True})

    @action(detail=True, methods=["post"], url_path="approve-moderation")
    def approve_moderation(self, request, pk=None):
        """Moderator o'lcham farqini ko'rib chiqib tasdiqlaydi (faqat platforma admini)."""
        if not (request.user.is_authenticated and request.user.role == "platform_admin"):
            raise PermissionDenied("Faqat platforma admini")
        product = self.get_object()
        product.needs_moderation = False
        product.moderation_note = ""
        product.save(update_fields=["needs_moderation", "moderation_note", "updated_at"])
        return Response(ProductSerializer(product, context={"request": request}).data)

    @action(detail=True, methods=["post"], url_path="set-primary-image")
    def set_primary_image(self, request, pk=None):
        """Galereyadagi (`ProductImage`) mavjud rasmlardan birini asosiy rasm
        (`Product.image`) sifatida belgilaydi — qayta yuklash shart emas,
        fayl serverda ichkarida nusxalanadi."""
        product = self.get_object()
        if not can_manage(request.user, product.company):
            raise PermissionDenied("Bu mahsulot sizniki emas")
        try:
            gallery_image = product.images.get(pk=request.data.get("image"), is_deleted=False)
        except ProductImage.DoesNotExist:
            raise NotFound("Bu rasm mahsulot galereyasida topilmadi")
        if not gallery_image.image:
            raise ValidationError("Bu rasm fayli mavjud emas")

        with gallery_image.image.open("rb") as f:
            product.image.save(gallery_image.image.name.rsplit("/", 1)[-1], ContentFile(f.read()), save=True)

        return Response(ProductSerializer(product, context={"request": request}).data)

    def perform_destroy(self, instance):
        instance.is_deleted = True
        instance.save(update_fields=["is_deleted"])


class ProductImageViewSet(viewsets.ModelViewSet):
    """Mahsulot galereyasi — bitta asosiy rasmdan tashqari qo'shimcha rasmlar
    (masalan "loyiha mahsuloti" — butun xona/loyihaning bir nechta burchagi)."""

    serializer_class = ProductImageSerializer
    permission_classes = (permissions.IsAuthenticatedOrReadOnly,)

    def get_queryset(self):
        return ProductImage.objects.filter(
            is_deleted=False, product_id=self.kwargs["product_pk"]
        ).order_by("sort_order")

    def _get_product(self):
        product = Product.objects.get(pk=self.kwargs["product_pk"], is_deleted=False)
        if not can_manage(self.request.user, product.company):
            raise PermissionDenied("Bu mahsulot sizniki emas")
        return product

    def perform_create(self, serializer):
        serializer.save(product=self._get_product())

    def perform_update(self, serializer):
        self._get_product()
        serializer.save()

    def perform_destroy(self, instance):
        self._get_product()
        instance.is_deleted = True
        instance.save(update_fields=["is_deleted"])


class VariantViewSet(viewsets.ModelViewSet):
    serializer_class = VariantSerializer
    permission_classes = (permissions.IsAuthenticatedOrReadOnly,)

    def get_queryset(self):
        return Variant.objects.filter(
            is_deleted=False, product_id=self.kwargs["product_pk"]
        )

    def _get_product(self):
        product = Product.objects.get(pk=self.kwargs["product_pk"], is_deleted=False)
        if not can_manage(self.request.user, product.company):
            raise PermissionDenied("Bu mahsulot sizniki emas")
        return product

    def perform_create(self, serializer):
        serializer.save(product=self._get_product())

    def perform_update(self, serializer):
        self._get_product()
        serializer.save()

    def perform_destroy(self, instance):
        product = self._get_product()
        instance.is_deleted = True
        instance.save(update_fields=["is_deleted"])
        # variantsiz mahsulot sotuvda qolmaydi
        if product.is_published and not product.variants.filter(is_deleted=False).exists():
            product.is_published = False
            product.save(update_fields=["is_published", "updated_at"])
        from .rendering import store

        store.after_variant_removed(product, instance)

    @action(detail=True, methods=["post", "delete"], url_path="confirm-dimensions")
    def confirm_dimensions(self, request, product_pk=None, pk=None):
        """PRO: sotuvchi shu variantning o'lchamlarini tasdiqlaydi (POST, `agree: true`) yoki
        tasdiqni qaytarib oladi (DELETE). Tasdiq o'lcham va model barmoq izi bilan bog'lanadi."""
        from . import dimension_badge as db

        self._get_product()
        variant = self.get_object()
        if request.method == "DELETE":
            db.revoke(variant)
        else:
            if request.data.get("agree") is not True:
                raise ValidationError({"agree": "Mas'uliyatni o'z zimmangizga olishni tasdiqlang"})
            if not all(float(x) > 0 for x in (variant.width, variant.height, variant.depth)):
                raise ValidationError("Avval eni, bo'yi va chuqurligini kiriting")
            db.confirm(variant, request.user)
        return Response(VariantSerializer(variant, context={"request": request}).data)

    @action(detail=True, methods=["post"], url_path="set-primary")
    def set_primary(self, request, product_pk=None, pk=None):
        """Variantni asosiy qiladi: marketda birinchi turadi va rasmi katalogda ko'rinadi."""
        from .rendering import store

        product = self._get_product()
        variant = self.get_object()
        product.variants.exclude(pk=variant.pk).update(is_primary=False)
        variant.is_primary = True
        variant.save(update_fields=["is_primary", "updated_at"])
        has_image = store.use_primary_image(product)
        return Response({"id": str(variant.pk), "image_updated": has_image})


class ProductSearchByImageView(APIView):
    """`/products/search-by-image/` — mijoz rasm yuklab, katalogdagi shu
    rasmga eng o'xshash nashr etilgan mahsulotlarni topadi. CLIP (OpenCLIP)
    embedding + Qdrant vektor qidiruvi orqali ishlaydi (qarang
    apps/products/embedding.py) — shakl/rang/uslub bo'yicha semantik
    o'xshashlikni ushlaydi, aynan bir xil piksel talab qilmaydi.
    Ixtiyoriy `category` (slug) parametri natijani shu kategoriya bilan
    cheklaydi. Faqat `min_similarity` (standart 80) foizdan yuqori yoki
    teng natijalar qaytariladi — aks holda umuman aloqador bo'lmagan
    mahsulot ham "eng yaqin"i sifatida chiqib qolardi."""

    permission_classes = (permissions.AllowAny,)
    MAX_RESULTS = 30
    CANDIDATE_LIMIT = 100
    DEFAULT_MIN_SIMILARITY = 75
    # Eng yaxshi natijadan shuncha foiz punktdan ko'p past bo'lganlar tashlanadi.
    # CLIP'da turli stullar ham 74-83% oladi, haqiqiy o'xshashi esa 88%+. Avval
    # chegara 8 punkt edi — natija juda kam chiqardi; endi 12 punkt, lekin eng
    # yaqinlari (<= CLOSE_MARGIN) `match_level="close"`, qolganlari "similar" deb
    # belgilanadi — ilova ularni "Yana o'xshashlari" sifatida ajratib ko'rsatishi mumkin.
    RELATIVE_MARGIN = 12
    CLOSE_MARGIN = 8

    @classmethod
    def select_hits(cls, hits):
        """(product_id, score 0..1) ro'yxatidan eng yaxshisiga nisbatan
        `RELATIVE_MARGIN` ichidagilarini qoldiradi (score kamayish tartibida
        kelgan deb qabul qilinadi)."""
        if not hits:
            return []
        top = max(score for _, score in hits) * 100
        return [h for h in hits if h[1] * 100 >= top - cls.RELATIVE_MARGIN]

    @classmethod
    def match_level(cls, score, top_score):
        return "close" if score * 100 >= top_score * 100 - cls.CLOSE_MARGIN else "similar"

    @staticmethod
    def _parse_search_coords(data):
        """lat/lng: ikkalasi yo'q — (None, None); ikkalasi to'g'ri — float; chala yoki
        noto'g'ri — aniq xato (jimgina "joylashuvsiz" qilib yuborilmaydi)."""
        raw_lat, raw_lng = data.get("lat"), data.get("lng")
        if raw_lat in (None, "") and raw_lng in (None, ""):
            return None, None
        lat, lng = _parse_coords(raw_lat, raw_lng)
        if lat is None:
            raise ValidationError("Joylashuv noto'g'ri: lat va lng ikkalasi ham to'g'ri son bo'lishi kerak")
        return lat, lng

    def _eligible_products(self, product_ids, lat, lng, viloyat):
        """Katalog qoidalari bo'yicha HOZIR ko'rsatilishi mumkin mahsulotlar:
        nashr etilgan, o'chirilmagan va mijoz hududiga mos. Qoidalar mahsulotlar
        ro'yxati bilan bir xil."""
        qs = Product.objects.filter(
            id__in=product_ids, is_deleted=False, is_published=True
        ).select_related("company", "company__delivery_settings", "category").prefetch_related("variants", "images")
        if lat is not None:
            qs = qs.filter(company_id__in=_companies_within_radius(lat, lng))
        else:
            if viloyat:
                qs = qs.filter(company_id__in=_companies_for_viloyat(viloyat))
            qs = qs.exclude(_radius_limited_q())
        return {str(p.id): p for p in qs}

    def post(self, request):
        serializer = ImageSearchSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        category_id = None
        category_slug = request.data.get("category")
        if category_slug:
            category_id = Category.objects.filter(slug=category_slug).values_list("id", flat=True).first()

        raw_min = request.data.get("min_similarity")
        if raw_min in (None, ""):
            min_similarity = self.DEFAULT_MIN_SIMILARITY
        else:
            try:
                min_similarity = float(raw_min)
            except (TypeError, ValueError):
                raise ValidationError("min_similarity son bo'lishi kerak (0-100)")
            if not 0 <= min_similarity <= 100:
                raise ValidationError("min_similarity 0 dan 100 gacha bo'lishi kerak")

        lat, lng = self._parse_search_coords(request.data)
        viloyat = request.data.get("viloyat")

        vector = embedding.compute_embedding(serializer.validated_data["image"])
        if vector is None:
            raise ValidationError("Rasmni o'qib bo'lmadi")

        limit = self.CANDIDATE_LIMIT
        candidates = {}
        hits = []
        # Eng yaqin nomzodlar boshqa hududda bo'lib, mos keladiganlari keyinroq
        # turgan bo'lishi mumkin — shunda nomzodlar paketini bir marta kattalashtiramiz.
        for attempt in range(2):
            hits = embedding.search_by_vector(
                vector, category_id=category_id, limit=limit, score_threshold=min_similarity / 100
            )
            if not hits:
                return Response([])
            candidates = self._eligible_products([pid for pid, _ in hits], lat, lng, viloyat)
            if candidates or len(hits) < limit:
                break
            limit = self.CANDIDATE_LIMIT * 3

        # Nisbiy chegara va "close" bazasi — faqat HAQIQATAN ko'rsatilishi mumkin
        # mahsulotlarning eng yaxshisi: boshqa hududdagi 94% mahalliy 81% va 78% ni
        # yo'q qilib yubormasin.
        eligible = [(pid, score) for pid, score in hits if pid in candidates]
        if not eligible:
            return Response([])
        top_score = max(score for _, score in eligible)
        eligible = self.select_hits(eligible)[: self.MAX_RESULTS]

        ordered = [(candidates[pid], score) for pid, score in eligible]
        products_data = ProductSerializer(
            [p for p, _ in ordered], many=True, context={"request": request}
        ).data
        for item, (_, score) in zip(products_data, ordered):
            item["similarity_percent"] = round(score * 100, 1)
            item["match_level"] = self.match_level(score, top_score)

        return Response(products_data)


class ShowcaseProductViewSet(viewsets.ModelViewSet):
    """Vitrina (demo) mahsulotlari: hamma o'qiy oladi (faqat nashr qilinganlari),
    yozish faqat platforma admini. `?lang=ru` — nom/tavsif shu tilda."""

    serializer_class = ShowcaseProductSerializer
    permission_classes = (IsPlatformAdminOrReadOnly,)

    def get_queryset(self):
        qs = ShowcaseProduct.objects.filter(is_deleted=False).select_related("category").prefetch_related("images")
        user = self.request.user
        if not (user.is_authenticated and user.role == "platform_admin"):
            qs = qs.filter(is_published=True)
        return qs

    def perform_destroy(self, instance):
        instance.is_deleted = True
        instance.save(update_fields=["is_deleted"])


class ShowcaseImageViewSet(viewsets.ModelViewSet):
    serializer_class = ShowcaseImageSerializer
    permission_classes = (IsPlatformAdminOrReadOnly,)

    def get_queryset(self):
        return ShowcaseImage.objects.filter(is_deleted=False)


def _flag_dimension_mismatch(product, dims: dict) -> None:
    """Sotuvchi kiritgan o'lcham modeldan >10% farq qilsa moderatsiyaga belgilanadi."""
    product.needs_moderation = False
    product.moderation_note = ""
    variant = product.variants.filter(is_deleted=False).order_by("created_at").first()
    if variant is None:
        return
    entered = sorted([float(variant.width) * 100, float(variant.height) * 100, float(variant.depth) * 100])
    if entered == [100.0, 100.0, 100.0]:
        return  # to'ldirilmagan standart qiymat
    actual = sorted([dims["w"], dims["h"], dims["d"]])
    for e, a in zip(entered, actual):
        if a > 0 and abs(e - a) / a > 0.10:
            product.needs_moderation = True
            product.moderation_note = (
                f"Kiritilgan o'lcham ({entered[0]:.0f}×{entered[1]:.0f}×{entered[2]:.0f} sm) modeldan "
                f"({actual[0]:.0f}×{actual[1]:.0f}×{actual[2]:.0f} sm) farq qiladi."
            )
            return

