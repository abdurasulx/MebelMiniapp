import logging
from datetime import timedelta

from django.conf import settings
from django.core import signing
from django.db import IntegrityError
from django.http import FileResponse, HttpResponse, HttpResponseForbidden, HttpResponseNotFound
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from rest_framework import mixins, permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.companies.views import user_company

from . import runpod, services, storage
from .models import VIEWS, Generation
from .serializers import CreateGenerationSerializer, GenerationSerializer, allowed_to_generate

log = logging.getLogger("ai3d")
MAX_BLOB = 60 * 1024 * 1024
MAX_TOTAL_ATTEMPTS = 4


def _refusal(user):
    """Yangi GPU ishi boshlashga to'sqinlik qiladigan sabab: (xabar, HTTP kodi) yoki None."""
    if not runpod.configured():
        return "AI 3D xizmati hali sozlanmagan.", 503
    mine = Generation.objects.filter(user=user)
    for gen in mine.filter(status__in=Generation.ACTIVE):
        services.sync(gen)        # tugab bo'lgan eski topshiriq yo'lni to'smasin
    if mine.filter(status__in=Generation.ACTIVE).exists():
        return "Oldingi model hali tayyorlanmoqda.", 429
    if mine.filter(created_at__gte=timezone.now() - timedelta(days=1)).count() >= settings.AI3D_DAILY_LIMIT:
        return f"Kunlik limit: {settings.AI3D_DAILY_LIMIT} ta model.", 429
    if not services.budget_allows():
        return "AI 3D budjeti tugagan. Administratorga murojaat qiling.", 503
    return None


class GenerationViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = GenerationSerializer
    permission_classes = (permissions.IsAuthenticated,)
    parser_classes = (MultiPartParser, FormParser)

    def get_queryset(self):
        qs = Generation.objects.filter(is_deleted=False)
        product = self.request.query_params.get("product")
        if product:
            qs = qs.filter(product_id=product)
        if self.request.user.role == "platform_admin":
            return qs
        return qs.filter(user=self.request.user)      # har kim faqat o'zinikini ko'radi

    def retrieve(self, request, *args, **kwargs):
        gen = services.sync(self.get_object())
        return Response(self.get_serializer(gen).data)

    def create(self, request):
        if not allowed_to_generate(request.user):
            raise PermissionDenied("AI 3D faqat firmalar uchun.")
        serializer = CreateGenerationSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        key = data["client_request_id"]
        if key:       # tarmoq uzilib qayta yuborilgan so'rov: ikkinchi GPU ishi boshlanmaydi
            same = Generation.objects.filter(user=request.user, client_request_id=key).first()
            if same:
                return Response(GenerationSerializer(same).data)
        refusal = _refusal(request.user)
        if refusal:
            return Response({"detail": refusal[0]}, status=refusal[1])
        try:
            gen = Generation.objects.create(
                user=request.user, company=user_company(request.user), product=data["product"], variant=data["variant"],
                name=data["name"], client_request_id=key, quality=data["quality"],
                width_cm=data["width_cm"], height_cm=data["height_cm"], depth_cm=data["depth_cm"])
        except IntegrityError:
            raise ValidationError("Bu so'rov allaqachon qabul qilingan.") from None
        try:
            for view in VIEWS:
                f = data[view]
                storage.put(gen.key(view), f.read(), f.content_type or "image/jpeg")
        except Exception:
            log.exception("upload %s", gen.id)
            gen.delete()
            return Response({"detail": "Rasmlarni saqlab bo'lmadi, qayta urinib ko'ring."}, status=503)
        services.submit(gen)
        return Response(GenerationSerializer(gen).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def retry(self, request, pk=None):
        gen = self.get_object()
        if gen.status != Generation.Status.FAILED:
            raise ValidationError("Faqat xato bilan tugagan topshiriqni qayta yuborish mumkin.")
        if gen.attempts >= MAX_TOTAL_ATTEMPTS:
            raise ValidationError("Bu topshiriq juda ko'p marta xato berdi. Rasmlarni yangilab, qaytadan yuboring.")
        refusal = _refusal(request.user)
        if refusal:
            return Response({"detail": refusal[0]}, status=refusal[1])
        services.submit(gen)      # qo'lda qayta urinish: avtomatik takror qo'shilmaydi
        return Response(GenerationSerializer(gen).data)

    @action(detail=False, methods=["get", "post"])
    def worker(self, request):
        """GPU holati (firma va admin ko'radi); POST — yoqish (faqat super admin)."""
        if request.method == "GET":
            if not allowed_to_generate(request.user):
                raise PermissionDenied()
            return Response(services.worker_state())
        if request.user.role != "platform_admin":
            raise PermissionDenied()
        if not runpod.configured():
            return Response({"detail": "AI 3D xizmati hali sozlanmagan."}, status=503)
        if not services.budget_allows():
            return Response({"detail": "AI 3D budjeti tugagan."}, status=503)
        try:
            return Response(services.warm_up(request.user))
        except runpod.RunPodError as err:
            return Response({"detail": str(err)}, status=503)

    @action(detail=False, methods=["get"])
    def budget(self, request):
        if request.user.role != "platform_admin":
            raise PermissionDenied()
        return Response(services.budget())


class WebhookView(APIView):
    """RunPod tugaganda chaqiradi. Yuborilgan ma'lumotga ishonilmaydi: holat qaytadan so'raladi."""

    permission_classes = (permissions.AllowAny,)
    authentication_classes = ()

    def post(self, request, token):
        try:
            pk = signing.loads(token, salt="ai3d.webhook", max_age=24 * 3600)
        except signing.BadSignature:
            return Response(status=403)
        gen = Generation.objects.filter(pk=pk).first()
        if gen:
            services.sync(gen)
        return Response({"ok": True})


@csrf_exempt
def blob(request, token):
    """R2 sozlanmagan holatdagi lokal saqlash uchun signed havola (R2'da ishlatilmaydi)."""
    if storage.uses_r2():
        return HttpResponseNotFound()
    try:
        data = signing.loads(token, salt=storage.SALT, max_age=storage.URL_TTL)
        path = storage.local_path(data["k"])
    except (signing.BadSignature, ValueError, KeyError):
        return HttpResponseForbidden()
    if request.method in ("GET", "HEAD") and data["m"] == "get":
        if not path.is_file():
            return HttpResponseNotFound()
        kind = {".glb": "model/gltf-binary", ".png": "image/png"}.get(path.suffix, "image/jpeg")
        return FileResponse(path.open("rb"), content_type=kind)
    if request.method == "PUT" and data["m"] == "put":
        body, total = [], 0
        while chunk := request.read(1024 * 1024):
            total += len(chunk)
            if total > MAX_BLOB:
                return HttpResponse(status=413)
            body.append(chunk)
        storage.put(data["k"], b"".join(body), "application/octet-stream")
        return HttpResponse(status=200)
    return HttpResponseForbidden()
