from datetime import timedelta
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.utils import timezone
from rest_framework.test import APITestCase

from . import billing, services
from .models import ARMaterial, ARPlan, ARSubscription

User = get_user_model()


def mk(email, role=User.Role.CUSTOMER, **kw):
    return User.objects.create_user(email=email, password="x12345678", role=role, **kw)


class EntitlementTests(APITestCase):
    def setUp(self):
        self.user = mk("u@ar.uz", phone="+998901112233")
        self.plan = ARPlan.objects.create(code="t-month", name="T", price=99000, features=["tile"], limits={"projects": 5})

    def test_no_subscription_means_empty_entitlement(self):
        self.client.force_authenticate(self.user)
        d = self.client.get("/api/v1/ar/entitlements/").data
        self.assertFalse(d["active"])
        self.assertEqual(d["features"], [])  # PRO vositalari umuman ko'rinmasin

    def test_anonymous_cannot_read_entitlement(self):
        self.assertEqual(self.client.get("/api/v1/ar/entitlements/").status_code, 401)

    def test_active_subscription_exposes_plan_features(self):
        services.grant(self.user, plan=self.plan)
        self.client.force_authenticate(self.user)
        d = self.client.get("/api/v1/ar/entitlements/").data
        self.assertTrue(d["active"])
        self.assertEqual(d["features"], ["tile"])
        self.assertEqual(d["limits"], {"projects": 5})
        self.assertEqual(d["source"], "manual")

    def test_expired_subscription_loses_access_but_row_is_kept(self):
        sub = services.grant(self.user, days=1)
        ARSubscription.objects.filter(pk=sub.pk).update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertFalse(services.has_pro(self.user))
        self.assertEqual(services.expire_due(), 1)
        self.assertEqual(ARSubscription.objects.get(pk=sub.pk).status, "expired")

    def test_grant_extends_existing_instead_of_overwriting(self):
        first = services.grant(self.user, days=10)
        second = services.grant(self.user, days=5)
        self.assertEqual(second.starts_at, first.expires_at)
        self.assertAlmostEqual((second.expires_at - first.expires_at).days, 5, delta=0)
        # Hozir birinchisi amal qiladi; foydalanuvchi esa umumiy (zanjir) tugash sanasini ko'radi.
        self.assertEqual(services.current_subscription(self.user).pk, first.pk)
        self.client.force_authenticate(self.user)
        self.assertEqual(self.client.get("/api/v1/ar/entitlements/").data["expires_at"], second.expires_at.isoformat())

    def test_cancel_immediately_revokes_access(self):
        sub = services.grant(self.user, days=30)
        services.cancel(sub, immediately=True)
        self.assertFalse(services.has_pro(self.user))

    def test_cancel_at_period_end_keeps_access(self):
        sub = services.grant(self.user, days=30)
        services.cancel(sub, immediately=False)
        self.assertTrue(services.has_pro(self.user))
        self.assertEqual(ARSubscription.objects.get(pk=sub.pk).status, "canceled")

    def test_discount_effective_price(self):
        plan = ARPlan.objects.create(code="d", name="D", price=100000, discount_percent=20)
        self.assertEqual(plan.effective_price, 80000)
        plan.discount_ends_at = timezone.now() - timedelta(days=1)
        self.assertEqual(plan.effective_price, 100000)  # chegirma muddati o'tgan

    def test_plans_endpoint_lists_only_active(self):
        ARPlan.objects.filter(pk=self.plan.pk).update(is_active=False)
        names = [p["code"] for p in self.client.get("/api/v1/ar/plans/").data]
        self.assertNotIn("t-month", names)


class ProAccessTests(APITestCase):
    def setUp(self):
        self.user = mk("p@ar.uz")
        ARMaterial.objects.create(kind="tile", name="Plitka 300x600", width_mm=300, height_mm=600)

    def test_non_pro_user_is_rejected_by_backend(self):
        self.client.force_authenticate(self.user)
        resp = self.client.get("/api/v1/ar/materials/")
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(resp.data["detail"].code, "AR_PRO_REQUIRED")

    def test_anonymous_is_rejected(self):
        self.assertIn(self.client.get("/api/v1/ar/materials/").status_code, (401, 403))

    def test_pro_user_gets_catalog_and_access_ends_on_cancel(self):
        sub = services.grant(self.user, days=30)
        self.client.force_authenticate(self.user)
        resp = self.client.get("/api/v1/ar/materials/")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data[0]["width_mm"], 300)
        services.cancel(sub)
        self.assertEqual(self.client.get("/api/v1/ar/materials/").status_code, 403)  # UI va backend sinxron

    def test_pro_is_independent_of_company_roles(self):
        # Oddiy mijoz ham, firma egasi ham bir xil: huquq faqat obunadan keladi.
        owner = mk("o@ar.uz", role=User.Role.COMPANY_OWNER)
        self.client.force_authenticate(owner)
        self.assertEqual(self.client.get("/api/v1/ar/materials/").status_code, 403)
        services.grant(self.user, days=3)
        self.client.force_authenticate(self.user)
        self.assertEqual(self.client.get("/api/v1/ar/materials/").status_code, 200)


