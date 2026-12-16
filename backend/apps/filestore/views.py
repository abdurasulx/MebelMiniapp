import re

from django.conf import settings
from django.http import Http404, HttpResponseRedirect
from django.views.static import serve
from rest_framework import permissions, serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.ai3d.models import Generation

from . import locations, services
from .backends import S3
from .models import StorageMigration, StorageTarget


def media(request, path):
    """`/media/...`: diskdan beradi yoki bulutdagi faylga yo'naltiradi."""
    if path.startswith("ai3d/") or ".." in path.split("/"):
        raise Http404  # AI 3D rasmlari maxfiy: faqat signed havola bilan
    cloud = locations.active_cloud()
    if not cloud:
        return serve(request, path, document_root=settings.MEDIA_ROOT)
    url = f"{cloud.public_url}/{path}" if cloud.public_url else cloud.url(path, expires=6 * 3600)
    response = HttpResponseRedirect(url)
    response["Cache-Control"] = "private, max-age=300"
    return response


class IsPlatformAdmin(permissions.BasePermission):
    def has_permission(self, request, view):
        return bool(request.user.is_authenticated and request.user.role == "platform_admin")


class TargetSerializer(serializers.Serializer):
    endpoint = serializers.CharField(max_length=300)
    bucket = serializers.RegexField(r"^[a-z0-9][a-z0-9.-]{1,62}$",
                                    error_messages={"invalid": "Bucket nomi: kichik lotin harflari, raqam, - va ."})
    access_key = serializers.CharField(max_length=200)
    secret_key = serializers.CharField(max_length=200)
    public_url = serializers.URLField(max_length=300, required=False, allow_blank=True, default="")

    def validate_endpoint(self, value):
        value = value.strip().rstrip("/")
        if re.fullmatch(r"[0-9a-f]{32}", value):          # faqat R2 account ID kiritilgan
            value = f"https://{value}.r2.cloudflarestorage.com"
        if not re.fullmatch(r"https://[a-zA-Z0-9.-]+", value):
            raise serializers.ValidationError("Manzil https://... ko'rinishida bo'lsin (bucket nomisiz).")
        return value


def _state():
    active = StorageTarget.objects.filter(is_active=True, is_deleted=False).first()
    job = services.running_migration() or StorageMigration.objects.first()
    return {
        "active": {"endpoint": active.endpoint, "bucket": active.bucket, "public_url": active.public_url,
                   "access_key": active.access_key[:4] + "…"} if active else None,
        "migration": {"status": job.status, "status_display": job.get_status_display(), "total": job.total,
                      "done": job.done, "failed": job.failed, "bytes": job.bytes_copied, "error": job.error,
                      "bucket": job.target.bucket, "created_at": job.created_at} if job else None,
    }


class StorageView(APIView):
    """Super admin: fayllar qayerda va yangi omborga ko'chirish."""

    permission_classes = (IsPlatformAdmin,)

    def get(self, request):
        return Response(_state())

    def post(self, request):
        serializer = TargetSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if services.running_migration():
            return Response({"detail": "Ko'chirish allaqachon ketyapti."}, status=409)
        if Generation.objects.filter(status__in=Generation.ACTIVE).exists():
            return Response({"detail": "AI 3D model tayyorlanmoqda. Tugagach qayta urinib ko'ring."}, status=409)

        store = S3(data["endpoint"], data["access_key"], data["secret_key"], data["bucket"], data["public_url"])
        cloud = locations.active_cloud()
        if cloud and cloud.same_place(store):
            return Response({"detail": "Fayllar allaqachon shu bucket'da."}, status=400)
        try:
            warnings = services.check_target(store)
        except Exception as e:  # noqa: BLE001 — sabab admin uchun
            code = getattr(e, "response", {}).get("Error", {}).get("Code") or type(e).__name__
            return Response({"detail": f"Omborga ulanib bo'lmadi: {code}. Manzil, bucket va kalitlarni tekshiring."},
                            status=400)
        target = StorageTarget(endpoint=store.endpoint, bucket=store.bucket, access_key=store.access_key,
                               public_url=store.public_url)
        target.set_secret(store.secret_key)
        target.save()
        job = StorageMigration.objects.create(target=target)
        services.start_process(job)
        return Response({**_state(), "warnings": warnings}, status=202)
