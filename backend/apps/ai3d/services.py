"""Topshiriq hayoti: yuborish, holatni yangilash, qayta urinish, xarajat va budjet."""
import logging
from datetime import datetime, timedelta
from datetime import timezone as dt_timezone
from decimal import Decimal

from django.conf import settings
from django.core import signing
from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Sum
from django.urls import reverse
from django.utils import timezone

from . import runpod, storage
from .models import VIEWS, Generation, Warmup

log = logging.getLogger("ai3d")

MAX_ATTEMPTS = 2          # birinchi urinish + bitta avtomatik qayta urinish
STALE_SECONDS = 3600      # shundan uzoq tugamagan topshiriq bekor qilinadi
BUDGET_WARNING = 0.8


# ---------------------------------------------------------------- budjet
def cost_of(seconds: float) -> Decimal:
    return (Decimal(str(seconds)) * Decimal(str(settings.AI3D_GPU_USD_PER_HOUR)) / 3600).quantize(Decimal("0.0001"))


def budget() -> dict:
    """Joriy yil: sarflangan (taxminiy) va ajratilgan, so'mda."""
    year = timezone.localtime().year
    spent = Generation.objects.filter(created_at__year=year).aggregate(s=Sum("cost_usd"))["s"] or Decimal(0)
    active = Generation.objects.filter(status__in=Generation.ACTIVE).count()
    rate = Decimal(str(settings.AI3D_USD_UZS))
    estimate = cost_of(settings.AI3D_EST_SECONDS + settings.AI3D_OVERHEAD_SECONDS)
    return {"spent_uzs": int(spent * rate), "reserved_uzs": int(estimate * active * rate),
            "next_job_uzs": int(estimate * rate), "limit_uzs": settings.AI3D_YEARLY_BUDGET_UZS}


def budget_allows() -> bool:
    b = budget()
    return b["spent_uzs"] + b["reserved_uzs"] + b["next_job_uzs"] <= b["limit_uzs"]


def _add_cost(gen: Generation, data: dict):
    """RunPod worker ishga tushishidan o'chguncha haq oladi: bajarish vaqti +
    sovuq start/idle uchun zaxira. Aniq hisob RunPod konsolida."""
    execution = (data.get("executionTime") or 0) / 1000
    if not execution:
        return
    seconds = execution + settings.AI3D_OVERHEAD_SECONDS
    before = budget()["spent_uzs"]
    gen.gpu_seconds += seconds
    gen.cost_usd += cost_of(seconds)
    gen.save(update_fields=["gpu_seconds", "cost_usd", "updated_at"])
    after = budget()
    line = BUDGET_WARNING * after["limit_uzs"]
    if before < line <= after["spent_uzs"]:
        _warn_admins(after)


def _warn_admins(b: dict):
    from django.contrib.auth import get_user_model

    from apps.notifications.models import Notification, NotificationType

    body = f"AI 3D budjetining {BUDGET_WARNING:.0%} qismi sarflandi: {b['spent_uzs']:,} / {b['limit_uzs']:,} so'm"
    log.warning(body)
    for admin in get_user_model().objects.filter(role="platform_admin", is_active=True):
        Notification.objects.create(recipient=admin, notif_type=NotificationType.BROADCAST,
                                    title="AI 3D budjeti tugayapti", body=body)


# ---------------------------------------------------------------- yuborish
def payload(gen: Generation) -> dict:
    return {
        "images": {v: storage.signed_url(gen.key(v)) for v in VIEWS},
        "dimensions": {"width": float(gen.width_cm), "height": float(gen.height_cm), "depth": float(gen.depth_cm)},
        "quality": gen.quality,
        "output_format": "glb",
        "upload": {n: storage.signed_url(gen.key(n), "put") for n in Generation.OUTPUTS},
    }


def webhook_url(gen: Generation) -> str | None:
    base = settings.BACKEND_URL.rstrip("/")
    if not base.startswith("https://"):
        return None   # lokal ishlab chiqish: RunPod bu yerga yetolmaydi, holat so'rab olinadi
    token = signing.dumps(str(gen.id), salt="ai3d.webhook")
    return base + reverse("ai3d-webhook", args=[token])


def submit(gen: Generation):
    gen.attempts += 1
    try:
        gen.runpod_job_id = runpod.submit(payload(gen), webhook_url(gen))
    except runpod.RunPodError as e:
        log.error("submit %s: %s", gen.id, e)
        _finish(gen, Generation.Status.FAILED, str(e))
        return
    gen.status, gen.error, gen.progress, gen.stage = Generation.Status.QUEUED, "", 0, ""
    gen.submitted_at, gen.finished_at = timezone.now(), None
    gen.save()