class SuperadminTests(APITestCase):
    def setUp(self):
        self.admin = mk("a@ar.uz", role=User.Role.PLATFORM_ADMIN)
        self.user = mk("c@ar.uz", phone="+998905556677")
        self.plan = ARPlan.objects.create(code="m", name="M", price=49000, features=["tile", "wallpaper"])

    def test_non_admin_cannot_manage(self):
        self.client.force_authenticate(self.user)
        self.assertEqual(self.client.get("/api/v1/admin/ar/plans/").status_code, 403)
        self.assertEqual(self.client.post("/api/v1/admin/ar/subscriptions/grant/", {"user": "c@ar.uz", "days": 3}, format="json").status_code, 403)

    def test_admin_edits_price_duration_and_discount(self):
        self.client.force_authenticate(self.admin)
        resp = self.client.patch(
            f"/api/v1/admin/ar/plans/{self.plan.pk}/",
            {"price": 79000, "billing_period": "year", "discount_percent": 25}, format="json",
        )
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertEqual(resp.data["effective_price"], 59250)
        self.assertEqual(resp.data["billing_period"], "year")

    def test_admin_grants_free_pro_by_email_and_phone(self):
        self.client.force_authenticate(self.admin)
        r1 = self.client.post("/api/v1/admin/ar/subscriptions/grant/", {"user": "c@ar.uz", "days": 14, "note": "sinov"}, format="json")
        self.assertEqual(r1.status_code, 201, r1.data)
        self.assertTrue(r1.data["is_free"])
        self.assertTrue(services.has_pro(self.user))
        other = mk("d@ar.uz", phone="+998907778899")
        r2 = self.client.post("/api/v1/admin/ar/subscriptions/grant/", {"user": "+998907778899", "plan": "m"}, format="json")
        self.assertEqual(r2.status_code, 201, r2.data)
        self.assertTrue(services.has_pro(other))

    def test_admin_cancel_immediately_and_at_period_end(self):
        self.client.force_authenticate(self.admin)
        sub = services.grant(self.user, days=30)
        r = self.client.post(f"/api/v1/admin/ar/subscriptions/{sub.pk}/cancel/", {"immediately": False}, format="json")
        self.assertEqual(r.data["status"], "canceled")
        self.assertTrue(services.has_pro(self.user))
        r = self.client.post(f"/api/v1/admin/ar/subscriptions/{sub.pk}/cancel/", {}, format="json")
        self.assertEqual(r.data["status"], "revoked")
        self.assertFalse(services.has_pro(self.user))

    def test_grant_validation(self):
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.post("/api/v1/admin/ar/subscriptions/grant/", {"user": "yoq@x.uz", "days": 3}, format="json").status_code, 400)
        self.assertEqual(self.client.post("/api/v1/admin/ar/subscriptions/grant/", {"user": "c@ar.uz"}, format="json").status_code, 400)
        self.assertEqual(self.client.post("/api/v1/admin/ar/subscriptions/grant/", {"user": "c@ar.uz", "days": 99999}, format="json").status_code, 400)

    def test_cannot_delete_plan_with_subscriptions(self):
        self.client.force_authenticate(self.admin)
        services.grant(self.user, plan=self.plan)
        self.assertEqual(self.client.delete(f"/api/v1/admin/ar/plans/{self.plan.pk}/").status_code, 400)

    def test_stats_and_listing(self):
        self.client.force_authenticate(self.admin)
        services.grant(self.user, days=3)
        self.assertEqual(self.client.get("/api/v1/admin/ar/subscriptions/stats/").data["active"], 1)
        rows = self.client.get("/api/v1/admin/ar/subscriptions/?status=current&q=c@ar").data
        self.assertEqual(rows["count"], 1)


class BillingReadinessTests(APITestCase):
    """Apple/Google billing ulanishiga tayyor arxitektura: idempotent xarid, refund, 501 stublar."""

    def setUp(self):
        self.user = mk("b@ar.uz")
        self.plan, _ = ARPlan.objects.update_or_create(
            code="pro-month", defaults=dict(name="P", price=1, apple_product_id="uz.vida.pro.month")
        )

    def _purchase(self, **kw):
        base = dict(provider="apple", external_id="orig-123", plan_code="pro-month",
                    expires_at=timezone.now() + timedelta(days=30))
        base.update(kw)
        return billing.VerifiedPurchase(**base)

    def test_same_purchase_twice_creates_single_subscription(self):
        billing.apply_verified_purchase(self.user, self._purchase())
        billing.apply_verified_purchase(self.user, self._purchase(expires_at=timezone.now() + timedelta(days=60)))
        self.assertEqual(ARSubscription.objects.filter(provider="apple").count(), 1)
        self.assertTrue(services.has_pro(self.user))

    def test_refund_revokes_access(self):
        billing.apply_verified_purchase(self.user, self._purchase())
        billing.apply_verified_purchase(self.user, self._purchase(revoked=True))
        self.assertFalse(services.has_pro(self.user))

    def test_store_endpoints_not_enabled_yet(self):
        self.client.force_authenticate(self.user)
        r = self.client.post("/api/v1/ar/subscriptions/verify/", {"provider": "apple", "receipt": "x"}, format="json")
        self.assertEqual(r.status_code, 501)
        self.assertEqual(r.data["code"], "BILLING_NOT_ENABLED")
        self.assertEqual(self.client.post("/api/v1/ar/billing/webhooks/google/", {}, format="json").status_code, 501)

    def test_seed_plans_are_inactive_until_admin_sets_price(self):
        year = ARPlan.objects.get(code="pro-year")
        self.assertFalse(year.is_active)
        self.assertEqual(year.price, 0)

    def test_expire_command(self):
        sub = services.grant(self.user, days=1)
        ARSubscription.objects.filter(pk=sub.pk).update(expires_at=timezone.now() - timedelta(minutes=1))
        call_command("expire_ar_subscriptions")
        self.assertEqual(ARSubscription.objects.get(pk=sub.pk).status, "expired")
