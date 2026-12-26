from django.urls import re_path

from apps.deliveries.consumers import DeliveryTrackConsumer

from apps.ar_studio.routing import websocket_urlpatterns as ar_ws_urlpatterns

from .consumers import NotificationConsumer

websocket_urlpatterns = [
    re_path(r"^ws/notifications/$", NotificationConsumer.as_asgi()),
    re_path(r"^ws/orders/(?P<order_id>[0-9a-f-]{36})/track/$", DeliveryTrackConsumer.as_asgi()),
]

websocket_urlpatterns = websocket_urlpatterns + ar_ws_urlpatterns
