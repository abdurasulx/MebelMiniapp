from django.contrib import admin

from .models import Generation


@admin.register(Generation)
class GenerationAdmin(admin.ModelAdmin):
    list_display = ("name", "user", "status", "attempts", "gpu_seconds", "cost_usd", "created_at")
    list_filter = ("status",)
    search_fields = ("name", "user__email", "runpod_job_id")
