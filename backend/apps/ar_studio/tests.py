import asyncio
from datetime import timedelta
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.utils import timezone
from django.test import TransactionTestCase
from rest_framework.test import APITestCase

from . import billing, services
from .models import ARMaterial, ARPlan, ARSession, ARSubscription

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


class CatalogTests(APITestCase):
    """PRO foydalanuvchi kirishi bilan plitka va oboy katalogi avtomatik mavjud (sinov katalogi seed)."""

    def setUp(self):
        self.user = mk("cat@ar.uz")
        self.admin = mk("catadmin@ar.uz", role=User.Role.PLATFORM_ADMIN)

    def test_seeded_catalog_has_tiles_and_wallpapers_for_pro(self):
        services.grant(self.user, days=3)
        self.client.force_authenticate(self.user)
        data = self.client.get("/api/v1/ar/materials/").data
        kinds = {m["kind"] for m in data}
        self.assertEqual(kinds, {"tile", "wallpaper"})
        self.assertGreaterEqual(len([m for m in data if m["kind"] == "tile"]), 10)
        self.assertGreaterEqual(len([m for m in data if m["kind"] == "wallpaper"]), 8)
        self.assertTrue(all(m["source"] == "test" for m in data))
        self.assertTrue(all(m["style"].get("pattern") for m in data))

    def test_kind_filter_and_dimensions_are_physical(self):
        services.grant(self.user, days=3)
        self.client.force_authenticate(self.user)
        walls = self.client.get("/api/v1/ar/materials/?kind=wallpaper").data
        self.assertTrue(all(w["roll_length_mm"] == 10050 and w["width_mm"] in (530, 1060) for w in walls))
        tiles = self.client.get("/api/v1/ar/materials/?kind=tile").data
        self.assertIn((600, 600), {(t["width_mm"], t["height_mm"]) for t in tiles})
        self.assertIn((300, 600), {(t["width_mm"], t["height_mm"]) for t in tiles})

    def test_non_pro_gets_no_catalog(self):
        self.client.force_authenticate(self.user)
        self.assertEqual(self.client.get("/api/v1/ar/materials/").status_code, 403)

    def test_admin_manages_materials_later_market_products(self):
        self.client.force_authenticate(self.admin)
        r = self.client.post("/api/v1/admin/ar/materials/", {
            "kind": "tile", "name": "Market plitka", "source": "market", "width_mm": 300, "height_mm": 600, "pack_qty": 8,
        }, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        bad = self.client.post("/api/v1/admin/ar/materials/", {"kind": "wallpaper", "name": "x", "width_mm": 530}, format="json")
        self.assertEqual(bad.status_code, 400)  # rulon uzunligi kerak
        self.client.force_authenticate(self.user)
        self.assertEqual(self.client.get("/api/v1/admin/ar/materials/").status_code, 403)


class AISessionTests(APITestCase):
    def setUp(self):
        self.user = mk("ai@ar.uz")

    def test_session_requires_pro(self):
        self.client.force_authenticate(self.user)
        self.assertEqual(self.client.post("/api/v1/ar/sessions/").status_code, 403)

    def test_session_limits(self):
        services.grant(self.user, days=3)
        self.client.force_authenticate(self.user)
        self.assertEqual(self.client.post("/api/v1/ar/sessions/").status_code, 201)
        self.assertEqual(self.client.post("/api/v1/ar/sessions/").status_code, 201)
        r = self.client.post("/api/v1/ar/sessions/")  # default: bir vaqtda 2 ta
        self.assertEqual(r.status_code, 429)
        self.assertEqual(r.data["code"], "AR_SESSION_LIMIT")


class AISessionWebSocketTests(TransactionTestCase):
    """WS: autentifikatsiya, PRO huquqi, rozilik, rate-limit va AI uzilganda `unavailable`."""

    def _setup(self, pro=True):
        user = mk("ws@ar.uz")
        if pro:
            services.grant(user, days=3)
        session = ARSession.objects.create(user=user)
        return user, session

    def _communicator(self, user, session):
        from channels.testing import WebsocketCommunicator

        from apps.ar_studio.consumers import ARSessionConsumer

        comm = WebsocketCommunicator(ARSessionConsumer.as_asgi(), f"/ws/ar/sessions/{session.id}/")
        comm.scope["user"] = user
        comm.scope["url_route"] = {"kwargs": {"session_id": str(session.id)}}
        return comm

    def test_anonymous_is_rejected(self):
        from channels.testing import WebsocketCommunicator
        from django.contrib.auth.models import AnonymousUser

        from apps.ar_studio.consumers import ARSessionConsumer

        async def run():
            comm = WebsocketCommunicator(ARSessionConsumer.as_asgi(), "/ws/ar/sessions/00000000-0000-0000-0000-000000000000/")
            comm.scope["user"] = AnonymousUser()
            comm.scope["url_route"] = {"kwargs": {"session_id": "00000000-0000-0000-0000-000000000000"}}
            connected, code = await comm.connect()
            self.assertFalse(connected)

        asyncio.run(run())

    def test_non_pro_gets_pro_required(self):
        user, session = self._setup(pro=False)

        async def run():
            comm = self._communicator(user, session)
            connected, _ = await comm.connect()
            self.assertTrue(connected)
            msg = await comm.receive_json_from()
            self.assertEqual(msg["code"], "AR_PRO_REQUIRED")
            await comm.disconnect()

        asyncio.run(run())

    def test_frame_flow_consent_ratelimit_and_unavailable(self):
        user, session = self._setup()

        async def run():
            comm = self._communicator(user, session)
            connected, _ = await comm.connect()
            self.assertTrue(connected)
            # Rozilik yo'q — kadr rad etiladi
            await comm.send_json_to({"type": "frame", "frame_id": 1, "image_b64": "x"})
            self.assertEqual((await comm.receive_json_from())["code"], "CONSENT_REQUIRED")
            await comm.send_json_to({"type": "consent", "camera": True})
            await comm.send_json_to({"type": "frame", "frame_id": 2, "image_b64": "x"})
            r = await comm.receive_json_from()
            self.assertEqual((r["type"], r["frame_id"]), ("unavailable", 2))  # AI serveri sozlanmagan -> manual rejim
            await comm.send_json_to({"type": "frame", "frame_id": 3, "image_b64": "x"})  # darhol: rate limit
            self.assertEqual((await comm.receive_json_from())["code"], "RATE_LIMIT")
            await comm.disconnect()

        asyncio.run(run())
        session.refresh_from_db()
        self.assertEqual(session.status, "ended")
        self.assertEqual(session.frames, 1)

    def test_subscription_revoked_mid_session_closes_stream(self):
        user, session = self._setup()

        async def run():
            comm = self._communicator(user, session)
            await comm.connect()
            await comm.send_json_to({"type": "consent", "camera": True})
            from asgiref.sync import sync_to_async
            await sync_to_async(lambda: [services.cancel(s) for s in ARSubscription.objects.filter(user=user)])()
            await comm.send_json_to({"type": "frame", "frame_id": 9, "image_b64": "x"})
            self.assertEqual((await comm.receive_json_from())["code"], "AR_PRO_REQUIRED")
            await comm.disconnect()

        asyncio.run(run())


class ProjectTests(APITestCase):
    def setUp(self):
        self.user = mk("proj@ar.uz")
        self.other = mk("proj2@ar.uz")
        services.grant(self.user, days=3)
        services.grant(self.other, days=3)
        self.mat = ARMaterial.objects.filter(kind="tile").first()

    def _payload(self, **kw):
        d = {"name": "Hammom", "kind": "tile", "material": str(self.mat.id),
             "data": {"surface": [[0, 0], [3000, 0], [3000, 2400], [0, 2400]], "tile": {"w": 300, "h": 600}},
             "estimate": {"net_area_m2": 7.2, "order_qty": 48}}
        d.update(kw)
        return d

    def test_crud_and_owner_isolation(self):
        self.client.force_authenticate(self.user)
        r = self.client.post("/api/v1/ar/projects/", self._payload(), format="json")
        self.assertEqual(r.status_code, 201, r.data)
        pid = r.data["id"]
        self.assertEqual(r.data["material_name"], self.mat.name)
        r = self.client.patch(f"/api/v1/ar/projects/{pid}/", {"name": "Oshxona"}, format="json")
        self.assertEqual(r.data["name"], "Oshxona")
        self.assertEqual(len(self.client.get("/api/v1/ar/projects/").data), 1)
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get("/api/v1/ar/projects/").data, [])
        self.assertEqual(self.client.get(f"/api/v1/ar/projects/{pid}/").status_code, 404)
        self.assertEqual(self.client.delete(f"/api/v1/ar/projects/{pid}/").status_code, 404)
        self.client.force_authenticate(self.user)
        self.assertEqual(self.client.delete(f"/api/v1/ar/projects/{pid}/").status_code, 204)
        self.assertEqual(self.client.get("/api/v1/ar/projects/").data, [])

    def test_requires_pro(self):
        u = mk("nopro@ar.uz")
        self.client.force_authenticate(u)
        self.assertEqual(self.client.get("/api/v1/ar/projects/").data, [])   # ko'rish ochiq (loyihalar saqlanadi), lekin bo'sh
        self.assertEqual(self.client.post("/api/v1/ar/projects/", self._payload(), format="json").status_code, 403)

    def test_limit_and_size_validation(self):
        u = mk("lim@ar.uz")
        plan = ARPlan.objects.create(code="lim-plan", name="Lim", price=1, features=["tile"], limits={"projects": 2})
        services.grant(u, plan=plan, days=3)
        self.client.force_authenticate(u)
        for _ in range(2):
            self.assertEqual(self.client.post("/api/v1/ar/projects/", self._payload(), format="json").status_code, 201)
        r = self.client.post("/api/v1/ar/projects/", self._payload(), format="json")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.data["code"][0] if isinstance(r.data["code"], list) else r.data["code"], "AR_PROJECT_LIMIT")
        self.client.force_authenticate(self.user)
        big = self._payload(data={"x": "a" * 200_000})
        self.assertEqual(self.client.post("/api/v1/ar/projects/", big, format="json").status_code, 400)
        self.assertEqual(self.client.post("/api/v1/ar/projects/", self._payload(kind="paint"), format="json").status_code, 400)


