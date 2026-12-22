from datetime import date, datetime, timedelta
from decimal import Decimal
from io import StringIO

from django.core.management import call_command
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.companies.models import Company
from apps.orders.models import Order, OrderItem
from apps.products.models import Category, Product, Variant
from apps.users.models import User

from . import services
from .models import MarketInvoice, TariffVersion

PERIOD = date(2026, 3, 1)


def at(day, hour=12, minute=0, second=0, month=3):
    return timezone.make_aware(datetime(2026, month, day, hour, minute, second))


class BillingBase(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user(email="b@t.uz", password="x", role=User.Role.COMPANY_OWNER)
        self.buyer = User.objects.create_user(email="c@t.uz", password="x", role=User.Role.CUSTOMER)
        self.company = Company.objects.create(name="F", owner=self.owner)
        cat = Category.objects.create(name_uz="C")
        self.product = Product.objects.create(company=self.company, category=cat, name_uz="P", is_published=True)
        Product.objects.filter(pk=self.product.pk).update(created_at=at(1, month=1))  # sinov tugagan
        self.variant = Variant.objects.create(product=self.product, name="V", base_price=1, width=1, height=1, depth=1)
        self.seq = 0

    def sale(self, amount, when, **kw):
        order = Order.objects.create(company=self.company, customer=self.buyer, status=Order.Status.COMPLETED, **kw)
        Order.objects.filter(pk=order.pk).update(completed_at=when)
        OrderItem.objects.create(order=order, product=self.product, variant=self.variant, product_name="P",
                                 width=1, height=1, depth=1, quantity=1, subtotal=Decimal(amount))
        order.refresh_from_db()
        return order

    def total_for(self, amount, period=PERIOD):
        MarketInvoice.objects.all().delete()
        Order.objects.all().delete()
        if amount:
            self.sale(amount, at(10))
        return services.compute(self.company, period)


class TierBoundaryTests(BillingBase):
    def test_boundaries(self):
        cases = [(0, 50_000), (1_000_000, 50_000), (1_000_001, 80_000), (2_000_000, 80_000), (2_000_001, 110_000),
                 (3_000_000, 110_000), (3_000_001, 150_000), (5_000_000, 150_000), (5_000_001, 250_000),
                 (10_000_000, 250_000), (10_000_001, 400_000), (20_000_000, 400_000), (20_000_001, 550_000),
                 (30_000_000, 550_000), (30_000_001, 750_000), (50_000_000, 750_000), (50_000_001, 1_200_000),
                 (100_000_000, 1_200_000), (100_000_001, 2_000_000), (200_000_000, 2_000_000),
                 (200_000_001, 4_000_000), (500_000_000, 4_000_000), (500_000_001, 6_000_000), (1_000_000_000, 6_000_000)]
        for amount, fee in cases:
            r = self.total_for(amount)
            self.assertEqual(r["total"], fee, f"{amount}")
            self.assertEqual(r["min_part"], 50_000)

    def test_over_one_billion_needs_tariff(self):
        r = self.total_for(1_000_000_001)
        self.assertEqual(r["status"], MarketInvoice.Status.NEEDS_TARIFF)
        self.assertEqual(r["total"], 0)


class RulesTests(BillingBase):
    def test_full_month_without_sales_is_min_fee_when_listed(self):
        self.assertEqual(self.total_for(0)["total"], 50_000)

    def test_no_listing_no_sales_is_zero(self):
        Product.objects.update(is_published=False)
        r = self.total_for(0)
        self.assertEqual(r["total"], 0)
        self.assertEqual(r["status"], MarketInvoice.Status.ZERO)

    def test_trial_month_is_free(self):
        # e'lon 10-martda, sinov 30 kun: mart oxirigacha davom etadi
        Product.objects.filter(pk=self.product.pk).update(created_at=at(10))
        self.sale(10_000_000, at(15))
        r = services.compute(self.company, PERIOD)
        self.assertEqual(r["status"], MarketInvoice.Status.TRIAL)
        self.assertEqual(r["total"], 0)
        self.assertEqual(r["turnover"], 10_000_000)  # hisobotda ko'rinadi

    def test_partial_month_proportional_min_and_full_extra(self):
        # sinov 20-martda tugaydi: 20..31 = 12 kun, mart 31 kun; sotuv 1.6 mln (20-mart keyin)
        Product.objects.filter(pk=self.product.pk).update(created_at=at(18, month=2))
        v = TariffVersion.objects.first()
        trial_end = at(18, month=2) + timedelta(days=v.trial_days)
        day = timezone.localtime(trial_end).date()
        self.sale(1_600_000, trial_end + timedelta(hours=1))
        self.sale(5_000_000, trial_end - timedelta(days=3))  # sinov davri: o'tmaydi
        r = services.compute(self.company, date(2026, 3, 1))
        days = (date(2026, 3, 31) - day).days + 1
        expected_min = int((Decimal(50_000) * days / 31).quantize(Decimal("1"), rounding="ROUND_HALF_UP"))
        self.assertTrue(r["is_partial"])
        self.assertEqual(r["turnover"], 1_600_000)
        self.assertEqual(r["min_part"], expected_min)
        self.assertEqual(r["extra_part"], 30_000)

    def test_month_edges_tashkent_time(self):
        self.sale(500_000, at(31, 23, 59, 59))
        self.sale(700_000, at(1, 0, 0, 0, month=4))  # aprelga
        r = services.compute(self.company, PERIOD)
        self.assertEqual(r["turnover"], 500_000)
        self.assertEqual(services.compute(self.company, date(2026, 4, 1))["turnover"], 700_000)

    def test_installment_counts_agreed_price_once_not_markup(self):
        o = self.sale(7_000_000, at(8), sale_type="vida_resale", customer_total=Decimal("8_400_000".replace("_", "")))
        self.sale(3_000_000, at(9))
        r = services.compute(self.company, PERIOD)
        self.assertEqual(r["turnover"], 10_000_000)
        self.assertEqual(r["total"], 250_000)
        self.assertIsNotNone(o)

    def test_unfinished_orders_do_not_count(self):
        order = self.sale(9_000_000, at(7))
        Order.objects.filter(pk=order.pk).update(status=Order.Status.DELIVERING)
        self.assertEqual(services.compute(self.company, PERIOD)["turnover"], 0)


class CloseAndReturnTests(BillingBase):
    def test_close_is_idempotent(self):
        self.sale(3_000_000, at(5))
        inv, created = services.close_period(self.company, PERIOD)
        self.assertTrue(created)
        self.assertEqual(inv.total, 110_000)
        inv2, created2 = services.close_period(self.company, PERIOD)
        self.assertFalse(created2)
        self.assertEqual(MarketInvoice.objects.filter(company=self.company, period=PERIOD).count(), 1)

    def test_command_creates_invoice_for_month(self):
        self.sale(2_500_000, at(5))
        out = StringIO()
        call_command("close_market_billing", month="2026-03", stdout=out)
        call_command("close_market_billing", month="2026-03", stdout=out)
        self.assertEqual(MarketInvoice.objects.filter(company=self.company, period=PERIOD).count(), 1)

    def test_return_after_close_creates_credit_and_keeps_old_invoice(self):
        order = self.sale(11_000_000, at(5))
        inv, _ = services.close_period(self.company, PERIOD)
        self.assertEqual(inv.total, 400_000)
        services.add_return(self.company, order, 2_000_000, "qaytdi")
        inv.refresh_from_db()
        self.assertEqual(inv.total, 400_000)  # eski hisob o'zgarmaydi
        self.assertEqual(services.balance(self.company), 150_000)  # 400k -> 250k

    def test_return_cannot_exceed_sale_or_repeat(self):
        order = self.sale(1_000_000, at(5))
        with self.assertRaises(ValueError):
            services.add_return(self.company, order, 1_000_001, "x")
        services.add_return(self.company, order, 600_000, "x", external_id="r1")
        with self.assertRaises(ValueError):
            services.add_return(self.company, order, 100_000, "x", external_id="r1")
        with self.assertRaises(ValueError):
            services.add_return(self.company, order, 500_000, "x")  # jami qolgandan oshadi


class ApiTests(BillingBase):
    def test_owner_sees_own_estimate_and_others_denied(self):
        self.sale(8_400_000, timezone.now())
        self.client.force_authenticate(self.owner)
        r = self.client.get("/api/v1/market/billing/current/")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["net_sales_uzs"], 8_400_000)
        self.assertEqual(r.data["estimated_fee_uzs"], 250_000)
        self.assertEqual(r.data["next_difference_uzs"], 150_000)
        self.client.force_authenticate(self.buyer)
        self.assertEqual(self.client.get("/api/v1/market/billing/current/").status_code, 403)

    def test_invoice_of_other_company_hidden(self):
        inv, _ = services.close_period(self.company, PERIOD)
        other_owner = User.objects.create_user(email="o@t.uz", password="x", role=User.Role.COMPANY_OWNER)
        Company.objects.create(name="O", owner=other_owner)
        self.client.force_authenticate(other_owner)
        self.assertEqual(self.client.get(f"/api/v1/market/billing/invoices/{inv.id}/").status_code, 403)

    def test_tariff_version_validation_admin_only(self):
        admin = User.objects.create_user(email="a@t.uz", password="x", role=User.Role.PLATFORM_ADMIN)
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.get("/api/v1/admin/market/tariff-versions/").status_code, 403)
        self.client.force_authenticate(admin)
        bad = {"effective_from": "2035-01-01", "tiers": [{"upper_limit": 100, "total_fee": 60000}, {"upper_limit": 50, "total_fee": 70000}]}
        self.assertEqual(self.client.post("/api/v1/admin/market/tariff-versions/", bad, format="json").status_code, 400)
        past = {"effective_from": "2020-01-01", "tiers": [{"upper_limit": 100, "total_fee": 60000}]}
        self.assertEqual(self.client.post("/api/v1/admin/market/tariff-versions/", past, format="json").status_code, 400)
        ok = {"effective_from": "2035-01-01", "tiers": [{"upper_limit": 100, "total_fee": 60000}, {"upper_limit": 200, "total_fee": 70000}]}
        self.assertEqual(self.client.post("/api/v1/admin/market/tariff-versions/", ok, format="json").status_code, 201)


