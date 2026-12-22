from django.contrib import admin

from .models import FirmPayable, InstallmentContract


@admin.register(InstallmentContract)
class InstallmentContractAdmin(admin.ModelAdmin):
    list_display = ("order", "provider", "months", "status", "external_contract_id", "sign_deadline", "created_at")
    list_filter = ("provider", "status")
    readonly_fields = ("webview_url", "registration_url")


@admin.register(FirmPayable)
class FirmPayableAdmin(admin.ModelAdmin):
    list_display = ("order", "company", "amount", "vida_margin", "status", "paid_at")
    list_filter = ("status",)
