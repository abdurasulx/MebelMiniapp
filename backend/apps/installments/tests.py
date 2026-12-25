from datetime import timedelta
from decimal import Decimal
from io import StringIO
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import SimpleTestCase, override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.companies.models import Company
from apps.orders.models import Order
from apps.products.models import Category, Product, Variant

from . import services
from .models import FakeContract, FirmPayable, InstallmentContract
from .providers.base import ProviderRefused, ProviderUnavailable
from .providers.uzum import UzumNasiyaProvider

User = get_user_model()
C = InstallmentContract.Status
# Sinov stavkalari: komissiya 0 (eski raqamlar o'zgarmaydi), 3 oyda 10% komissiya alohida sinaladi.
TEST_RATES = {
    "uzum": {"3": {"commission": 10, "markup": 0}, "6": {"commission": 0, "markup": 26}, "12": {"commission": 0, "markup": 44}},
    "anor": {"6": {"commission": 0, "markup": 20}},
}
FAKE = override_settings(INSTALLMENT_MODE="fake", INSTALLMENT_RATES=TEST_RATES)


def make_customer(phone, email):
    return User.objects.create_user(
        email=email, password="x12345678", role=User.Role.CUSTOMER, phone=phone, phone_verified=True
    )


@FAKE
class InstallmentFlowTests(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user(email="o@n.uz", password="x12345678", role=User.Role.COMPANY_OWNER)
        self.company = Company.objects.create(owner=self.owner, name="Firma", slug="firma-n")
        cat = Category.objects.create(name_uz="Divan", slug="divan-n")
        self.product = Product.objects.create(company=self.company, category=cat, name_uz="Divan", is_published=True)
        self.variant = Variant.objects.create(product=self.product, name="oddiy", base_price=Decimal("1000000"))
        self.customer = make_customer("+998901234571", "c1@n.uz")   # oxiri 1: tasdiqlangan
        self.newbie = make_customer("+998901234570", "c0@n.uz")     # oxiri 0: ro'yxatdan o'tmagan
        self.refused = make_customer("+998901234579", "c9@n.uz")    # oxiri 9: rad etilgan
        self.admin = User.objects.create_user(email="a@n.uz", password="x12345678", role=User.Role.PLATFORM_ADMIN)

    def order_body(self, qty=1, **extra):
        body = {
            "items": [{"variant": str(self.variant.id), "width": "1", "height": "1", "depth": "1", "quantity": qty}],
            "payment_method": "installment", "installment_provider": "uzum", "installment_months": 6,
        }
        body.update(extra)
        return body

    def place(self, user=None, **kw):
        self.client.force_authenticate(user or self.customer)
        return self.client.post("/api/v1/orders/", self.order_body(**kw), format="json")

    def firm(self, order_id, status):
        self.client.force_authenticate(self.owner)
        return self.client.post(f"/api/v1/orders/{order_id}/set_status/", {"status": status}, format="json")

    def accepted_order(self):
        resp = self.place()
        self.assertEqual(resp.status_code, 201, resp.data)
        oid = resp.data["id"]
        self.assertEqual(self.firm(oid, "accepted").status_code, 200)
        return Order.objects.get(pk=oid)

    def sign_and_sync(self, order):
        c = InstallmentContract.objects.get(order=order)
        FakeContract.objects.filter(pk=int(c.external_contract_id)).update(is_signed=True)
        services.sync(c)
        c.refresh_from_db()
        return c

    # --- narx ---
    def test_order_gets_vida_markup_and_marked_resale(self):
        resp = self.place()
        self.assertEqual(resp.status_code, 201, resp.data)
        o = Order.objects.get(pk=resp.data["id"])
        self.assertEqual(o.sale_type, Order.SaleType.VIDA_RESALE)
        self.assertEqual(o.total_price, Decimal("1000000.00"))        # firmaga to'lanadigan
        self.assertEqual(o.customer_total, Decimal("1040000.00"))     # +4%
        self.assertEqual(resp.data["installment"]["status"], "identity_ok")

    def test_seller_gets_his_price_after_provider_commission_then_vida_4_percent(self):
        resp = self.place(installment_months=3)  # Uzum 3 oy: mijozga 0%, sotuvchidan 10%
        o = Order.objects.get(pk=resp.data["id"])
        # F / (1 - 0,10) x 1,04 = 1 155 555,56 -> 1 155 556
        self.assertEqual(o.customer_total, Decimal("1155556.00"))
        self.assertEqual(o.installment.merchant_commission_percent, Decimal("10"))
        after_commission = o.customer_total * Decimal("0.9")
        self.assertAlmostEqual(float(after_commission), 1040000.0, delta=1)  # VIDA oladi: firma narxi x 1,04
        # firma 1 000 000 oladi, VIDA'da 40 000 (4%) qoladi
        self.assertEqual(o.total_price, Decimal("1000000.00"))

    def test_rate_for_unknown_term_is_rejected(self):
        self.assertEqual(self.place(installment_months=24).status_code, 400)  # Uzum'da 24 oy yo'q

    def test_rates_endpoint_hides_provider_commission(self):
        self.client.force_authenticate(None)
        resp = self.client.get("/api/v1/installments/rates/")
        self.assertEqual(resp.status_code, 200)
        self.assertNotIn("commission", str(resp.data))
        t3 = resp.data["providers"]["uzum"]["terms"]["3"]
        self.assertAlmostEqual(t3["factor"], 1.04 / 0.9, places=4)
        self.assertEqual(t3["markup"], 0)
        self.assertFalse(resp.data["providers"]["anor"]["available"])
        self.assertTrue(resp.data["providers"]["anor"]["estimated"])

    def test_lines_sum_equals_customer_total_even_when_not_divisible(self):
        resp = self.place(qty=3)
        o = Order.objects.get(pk=resp.data["id"])
        lines = services.build_lines(o)
        self.assertEqual(sum(l.price * l.amount for l in lines), int(o.customer_total))
        self.assertTrue(all(l.price > 0 for l in lines))

    # --- buyurtma yaratish qoidalari ---
    def test_unregistered_customer_can_order_but_firm_cannot_accept(self):
        resp = self.place(self.newbie)
        self.assertEqual(resp.status_code, 201, resp.data)
        self.assertEqual(resp.data["installment"]["status"], "identity_needed")
        self.assertTrue(resp.data["installment"]["identity_url"])  # mijozga ro'yxatdan o'tish havolasi
        self.assertEqual(self.firm(resp.data["id"], "accepted").status_code, 400)

    def test_refused_customer_cannot_order(self):
        self.assertEqual(self.place(self.refused).status_code, 400)
        self.assertEqual(Order.objects.count(), 0)

    @override_settings(INSTALLMENT_MODE="off")
    def test_off_mode_rejects_installment(self):
        self.assertEqual(self.place().status_code, 400)

    def test_anor_is_not_available_yet(self):
        resp = self.place(installment_provider="anor")
        self.assertEqual(resp.status_code, 400)
        self.assertIn("tez orada", str(resp.data))

    def test_bad_months_and_custom_size_rejected(self):
        self.assertEqual(self.place(installment_months=5).status_code, 400)
        body = self.order_body()
        body["items"][0]["is_custom_size"] = True
        self.client.force_authenticate(self.customer)
        self.assertEqual(self.client.post("/api/v1/orders/", body, format="json").status_code, 400)

    # --- sotuvchi mijoz nomidan nasiya kiritadi ---
    def _seller(self):
        from apps.companies.models import Employee

        seller_user = User.objects.create_user(email="sl@n.uz", password="x12345678", role=User.Role.EMPLOYEE)
        Employee.objects.create(company=self.company, user=seller_user, positions=["sotuvchi"])
        return seller_user

    def _seller_post(self, customer, **extra):
        self.client.force_authenticate(self._seller())
        body = self.order_body(**extra)
        body["customer_phone"] = customer.phone
        return self.client.post("/api/v1/seller/orders/", body, format="json")

    def test_seller_can_create_installment_order_for_verified_customer(self):
        resp = self._seller_post(self.customer)
        self.assertEqual(resp.status_code, 201, resp.data)
        order = Order.objects.get(pk=resp.data["id"])
        self.assertEqual(order.sale_type, Order.SaleType.VIDA_RESALE)
        self.assertEqual(order.customer_id, self.customer.id)  # mijoz — haqiqiy xaridor, sotuvchi emas
        self.assertFalse(order.customer_confirmed)
        self.assertTrue(hasattr(order, "installment"))

    def test_seller_installment_checks_customer_not_seller(self):
        # Mijoz provayderda rad etilgan -> sotuvchi nomidan ham nasiya bo'lmaydi.
        self.assertEqual(self._seller_post(self.refused).status_code, 400)
        self.assertEqual(Order.objects.count(), 0)

    def test_eligibility_endpoint_states(self):
        self.client.force_authenticate(self.customer)
        self.assertEqual(self.client.get("/api/v1/installments/eligibility/?provider=uzum").data["state"], "verified")
        self.client.force_authenticate(self.newbie)
        d = self.client.get("/api/v1/installments/eligibility/?provider=uzum").data
        self.assertEqual(d["state"], "needs_registration")
        self.assertTrue(d["registration_url"])
        self.client.force_authenticate(self.refused)
        self.assertEqual(self.client.get("/api/v1/installments/eligibility/?provider=uzum").data["state"], "refused")
        self.client.force_authenticate(self.customer)
        self.assertEqual(self.client.get("/api/v1/installments/eligibility/?provider=anor").data["state"], "coming_soon")

    # --- firma qabuli -> shartnoma -> imzo -> tasdiq ---
    def test_accept_creates_contract_with_sign_link_visible_only_to_customer(self):
        order = self.accepted_order()
        c = order.installment
        self.assertEqual(c.status, C.AWAITING_SIGNATURE)
        self.assertTrue(c.external_contract_id and c.sign_deadline)
        self.client.force_authenticate(self.customer)
        mine = self.client.get(f"/api/v1/orders/{order.id}/installment/").data
        self.assertTrue(mine["sign_url"])
        self.client.force_authenticate(self.owner)
        firm_view = self.client.get(f"/api/v1/orders/{order.id}/installment/").data
        self.assertEqual(firm_view["sign_url"], "")
        self.assertEqual(firm_view["status"], "awaiting_signature")

    def test_production_blocked_until_contract_confirmed(self):
        order = self.accepted_order()
        self.assertEqual(self.firm(order.id, "in_production").status_code, 400)
        from apps.workflow.services import sync_order_status_on_step_start

        sync_order_status_on_step_start(order)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.ACCEPTED)
        c = self.sign_and_sync(order)
        self.assertEqual(c.status, C.CONFIRMED)
        self.assertEqual(self.firm(order.id, "in_production").status_code, 200)

    def test_unsigned_contract_stays_waiting_then_expires_and_resign_makes_a_new_one(self):
        order = self.accepted_order()
        c = order.installment
        services.sync(c)
        c.refresh_from_db()
        self.assertEqual(c.status, C.AWAITING_SIGNATURE)
        InstallmentContract.objects.filter(pk=c.pk).update(sign_deadline=timezone.now() - timedelta(minutes=1))
        services.sync(c)
        c.refresh_from_db()
        self.assertEqual(c.status, C.EXPIRED)
        self.assertEqual(FakeContract.objects.get(pk=int(c.external_contract_id)).status, 5)  # provayderda bekor
        self.client.force_authenticate(self.customer)
        resp = self.client.post(f"/api/v1/orders/{order.id}/installment/resign/")
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertEqual(resp.data["status"], "awaiting_signature")
        self.assertEqual(FakeContract.objects.count(), 2)

    def test_only_customer_can_resign(self):
        order = self.accepted_order()
        InstallmentContract.objects.filter(order=order).update(status=C.EXPIRED)
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.post(f"/api/v1/orders/{order.id}/installment/resign/").status_code, 403)

    def test_stranger_cannot_see_installment(self):
        order = self.accepted_order()
        self.client.force_authenticate(self.newbie)
        self.assertEqual(self.client.get(f"/api/v1/orders/{order.id}/installment/").status_code, 404)

    def test_lost_create_answer_marks_manual_and_never_resends(self):
        resp = self.place()
        oid = resp.data["id"]
        with mock.patch("apps.installments.providers.fake.FakeProvider.create_contract", side_effect=ProviderUnavailable("timeout", sent=True)) as m:
            self.assertEqual(self.firm(oid, "accepted").status_code, 400)
            self.assertEqual(m.call_count, 1)
        c = InstallmentContract.objects.get(order_id=oid)
        self.assertEqual(c.status, C.MANUAL)
        self.assertIsNotNone(c.create_unknown_at)
        self.assertEqual(Order.objects.get(pk=oid).status, Order.Status.NEW)
        # qayta urinish bloklanadi: provayderga ikkinchi marta yuborilmaydi
        with mock.patch("apps.installments.providers.fake.FakeProvider.create_contract") as m2:
            self.assertEqual(self.firm(oid, "accepted").status_code, 400)
            m2.assert_not_called()

    # --- bekor qilish ---
    def test_cancel_before_signature_cancels_provider_contract(self):
        order = self.accepted_order()
        self.assertEqual(self.firm(order.id, "cancelled").status_code, 200)
        c = InstallmentContract.objects.get(order=order)
        self.assertEqual(c.status, C.CANCELLED)
        self.assertEqual(FakeContract.objects.get(pk=int(c.external_contract_id)).status, 5)

    def test_customer_cancel_of_new_order_cancels_contract_record(self):
        resp = self.place()
        self.client.force_authenticate(self.customer)
        r = self.client.post(f"/api/v1/orders/{resp.data['id']}/set_status/", {"status": "cancelled"}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(InstallmentContract.objects.get(order_id=resp.data["id"]).status, C.CANCELLED)

    def test_confirmed_contract_refused_by_provider_blocks_cancel(self):
        order = self.accepted_order()
        c = self.sign_and_sync(order)
        FakeContract.objects.filter(pk=int(c.external_contract_id)).update(refuse_cancel=True)
        self.assertEqual(self.firm(order.id, "cancelled").status_code, 400)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.ACCEPTED)
        c.refresh_from_db()
        self.assertEqual(c.status, C.MANUAL)

    # --- yetkazilgach firmaga to'lov ---
    def test_firm_payable_opens_only_after_delivery_and_admin_marks_paid(self):
        order = self.accepted_order()
        self.sign_and_sync(order)
        self.assertEqual(self.firm(order.id, "in_production").status_code, 200)
        self.assertEqual(self.firm(order.id, "ready").status_code, 200)
        self.assertFalse(FirmPayable.objects.exists())  # hali yetkazilmagan
        self.assertEqual(self.firm(order.id, "completed").status_code, 200)
        p = FirmPayable.objects.get(order=order)
        self.assertEqual(p.amount, Decimal("1000000.00"))
        self.assertEqual(p.vida_margin, Decimal("40000.00"))       # 4%
        self.assertEqual(p.status, FirmPayable.Status.PENDING)

        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.get("/api/v1/firm-payables/").data["count"], 1)
        self.assertEqual(self.client.post(f"/api/v1/firm-payables/{p.id}/mark_paid/").status_code, 403)
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.post(f"/api/v1/firm-payables/{p.id}/mark_paid/", {"note": "bank"}, format="json").status_code, 200)
        self.assertEqual(self.client.post(f"/api/v1/firm-payables/{p.id}/mark_paid/").status_code, 400)
        p.refresh_from_db()
        self.assertEqual(p.status, FirmPayable.Status.PAID)

    def test_cash_orders_are_untouched(self):
        self.client.force_authenticate(self.customer)
        resp = self.client.post("/api/v1/orders/", {"items": self.order_body()["items"]}, format="json")
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["sale_type"], "direct")
        self.assertIsNone(resp.data["installment"])
        self.assertEqual(self.firm(resp.data["id"], "accepted").status_code, 200)
        self.assertEqual(self.firm(resp.data["id"], "in_production").status_code, 200)

    def test_sync_command_runs_and_fake_sign_command_needs_fake_mode(self):
        order = self.accepted_order()
        call_command("fake_sign_installment", str(order.id), stdout=StringIO())
        call_command("sync_installments", stdout=StringIO())
        self.assertEqual(InstallmentContract.objects.get(order=order).status, C.CONFIRMED)