class FreeForAllTests(APITestCase):
    def test_flag_gives_pro_to_everyone_and_off_by_default(self):
        u = mk("free@ar.uz")
        self.client.force_authenticate(u)
        self.assertFalse(self.client.get("/api/v1/ar/entitlements/").data["active"])
        with self.settings(AR_PRO_FREE_FOR_ALL=True):
            ent = self.client.get("/api/v1/ar/entitlements/").data
            self.assertTrue(ent["active"])
            self.assertIn("tile", ent["features"])
            self.assertEqual(self.client.get("/api/v1/ar/materials/").status_code, 200)
        self.assertEqual(self.client.get("/api/v1/ar/materials/").status_code, 403)


class Stage5Tests(APITestCase):
    def setUp(self):
        self.user = mk("s5@ar.uz")

    def _project(self, user, material=None, qty=3):
        from .models import ARProject

        return ARProject.objects.create(
            user=user, name="Hammom", kind="tile", material=material,
            data={"layers": [{"material_id": str(material.id) if material else None, "mode": "tile"}]},
            estimate={"net_area_m2": 7.2, "lines": [{"title": "Plitka", "qty": qty, "unit": "pcs"}]},
        )

    def test_expired_user_keeps_and_lists_projects_but_cannot_edit(self):
        sub = services.grant(self.user, days=3)
        self.client.force_authenticate(self.user)
        pid = self._project(self.user, ARMaterial.objects.filter(kind="tile").first()).id
        services.cancel(sub, immediately=True)
        self.assertFalse(services.has_pro(self.user))
        r = self.client.get("/api/v1/ar/projects/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.data), 1)                         # o'chirilmagan
        self.assertEqual(self.client.get(f"/api/v1/ar/projects/{pid}/").status_code, 200)
        self.assertEqual(self.client.patch(f"/api/v1/ar/projects/{pid}/", {"name": "x"}, format="json").status_code, 403)
        self.assertEqual(self.client.delete(f"/api/v1/ar/projects/{pid}/").status_code, 403)
        services.grant(self.user, days=3)                        # qayta obuna — tahrirlash tiklanadi
        self.assertEqual(self.client.patch(f"/api/v1/ar/projects/{pid}/", {"name": "x"}, format="json").status_code, 200)

    def test_add_to_cart_skips_test_materials(self):
        services.grant(self.user, days=3)
        self.client.force_authenticate(self.user)
        p = self._project(self.user, ARMaterial.objects.filter(kind="tile").first())
        r = self.client.post(f"/api/v1/ar/projects/{p.id}/add-to-cart/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["added"], [])
        self.assertEqual(r.data["skipped"], ["Plitka"])

    def test_add_to_cart_adds_linked_market_product(self):
        from apps.cart.models import CartItem
        from apps.products.models import Category, Product, Variant

        from apps.companies.models import Company

        services.grant(self.user, days=3)
        self.client.force_authenticate(self.user)
        company = Company.objects.create(name="Co", owner=mk("owner@ar.uz"))
        prod = Product.objects.create(company=company, category=Category.objects.create(name_uz="Plitka", slug="s5-plitka"), name_uz="Market plitka", is_published=True)
        var = Variant.objects.create(product=prod, name="Oq", base_price=1000, is_primary=True)
        mat = ARMaterial.objects.create(kind="tile", name="Market", source="market", width_mm=300, height_mm=600, product=prod)
        p = self._project(self.user, mat, qty=7)
        r = self.client.post(f"/api/v1/ar/projects/{p.id}/add-to-cart/")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(len(r.data["added"]), 1)
        self.client.post(f"/api/v1/ar/projects/{p.id}/add-to-cart/")        # takror — miqdor qo'shiladi, qator ko'paymaydi
        item = CartItem.objects.get(user=self.user, product=prod)
        self.assertEqual(item.quantity, 14)
        self.assertEqual(item.variant_id, var.id)
        other = mk("other@ar.uz")
        self.client.force_authenticate(other)
        self.assertEqual(self.client.post(f"/api/v1/ar/projects/{p.id}/add-to-cart/").status_code, 404)  # boshqa egasi

    def test_stats_include_projects_and_sessions(self):
        admin = mk("s5admin@ar.uz", role=User.Role.PLATFORM_ADMIN)
        self.client.force_authenticate(admin)
        d = self.client.get("/api/v1/admin/ar/subscriptions/stats/").data
        for k in ("projects", "sessions_24h", "ai_gpu_ms_24h"):
            self.assertIn(k, d)


class PhotoCatalogTests(APITestCase):
    def test_catalog_photos_seeded_with_license_flag_and_sizes(self):
        u = mk("photo@ar.uz")
        services.grant(u, days=3)
        self.client.force_authenticate(u)
        data = self.client.get("/api/v1/ar/materials/").data
        photos = [m for m in data if m["style"].get("license") == "unverified_photo_test_only"]
        self.assertEqual(len(photos), 10)
        self.assertEqual(len([m for m in photos if m["kind"] == "tile"]), 3)
        self.assertTrue(all((m["width_mm"], m["height_mm"]) == (600, 1200) for m in photos if m["kind"] == "tile"))
        walls = [m for m in photos if m["kind"] == "wallpaper"]
        self.assertTrue(all(m["width_mm"] == 530 and m["pattern_repeat_mm"] > 0 and m["style"]["uv"] == "full" for m in walls))
        self.assertTrue(all(m["price_unit"] == 0 for m in photos))     # narx o'ylab topilmagan
