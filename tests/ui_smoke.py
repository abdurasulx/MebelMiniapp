"""UI smoke test: open every page of a project in headless Chromium, collect console errors, save screenshots.

    .tools/pw/bin/python tests/ui_smoke.py <project_id> [out_dir]
"""
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

pid = sys.argv[1]
out = Path(sys.argv[2] if len(sys.argv) > 2 else "tests/screenshots")
out.mkdir(parents=True, exist_ok=True)
base = "http://127.0.0.1:8000"
pages = [("dashboard", "/"), ("projects", "/projects"), ("new", "/new"), ("settings", "/settings"),
         ("upload", f"/p/{pid}/upload"), ("generate", f"/p/{pid}/generate"), ("texture", f"/p/{pid}/texture"),
         ("viewer", f"/p/{pid}/viewer"), ("dimensions", f"/p/{pid}/dimensions"), ("export", f"/p/{pid}/export")]
errors = []
with sync_playwright() as p:
    b = p.chromium.launch(args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
    for vp_name, vp in (("desktop", {"width": 1440, "height": 900}), ("mobile", {"width": 390, "height": 844})):
        ctx = b.new_context(viewport=vp, device_scale_factor=1)
        page = ctx.new_page()
        page.on("console", lambda m: m.type == "error" and errors.append(f"[{vp_name}] {page.url}: {m.text}"))
        page.on("pageerror", lambda e: errors.append(f"[{vp_name}] {page.url}: PAGEERROR {e}"))
        for name, path in pages:
            if vp_name == "mobile" and name not in ("dashboard", "upload", "viewer"):
                continue
            page.goto(base + path, wait_until="networkidle")
            page.wait_for_timeout(3500 if name in ("viewer", "generate", "texture", "dimensions", "export") else 800)
            page.screenshot(path=str(out / f"{vp_name}_{name}.png"))
        ctx.close()
    b.close()
print("screenshots in", out)
print("console errors:", len(errors))
for e in errors[:30]:
    print("  ", e[:300])
