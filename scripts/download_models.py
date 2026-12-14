#!/usr/bin/env python3
"""Download every model checkpoint once into ./models so the app runs offline.

Usage:
    .venv/bin/python scripts/download_models.py            # required models
    .venv/bin/python scripts/download_models.py --turbo    # + fast 'turbo' shape model (~5 GB)
    .venv/bin/python scripts/download_models.py --check    # only verify what is present
"""
import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODELS = Path(os.environ.get("FAS_MODELS_DIR", ROOT / "models"))

# (repo_id, allow_patterns, description)
REQUIRED = [
    ("tencent/Hunyuan3D-2mv",
     ["hunyuan3d-dit-v2-mv/config.yaml", "hunyuan3d-dit-v2-mv/model.fp16.safetensors"],
     "Hunyuan3D-2mv multi-view shape model (~5 GB)"),
    ("tencent/Hunyuan3D-2",
     ["hunyuan3d-vae-v2-0-turbo/config.yaml", "hunyuan3d-vae-v2-0-turbo/model.fp16.safetensors"],
     "Hunyuan3D FlashVDM turbo VAE decoder - fast, low-VRAM mesh extraction (~0.4 GB)"),
    ("tencent/Hunyuan3D-2",
     ["hunyuan3d-delight-v2-0/*"],
     "Hunyuan3D delight model - removes baked lighting from photos (~4.3 GB)"),
    ("tencent/Hunyuan3D-2",
     ["hunyuan3d-paint-v2-0/*.json", "hunyuan3d-paint-v2-0/*.txt",
      "hunyuan3d-paint-v2-0/*/*.json", "hunyuan3d-paint-v2-0/*/*.txt",
      # Tencent's custom UNet loader reads the .bin file explicitly
      "hunyuan3d-paint-v2-0/unet/diffusion_pytorch_model.bin", "hunyuan3d-paint-v2-0/unet/*.py",
      "hunyuan3d-paint-v2-0/vae/*.safetensors",
      "hunyuan3d-paint-v2-0/text_encoder/*",
      "hunyuan3d-paint-v2-0/tokenizer/*",
      "hunyuan3d-paint-v2-0/scheduler/*",
      "hunyuan3d-paint-v2-0/feature_extractor/*"],
     "Hunyuan3D-Paint v2.0 texture model (~5.2 GB)"),
    ("openai/clip-vit-base-patch16",
     ["*.json", "*.txt", "pytorch_model.bin"],
     "CLIP - offline furniture category / view / material recognition (~0.6 GB)"),
]
OPTIONAL_TURBO = [
    ("tencent/Hunyuan3D-2mv",
     ["hunyuan3d-dit-v2-mv-turbo/config.yaml", "hunyuan3d-dit-v2-mv-turbo/model.fp16.safetensors"],
     "Hunyuan3D-2mv turbo (fast, 5-10 steps) shape model (~5 GB)"),
]

U2NET_URL = "https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2net.onnx"


def download_hf(repo, patterns, desc):
    from huggingface_hub import snapshot_download
    print(f"\n==> {desc}\n    {repo}  {patterns[0]} ...", flush=True)
    snapshot_download(repo_id=repo, allow_patterns=patterns,
                      local_dir=MODELS / repo, max_workers=4)


def download_u2net():
    dst = MODELS / "rembg" / "u2net.onnx"
    if dst.exists() and dst.stat().st_size > 100e6:
        print("==> rembg u2net already present")
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    import urllib.request
    print("\n==> rembg background-removal model u2net (~170 MB)", flush=True)
    tmp = dst.with_suffix(".part")
    urllib.request.urlretrieve(U2NET_URL, tmp)
    tmp.rename(dst)


def download_birefnet():
    """rembg BiRefNet - background removal (~1 GB)."""
    os.environ["U2NET_HOME"] = str(MODELS / "rembg")
    from rembg import new_session
    print("\n==> rembg BiRefNet background-removal model (~1 GB)", flush=True)
    new_session("birefnet-general", providers=["CPUExecutionProvider"])


def download_maskrcnn():
    """torchvision Mask R-CNN (COCO) - finds people in video frames (~170 MB)."""
    os.environ["TORCH_HOME"] = str(MODELS / "torchvision")
    print("\n==> Mask R-CNN person detector for video import (~170 MB)", flush=True)
    from torchvision.models.detection import MaskRCNN_ResNet50_FPN_V2_Weights
    MaskRCNN_ResNet50_FPN_V2_Weights.COCO_V1.get_state_dict(progress=True)


def check():
    sys.path.insert(0, str(ROOT / "backend"))
    from app.config import model_status
    ok = True
    for item in model_status():
        mark = "OK " if item["present"] else "MISSING"
        print(f"  [{mark}] {item['name']:<40} {item['path']}")
        ok &= item["present"] or item.get("optional", False)
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--turbo", action="store_true", help="also fetch the fast turbo shape model")
    ap.add_argument("--check", action="store_true", help="only report what is installed")
    args = ap.parse_args()

    if not args.check:
        os.environ.setdefault("HF_HUB_ENABLE_HF_TRANSFER", "0")
        for repo, pats, desc in REQUIRED + (OPTIONAL_TURBO if args.turbo else []):
            download_hf(repo, pats, desc)
        download_birefnet()
        download_maskrcnn()

    print("\nModel status:")
    ok = check()
    print("\nAll required models present - the app can now run offline." if ok
          else "\nSome required models are missing. Re-run this script.")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
