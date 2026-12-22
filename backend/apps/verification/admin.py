from django.contrib import admin

from .models import VerificationApplication, VerificationEvent


@admin.register(VerificationApplication)
class VerificationApplicationAdmin(admin.ModelAdmin):
    list_display = ("company", "kind", "version", "status", "submitted_at", "reviewer")
    list_filter = ("status", "kind")
    readonly_fields = ("identifier",)


admin.site.register(VerificationEvent)