from django.test import override_settings  # noqa: E402

from . import payments  # noqa: E402
from .models import MarketPayment  # noqa: E402

CLICK = dict(CLICK_SERVICE_ID="77", CLICK_MERCHANT_ID="55", CLICK_SECRET_KEY="test-secret", CLICK_RETURN_URL="https://vidamarket.uz/billing")


def _prep(invoice, amount, trans=1001, **over):
    d = {"click_trans_id": str(trans), "service_id": "77", "click_paydoc_id": "9", "merchant_trans_id": str(invoice.id),
         "amount": str(amount), "action": "0", "error": "0", "error_note": "Success", "sign_time": "2026-04-02 10:00:00"}
    d.update(over)
    d["sign_string"] = payments.sign(d["click_trans_id"], d["service_id"], "test-secret", d["merchant_trans_id"], d["amount"], d["action"], d["sign_time"])
    return d


def _comp(invoice, amount, prepare_id, trans=1001, **over):
    d = {"click_trans_id": str(trans), "service_id": "77", "click_paydoc_id": "9", "merchant_trans_id": str(invoice.id),
         "merchant_prepare_id": str(prepare_id), "amount": str(amount), "action": "1", "error": "0", "error_note": "Success",
         "sign_time": "2026-04-02 10:00:05"}
    d.update(over)
    d["sign_string"] = payments.sign(d["click_trans_id"], d["service_id"], "test-secret", d["merchant_trans_id"], d["merchant_prepare_id"], d["amount"], d["action"], d["sign_time"])
    return d


