import io

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.notifications.models import Notification, NotificationType
from apps.notifications.push import send_push
from apps.notifications.ws import push_unread_count

from .models import VerificationApplication as App
from .models import VerificationDocument, VerificationEvent

MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_FILES = 5
ALLOWED = {"pdf": "application/pdf", "jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png"}


class Conflict(Exception):
    """409: ariza allaqachon hal qilingan yoki versiya eskirgan."""


def _event(app, actor, action, old="", new="", reason=""):
    VerificationEvent.objects.create(application=app, actor=actor, action=action, old_status=old, new_status=new, reason=reason[:500])


def check_file(upload):
    """Kengaytma, hajm va HAQIQIY mazmun (kengaytmaga ishonilmaydi)."""
    name = upload.name or ""
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in ALLOWED:
        raise ValidationError({"detail": "Faqat PDF, JPG yoki PNG fayl yuklanadi"})
    if upload.size > MAX_FILE_BYTES:
        raise ValidationError({"detail": "Har bir fayl 10 MB dan oshmasligi kerak"})
    head = upload.read(8)
    upload.seek(0)
    if ext == "pdf":
        if not head.startswith(b"%PDF-"):
            raise ValidationError({"detail": "PDF fayl yaroqsiz"})
        return "application/pdf"
    from PIL import Image

    try:
        with Image.open(io.BytesIO(upload.read())) as img:
            fmt = (img.format or "").upper()
    except Exception:
        raise ValidationError({"detail": "Rasm fayli yaroqsiz"})
    finally:
        upload.seek(0)
    if fmt not in ("JPEG", "PNG"):
        raise ValidationError({"detail": "Faqat JPG yoki PNG rasm yuklanadi"})
    return "image/jpeg" if fmt == "JPEG" else "image/png"


@transaction.atomic
def submit_application(company, user, data, files):
    """Firma egasi ariza yuboradi. Bir vaqtda faqat bitta faol (tekshirilayotgan) ariza."""
    from apps.companies.models import Company

    company = Company.objects.select_for_update().get(pk=company.pk)  # qulf: ikki marta yuborishdan himoya
    if App.objects.filter(company=company, status=App.Status.SUBMITTED).exists():
        raise ValidationError({"detail": "Ariza allaqachon tekshirilmoqda"})
    if company.is_verified:
        raise ValidationError({"detail": "Firma allaqachon tasdiqlangan. O'zgarish bo'lsa, administrator tasdiqni bekor qilgach qayta ariza bering"})
    kind = data.get("kind")
    legal_name = (data.get("legal_name") or "").strip()
    identifier = "".join(ch for ch in (data.get("identifier") or "") if ch.isalnum())
    representative = (data.get("representative_name") or "").strip()
    if kind not in (App.Kind.YTT, App.Kind.MCHJ):
        raise ValidationError({"detail": "YaTT yoki MChJni tanlang"})
    if len(legal_name) < 3 or len(identifier) < 9:
        raise ValidationError({"detail": "Rasmiy nom va STIR/JSHSHIR ni to'g'ri kiriting"})
    if kind == App.Kind.MCHJ and not representative:
        raise ValidationError({"detail": "MChJ uchun vakilning F.I.Sh. kerak"})
    if str(data.get("consent")).lower() not in ("true", "1", "on"):
        raise ValidationError({"detail": "Ma'lumotlardan foydalanishga rozilik va vakolatni tasdiqlang"})
    files = list(files)
    if not files or len(files) > MAX_FILES:
        raise ValidationError({"detail": f"1 tadan {MAX_FILES} tagacha fayl yuklang"})
    checked = [(f, check_file(f)) for f in files]
    types = data.get("doc_types") or []
    last = App.objects.filter(company=company).order_by("-version").first()
    app = App.objects.create(
        company=company, applicant=user, kind=kind, legal_name=legal_name, identifier=identifier,
        representative_name=representative, consent=True, version=(last.version + 1) if last else 1,
    )
    for i, (f, ctype) in enumerate(checked):
        dt = types[i] if i < len(types) and types[i] in VerificationDocument.DocType.values else (
            "certificate" if i == 0 else "other"
        )
        VerificationDocument.objects.create(
            application=app, doc_type=dt, file=f, original_name=(f.name or "fayl")[:200], content_type=ctype, size=f.size
        )
    _event(app, user, "submitted", "", App.Status.SUBMITTED)
    return app


def _notify_owner(app, title, body):
    owner = app.company.owner
    Notification.objects.create(recipient=owner, notif_type=NotificationType.BROADCAST, title=title, body=body)
    send_push(owner, title, body, data={"type": "verification"})  # shaxsiy rekvizit pushga chiqmaydi
    push_unread_count(owner.id)


@transaction.atomic
def decide(app_id, reviewer, decision, reason, version):
    """Superadmin: qabul yoki rad. Qaror va profil yangilanishi bitta tranzaksiyada."""
    app = App.objects.select_for_update().select_related("company__owner").get(pk=app_id)
    if reviewer.role != "platform_admin":
        raise PermissionDenied("Faqat platforma administratori qaror qiladi")
    if app.company.owner_id == reviewer.id:
        raise PermissionDenied("O'z firmangiz arizasini o'zingiz tasdiqlay olmaysiz")
    if app.status != App.Status.SUBMITTED or (version is not None and int(version) != app.version):
        raise Conflict("Ariza eskirgan yoki allaqachon hal qilingan")
    reason = (reason or "").strip()
    if decision == "reject" and not reason:
        raise ValidationError({"detail": "Rad etish sababini yozing"})
    new = App.Status.APPROVED if decision == "approve" else App.Status.REJECTED
    if decision not in ("approve", "reject"):
        raise ValidationError({"detail": "Noto'g'ri qaror"})
    old = app.status
    app.status, app.reviewer, app.decided_at, app.reason = new, reviewer, timezone.now(), reason[:500]
    app.save()
    if new == App.Status.APPROVED:
        app.company.set_verified(True)
    _event(app, reviewer, decision, old, new, reason)
    if new == App.Status.APPROVED:
        _notify_owner(app, "Firmangiz tasdiqlandi", "Vida ro'yxatdan o'tganlik hujjatlaringizni tekshirdi. Do'koningizda belgi ko'rinadi.")
    else:
        _notify_owner(app, "Tasdiqlash arizasi rad etildi", "Sababni Sozlamalar > Firma > Tasdiqlash bo'limida ko'ring va qayta ariza bering.")
    return app


@transaction.atomic
def revoke(app_id, reviewer, reason):
    app = App.objects.select_for_update().select_related("company__owner").get(pk=app_id)
    if reviewer.role != "platform_admin":
        raise PermissionDenied("Faqat platforma administratori bekor qila oladi")
    if app.status != App.Status.APPROVED:
        raise Conflict("Faqat amaldagi tasdiqni bekor qilish mumkin")
    if not (reason or "").strip():
        raise ValidationError({"detail": "Bekor qilish sababini yozing"})
    old = app.status
    app.status, app.reason = App.Status.REVOKED, reason.strip()[:500]
    app.save()
    app.company.set_verified(False)
    _event(app, reviewer, "revoked", old, app.status, reason)
    _notify_owner(app, "Tasdiq bekor qilindi", "Sababni Sozlamalar > Firma > Tasdiqlash bo'limida ko'ring.")
    return app


def log_document_view(doc, actor):
    _event(doc.application, actor, "document_viewed")
