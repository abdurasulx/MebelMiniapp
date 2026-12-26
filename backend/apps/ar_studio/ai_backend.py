"""AR Studio yordamchi AI (segmentatsiya/depth) adapteri.

Server FAQAT tanlangan siqilgan keyframe'larni qabul qiladi (rozilik bilan, TLS orqali; rasm diskka YOZILMAYDI).
Model serveri (NVIDIA GPU: SAM 2 / Depth Anything V2 nomzodlar) sozlanmaguncha `NullBackend` ishlaydi va
mijozga `unavailable` qaytaradi — mijoz native tekislik + qo'lda poligon rejimiga o'tadi (hujjat §7, "AI ishlamasa").
Haqiqiy backend `AI_BACKEND` sozlamasi orqali ulanadi (hozir yo'q)."""

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class FrameResult:
    ok: bool
    masks: list = field(default_factory=list)      # [{"label": "wall|floor|door|window|person", "polygon": [[x,y],...], "confidence": 0.9}]
    depth: Optional[dict] = None                   # {"relative": true, "width": w, "height": h, "data_b64": "..."} — mutlaq metr kafolati YO'Q
    gpu_ms: int = 0
    reason: str = ""


class BaseAIBackend:
    def process(self, frame: dict) -> FrameResult:  # pragma: no cover - interfeys
        raise NotImplementedError


class NullBackend(BaseAIBackend):
    def process(self, frame: dict) -> FrameResult:
        return FrameResult(ok=False, reason="ai_unavailable")


def get_backend() -> BaseAIBackend:
    from django.conf import settings
    from django.utils.module_loading import import_string

    path = getattr(settings, "AR_AI_BACKEND", "")
    return import_string(path)() if path else NullBackend()