@override_settings(**CLICK)
class ClickPaymentTests(BillingBase):
    def setUp(self):
        super().setUp()
        self.sale(3_000_000, at(5))
        self.invoice, _ = services.close_period(self.company, PERIOD)  # 110 000
        self.url = "/api/v1/payments/click/"

    def post(self, data):
        return self.client.post(self.url, data, format="multipart").json()

    def test_prepare_complete_happy_path(self):
        r = self.post(_prep(self.invoice, "110000.00"))
        self.assertEqual(r["error"], 0, r)
        pid = r["merchant_prepare_id"]
        c = self.post(_comp(self.invoice, "110000.00", pid))
        self.assertEqual(c["error"], 0, c)
        self.invoice.refresh_from_db()
        self.assertIsNotNone(self.invoice.paid_at)
        self.assertEqual(payments.due_amount(self.invoice), 0)
        # qayta Complete: allaqachon to'langan
        self.assertEqual(self.post(_comp(self.invoice, "110000.00", pid))["error"], -4)

    def test_bad_signature_and_service(self):
        d = _prep(self.invoice, "110000.00")
        d["sign_string"] = "0" * 32
        self.assertEqual(self.post(d)["error"], -1)
        self.assertEqual(self.post(_prep(self.invoice, "110000.00", service_id="1"))["error"], -8)

    def test_wrong_amount_and_unknown_order(self):
        self.assertEqual(self.post(_prep(self.invoice, "109999.00"))["error"], -2)
        other = MarketInvoice(id="00000000-0000-0000-0000-000000000001")
        self.assertEqual(self.post(_prep(other, "110000.00"))["error"], -5)
        bad = _prep(self.invoice, "110000.00", merchant_trans_id="not-a-uuid")
        bad["sign_string"] = payments.sign(bad["click_trans_id"], bad["service_id"], "test-secret", "not-a-uuid", bad["amount"], bad["action"], bad["sign_time"])
        self.assertEqual(self.post(bad)["error"], -5)

    def test_prepare_is_idempotent(self):
        a = self.post(_prep(self.invoice, "110000.00"))
        b = self.post(_prep(self.invoice, "110000.00"))
        self.assertEqual(a["merchant_prepare_id"], b["merchant_prepare_id"])
        self.assertEqual(MarketPayment.objects.count(), 1)

    def test_complete_unknown_prepare_and_amount_mismatch(self):
        self.assertEqual(self.post(_comp(self.invoice, "110000.00", 999))["error"], -6)
        pid = self.post(_prep(self.invoice, "110000.00"))["merchant_prepare_id"]
        self.assertEqual(self.post(_comp(self.invoice, "50000.00", pid))["error"], -2)
        self.invoice.refresh_from_db()
        self.assertIsNone(self.invoice.paid_at)

    def test_click_error_cancels_then_complete_returns_minus_nine(self):
        pid = self.post(_prep(self.invoice, "110000.00"))["merchant_prepare_id"]
        self.assertEqual(self.post(_comp(self.invoice, "110000.00", pid, error="-5017"))["error"], -9)
        self.assertEqual(self.post(_comp(self.invoice, "110000.00", pid))["error"], -9)
        self.invoice.refresh_from_db()
        self.assertIsNone(self.invoice.paid_at)

    def test_paid_invoice_cannot_be_paid_again(self):
        pid = self.post(_prep(self.invoice, "110000.00"))["merchant_prepare_id"]
        self.post(_comp(self.invoice, "110000.00", pid))
        self.assertEqual(self.post(_prep(self.invoice, "110000.00", trans=2002))["error"], -4)

    def test_credit_reduces_due_amount(self):
        from .models import MarketAdjustment, MarketCredit

        adj = MarketAdjustment.objects.create(company=self.company, sale_period=PERIOD, amount=1, reason="x")
        MarketCredit.objects.create(company=self.company, invoice=self.invoice, adjustment=adj, amount=30_000, reason="x")
        self.assertEqual(payments.due_amount(self.invoice), 80_000)
        self.assertEqual(self.post(_prep(self.invoice, "110000.00"))["error"], -2)
        self.assertEqual(self.post(_prep(self.invoice, "80000.00"))["error"], 0)

    def test_payment_link_for_owner_only_and_server_amount(self):
        self.client.force_authenticate(self.owner)
        r = self.client.post(f"/api/v1/market/billing/invoices/{self.invoice.id}/payments/", {"amount": 1}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["amount"], 110_000)  # klient yuborgan 1 e'tiborga olinmaydi
        self.assertIn("service_id=77", r.data["payment_url"])
        self.assertIn("amount=110000.00", r.data["payment_url"])
        self.assertIn(f"transaction_param={self.invoice.id}", r.data["payment_url"])
        self.assertNotIn("test-secret", r.data["payment_url"])
        self.client.force_authenticate(self.buyer)
        self.assertEqual(self.client.post(f"/api/v1/market/billing/invoices/{self.invoice.id}/payments/").status_code, 403)

    def test_not_configured_is_safe(self):
        with override_settings(CLICK_SECRET_KEY=""):
            self.assertEqual(self.post(_prep(self.invoice, "110000.00"))["error"], -8)
            self.client.force_authenticate(self.owner)
            self.assertEqual(self.client.post(f"/api/v1/market/billing/invoices/{self.invoice.id}/payments/").status_code, 503)


