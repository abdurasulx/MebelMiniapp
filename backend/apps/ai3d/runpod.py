"""RunPod Serverless REST API. Kalit faqat serverda (env), frontendga chiqmaydi."""
import requests
from django.conf import settings


class RunPodError(Exception):
    pass


class JobGone(RunPodError):
    """RunPod bu topshiriqni endi bilmaydi (natija ~30 daqiqagina saqlanadi)."""


WARM_TTL = 20 * 60   # shuncha vaqtda uyg'onmasa, topshiriq bekor bo'ladi


def configured() -> bool:
    return bool(settings.AI3D_RUNPOD_API_KEY and settings.AI3D_RUNPOD_ENDPOINT_ID)


def _call(method: str, path: str, body=None) -> dict:
    url = f"{settings.AI3D_RUNPOD_BASE.rstrip('/')}/{settings.AI3D_RUNPOD_ENDPOINT_ID}/{path}"
    try:
        r = requests.request(method, url, json=body, timeout=20,
                             headers={"Authorization": f"Bearer {settings.AI3D_RUNPOD_API_KEY}"})
    except requests.RequestException as e:
        raise RunPodError(f"RunPod bilan aloqa yo'q: {type(e).__name__}") from e
    if r.status_code == 404:
        raise JobGone(path)
    if r.status_code >= 400:
        raise RunPodError(f"RunPod xatosi: HTTP {r.status_code}")
    try:
        return r.json()
    except ValueError as e:
        raise RunPodError("RunPod javobi JSON emas") from e


def submit(payload: dict, webhook: str | None = None) -> str:
    body = {"input": payload,
            "policy": {"executionTimeout": settings.AI3D_EXECUTION_TIMEOUT * 1000, "ttl": 3600 * 1000}}
    if webhook:
        body["webhook"] = webhook
    job_id = _call("POST", "run", body).get("id")
    if not job_id:
        raise RunPodError("RunPod topshiriq raqamini qaytarmadi")
    return job_id


def warm() -> str:
    """Worker'ni uyg'otadi (rasmsiz topshiriq)."""
    body = {"input": {"setup": "warm"}, "policy": {"executionTimeout": 900 * 1000, "ttl": WARM_TTL * 1000}}
    job_id = _call("POST", "run", body).get("id")
    if not job_id:
        raise RunPodError("RunPod topshiriq raqamini qaytarmadi")
    return job_id


def health() -> dict:
    """Endpoint holati: {"workers": {"running": 0, "initializing": 0, ...}, "jobs": {...}}."""
    return _call("GET", "health")


def status(job_id: str) -> dict:
    return _call("GET", f"status/{job_id}")


def cancel(job_id: str):
    try:
        _call("POST", f"cancel/{job_id}")
    except RunPodError:
        pass
