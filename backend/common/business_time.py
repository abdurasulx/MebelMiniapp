"""Ish vaqti hisobi (Asia/Tashkent): buyurtmaga javob muddati faqat ish soatlarida o'tadi."""
from datetime import datetime, time, timedelta

from django.conf import settings
from django.utils import timezone


def _hours():
    start, end = getattr(settings, "BUSINESS_HOURS", (8, 22))
    return start, end


def add_business_hours(start: datetime, hours: float) -> datetime:
    """`start`dan boshlab `hours` ish soati o'tgan paytni qaytaradi.

    Ish vaqtidan tashqarida kelgan so'rov keyingi ish kuni ochilishidan
    hisoblanadi (masalan 23:30 + 8 soat -> ertasi 16:00)."""
    open_h, close_h = _hours()
    cursor = timezone.localtime(start)
    remaining = timedelta(hours=hours)
    while True:
        day_open = cursor.replace(hour=open_h, minute=0, second=0, microsecond=0)
        day_close = cursor.replace(hour=close_h, minute=0, second=0, microsecond=0)
        if cursor < day_open:
            cursor = day_open
        if cursor >= day_close:
            cursor = (day_open + timedelta(days=1))
            continue
        available = day_close - cursor
        if remaining <= available:
            return cursor + remaining
        remaining -= available
        cursor = day_open + timedelta(days=1)
