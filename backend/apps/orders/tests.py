from decimal import Decimal

from django.contrib.auth import get_user_model
from rest_framework.test import APIClient, APITestCase

from apps.companies.models import Company
from apps.custom_orders.models import AuditLogEntry
from apps.inventory.models import ManufacturedUnit, ProductMovement, ProductStock, Warehouse
from apps.products.models import Category, Product, Variant

from .models import Order, OrderItem

User = get_user_model()


def make_company_with_product():
    owner = User.objects.create_user(email="owner@shop.uz", password="pass12345", role=User.Role.COMPANY_OWNER)
    company = Company.objects.create(owner=owner, name="Shop", slug="shop")
    category = Category.objects.create(name_uz="Stullar", slug="stullar")
    product = Product.objects.create(
        company=company, category=category, name_uz="Stul", is_published=True
    )
    variant = Variant.objects.create(product=product, name="oddiy", base_price=Decimal("100000"))
    customer = User.objects.create_user(email="mijoz@test.uz", password="pass12345", role=User.Role.CUSTOMER)
    return owner, company, product, variant, customer


class OrderFlowTests(APITestCase):
    def setUp(self):
        self.owner, self.company, self.product, self.variant, self.customer = make_company_with_product()
        self.client = APIClient()

    def test_customer_creates_order_with_computed_total(self):
        self.client.force_authenticate(self.customer)
        resp = self.client.post(
            "/api/v1/orders/",
            {
                "phone": "+998900000000",
                "address": "Toshkent",
                "items": [
                    {"variant": str(self.variant.id), "width": "1", "height": "1", "depth": "1", "quantity": 2}
                ],
            },
            format="json",
        )
        self.assertEqual(resp.status_code, 201, resp.data)
        order = Order.objects.get(pk=resp.data["id"])
        self.assertEqual(order.total_price, Decimal("200000.00"))
        self.assertEqual(order.status, Order.Status.NEW)

    def _create_order(self):
        self.client.force_authenticate(self.customer)
        resp = self.client.post(
            "/api/v1/orders/",
            {
                "phone": "+998900000000",
                "address": "Toshkent",
                "items": [
                    {"variant": str(self.variant.id), "width": "1", "height": "1", "depth": "1", "quantity": 1}
                ],
            },
            format="json",
        )
        return Order.objects.get(pk=resp.data["id"])

    def test_customer_can_only_cancel_new_order(self):
        order = self._create_order()
        self.client.force_authenticate(self.customer)
        resp = self.client.post(f"/api/v1/orders/{order.id}/set_status/", {"status": "accepted"}, format="json")
        self.assertEqual(resp.status_code, 400)

        resp = self.client.post(f"/api/v1/orders/{order.id}/set_status/", {"status": "cancelled"}, format="json")
        self.assertEqual(resp.status_code, 200)

    def test_company_owner_follows_transition_graph(self):
        order = self._create_order()
        self.client.force_authenticate(self.owner)
        resp = self.client.post(f"/api/v1/orders/{order.id}/set_status/", {"status": "ready"}, format="json")
        self.assertEqual(resp.status_code, 400)

        resp = self.client.post(f"/api/v1/orders/{order.id}/set_status/", {"status": "accepted"}, format="json")
        self.assertEqual(resp.status_code, 200)

    def test_unverified_phone_cannot_create_order(self):
        """Google/Telegram orqali kirgan-u hali telefonini tasdiqlamagan
        foydalanuvchi (`phone_verified=False`) buyurtma bera olmasligi kerak."""
        self.customer.phone_verified = False
        self.customer.save(update_fields=["phone_verified"])
        self.client.force_authenticate(self.customer)
        resp = self.client.post(
            "/api/v1/orders/",
            {
                "phone": "+998900000000",
                "address": "Toshkent",
                "items": [
                    {"variant": str(self.variant.id), "width": "1", "height": "1", "depth": "1", "quantity": 1}
                ],
            },
            format="json",
        )
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(Order.objects.count(), 0)

    def test_stranger_cannot_touch_order(self):
        # Boshqa mijozning queryset'ida bu buyurtma umuman ko'rinmaydi, shuning
        # uchun 403 emas 404 qaytadi (mavjudligini ham tasdiqlamaydi).
        order = self._create_order()
        stranger = User.objects.create_user(email="stranger@test.uz", password="pass12345", role=User.Role.CUSTOMER)
        self.client.force_authenticate(stranger)
        resp = self.client.post(f"/api/v1/orders/{order.id}/set_status/", {"status": "cancelled"}, format="json")
        self.assertEqual(resp.status_code, 404)