class PricingTests(SimpleTestCase):
    def test_item_total_rounds_half_up_to_whole_som(self):
        self.assertEqual(services.customer_item_total(Decimal("1000000"), Decimal("4")), 1040000)
        self.assertEqual(services.customer_item_total(Decimal("12345"), Decimal("4")), 12839)  # 12839.4
        # komissiya qoplanadi: 1 000 000 / 0,9 x 1,04
        self.assertEqual(services.customer_item_total(Decimal("1000000"), Decimal("4"), Decimal("10")), 1155556)


class UzumAdapterTests(SimpleTestCase):
    """Hujjat (OpenAPI 1.0.2) namunalari bilan: haqiqiy serverga qarshi emas."""

    def provider(self):
        with override_settings(UZUM_NASIYA_TOKEN="t", UZUM_NASIYA_CATEGORY_ID=7, UZUM_NASIYA_UNIT_ID=1):
            return UzumNasiyaProvider()

    def resp(self, status=200, body=None):
        r = mock.Mock()
        r.status_code = status
        r.json.return_value = body
        return r

    def test_not_available_without_token(self):
        p = UzumNasiyaProvider()
        self.assertFalse(p.available)
        with self.assertRaises(ProviderUnavailable):
            p.check_buyer("998901234567")

    def test_check_buyer_parses_status_and_registration_link(self):
        body = {"status": "success", "error": [], "data": {"phone": "998947871030", "has_limit": False, "status": 5, "buyer_id": 2956739,
                "is_in_black_list": False, "webview": "https://auth.uzumnasiya.uz/?phone=998947871030", "balance": "0.00",
                "has_overdue_contracts": False, "available_periods": []}}
        with mock.patch("requests.post", return_value=self.resp(200, body)) as post:
            b = self.provider().check_buyer("+998 94 787 10 30")
        self.assertEqual(post.call_args.kwargs["json"], {"phone": 998947871030})
        self.assertEqual(post.call_args.kwargs["headers"]["Authorization"], "Bearer t")
        self.assertFalse(b.verified)
        self.assertEqual(b.buyer_id, 2956739)
        self.assertTrue(b.registration_url.startswith("https://auth.uzumnasiya.uz"))

    def test_blacklist_and_overdue_are_refused(self):
        body = {"status": "success", "error": [], "data": {"status": 4, "buyer_id": 1, "is_in_black_list": True}}
        with mock.patch("requests.post", return_value=self.resp(200, body)):
            self.assertTrue(self.provider().check_buyer("998901112233").refused)

    def test_error_body_with_http_200_is_an_error(self):
        body = {"status": "error", "error": [{"type": "danger", "text": "Длина телефона 12 цифр."}], "data": []}
        with mock.patch("requests.post", return_value=self.resp(200, body)):
            with self.assertRaises(Exception) as cm:
                self.provider().check_buyer("998901112233")
        self.assertIn("12", str(cm.exception))

    def test_create_contract_parses_webview_and_refs(self):
        body = {"status": "success", "error": [], "data": {"paymart_client": {"contract_id": 12454, "order": 5511, "price_month": "210", "total": "1260"},
                "cart": [], "client_act_pdf": "https://x/act.pdf", "webview_path": "https://sign/1"}}
        from .providers.base import Line

        with mock.patch("requests.post", return_value=self.resp(200, body)) as post:
            c = self.provider().create_contract(1, "6 Default", [Line("Divan", 1040000, 1)], "vida-1", callback="https://v/o")
        sent = post.call_args.kwargs["json"]
        self.assertEqual(sent["period"], "6 Default")
        self.assertEqual(sent["products"][0]["category"], 7)
        self.assertEqual(sent["products"][0]["unit_id"], 1)
        self.assertEqual((c.contract_id, c.order_ref, c.webview_url), ("12454", "5511", "https://sign/1"))

    def test_read_timeout_means_sent_connect_error_means_not_sent(self):
        import requests

        with mock.patch("requests.post", side_effect=requests.ReadTimeout("slow")):
            with self.assertRaises(ProviderUnavailable) as cm:
                self.provider().create_contract(1, "6 Default", [], "x")
        self.assertTrue(cm.exception.sent)
        with mock.patch("requests.post", side_effect=requests.ConnectionError("down")):
            with self.assertRaises(ProviderUnavailable) as cm:
                self.provider().create_contract(1, "6 Default", [], "x")
        self.assertFalse(cm.exception.sent)

    def test_confirm_treats_already_activated_as_success_and_cancel_refusal_raises(self):
        ok = {"status": "success", "error": [], "data": {"client_act_pdf": "https://x/act.pdf"}, "response_code": 0}
        already = {"status": "error", "error": [{"text": "Shartnoma allaqachon tasdiqlangan!"}], "data": [], "response_code": 4010}
        with mock.patch("requests.post", return_value=self.resp(200, ok)):
            self.assertEqual(self.provider().confirm(1), "https://x/act.pdf")
        with mock.patch("requests.post", return_value=self.resp(400, already)):
            self.provider().confirm(1)  # 4010 = faol, xato emas
        refused = {"status": "success", "error": [], "data": [], "response_code": 4009}
        with mock.patch("requests.post", return_value=self.resp(200, refused)):
            with self.assertRaises(ProviderRefused):
                self.provider().cancel(5511)
