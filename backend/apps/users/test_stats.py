from datetime import timedelta

from django.utils import timezone
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken

from apps.companies.models import Company
from apps.orders.models import Order

from . import activity
from .models import User, UserActivity


class UserStatsTests(APITestCase):
    def setUp(self):
        activity._written.clear()
        self.admin = User.objects.create_user(email="a@test.uz", password="x", role="platform_admin")
        self.old = User.objects.create_user(email="old@test.uz", password="x", role="customer")
        User.objects.filter(pk=self.old.pk).update(date_joined=timezone.now() - timedelta(days=400))
        self.buyer = User.objects.create_user(email="b@test.uz", password="x", role="customer")
        owner = User.objects.create_user(email="o@test.uz", password="x", role="company_owner")
        company = Company.objects.create(owner=owner, name="F", slug="f")
        for price, status in ((100, "completed"), (50, "new"), (999, "cancelled")):
            Order.objects.create(company=company, customer=self.buyer, total_price=price, status=status)

    def get(self, granularity="month"):
        self.client.force_authenticate(self.admin)
        return self.client.get(f"/api/v1/admin/user-stats/?granularity={granularity}").json()

    def test_totals_and_buyers(self):
        data = self.get()
        t = data["totals"]
        self.assertEqual((t["total"], t["buyers"], t["repeat_buyers"], t["without_purchase"]), (4, 1, 1, 3))
        self.assertEqual((t["orders"], t["revenue"], t["completed_orders"]), (2, 150, 1))
        self.assertEqual(data["series"][-1]["total"], 4)
        self.assertEqual(data["series"][-1]["buyers_total"], 1)
        self.assertGreaterEqual(len(data["series"]), 13)                 # bo'sh oylar ham bor
        self.assertEqual(sum(p["new"] for p in data["series"]), 4)

    def test_year_granularity(self):
        series = self.get("year")["series"]
        self.assertEqual(series[-1]["period"], str(timezone.localdate().year))
        self.assertEqual(series[-1]["orders"], 2)

    def test_request_with_token_marks_user_online(self):
        token = RefreshToken.for_user(self.buyer).access_token
        self.client.get("/api/v1/users/me/", HTTP_AUTHORIZATION=f"Bearer {token}")
        self.buyer.refresh_from_db()
        self.assertIsNotNone(self.buyer.last_seen)
        self.assertEqual(UserActivity.objects.filter(user=self.buyer).count(), 1)
        data = self.get("day")
        self.assertIn("b@test.uz", [u["name"] for u in data["online"]])
        self.assertGreaterEqual(data["totals"]["active_today"], 1)

    def test_only_platform_admin(self):
        self.client.force_authenticate(self.buyer)
        self.assertEqual(self.client.get("/api/v1/admin/user-stats/").status_code, 403)