class StockOrderFulfillmentTests(APITestCase):
    """"Market buyurtmasi berilishi ≠ ombordan chiqim" tamoyili — buyurtma
    yaratilishi hech qanday holatda ombor qoldig'iga tegmaydi, chiqim
    faqat firma `confirm_sold_from_stock` orqali aniq tasdiqlaganda
    yaratiladi (docs "Market buyurtmasi va ombor prinsipi")."""

    def setUp(self):
        self.owner, self.company, self.product, self.variant, self.customer = make_company_with_product()
        self.client = APIClient()
        self.warehouse = Warehouse.objects.create(
            company=self.company, name="Asosiy", kind=Warehouse.Kind.FINISHED_GOODS, address="Toshkent"
        )

    def _make_units(self, n):
        for _ in range(n):
            ManufacturedUnit.objects.create(
                product=self.product, variant=self.variant, warehouse=self.warehouse,
                material_cost=Decimal("10000"), labor_cost=Decimal("5000"),
            )
        ProductStock.objects.update_or_create(
            warehouse=self.warehouse, product=self.product, variant=self.variant,
            defaults={"quantity": Decimal(n)},
        )

    def _create_order(self, quantity=1):
        self.client.force_authenticate(self.customer)
        resp = self.client.post(
            "/api/v1/orders/",
            {
                "phone": "+998900000000",
                "address": "Toshkent",
                "items": [
                    {"variant": str(self.variant.id), "width": "1", "height": "1", "depth": "1", "quantity": quantity}
                ],
            },
            format="json",
        )
        return Order.objects.get(pk=resp.data["id"])

    def test_order_creation_never_touches_stock(self):
        self._make_units(5)
        self._create_order(quantity=1)
        self.assertEqual(
            ManufacturedUnit.objects.filter(status=ManufacturedUnit.Status.IN_STOCK).count(), 5
        )
        self.assertEqual(ProductMovement.objects.count(), 0)

    def test_confirm_sold_from_stock_deducts_and_links_units(self):
        self._make_units(5)
        order = self._create_order(quantity=2)
        self.client.force_authenticate(self.owner)
        resp = self.client.post(f"/api/v1/orders/{order.id}/confirm_sold_from_stock/", format="json")
        self.assertEqual(resp.status_code, 200, resp.data)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.READY)
        self.assertEqual(
            ManufacturedUnit.objects.filter(status=ManufacturedUnit.Status.SOLD, order=order).count(), 2
        )
        self.assertEqual(
            ManufacturedUnit.objects.filter(status=ManufacturedUnit.Status.IN_STOCK).count(), 3
        )
        movement = ProductMovement.objects.get()
        self.assertEqual(movement.source_order_id, order.id)
        self.assertEqual(movement.quantity, 2)
        self.assertEqual(movement.movement_type, ProductMovement.Type.OUT)
        stock = ProductStock.objects.get(warehouse=self.warehouse, product=self.product, variant=self.variant)
        self.assertEqual(stock.quantity, Decimal("3"))

    def test_confirm_sold_rejected_when_insufficient_stock(self):
        self._make_units(1)
        order = self._create_order(quantity=3)
        self.client.force_authenticate(self.owner)
        resp = self.client.post(f"/api/v1/orders/{order.id}/confirm_sold_from_stock/", format="json")
        self.assertEqual(resp.status_code, 400)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.NEW)
        self.assertEqual(
            ManufacturedUnit.objects.filter(status=ManufacturedUnit.Status.IN_STOCK).count(), 1
        )
        self.assertEqual(ProductMovement.objects.count(), 0)

    def test_customer_cannot_confirm_sold(self):
        self._make_units(5)
        order = self._create_order(quantity=1)
        self.client.force_authenticate(self.customer)
        resp = self.client.post(f"/api/v1/orders/{order.id}/confirm_sold_from_stock/", format="json")
        self.assertEqual(resp.status_code, 403)

    def test_stock_availability_endpoint_reports_per_item(self):
        self._make_units(1)
        order = self._create_order(quantity=3)
        self.client.force_authenticate(self.owner)
        resp = self.client.get(f"/api/v1/orders/{order.id}/stock_availability/")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data[0]["available"], 1)
        self.assertEqual(resp.data[0]["requested"], 3)
        self.assertFalse(resp.data[0]["sufficient"])


class FinanceSummaryTests(APITestCase):
    def setUp(self):
        self.owner, self.company, self.product, self.variant, self.customer = make_company_with_product()
        self.client = APIClient()

    def test_owner_sees_company_scope(self):
        self.client.force_authenticate(self.owner)
        resp = self.client.get("/api/v1/finance/summary/")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["scope"], "company")

    def test_platform_admin_sees_platform_scope(self):
        admin = User.objects.create_user(
            email="admin@test.uz", password="pass12345", role=User.Role.PLATFORM_ADMIN
        )
        self.client.force_authenticate(admin)
        resp = self.client.get("/api/v1/finance/summary/")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["scope"], "platform")
        self.assertIn("top_companies", resp.data)

    def test_non_company_customer_forbidden(self):
        self.client.force_authenticate(self.customer)
        resp = self.client.get("/api/v1/finance/summary/")
        self.assertEqual(resp.status_code, 403)


