"""Kim onlayn va qaysi kuni faol bo'lgan: kirgan foydalanuvchining har so'rovidan.

Bazaga ortiqcha yozilmasligi uchun bitta jarayon bir foydalanuvchini daqiqada bir marta yozadi.
"""
import logging
import time

from django.utils import timezone

log = logging.getLogger("activity")

WRITE_EVERY = 60          # soniya
_written: dict = {}


def touch(user):
    now = time.monotonic()
    key = (user.pk, timezone.localdate())
    if now - _written.get(key, -WRITE_EVERY) < WRITE_EVERY:
        return
    if len(_written) > 20000:
        _written.clear()
    _written[key] = now

    from .models import User, UserActivity

    User.objects.filter(pk=user.pk).update(last_seen=timezone.now())
    UserActivity.objects.get_or_create(user_id=user.pk, date=key[1])


class ActivityMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        # DRF (JWT) foydalanuvchini view ichida aniqlaydi, shuning uchun javobdan keyin qaraladi
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            try:
                touch(user)
            except Exception:  # noqa: BLE001 — statistika so'rovni yiqitmasin
                log.warning("activity not saved", exc_info=True)
        return response