def _finish(gen: Generation, status: str, error: str = ""):
    gen.status, gen.error, gen.finished_at = status, error[:500], timezone.now()
    if status == Generation.Status.COMPLETED:
        gen.progress = 100
    gen.save()
    if status == Generation.Status.FAILED:    # yarim yuklangan natijalar qolmasin
        for name in Generation.OUTPUTS:
            try:
                storage.delete(gen.key(name))
            except Exception:  # noqa: BLE001
                log.warning("cleanup %s/%s failed", gen.id, name, exc_info=True)


def _failed_attempt(gen: Generation, error: str):
    retryable = not error.startswith("bad_input")
    if retryable and gen.attempts < MAX_ATTEMPTS and budget_allows():
        log.warning("retry %s after: %s", gen.id, error)
        submit(gen)
    else:
        _finish(gen, Generation.Status.FAILED, error)


def _completed(gen: Generation, output: dict):
    if not storage.exists(gen.key("glb")):
        _failed_attempt(gen, "Natija fayli saqlanmagan")
        return
    gen.result = {k: output[k] for k in ("triangles", "bytes", "seconds", "projection", "materials") if k in output}
    _finish(gen, Generation.Status.COMPLETED)
    try:
        with transaction.atomic():
            attach_to_product(gen)
    except Exception:  # noqa: BLE001 — model tayyor, biriktirish alohida muammo
        log.exception("attach %s failed", gen.id)


def sync(gen: Generation) -> Generation:
    """RunPod'dagi holatni olib, yozuvni yangilaydi. Qayta chaqirish xavfsiz."""
    if gen.status not in Generation.ACTIVE or not gen.runpod_job_id:
        return gen
    with transaction.atomic():
        gen = Generation.objects.select_for_update().get(pk=gen.pk)
        if gen.status not in Generation.ACTIVE:
            return gen
        stale = gen.submitted_at and timezone.now() - gen.submitted_at > timedelta(seconds=STALE_SECONDS)
        try:
            data = runpod.status(gen.runpod_job_id)
        except runpod.JobGone:
            if storage.exists(gen.key("glb")):
                _completed(gen, {})
            else:
                _failed_attempt(gen, "RunPod topshiriqni yo'qotdi (muddati o'tgan)")
            return gen
        except runpod.RunPodError as e:
            log.warning("status %s: %s", gen.id, e)
            if stale:
                _finish(gen, Generation.Status.FAILED, "RunPod javob bermadi")
            return gen

        state, output = data.get("status"), data.get("output")
        output = output if isinstance(output, dict) else {}
        if state in ("IN_QUEUE", "IN_PROGRESS"):
            if stale:
                runpod.cancel(gen.runpod_job_id)
                _finish(gen, Generation.Status.FAILED, "Vaqt tugadi (timeout)")
                return gen
            gen.status = Generation.Status.IN_PROGRESS if state == "IN_PROGRESS" else Generation.Status.QUEUED
            gen.stage = str(output.get("stage", gen.stage))[:20]
            gen.progress = min(99, int(output.get("progress", gen.progress) or 0))
            gen.save(update_fields=["status", "stage", "progress", "updated_at"])
            return gen

        _add_cost(gen, data)
        if state == "COMPLETED" and not output.get("error"):
            _completed(gen, output)
        else:
            _failed_attempt(gen, str(data.get("error") or output.get("error") or state or "noma'lum xato"))
        return gen


def attach_to_product(gen: Generation):
    """Natijani variantga (bo'lmasa mahsulotga) biriktiradi. Faqat "AI" turidagi mahsulotda."""
    from apps.assets.geometry import extract_bbox
    from apps.assets.models import Model3D
    from apps.assets.serializers import Model3DSerializer
    from apps.products.models import Product

    if not gen.product_id or gen.product.model_source != Product.ModelSource.AI:
        return
    if gen.variant_id and gen.variant.is_deleted:
        return
    target = {"variant_id": gen.variant_id} if gen.variant_id else {"product_id": gen.product_id}
    model = Model3D.objects.filter(**target).first() or Model3D(**target)   # qayta yaratilsa almashtiriladi
    data = storage.get(gen.key("glb"))
    model.scale_width, model.scale_height, model.scale_depth = (
        gen.width_cm / 100, gen.height_cm / 100, gen.depth_cm / 100)
    model.usdz_file = None
    model.glb_file = ContentFile(data, name=f"ai-{gen.id}.glb")
    model.apply_bbox(extract_bbox(ContentFile(data)))
    model.status = Model3D.Status.PROCESSING
    model.is_deleted = False
    model.save()
    # manbasi aniq ma'lum: belgi aniqlanishiga bog'liq qolmaydi
    Model3D.objects.filter(pk=model.pk).update(is_ai_generated=True)
    # iPhone AR uchun USDZ (serverda Blender bo'lsa) — bo'lmasa GLB bilan "ready" bo'ladi
    transaction.on_commit(lambda: Model3DSerializer._trigger_processing(model.pk))