class SummaryApiTests(BillingBase):
    def get(self, period=None):
        self.client.force_authenticate(self.owner)
        url = "/api/v1/market/billing/current/" + (f"?period={period}" if period else "")
        return self.client.get(url)

    def test_current_summary_fields_8_4m(self):
        self.sale(8_400_000, timezone.now())
        d = self.get().data
        self.assertEqual(d["net_sales_uzs"], 8_400_000)
        self.assertEqual(d["estimated_fee_uzs"], 250_000)
        self.assertEqual(d["current_tier_max_uzs"], 10_000_000)
        self.assertEqual(d["next_tier_start_uzs"], 10_000_001)
        self.assertEqual(d["next_fee_uzs"], 400_000)
        self.assertEqual(d["next_difference_uzs"], 150_000)
        self.assertEqual(d["until_next_uzs"], 1_600_000)
        self.assertEqual(d["mode"], "simulation")
        self.assertEqual(d["period_status"], "open")
        self.assertFalse(d["can_pay"])
        self.assertEqual(len(d["tiers"]), 12)

    def test_zero_sales_minimum_and_no_debt(self):
        d = self.get().data
        self.assertEqual(d["estimated_fee_uzs"], 50_000)
        self.assertEqual(d["next_fee_uzs"], 80_000)
        self.assertIsNone(d["amount_due_uzs"])  # noma'lum 0 ga aylantirilmaydi

    def test_closed_period_uses_invoice_and_future_rejected(self):
        self.sale(3_000_000, at(5))
        services.close_period(self.company, PERIOD)
        d = self.get("2026-03").data
        self.assertEqual(d["period_status"], "closed")
        self.assertEqual(d["estimated_fee_uzs"], 110_000)
        self.assertEqual(d["amount_due_uzs"], 110_000)
        self.assertEqual(self.get("2999-01").status_code, 400)
        self.assertEqual(self.get("bad").status_code, 400)

    def test_top_tier_has_no_fake_next(self):
        self.sale(600_000_000, timezone.now())
        d = self.get().data
        self.assertTrue(d["max_tier_reached"])
        self.assertIsNone(d["next_fee_uzs"])