class CoordinatePrecisionTests(APITestCase):
    def test_gps_coordinates_with_many_decimals_are_rounded(self):
        from common.fields import CoordinateField

        f = CoordinateField()
        self.assertEqual(str(f.run_validation(41.31108123456)), "41.311081")
        self.assertEqual(str(f.run_validation("69.2405629999")), "69.240563")


class OrderResponseTimestampTests(APITestCase):
    def setUp(self):
        self.owner, self.company, self.product, self.variant, self.customer = make_company_with_product()
        self.order = Order.objects.create(company=self.company, customer=self.customer)

    def test_company_accept_sets_responded_at(self):
        self.client.force_authenticate(self.owner)
        resp = self.client.post(f"/api/v1/orders/{self.order.id}/set_status/", {"status": "accepted"}, format="json")
        self.assertEqual(resp.status_code, 200, resp.data)
        self.order.refresh_from_db()
        self.assertIsNotNone(self.order.responded_at)

    def test_customer_cancel_does_not_set_responded_at(self):
        self.client.force_authenticate(self.customer)
        resp = self.client.post(f"/api/v1/orders/{self.order.id}/set_status/", {"status": "cancelled"}, format="json")
        self.assertEqual(resp.status_code, 200, resp.data)
        self.order.refresh_from_db()
        self.assertIsNone(self.order.responded_at)


class RespondedAtFlowsTests(APITestCase):
    """responded_at barcha tegishli oqimlarda, faqat bir marta yoziladi."""

    def setUp(self):
        self.owner, self.company, self.product, self.variant, self.customer = make_company_with_product()
        self.warehouse = Warehouse.objects.create(
            company=self.company, name="Asosiy", kind=Warehouse.Kind.FINISHED_GOODS, address="Toshkent"
        )

    def _order(self, **kw):
        order = Order.objects.create(company=self.company, customer=self.customer, **kw)
        OrderItem.objects.create(
            order=order, product=self.product, variant=self.variant, product_name="Stul",
            width=1, height=1, depth=1, quantity=1, subtotal=Decimal("100000"),
        )
        return order

    def _units(self, n):
        for _ in range(n):
            ManufacturedUnit.objects.create(
                product=self.product, variant=self.variant, warehouse=self.warehouse,
                material_cost=Decimal("1"), labor_cost=Decimal("1"),
            )
        ProductStock.objects.update_or_create(
            warehouse=self.warehouse, product=self.product, variant=self.variant,
            defaults={"quantity": Decimal(n)},
        )

    def _set(self, user, order, status):
        self.client.force_authenticate(user)
        return self.client.post(f"/api/v1/orders/{order.id}/set_status/", {"status": status}, format="json")

    def test_company_reject_sets_responded_at(self):
        order = self._order()
        self.assertEqual(self._set(self.owner, order, "cancelled").status_code, 200)
        order.refresh_from_db()
        self.assertIsNotNone(order.responded_at)

    def test_sold_from_stock_on_new_sets_responded_at_and_ready(self):
        self._units(1)
        order = self._order()
        self.client.force_authenticate(self.owner)
        resp = self.client.post(f"/api/v1/orders/{order.id}/confirm_sold_from_stock/", format="json")
        self.assertEqual(resp.status_code, 200, resp.data)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.READY)
        self.assertIsNotNone(order.responded_at)
        self.assertEqual(ProductMovement.objects.count(), 1)
        self.assertTrue(
            AuditLogEntry.objects.filter(entity_id=order.id, action="sold_from_stock").exists()
        )

    def test_sold_from_stock_twice_does_not_deduct_twice(self):
        self._units(2)
        order = self._order()
        self.client.force_authenticate(self.owner)
        url = f"/api/v1/orders/{order.id}/confirm_sold_from_stock/"
        self.assertEqual(self.client.post(url, format="json").status_code, 200)
        self.assertEqual(self.client.post(url, format="json").status_code, 400)
        self.assertEqual(ManufacturedUnit.objects.filter(status=ManufacturedUnit.Status.SOLD).count(), 1)
        self.assertEqual(ProductMovement.objects.count(), 1)

    def test_sold_from_stock_insufficient_changes_nothing(self):
        self._units(0)
        order = self._order()
        self.client.force_authenticate(self.owner)
        resp = self.client.post(f"/api/v1/orders/{order.id}/confirm_sold_from_stock/", format="json")
        self.assertEqual(resp.status_code, 400)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.NEW)
        self.assertIsNone(order.responded_at)

    def test_responded_at_written_once_and_not_overwritten(self):
        order = self._order()
        self._set(self.owner, order, "accepted")
        order.refresh_from_db()
        first = order.responded_at
        self.assertIsNotNone(first)
        self._set(self.owner, order, "in_production")
        order.refresh_from_db()
        self.assertEqual(order.responded_at, first)

    def test_legacy_accepted_order_does_not_get_guessed_responded_at(self):
        order = self._order(status=Order.Status.ACCEPTED)  # responded_at yo'q (eski buyurtma)
        self._set(self.owner, order, "in_production")
        order.refresh_from_db()
        self.assertIsNone(order.responded_at)

    def test_plain_status_edit_cannot_bypass_stock_flow(self):
        order = self._order()
        for status in ("ready", "completed", "delivering", "in_production"):
            self.assertEqual(self._set(self.owner, order, status).status_code, 400, status)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.NEW)


