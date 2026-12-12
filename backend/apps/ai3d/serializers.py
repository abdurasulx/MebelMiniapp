from django.conf import settings
from PIL import Image
from rest_framework import serializers

from apps.companies.views import user_company
from apps.products.models import Product, Variant

from . import storage
from .models import VIEWS, Generation

MAX_PHOTO_BYTES = 15 * 1024 * 1024
MIN_SIDE = 512
MAX_PIXELS = 40_000_000


def check_photo(f):
    if f.size > MAX_PHOTO_BYTES:
        raise serializers.ValidationError("Rasm 15 MB dan katta bo'lmasin.")
    try:
        img = Image.open(f)
        fmt, (w, h) = img.format, img.size
        if w * h > MAX_PIXELS:
            raise serializers.ValidationError("Rasm piksellari juda ko'p.")
        img.verify()
    except serializers.ValidationError:
        raise
    except Exception:
        raise serializers.ValidationError("Bu rasm fayli emas yoki buzilgan.") from None
    finally:
        f.seek(0)
    if fmt not in ("JPEG", "PNG", "WEBP", "MPO"):
        raise serializers.ValidationError("Faqat JPG, PNG yoki WEBP.")
    if min(w, h) < MIN_SIDE:
        raise serializers.ValidationError(f"Rasm juda kichik: kamida {MIN_SIDE} piksel bo'lsin.")


def _dimension():
    return serializers.DecimalField(max_digits=6, decimal_places=1, min_value=1, max_value=1000)


class CreateGenerationSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=200, required=False, allow_blank=True)
    width_cm = _dimension()
    height_cm = _dimension()
    depth_cm = _dimension()
    quality = serializers.ChoiceField(("draft", "standard", "high"), default="standard")
    product = serializers.UUIDField()
    variant = serializers.UUIDField(required=False, allow_null=True)
    client_request_id = serializers.CharField(max_length=64, required=False, allow_blank=True, default="")

    def get_fields(self):
        fields = super().get_fields()
        for view in VIEWS:
            fields[view] = serializers.FileField(write_only=True, validators=[check_photo])
        return fields

    def validate_product(self, value):
        company = user_company(self.context["request"].user)
        product = Product.objects.filter(pk=value, company=company, is_deleted=False).first() if company else None
        if not product:
            raise serializers.ValidationError("Bunday mahsulot sizning firmangizda yo'q.")
        if product.model_source != Product.ModelSource.AI:
            raise serializers.ValidationError("Bu mahsulot 3D turi \"Rasmdan (AI)\" emas.")
        return product

    def validate(self, attrs):
        product, variant_id = attrs["product"], attrs.get("variant")
        attrs["variant"] = None
        if variant_id:
            attrs["variant"] = Variant.objects.filter(pk=variant_id, product=product, is_deleted=False).first()
            if not attrs["variant"]:
                raise serializers.ValidationError({"variant": "Bu variant shu mahsulotga tegishli emas."})
        if not attrs.get("name"):
            suffix = f" — {attrs['variant'].name}" if attrs["variant"] else ""
            attrs["name"] = f"{product.name_uz}{suffix}"[:200]
        return attrs


class GenerationSerializer(serializers.ModelSerializer):
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    glb_url = serializers.SerializerMethodField()
    thumbnail_url = serializers.SerializerMethodField()

    class Meta:
        model = Generation
        fields = ("id", "name", "product", "variant", "status", "status_display", "progress", "stage", "error",
                  "width_cm", "height_cm", "depth_cm", "quality", "attempts", "result",
                  "glb_url", "thumbnail_url", "created_at", "finished_at")

    def _url(self, obj, name):
        if obj.status != Generation.Status.COMPLETED:
            return None
        return storage.signed_url(obj.key(name))

    def get_glb_url(self, obj):
        return self._url(obj, "glb")

    def get_thumbnail_url(self, obj):
        return self._url(obj, "thumbnail")


def allowed_to_generate(user) -> bool:
    """GPU pullik: sukut bo'yicha faqat firma egasi/xodimi va platforma admini."""
    return bool(settings.AI3D_ALLOW_CUSTOMERS or user.role == "platform_admin" or user_company(user))
