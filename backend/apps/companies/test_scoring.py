from datetime import datetime
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.orders.models import Order
from common.business_time import add_business_hours

from .models import Company, Review, ScoreEvent
from .scoring import evaluate_order, evaluate_pending_orders, response_hours

User = get_user_model()
TZ = ZoneInfo("Asia/Tashkent")


def dt(day, hour, minute=0):
    return datetime(2026, 10, day, hour, minute, tzinfo=TZ)


class BusinessHoursTests(TestCase):
    def test_within_day(self):
        self.assertEqual(add_business_hours(dt(12, 9), 8), dt(12, 17))

    def test_spills_to_next_day(self):
        self.assertEqual(add_business_hours(dt(12, 18), 8), dt(13, 12))

    def test_night_order_starts_at_opening(self):
        self.assertEqual(add_business_hours(dt(12, 23, 30), 8), dt(13, 16))
        self.assertEqual(add_business_hours(dt(12, 3), 4), dt(12, 12))


class LateResponseTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(email="o@shop.uz", password="x", role=User.Role.COMPANY_OWNER)
        self.company = Company.objects.create(owner=self.owner, name="Shop", slug="shop")
        self.customer = User.objects.create_user(email="m@t.uz", password="x", role=User.Role.CUSTOMER)

    def make_order(self, created, **kw):
        order = Order.objects.create(company=self.company, customer=self.customer, **kw)
        Order.objects.filter(pk=order.pk).update(created_at=created)
        order.refresh_from_db()
        return order

    def score(self):
        self.company.refresh_from_db()
        return self.company.platform_score

    def test_unanswered_after_deadline_is_penalized_once(self):
        order = self.make_order(dt(12, 9))
        self.assertIsNone(evaluate_order(order, dt(12, 16)))  # muddat hali tugamagan
        self.assertEqual(evaluate_order(order, dt(12, 18)), "late")
        self.assertEqual(self.score(), 95)
        self.assertIsNone(evaluate_order(order, dt(12, 19)))  # takror jarima yo'q
        self.assertEqual(self.score(), 95)

    def test_on_time_response_gives_bonus_capped_at_100(self):
        self.company.platform_score = 90
        self.company.save()
        order = self.make_order(dt(12, 9), status=Order.Status.ACCEPTED, responded_at=dt(12, 12))
        self.assertEqual(evaluate_order(order, dt(12, 20)), "on_time")
        self.assertEqual(self.score(), 91)
        full = Company.objects.create(owner=self.owner, name="B", slug="b")
        o2 = Order.objects.create(
            company=full, customer=self.customer, status=Order.Status.ACCEPTED, responded_at=timezone.now()
        )
        evaluate_order(o2)
        full.refresh_from_db()
        self.assertEqual(full.platform_score, 100)

    def test_late_answer_is_penalized(self):
        order = self.make_order(dt(12, 9), status=Order.Status.CANCELLED, responded_at=dt(12, 20))
        self.assertEqual(evaluate_order(order, dt(12, 21)), "late")

    def test_customer_cancel_is_exempt(self):
        order = self.make_order(dt(12, 9), status=Order.Status.CANCELLED)
        self.assertIsNone(evaluate_order(order, dt(14, 9)))
        self.assertEqual(self.score(), 100)

    def test_score_floor_is_zero(self):
        self.company.platform_score = 3
        self.company.save()
        evaluate_order(self.make_order(dt(12, 9)), dt(13, 9))
        self.assertEqual(self.score(), 0)

    @override_settings(TOP_COMPANY_MIN_REVIEWS=1)
    def test_top_company_gets_shorter_window(self):
        self.assertEqual(response_hours(self.company), 8)
        Review.objects.create(company=self.company, customer=self.customer, rating=5)
        self.assertEqual(response_hours(self.company), 4)
        order = self.make_order(dt(12, 9))
        self.assertEqual(evaluate_order(order, dt(12, 14)), "late")  # 4 soatdan keyin

    def test_batch_command_logic(self):
        self.make_order(dt(12, 9))
        stats = evaluate_pending_orders(dt(13, 9))
        self.assertEqual(stats["late"], 1)
        self.assertEqual(ScoreEvent.objects.count(), 1)
        self.assertEqual(evaluate_pending_orders(dt(13, 10)), {"late": 0, "on_time": 0})
