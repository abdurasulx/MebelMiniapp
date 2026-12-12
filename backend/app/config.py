"""Central paths, model registry and quality presets."""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MODELS_DIR = Path(os.environ.get("FAS_MODELS_DIR", ROOT / "models"))
DATA_DIR = Path(os.environ.get("FAS_DATA_DIR", ROOT / "data"))
PROJECTS_DIR = DATA_DIR / "projects"
LOG_DIR = DATA_DIR / "logs"
DB_PATH = DATA_DIR / "studio.sqlite3"
SETTINGS_PATH = DATA_DIR / "settings.json"
HY3D_REPO = ROOT / "third_party" / "Hunyuan3D-2"
FRONTEND_DIST = ROOT / "frontend" / "dist"
BLENDER_SCRIPTS = Path(__file__).resolve().parent / "blender_scripts"

for d in (DATA_DIR, PROJECTS_DIR, LOG_DIR):
    d.mkdir(parents=True, exist_ok=True)

# Offline: every model is loaded from MODELS_DIR, never fetched at runtime.
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ["HF_DATASETS_OFFLINE"] = "1"
os.environ["HY3DGEN_MODELS"] = str(MODELS_DIR)
os.environ["U2NET_HOME"] = str(MODELS_DIR / "rembg")
os.environ["TORCH_HOME"] = str(MODELS_DIR / "torchvision")
os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")

SHAPE_REPO = "tencent/Hunyuan3D-2mv"
SHAPE_SUBFOLDER = "hunyuan3d-dit-v2-mv"
SHAPE_TURBO_SUBFOLDER = "hunyuan3d-dit-v2-mv-turbo"
PAINT_REPO_DIR = MODELS_DIR / "tencent" / "Hunyuan3D-2"
CLIP_DIR = MODELS_DIR / "openai" / "clip-vit-base-patch16"

MODEL_FILES = [
    ("Hunyuan3D-2mv shape (DiT + VAE)", MODELS_DIR / SHAPE_REPO / SHAPE_SUBFOLDER / "model.fp16.safetensors", False),
    ("Hunyuan3D-2mv turbo shape", MODELS_DIR / SHAPE_REPO / SHAPE_TURBO_SUBFOLDER / "model.fp16.safetensors", True),
    ("Hunyuan3D FlashVDM turbo VAE", PAINT_REPO_DIR / "hunyuan3d-vae-v2-0-turbo" / "model.fp16.safetensors", False),
    ("Hunyuan3D delight", PAINT_REPO_DIR / "hunyuan3d-delight-v2-0" / "unet" / "diffusion_pytorch_model.safetensors", False),
    ("Hunyuan3D-Paint v2.0", PAINT_REPO_DIR / "hunyuan3d-paint-v2-0" / "unet" / "diffusion_pytorch_model.bin", False),
    ("CLIP ViT-B/16 (recognition)", CLIP_DIR / "pytorch_model.bin", False),
    ("rembg BiRefNet (background removal)", MODELS_DIR / "rembg" / "models" / "birefnet-general" / "birefnet-general.onnx", False),
    ("Mask R-CNN (people in video frames)", MODELS_DIR / "torchvision" / "hub" / "checkpoints" / "maskrcnn_resnet50_fpn_v2_coco-73cbd019.pth", True),
]


def model_status() -> list[dict]:
    return [{"name": n, "path": str(p), "present": p.exists(), "optional": opt,
             "size_gb": round(p.stat().st_size / 1e9, 2) if p.exists() else 0}
            for n, p, opt in MODEL_FILES]


def turbo_available() -> bool:
    return (MODELS_DIR / SHAPE_REPO / SHAPE_TURBO_SUBFOLDER / "model.fp16.safetensors").exists()


def find_blender() -> str | None:
    env = os.environ.get("FAS_BLENDER")
    if env and Path(env).exists():
        return env
    return shutil.which("blender")


# Quality presets tuned for a 12 GB card. Users can override individual values.
QUALITY_PRESETS = {
    "draft":    {"steps": 30, "octree_resolution": 256, "num_chunks": 8000,  "guidance_scale": 5.0, "target_faces": 40000,  "paint_steps": 20},
    "standard": {"steps": 50, "octree_resolution": 320, "num_chunks": 12000, "guidance_scale": 5.0, "target_faces": 80000,  "paint_steps": 30},
    "high":     {"steps": 50, "octree_resolution": 384, "num_chunks": 16000, "guidance_scale": 5.5, "target_faces": 150000, "paint_steps": 30},
}

DEFAULT_SETTINGS = {
    "quality": "standard",
    "texture_size": 2048,          # 2048 default, 4096 optional
    "web_target_faces": 30000,
    "web_texture_size": 1024,
    "remove_background": "auto",   # auto | always | never
    "seed": 12345,
    "use_turbo": False,
    "vram_safety_margin_gb": 1.0,
    "offload": "auto",             # auto | always | never  (model CPU offload)
    "units": "cm",
}


def load_settings() -> dict:
    s = dict(DEFAULT_SETTINGS)
    if SETTINGS_PATH.exists():
        try:
            s.update(json.loads(SETTINGS_PATH.read_text()))
        except Exception:
            pass
    return s


def save_settings(new: dict) -> dict:
    s = load_settings()
    s.update({k: v for k, v in new.items() if k in DEFAULT_SETTINGS})
    SETTINGS_PATH.write_text(json.dumps(s, indent=2))
    return s
