from decimal import Decimal

from asgiref.sync import async_to_sync

from django.contrib.auth import get_user_model
from django.test import TransactionTestCase
from rest_framework.test import APITestCase

from apps.companies.models import Company, Employee
from apps.orders.models import Order

from .models import Delivery

User = get_user_model()


class DeliveryFlowTests(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user(email="o@d.uz", password="x12345678", role=User.Role.COMPANY_OWNER)
        self.company = Company.objects.create(owner=self.owner, name="Shop", slug="shop-d")
        self.cu = User.objects.create_user(email="k1@d.uz", password="x12345678", role=User.Role.EMPLOYEE)
        self.cu2 = User.objects.create_user(email="k2@d.uz", password="x12345678", role=User.Role.EMPLOYEE)
        self.courier = Employee.objects.create(company=self.company, user=self.cu, positions=["haydovchi"])
        self.courier2 = Employee.objects.create(company=self.company, user=self.cu2, positions=["haydovchi"])
        self.customer = User.objects.create_user(email="m@d.uz", password="x12345678", role=User.Role.CUSTOMER)
        self.order = Order.objects.create(
            company=self.company, customer=self.customer, status=Order.Status.IN_PRODUCTION,
            latitude=Decimal("40.78"), longitude=Decimal("72.34"), phone="+998901112233",
        )

    def _ready(self, order=None):
        order = order or self.order
        self.client.force_authenticate(self.owner)
        resp = self.client.post(f"/api/v1/orders/{order.id}/set_status/", {"status": "ready"}, format="json")
        self.assertEqual(resp.status_code, 200, resp.data)
        return Delivery.objects.get(order=order)

    def _act(self, user, delivery, action, **body):
        self.client.force_authenticate(user)
        return self.client.post(f"/api/v1/deliveries/{delivery.id}/{action}/", body, format="json")

    def _assign(self, delivery, courier=None, **extra):
        self.client.force_authenticate(self.owner)
        return self.client.post(
            f"/api/v1/deliveries/{delivery.id}/assign/",
            {"courier": str((courier or self.courier).id), **extra}, format="json",
        )

    def test_ready_creates_single_unassigned_delivery(self):
        d = self._ready()
        self.assertEqual(d.status, Delivery.Status.UNASSIGNED)
        from .services import ensure_delivery_for_order

        ensure_delivery_for_order(self.order)
        self.assertEqual(Delivery.objects.filter(order=self.order).count(), 1)

    def test_pickup_order_gets_no_delivery(self):
        self.order.is_pickup = True
        self.order.save()
        self.client.force_authenticate(self.owner)
        self.client.post(f"/api/v1/orders/{self.order.id}/set_status/", {"status": "ready"}, format="json")
        self.assertEqual(Delivery.objects.count(), 0)

    def test_full_happy_path_completes_order(self):
        d = self._ready()
        self.assertEqual(self._assign(d).status_code, 200)
        for act in ("accept", "pickup", "depart"):
            self.assertEqual(self._act(self.cu, d, act).status_code, 200, act)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.DELIVERING)
        self.assertEqual(self._act(self.cu, d, "arrive").status_code, 200)
        self.assertEqual(self._act(self.cu, d, "deliver").status_code, 200)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.COMPLETED)
        d.refresh_from_db()
        self.assertEqual(d.status, Delivery.Status.DELIVERED)
        self.assertGreaterEqual(d.events.count(), 6)

    def test_cannot_skip_steps(self):
        d = self._ready()
        self._assign(d)
        self.assertEqual(self._act(self.cu, d, "pickup").status_code, 400)
        self.assertEqual(self._act(self.cu, d, "deliver").status_code, 400)

    def test_courier_sees_only_own_deliveries(self):
        d = self._ready()
        self._assign(d)
        self.client.force_authenticate(self.cu2)
        data = self.client.get("/api/v1/deliveries/").data
        self.assertEqual(data["results"] if isinstance(data, dict) else data, [])
        self.assertEqual(self.client.get(f"/api/v1/deliveries/{d.id}/").status_code, 404)
        self.assertEqual(self._act(self.cu2, d, "accept").status_code, 404)

    def test_reassigned_courier_loses_access(self):
        d = self._ready()
        self._assign(d)
        self._assign(d, self.courier2)
        self.client.force_authenticate(self.cu)
        self.assertEqual(self.client.get(f"/api/v1/deliveries/{d.id}/").status_code, 404)

    def test_assign_requires_haydovchi_position(self):
        d = self._ready()
        self.courier.positions = ["usta"]
        self.courier.save()
        self.assertEqual(self._assign(d).status_code, 400)

    def test_reassign_after_pickup_needs_handover_note(self):
        d = self._ready()
        self._assign(d)
        self._act(self.cu, d, "accept")
        self._act(self.cu, d, "pickup")
        self.assertEqual(self._assign(d, self.courier2).status_code, 400)
        self.assertEqual(self._assign(d, self.courier2, handover_note="Yuk Alisherga berildi").status_code, 200)
        d.refresh_from_db()
        self.assertEqual(d.status, Delivery.Status.PICKED_UP)
        self.assertEqual(d.courier_id, self.courier2.id)

    def test_decline_returns_to_unassigned_with_reason(self):
        d = self._ready()
        self._assign(d)
        self.assertEqual(self._act(self.cu, d, "decline").status_code, 400)  # sabab shart
        self.assertEqual(self._act(self.cu, d, "decline", reason="Mashina buzuq").status_code, 200)
        d.refresh_from_db()
        self.assertEqual(d.status, Delivery.Status.UNASSIGNED)
        self.assertIsNone(d.courier_id)

    def test_depart_without_coordinates_rejected(self):
        self.order.latitude = None
        self.order.longitude = None
        self.order.save()
        d = self._ready()
        self._assign(d)
        self._act(self.cu, d, "accept")
        self._act(self.cu, d, "pickup")
        self.assertEqual(self._act(self.cu, d, "depart").status_code, 400)

    def test_owner_cannot_set_delivering_without_courier(self):
        d = self._ready()
        self.client.force_authenticate(self.owner)
        resp = self.client.post(f"/api/v1/orders/{self.order.id}/set_status/", {"status": "delivering"}, format="json")
        self.assertEqual(resp.status_code, 400)
        self._assign(d)
        resp = self.client.post(f"/api/v1/orders/{self.order.id}/set_status/", {"status": "delivering"}, format="json")
        self.assertEqual(resp.status_code, 200)

    def test_failed_delivery_keeps_order_delivering_and_retry_creates_new_attempt(self):
        d = self._ready()
        self._assign(d)
        for act in ("accept", "pickup", "depart"):
            self._act(self.cu, d, act)
        self.assertEqual(self._act(self.cu, d, "fail").status_code, 400)  # sabab shart
        self.assertEqual(self._act(self.cu, d, "fail", reason="Mijoz yo'q").status_code, 200)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.DELIVERING)
        self.client.force_authenticate(self.owner)
        resp = self.client.post(f"/api/v1/deliveries/{d.id}/retry/")
        self.assertEqual(resp.status_code, 201, resp.data)
        self.assertEqual(resp.data["attempt_no"], 2)
        self.assertEqual(self.client.post(f"/api/v1/deliveries/{d.id}/retry/").status_code, 400)  # faol bor
        self.assertEqual(Delivery.objects.filter(order=self.order).count(), 2)

    def test_foreign_company_owner_cannot_assign(self):
        d = self._ready()
        other = User.objects.create_user(email="x@d.uz", password="x12345678", role=User.Role.COMPANY_OWNER)
        Company.objects.create(owner=other, name="Boshqa", slug="boshqa-d")
        self.client.force_authenticate(other)
        resp = self.client.post(f"/api/v1/deliveries/{d.id}/assign/", {"courier": str(self.courier.id)}, format="json")
        self.assertEqual(resp.status_code, 404)