# ---------------------------------------------------------------- GPU holati
def _sync_warmup(warm: Warmup):
    if warm.finished_at:
        return
    try:
        data = runpod.status(warm.runpod_job_id)
    except runpod.JobGone:
        data = {"status": "EXPIRED"}
    except runpod.RunPodError as e:
        log.warning("warm status: %s", e)
        data = {}
    state, output = data.get("status"), data.get("output")
    output = output if isinstance(output, dict) else {}
    expired = timezone.now() - warm.created_at > timedelta(seconds=runpod.WARM_TTL)
    if state == "COMPLETED" and not output.get("error"):
        warm.ready_at = warm.finished_at = timezone.now()
        if output.get("ready_at"):   # worker vaqti: kech so'ralsa ham to'g'ri hisoblanadi
            warm.ready_at = datetime.fromtimestamp(float(output["ready_at"]), tz=dt_timezone.utc)
    elif state in ("FAILED", "CANCELLED", "TIMED_OUT", "EXPIRED", "COMPLETED") or expired:
        if expired and state in ("IN_QUEUE", "IN_PROGRESS"):
            runpod.cancel(warm.runpod_job_id)
        warm.finished_at = timezone.now()
        warm.error = str(data.get("error") or output.get("error") or "Videokarta yoqilmadi")[:500]
    else:
        return
    warm.save(update_fields=["ready_at", "finished_at", "error", "updated_at"])


def _no_gpu() -> bool:
    """RunPod'da ishlayotgan ham, ko'tarilayotgan ham worker yo'q: bo'sh videokarta
    qidirilmoqda. Javob tushunarsiz bo'lsa — False (oddiy "yoqilmoqda" qoladi)."""
    try:
        workers = runpod.health().get("workers")
    except runpod.RunPodError as e:
        log.warning("health: %s", e)
        return False
    if not isinstance(workers, dict):
        return False
    return not any(workers.get(k) for k in ("running", "initializing", "ready", "idle"))


def worker_state() -> dict:
    """off (o'chiq) / searching (videokarta qidirilmoqda) / starting (yoqilmoqda) /
    ready (yoniq) / busy (model yasayapti)."""
    if not runpod.configured():
        return {"state": "off", "seconds_left": 0, "queue": 0, "error": "AI 3D xizmati sozlanmagan"}
    for gen in Generation.objects.filter(status__in=Generation.ACTIVE):
        sync(gen)
    active = list(Generation.objects.filter(status__in=Generation.ACTIVE).values_list("status", flat=True))
    warm = Warmup.objects.first()
    if warm:
        _sync_warmup(warm)

    result = {"state": "off", "seconds_left": 0, "queue": len(active), "error": ""}
    if Generation.Status.IN_PROGRESS in active:
        result["state"] = "busy"
    elif active or (warm and not warm.finished_at):
        result["state"] = "searching" if _no_gpu() else "starting"
        since = [t for t in Generation.objects.filter(status__in=Generation.ACTIVE)
                 .values_list("submitted_at", flat=True) if t]
        if warm and not warm.finished_at:
            since.append(warm.created_at)
        if since:
            result["waiting_seconds"] = int((timezone.now() - min(since)).total_seconds())
    else:
        last_job = (Generation.objects.filter(status=Generation.Status.COMPLETED)
                    .order_by("-finished_at").values_list("finished_at", flat=True).first())
        moments = [t for t in (warm and warm.ready_at, last_job) if t]
        if moments:
            left = settings.AI3D_WARM_SECONDS - (timezone.now() - max(moments)).total_seconds()
            if left > 0:
                result.update(state="ready", seconds_left=int(left))
        if result["state"] == "off" and warm and warm.error:
            result["error"] = warm.error
    return result


def warm_up(user) -> dict:
    """Allaqachon yoniq yoki yoqilayotgan bo'lsa, ikkinchi topshiriq yuborilmaydi."""
    current = worker_state()
    if current["state"] != "off":
        return current
    Warmup.objects.create(user=user, runpod_job_id=runpod.warm())
    return {"state": "starting", "seconds_left": 0, "queue": 0, "error": ""}
