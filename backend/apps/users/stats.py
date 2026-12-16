"""Super admin uchun foydalanuvchilar statistikasi (kun / oy / yil bo'yicha).

Sana bo'yicha guruhlash Python'da: MySQL vaqt zonasi jadvallarisiz ham to'g'ri ishlaydi.
"""
from collections import Counter, defaultdict
from datetime import date, timedelta

from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.orders.models import Order

from .models import User, UserActivity
from .views import IsPlatformAdmin

ONLINE_FOR = timedelta(minutes=5)
ROLES = {"platform_admin": "Platforma admini", "company_owner": "Firma egasi", "employee": "Xodim", "customer": "Mijoz"}
KEYS = {"day": lambda d: d.isoformat(), "month": lambda d: d.strftime("%Y-%m"), "year": lambda d: str(d.year)}


def periods(start: date, end: date, granularity: str) -> list[str]:
    """start..end oralig'idagi barcha davrlar (bo'shlari ham)."""
    key, seen, day = KEYS[granularity], [], start
    while day <= end:
        k = key(day)
        if not seen or seen[-1] != k:
            seen.append(k)
        day += timedelta(days=1)
    return seen


def build(granularity: str) -> dict:
    now, today = timezone.now(), timezone.localdate()
    local = lambda moment: timezone.localtime(moment).date()  # noqa: E731
    key = KEYS[granularity]

    users = list(User.objects.values("pk", "role", "date_joined", "is_active", "phone_verified",
                                     "registration_completed"))
    joined = {u["pk"]: local(u["date_joined"]) for u in users}

    orders = list(Order.objects.filter(is_deleted=False).exclude(status=Order.Status.CANCELLED)
                  .values("customer_id", "created_at", "total_price", "status"))
    first_order, per_customer = {}, Counter()
    for o in orders:
        day = local(o["created_at"])
        per_customer[o["customer_id"]] += 1
        first_order[o["customer_id"]] = min(day, first_order.get(o["customer_id"], day))

    activity = list(UserActivity.objects.values_list("user_id", "date"))

    start = min([today, *joined.values(), *first_order.values()])
    new = Counter(key(d) for d in joined.values())
    buyers_new = Counter(key(d) for d in first_order.values())
    order_count, revenue = Counter(), defaultdict(float)
    for o in orders:
        k = key(local(o["created_at"]))
        order_count[k] += 1
        revenue[k] += float(o["total_price"])
    active = defaultdict(set)
    for user_id, day in activity:
        active[key(day)].add(user_id)

    series, total, buyers = [], 0, 0
    for period in periods(start, today, granularity):
        total += new[period]
        buyers += buyers_new[period]
        series.append({"period": period, "new": new[period], "total": total, "active": len(active[period]),
                       "buyers_new": buyers_new[period], "buyers_total": buyers,
                       "orders": order_count[period], "revenue": round(revenue[period])})

    online_qs = User.objects.filter(last_seen__gte=now - ONLINE_FOR).order_by("-last_seen")
    joined_since = lambda days: sum(d > today - timedelta(days=days) for d in joined.values())  # noqa: E731
    active_since = lambda days: len({u for u, d in activity if d > today - timedelta(days=days)})  # noqa: E731
    return {
        "granularity": granularity,
        "activity_since": min((d for _, d in activity), default=None),
        "totals": {
            "total": len(users), "online": online_qs.count(), "buyers": len(first_order),
            "repeat_buyers": sum(c > 1 for c in per_customer.values()),
            "without_purchase": len(users) - len(first_order),
            "new_today": joined_since(1), "new_week": joined_since(7), "new_month": joined_since(30),
            "new_year": joined_since(365),
            "active_today": active_since(1), "active_week": active_since(7), "active_month": active_since(30),
            "blocked": sum(not u["is_active"] for u in users),
            "phone_verified": sum(u["phone_verified"] for u in users),
            "registration_incomplete": sum(not u["registration_completed"] for u in users),
            "orders": len(orders),
            "revenue": round(sum(float(o["total_price"]) for o in orders)),
            "completed_orders": sum(o["status"] == Order.Status.COMPLETED for o in orders),
        },
        "roles": [{"role": value, "label": label, "count": sum(u["role"] == value for u in users)}
                  for value, label in ROLES.items()],
        "online": [{"id": str(u.pk), "name": u.display_name, "role": ROLES.get(u.role, u.role), "last_seen": u.last_seen}
                   for u in online_qs[:50]],
        "series": series,
    }


class AdminUserStatsView(APIView):
    permission_classes = (IsPlatformAdmin,)

    def get(self, request):
        granularity = request.query_params.get("granularity", "day")
        return Response(build(granularity if granularity in KEYS else "day"))
