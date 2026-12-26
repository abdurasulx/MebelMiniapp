import json
import time

from asgiref.sync import sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer
from django.contrib.auth.models import AnonymousUser
from django.utils import timezone

from . import ai_backend, services
from .models import ARSession

MAX_FRAMES_PER_SEC = 2          # adaptiv keyframe: serverga yuboriladigan kadrlar soni cheklanadi
IDLE_TIMEOUT_SEC = 60           # faolsiz sessiya yopiladi
MAX_FRAME_BYTES = 2 * 1024 * 1024


class ARSessionConsumer(AsyncWebsocketConsumer):
    """`/ws/ar/sessions/<id>/` — autentifikatsiyalangan, PRO huquqi tekshirilgan AI yordamchi oqimi.

    Protokol (JSON):
      client -> {"type":"consent","camera":true}                      (rozilik BO'LMASA kadrlar rad etiladi)
      client -> {"type":"frame","frame_id":1,"timestamp":...,"intrinsics":{...},"pose":[...16],"image_b64":"..."}
      server -> {"type":"result","frame_id":1,"masks":[...],"depth":{...}|null,"confidence":...}
      server -> {"type":"unavailable","frame_id":1,"reason":"ai_unavailable"}   (mijoz manual rejimga o'tadi)
      server -> {"type":"error","code":"AR_PRO_REQUIRED|RATE_LIMIT|CONSENT_REQUIRED|FRAME_TOO_LARGE"}
    Eskirgan javoblarni mijoz `frame_id` bo'yicha tashlaydi."""

    async def connect(self):
        user = self.scope.get("user")
        if user is None or isinstance(user, AnonymousUser) or not getattr(user, "is_authenticated", False):
            await self.close(code=4001)
            return
        self.user = user
        self.session_id = self.scope["url_route"]["kwargs"]["session_id"]
        ok = await self._load_session()
        if not ok:
            await self.close(code=4004)
            return
        if not await sync_to_async(services.has_pro)(user):
            await self.accept()
            await self.send(text_data=json.dumps({"type": "error", "code": "AR_PRO_REQUIRED"}))
            await self.close(code=4003)
            return
        self.consent = False
        self.frames = 0
        self.gpu_ms = 0
        self.last_frame_at = 0.0
        self.last_activity = time.monotonic()
        self.backend = ai_backend.get_backend()
        await self.accept()

    @sync_to_async
    def _load_session(self):
        return ARSession.objects.filter(pk=self.session_id, user=self.user, status="active").exists()

    async def receive(self, text_data=None, bytes_data=None):
        now = time.monotonic()
        if now - self.last_activity > IDLE_TIMEOUT_SEC:
            await self.close(code=4008)
            return
        self.last_activity = now
        try:
            msg = json.loads(text_data or "{}")
        except ValueError:
            return
        kind = msg.get("type")
        # Obuna WS ochiq turganda bekor qilinsa ham keyingi kadrda huquq qayta tekshiriladi.
        if not await sync_to_async(services.has_pro)(self.user):
            await self.send(text_data=json.dumps({"type": "error", "code": "AR_PRO_REQUIRED"}))
            await self.close(code=4003)
            return
        if kind == "consent":
            self.consent = bool(msg.get("camera"))
            return
        if kind != "frame":
            return
        frame_id = msg.get("frame_id")
        if not self.consent:
            await self.send(text_data=json.dumps({"type": "error", "code": "CONSENT_REQUIRED", "frame_id": frame_id}))
            return
        if len(msg.get("image_b64") or "") > MAX_FRAME_BYTES:
            await self.send(text_data=json.dumps({"type": "error", "code": "FRAME_TOO_LARGE", "frame_id": frame_id}))
            return
        if now - self.last_frame_at < 1.0 / MAX_FRAMES_PER_SEC:
            await self.send(text_data=json.dumps({"type": "error", "code": "RATE_LIMIT", "frame_id": frame_id}))
            return
        self.last_frame_at = now
        result = await sync_to_async(self.backend.process)(msg)
        self.frames += 1
        self.gpu_ms += result.gpu_ms
        if not result.ok:
            await self.send(text_data=json.dumps({"type": "unavailable", "frame_id": frame_id, "reason": result.reason}))
            return
        await self.send(text_data=json.dumps(
            {"type": "result", "frame_id": frame_id, "masks": result.masks, "depth": result.depth}
        ))

    async def disconnect(self, code):
        if getattr(self, "session_id", None) and getattr(self, "user", None):
            await self._finish()

    @sync_to_async
    def _finish(self):
        ARSession.objects.filter(pk=self.session_id, user=self.user).update(
            status="ended", ended_at=timezone.now(), frames=getattr(self, "frames", 0), gpu_ms=getattr(self, "gpu_ms", 0)
        )
