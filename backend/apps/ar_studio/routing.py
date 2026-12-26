from django.urls import re_path

from .consumers import ARSessionConsumer

websocket_urlpatterns = [
    re_path(r"^ws/ar/sessions/(?P<session_id>[0-9a-f-]{36})/$", ARSessionConsumer.as_asgi()),
]