class LiveTrackingHttpTests(DeliveryFlowTests):
    """Jonli joylashuv qoidalari (HTTP qatlami). DeliveryFlowTests fixturalaridan foydalanadi."""

    def _in_transit(self):
        d = self._ready()
        self._assign(d)
        for act in ("accept", "pickup", "depart"):
            self._act(self.cu, d, act)
        d.refresh_from_db()
        return d

    def _send(self, user, d, lat=40.8, lng=72.3):
        self.client.force_authenticate(user)
        return self.client.post(f"/api/v1/deliveries/{d.id}/location/", {"lat": lat, "lng": lng, "accuracy_m": 8}, format="json")

    def test_location_only_when_in_transit(self):
        d = self._ready()
        self._assign(d)
        self.assertEqual(self._send(self.cu, d).status_code, 400)

    def test_only_assigned_courier_can_send_location(self):
        d = self._in_transit()
        self.assertEqual(self._send(self.owner, d).status_code, 403)  # firma egasi soxta nuqta yubora olmaydi
        self.assertEqual(self._send(self.cu2, d).status_code, 404)  # boshqa haydovchi topshiriqni ko'rmaydi
        self.assertEqual(self._send(self.cu, d).status_code, 200)

    def test_invalid_coordinates_rejected(self):
        d = self._in_transit()
        self.assertEqual(self._send(self.cu, d, lat=123, lng=10).status_code, 400)
        self.assertEqual(self._send(self.cu, d, lat="x", lng=10).status_code, 400)

    def test_fast_updates_are_throttled(self):
        d = self._in_transit()
        self._send(self.cu, d, 40.80, 72.30)
        self._send(self.cu, d, 40.90, 72.40)  # 3 soniyadan tez — tashlab yuboriladi
        d.refresh_from_db()
        self.assertEqual(float(d.last_latitude), 40.80)

    def test_tracking_endpoint_shows_location_only_in_transit_and_to_owners(self):
        d = self._in_transit()
        self._send(self.cu, d)
        self.client.force_authenticate(self.customer)
        snap = self.client.get(f"/api/v1/orders/{self.order.id}/tracking/").data
        self.assertEqual(snap["delivery_status"], "in_transit")
        self.assertEqual(snap["location"]["lat"], 40.8)
        self.assertEqual(snap["destination"]["lat"], 40.78)
        stranger = User.objects.create_user(email="s@d.uz", password="x12345678", role=User.Role.CUSTOMER)
        self.client.force_authenticate(stranger)
        self.assertEqual(self.client.get(f"/api/v1/orders/{self.order.id}/tracking/").status_code, 404)
        # yetib kelgach joylashuv tozalanadi
        self._act(self.cu, d, "arrive")
        self.client.force_authenticate(self.customer)
        snap = self.client.get(f"/api/v1/orders/{self.order.id}/tracking/").data
        self.assertIsNone(snap["location"])
        d.refresh_from_db()
        self.assertIsNone(d.last_latitude)

    def test_reassign_clears_previous_courier_location(self):
        d = self._in_transit()
        self._send(self.cu, d)
        self._assign(d, self.courier2, handover_note="Yuk berildi")
        d.refresh_from_db()
        self.assertIsNone(d.last_latitude)


