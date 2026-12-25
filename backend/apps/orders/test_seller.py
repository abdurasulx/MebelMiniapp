from decimal import Decimal

from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from apps.companies.models import Company, Employee
from apps.notifications.models import Notification, NotificationType
from apps.products.models import Category, Product, Variant

from .models import Order

User = get_user_model()


class SellerOrderTests(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user(email="o@s.uz", password="x12345678", role=User.Role.COMPANY_OWNER)
        self.company = Company.objects.create(owner=self.owner, name="Shop", slug="shop-s")
        self.other_owner = User.objects.create_user(email="o2@s.uz", password="x12345678", role=User.Role.COMPANY_OWNER)
        self.other_company = Company.objects.create(owner=self.other_owner, name="Boshqa", slug="boshqa-s")
        cat = Category.objects.create(name_uz="Stullar", slug="stullar-s")
        self.product = Product.objects.create(company=self.company, category=cat, name_uz="Stul", is_published=True)
        self.variant = Variant.objects.create(product=self.product, name="oddiy", base_price=Decimal("100000"))
        self.other_product = Product.objects.create(company=self.other_company, category=cat, name_uz="Divan", is_published=True)
        self.other_variant = Variant.objects.create(product=self.other_product, name="x", base_price=Decimal("50000"))
        self.seller_user = User.objects.create_user(email="s@s.uz", password="x12345678", role=User.Role.EMPLOYEE)
        self.seller = Employee.objects.create(company=self.company, user=self.seller_user, positions=["sotuvchi"])
        self.customer = User.objects.create_user(
            email="c@s.uz", password="x12345678", role=User.Role.CUSTOMER, phone="+998901234567", phone_verified=True
        )
        self.client.force_authenticate(self.seller_user)

    def _body(self, variant=None, **extra):
        body = {
            "customer_phone": "90 123 45 67",
            "items": [{"variant": str((variant or self.variant).id), "width": "1", "height": "1", "depth": "1", "quantity": 1}],
        }
        body.update(extra)
        return body

    def test_non_seller_forbidden(self):
        self.client.force_authenticate(self.customer)
        self.assertEqual(self.client.get("/api/v1/seller/catalog/").status_code, 403)
        self.assertEqual(self.client.post("/api/v1/seller/orders/", self._body(), format="json").status_code, 403)

    def test_catalog_lists_all_firms_without_internal_data(self):
        resp = self.client.get("/api/v1/seller/catalog/")
        self.assertEqual(resp.status_code, 200)
        names = {p["name"] for p in resp.data}
        self.assertEqual(names, {"Stul", "Divan"})
        self.assertNotIn("cost", str(resp.data).lower())

    def test_catalog_variants_have_unit_price_and_stock_filter(self):
        self.variant.width, self.variant.height, self.variant.depth = Decimal("0.5"), Decimal("2"), Decimal("1")
        self.variant.save()
        resp = self.client.get("/api/v1/seller/catalog/")
        stul = next(p for p in resp.data if p["name"] == "Stul")
        # narx(m³) 100000 x 0.5 x 2 x 1
        self.assertEqual(Decimal(stul["variants"][0]["unit_price"]), Decimal("100000"))
        self.assertEqual(stul["in_stock_total"], 0)
        # omborda borlari filtri: ombor bo'sh -> ro'yxat bo'sh
        self.assertEqual(self.client.get("/api/v1/seller/catalog/?in_stock=1").data, [])

    def test_seller_creates_order_for_verified_customer(self):
        resp = self.client.post("/api/v1/seller/orders/", self._body(), format="json")
        self.assertEqual(resp.status_code, 201, resp.data)
        order = Order.objects.get(pk=resp.data["id"])
        self.assertEqual(order.customer_id, self.customer.id)
        self.assertEqual(order.source, Order.Source.SELLER)
        self.assertEqual(order.created_by_id, self.seller_user.id)
        self.assertFalse(order.customer_confirmed)
        self.assertEqual(order.status, Order.Status.NEW)
        self.assertEqual(order.sold_by_id, self.seller.id)
        self.assertTrue(
            Notification.objects.filter(
                recipient=self.customer, notif_type=NotificationType.ORDER_NEEDS_CONFIRMATION
            ).exists()
        )

    def test_other_company_order_does_not_credit_commission(self):
        resp = self.client.post("/api/v1/seller/orders/", self._body(self.other_variant), format="json")
        self.assertEqual(resp.status_code, 201, resp.data)
        self.assertIsNone(Order.objects.get(pk=resp.data["id"]).sold_by_id)

    def test_unverified_or_unknown_customer_rejected(self):
        self.customer.phone_verified = False
        self.customer.save()
        self.assertEqual(self.client.post("/api/v1/seller/orders/", self._body(), format="json").status_code, 400)
        self.assertEqual(
            self.client.post("/api/v1/seller/orders/", self._body(customer_phone="+998900000000"), format="json").status_code, 400
        )
        self.assertEqual(Order.objects.count(), 0)

    def test_mixed_firms_rejected(self):
        body = self._body()
        body["items"].append({"variant": str(self.other_variant.id), "width": "1", "height": "1", "depth": "1", "quantity": 1})
        self.assertEqual(self.client.post("/api/v1/seller/orders/", body, format="json").status_code, 400)

    def test_firm_cannot_accept_before_customer_confirms(self):
        order = Order.objects.get(pk=self.client.post("/api/v1/seller/orders/", self._body(), format="json").data["id"])
        self.client.force_authenticate(self.owner)
        url = f"/api/v1/orders/{order.id}/set_status/"
        self.assertEqual(self.client.post(url, {"status": "accepted"}, format="json").status_code, 400)
        self.client.force_authenticate(self.customer)
        self.assertEqual(
            self.client.post(f"/api/v1/orders/{order.id}/confirm/", {"latitude": 40.78, "longitude": 72.34}, format="json").status_code, 200
        )
        order.refresh_from_db()
        self.assertEqual(float(order.latitude), 40.78)
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.post(url, {"status": "accepted"}, format="json").status_code, 200)

    def test_confirm_needs_location_for_delivery_and_checks_service_area(self):
        self.company.latitude, self.company.longitude, self.company.service_radius_km = Decimal("40.782100"), Decimal("72.344200"), 30
        self.company.save()
        order = Order.objects.get(pk=self.client.post("/api/v1/seller/orders/", self._body(), format="json").data["id"])
        self.client.force_authenticate(self.customer)
        url = f"/api/v1/orders/{order.id}/confirm/"
        self.assertEqual(self.client.post(url, {}, format="json").status_code, 400)  # manzil yo'q
        far = self.client.post(url, {"latitude": 41.3111, "longitude": 69.2797}, format="json")
        self.assertEqual(far.status_code, 400)  # hududdan tashqarida
        ok = self.client.post(url, {"pickup": True}, format="json")  # olib ketish — cheklov yo'q
        self.assertEqual(ok.status_code, 200)

    def test_only_the_customer_can_confirm(self):
        order = Order.objects.get(pk=self.client.post("/api/v1/seller/orders/", self._body(), format="json").data["id"])
        self.client.force_authenticate(self.seller_user)
        self.assertIn(self.client.post(f"/api/v1/orders/{order.id}/confirm/").status_code, (403, 404))
        order.refresh_from_db()
        self.assertFalse(order.customer_confirmed)

    def test_seller_orders_list_is_own_only(self):
        self.client.post("/api/v1/seller/orders/", self._body(), format="json")
        resp = self.client.get("/api/v1/seller/orders/")
        self.assertEqual(len(resp.data), 1)

    def test_seller_cannot_deduct_stock_or_set_status(self):
        order = Order.objects.get(pk=self.client.post("/api/v1/seller/orders/", self._body(), format="json").data["id"])
        r1 = self.client.post(f"/api/v1/orders/{order.id}/confirm_sold_from_stock/")
        self.assertIn(r1.status_code, (403, 404))
        r2 = self.client.post(f"/api/v1/orders/{order.id}/set_status/", {"status": "accepted"}, format="json")
        self.assertIn(r2.status_code, (403, 404))
