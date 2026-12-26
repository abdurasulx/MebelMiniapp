from django.contrib import admin

from .models import ARMaterial, ARPlan, ARSubscription


@admin.register(ARPlan)
class ARPlanAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "billing_period", "price", "discount_percent", "is_active")
    list_filter = ("billing_period", "is_active")


@admin.register(ARSubscription)
class ARSubscriptionAdmin(admin.ModelAdmin):
    list_display = ("user", "plan", "provider", "status", "expires_at", "is_free")
    list_filter = ("provider", "status", "is_free")
    search_fields = ("user__email", "user__phone", "external_id")
    raw_id_fields = ("user", "granted_by")


@admin.register(ARMaterial)
class ARMaterialAdmin(admin.ModelAdmin):
    list_display = ("name", "kind", "width_mm", "height_mm", "is_active")
    list_filter = ("kind", "is_active")
    search_fields = ("name", "sku")
