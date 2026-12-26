from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework import serializers

from .models import ARProject, ARMaterial, ARPlan, ARSubscription

User = get_user_model()


class ARPlanPublicSerializer(serializers.ModelSerializer):
    effective_price = serializers.IntegerField(read_only=True)
    discount_active = serializers.BooleanField(read_only=True)

    class Meta:
        model = ARPlan
        fields = (
            "id", "code", "name", "description", "billing_period", "price", "effective_price", "currency",
            "discount_percent", "discount_active", "discount_ends_at", "features", "limits",
            "apple_product_id", "google_product_id",
        )


class ARPlanAdminSerializer(ARPlanPublicSerializer):
    subscribers = serializers.SerializerMethodField()

    class Meta(ARPlanPublicSerializer.Meta):
        fields = ARPlanPublicSerializer.Meta.fields + ("is_active", "sort_order", "subscribers")

    def get_subscribers(self, obj):
        now = timezone.now()
        return obj.subscriptions.filter(
            is_deleted=False, status__in=("active", "canceled"), expires_at__gt=now
        ).count()

    def validate_features(self, value):
        if not isinstance(value, list) or not all(isinstance(x, str) for x in value):
            raise serializers.ValidationError("features — matnlar ro'yxati bo'lishi kerak")
        return value

    def validate_limits(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError("limits — {kalit: son} lug'ati bo'lishi kerak")
        return value

    def validate_price(self, value):
        if value < 0:
            raise serializers.ValidationError("Narx manfiy bo'lishi mumkin emas")
        return value


class ARSubscriptionAdminSerializer(serializers.ModelSerializer):
    user_email = serializers.CharField(source="user.email", read_only=True)
    user_phone = serializers.CharField(source="user.phone", read_only=True)
    user_name = serializers.SerializerMethodField()
    plan_name = serializers.CharField(source="plan.name", read_only=True, default=None)
    is_current = serializers.SerializerMethodField()

    class Meta:
        model = ARSubscription
        fields = (
            "id", "user", "user_email", "user_phone", "user_name", "plan", "plan_name", "provider",
            "external_id", "status", "starts_at", "expires_at", "auto_renew", "is_free", "note",
            "canceled_at", "is_current", "created_at",
        )
        read_only_fields = fields

    def get_user_name(self, obj):
        return f"{obj.user.first_name} {obj.user.last_name}".strip()

    def get_is_current(self, obj):
        return obj.is_current()


class ARMaterialSerializer(serializers.ModelSerializer):
    class Meta:
        model = ARMaterial
        fields = (
            "id", "kind", "name", "brand", "sku", "source", "style", "width_mm", "height_mm", "roll_length_mm",
            "pattern_repeat_mm", "pattern_offset_mm", "match_type", "grout_default_mm", "texture_urls", "finish",
            "pack_qty", "price_unit",
        )


class ARMaterialAdminSerializer(ARMaterialSerializer):
    class Meta(ARMaterialSerializer.Meta):
        fields = ARMaterialSerializer.Meta.fields + ("is_active", "product")

    def validate(self, data):
        kind = data.get("kind", getattr(self.instance, "kind", None))
        if kind == "tile" and not (data.get("width_mm", getattr(self.instance, "width_mm", 0)) and data.get("height_mm", getattr(self.instance, "height_mm", 0))):
            raise serializers.ValidationError("Plitka uchun eni va bo'yi (mm) kerak")
        if kind == "wallpaper" and not (data.get("width_mm", getattr(self.instance, "width_mm", 0)) and data.get("roll_length_mm", getattr(self.instance, "roll_length_mm", 0))):
            raise serializers.ValidationError("Oboy uchun rulon eni va uzunligi (mm) kerak")
        return data


MAX_PROJECT_JSON = 100_000  # bayt


class ARProjectSerializer(serializers.ModelSerializer):
    material_name = serializers.CharField(source="material.name", read_only=True, default=None)
    unit_price = serializers.IntegerField(source="material.price_unit", read_only=True, default=None)

    class Meta:
        model = ARProject
        fields = ("id", "name", "kind", "material", "material_name", "unit_price", "data", "estimate", "created_at", "updated_at")
        read_only_fields = ("id", "created_at", "updated_at")

    def validate_kind(self, v):
        if v not in ("tile", "wallpaper"):
            raise serializers.ValidationError("kind: tile yoki wallpaper")
        return v

    def validate(self, attrs):
        import json

        for key in ("data", "estimate"):
            if key in attrs:
                if not isinstance(attrs[key], dict):
                    raise serializers.ValidationError({key: "obyekt bo'lishi kerak"})
                if len(json.dumps(attrs[key])) > MAX_PROJECT_JSON:
                    raise serializers.ValidationError({key: "juda katta"})
        return attrs