class LiveTrackingWebSocketTests(TransactionTestCase):
    def setUp(self):
        self.owner = User.objects.create_user(email="o@w.uz", password="x12345678", role=User.Role.COMPANY_OWNER)
        self.company = Company.objects.create(owner=self.owner, name="Shop", slug="shop-w")
        self.cu = User.objects.create_user(email="k@w.uz", password="x12345678", role=User.Role.EMPLOYEE)
        self.courier = Employee.objects.create(company=self.company, user=self.cu, positions=["haydovchi"])
        self.customer = User.objects.create_user(email="m@w.uz", password="x12345678", role=User.Role.CUSTOMER)
        self.stranger = User.objects.create_user(email="x@w.uz", password="x12345678", role=User.Role.CUSTOMER)
        self.order = Order.objects.create(
            company=self.company, customer=self.customer, status=Order.Status.DELIVERING,
            latitude=Decimal("40.78"), longitude=Decimal("72.34"),
        )
        self.delivery = Delivery.objects.create(
            order=self.order, company=self.company, courier=self.courier, status=Delivery.Status.IN_TRANSIT
        )

    def _comm(self, user):
        from channels.routing import URLRouter
        from channels.testing import WebsocketCommunicator

        from apps.notifications.routing import websocket_urlpatterns

        comm = WebsocketCommunicator(URLRouter(websocket_urlpatterns), f"/ws/orders/{self.order.id}/track/")
        comm.scope["user"] = user
        return comm

    def test_customer_gets_snapshot_and_live_location_from_courier(self):
        async def run():
            customer, courier = self._comm(self.customer), self._comm(self.cu)
            ok, _ = await customer.connect()
            self.assertTrue(ok)
            snap = await customer.receive_json_from()
            self.assertEqual(snap["type"], "snapshot")
            self.assertEqual(snap["delivery_status"], "in_transit")
            ok, _ = await courier.connect()
            self.assertTrue(ok)
            await courier.receive_json_from()  # o'z snapshot'i
            await courier.send_json_to({"type": "location", "lat": 40.81, "lng": 72.31, "accuracy_m": 5})
            msg = await customer.receive_json_from()
            self.assertEqual(msg["type"], "location")
            self.assertEqual(msg["lat"], 40.81)
            await customer.disconnect()
            await courier.disconnect()

        async_to_sync(run)()

    def test_stranger_is_rejected(self):
        async def run():
            comm = self._comm(self.stranger)
            ok, code = await comm.connect()
            self.assertFalse(ok)

        async_to_sync(run)()

    def test_customer_cannot_inject_location(self):
        async def run():
            customer = self._comm(self.customer)
            await customer.connect()
            await customer.receive_json_from()
            await customer.send_json_to({"type": "location", "lat": 1, "lng": 1})
            err = await customer.receive_json_from()
            self.assertEqual(err["type"], "error")
            await customer.disconnect()

        async_to_sync(run)()