@override_settings(**CLICK)
class TestInvoiceTests(BillingBase):
    url = "/api/v1/admin/market/test-invoices/"

    def setUp(self):
        super().setUp()
        self.admin = User.objects.create_user(email="adm@t.uz", password="x", role=User.Role.PLATFORM_ADMIN)

    def create(self, amount=5000, **kw):
        self.client.force_authenticate(self.admin)
        return self.client.post(self.url, {"company": self.company.slug, "amount": amount, **kw}, format="json")

    def test_admin_only(self):
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertEqual(self.client.post(self.url, {"company": self.company.slug, "amount": 5000}, format="json").status_code, 403)
        self.assertEqual(self.create().status_code, 201)

    def test_amount_bounds_and_unknown_company(self):
        self.assertEqual(self.create(999).status_code, 400)
        self.assertEqual(self.create(5_000_001).status_code, 400)
        self.assertEqual(self.create("abc").status_code, 400)
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.post(self.url, {"company": "yo'q", "amount": 5000}, format="json").status_code, 400)

    def test_does_not_touch_real_month_invoice_or_turnover(self):
        self.sale(3_000_000, at(5))
        self.create(5000)
        inv, created = services.close_period(self.company, PERIOD)
        self.assertTrue(created)
        self.assertFalse(inv.is_test)
        self.assertEqual(inv.total, 110_000)
        self.assertEqual(MarketInvoice.objects.filter(company=self.company, is_test=True).count(), 1)
        # real hisob qayta yopilsa dublikat yo'q, sinov hisoblar soni ham ko'paymaydi
        self.assertFalse(services.close_period(self.company, PERIOD)[1])

    def test_several_test_invoices_allowed(self):
        self.create(5000)
        self.create(7000)
        self.assertEqual(MarketInvoice.objects.filter(is_test=True).count(), 2)

    def test_firm_pays_test_invoice_through_click(self):
        inv_id = self.create(5000).data["id"]
        self.client.force_authenticate(self.owner)
        lst = self.client.get("/api/v1/market/billing/invoices/").data
        row = next(i for i in lst if i["id"] == inv_id)
        self.assertTrue(row["is_test"])
        self.assertEqual(row["due_amount"], 5000)
        link = self.client.post(f"/api/v1/market/billing/invoices/{inv_id}/payments/", {}, format="json")
        self.assertEqual(link.status_code, 200, link.data)
        self.assertIn("amount=5000.00", link.data["payment_url"])
        invoice = MarketInvoice.objects.get(pk=inv_id)
        self.client.force_authenticate(None)
        prep = self.client.post("/api/v1/payments/click/", _prep(invoice, "5000.00"), format="multipart").json()
        self.assertEqual(prep["error"], 0, prep)
        comp = self.client.post("/api/v1/payments/click/", _comp(invoice, "5000.00", prep["merchant_prepare_id"]), format="multipart").json()
        self.assertEqual(comp["error"], 0, comp)
        invoice.refresh_from_db()
        self.assertIsNotNone(invoice.paid_at)
        self.client.force_authenticate(self.admin)
        rows = self.client.get(self.url).data["items"]
        self.assertEqual(rows[0]["payments"][0]["status"], "paid")
        self.assertEqual(rows[0]["due_amount"], 0)

    def test_delete_only_unpaid_without_attempts(self):
        a = self.create(5000).data["id"]
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.delete(f"{self.url}?id={a}").status_code, 204)
        b = self.create(5000).data["id"]
        invoice = MarketInvoice.objects.get(pk=b)
        self.client.post("/api/v1/payments/click/", _prep(invoice, "5000.00", trans=777), format="multipart")
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.delete(f"{self.url}?id={b}").status_code, 400)


@override_settings(**CLICK)
class ClickCallbackReachabilityTests(BillingBase):
    def test_get_ping_and_urlencoded_post_without_app_headers(self):
        r = self.client.get("/api/v1/payments/click/")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["ok"])
        # Click aynan application/x-www-form-urlencoded yuboradi, hech qanday mobil/versiya headerisiz
        self.sale(3_000_000, at(5))
        inv, _ = services.close_period(self.company, PERIOD)
        from urllib.parse import urlencode

        r = self.client.post("/api/v1/payments/click/", urlencode(_prep(inv, "110000.00")), content_type="application/x-www-form-urlencoded")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["error"], 0, r.json())