class OrderServiceAreaTests(APITestCase):
    """Buyurtma yaratishda ham firma xizmat hududi backendda tekshiriladi."""

    def setUp(self):
        self.owner, self.company, self.product, self.variant, self.customer = make_company_with_product()
        # Andijon markazida, 30 km radius
        self.company.latitude = Decimal("40.782100")
        self.company.longitude = Decimal("72.344200")
        self.company.service_radius_km = 30
        self.company.service_mode = Company.ServiceMode.RADIUS
        self.company.save()
        self.client.force_authenticate(self.customer)

    def _post(self, **extra):
        body = {
            "items": [{"variant": str(self.variant.id), "width": "1", "height": "1", "depth": "1", "quantity": 1}],
        }
        body.update(extra)
        return self.client.post("/api/v1/orders/", body, format="json")

    def test_inside_radius_allowed(self):
        self.assertEqual(self._post(latitude=40.80, longitude=72.35).status_code, 201)

    def test_outside_radius_rejected(self):
        resp = self._post(latitude=41.3111, longitude=69.2797)  # Toshkent
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(Order.objects.count(), 0)

    def test_radius_company_without_location_rejected(self):
        self.assertEqual(self._post().status_code, 400)

    def test_pickup_skips_radius_check_and_is_saved(self):
        resp = self._post(latitude=41.3111, longitude=69.2797, pickup=True)
        self.assertEqual(resp.status_code, 201, resp.data)
        self.assertTrue(Order.objects.get(pk=resp.data["id"]).is_pickup)

    def test_unconfigured_company_open_to_all(self):
        self.company.service_radius_km = None
        self.company.save()
        self.assertEqual(self._post(latitude=41.3111, longitude=69.2797).status_code, 201)
        self.assertEqual(self._post().status_code, 201)

    def test_viloyat_mode(self):
        self.company.service_mode = Company.ServiceMode.VILOYAT
        self.company.viloyat = "andijon"
        self.company.save()
        self.assertEqual(self._post(latitude=40.80, longitude=72.35).status_code, 201)
        self.assertEqual(self._post(latitude=41.3111, longitude=69.2797).status_code, 400)
        # Chet eldagi nuqta viloyat rejimida rad etiladi (katalog qoidasi bilan bir xil)
        self.assertEqual(self._post(latitude=51.5, longitude=-0.12).status_code, 400)


class OrderItemDimensionBadgeSnapshotTests(APITestCase):
    """Buyurtmada xarid paytidagi PRO/AI belgisi muhrlanadi."""

    def test_badge_is_frozen_at_order_time(self):
        from apps.products.dimension_badge import confirm

        User = get_user_model()
        client = APIClient()
        owner = User.objects.create_user(email="own@t.uz", password="x", role=User.Role.COMPANY_OWNER)
        buyer = User.objects.create_user(email="buy@t.uz", password="x", role=User.Role.CUSTOMER, phone_verified=True)
        company = Company.objects.create(name="F", owner=owner)
        cat = Category.objects.create(name_uz="C")
        p = Product.objects.create(company=company, category=cat, name_uz="P", is_published=True)
        v = Variant.objects.create(product=p, name="V", base_price=1000, width=1, height=1, depth=1)
        confirm(v, owner)
        client.force_authenticate(buyer)
        r = client.post("/api/v1/orders/", {
            "items": [{"variant": str(v.id), "width": 1, "height": 1, "depth": 1, "quantity": 1}],
            "latitude": None, "longitude": None,
        }, format="json")
        self.assertIn(r.status_code, (200, 201), r.data)
        item = OrderItem.objects.get(order_id=r.data["id"])
        self.assertEqual(item.dimension_badge, "pro")
        v.width = 2
        v.save()  # tasdiq eskirdi
        item.refresh_from_db()
        self.assertEqual(item.dimension_badge, "pro")  # buyurtmada o'zgarmaydi
