import json

from asgiref.sync import sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer
from django.contrib.auth.models import AnonymousUser

from . import services


class DeliveryTrackConsumer(AsyncWebsocketConsumer):
    """`/ws/orders/<order_id>/track/` — buyurtma yetkazilishini jonli kuzatish.

    Tinglovchilar: buyurtma mijozi, firma egasi, platforma admini va shu
    buyurtmadagi faol topshiriq haydovchisi. Ulangan zahoti joriy holat
    (`snapshot`) yuboriladi. Haydovchi shu socket orqali
    `{"type": "location", "lat": .., "lng": .., "accuracy_m": ..}` yuboradi —
    server uni FAQAT 'yo'lda' holatida va FAQAT biriktirilgan haydovchidan qabul qiladi."""

    async def connect(self):
        user = self.scope.get("user")
        if user is None or isinstance(user, AnonymousUser):
            await self.close(code=4001)
            return
        self.order_id = self.scope["url_route"]["kwargs"]["order_id"]
        order = await self._load_order(user)
        if order is None:
            await self.close(code=4003)
            return
        self.group_name = services.track_group(self.order_id)
        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()
        await self.send(text_data=json.dumps(await self._snapshot()))

    async def disconnect(self, close_code):
        if hasattr(self, "group_name"):
            await self.channel_layer.group_discard(self.group_name, self.channel_name)

    async def receive(self, text_data=None, bytes_data=None):
        try:
            msg = json.loads(text_data or "")
        except ValueError:
            return
        if msg.get("type") != "location":
            return
        error = await self._record(msg)
        if error:
            await self.send(text_data=json.dumps({"type": "error", "detail": error}))

    async def track(self, event):
        await self.send(text_data=json.dumps(event["data"]))

    @sync_to_async
    def _load_order(self, user):
        from apps.orders.models import Order

        order = Order.objects.filter(pk=self.order_id, is_deleted=False).select_related("company").first()
        return order if order and services.can_view_tracking(user, order) else None

    @sync_to_async
    def _snapshot(self):
        from apps.orders.models import Order

        return services.tracking_snapshot(Order.objects.get(pk=self.order_id))

    @sync_to_async
    def _record(self, msg):
        from rest_framework.exceptions import APIException

        from apps.orders.models import Order

        order = Order.objects.get(pk=self.order_id)
        delivery = services.active_delivery(order)
        if delivery is None:
            return "Faol yetkazish yo'q"
        try:
            services.record_location(delivery, self.scope["user"], msg.get("lat"), msg.get("lng"), msg.get("accuracy_m"))
        except APIException as e:
            detail = e.detail
            return str(detail[0] if isinstance(detail, list) and detail else detail)
        return None
