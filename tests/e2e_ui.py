"""End-to-end test through the real web UI (headless Chromium).

New project -> upload photos -> automatic analysis -> generate (draft) -> viewer ->
material change -> calibration -> export all formats -> download.

    .tools/pw/bin/python tests/e2e_ui.py [examples/oak_nightstand]
Requires the studio running on http://127.0.0.1:8000.
"""
import json
import sys
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

BASE = "http://127.0.0.1:8000"
ROOT = Path(__file__).resolve().parents[1]
photos_dir = ROOT / (sys.argv[1] if len(sys.argv) > 1 else "examples/oak_nightstand")
shots = ROOT / ".tools" / "shots" / "e2e"
shots.mkdir(parents=True, exist_ok=True)
photos = sorted(str(p) for p in photos_dir.iterdir() if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"))


def api(path):
    return json.load(urllib.request.urlopen(BASE + path))


def wait_job(pid, kinds, timeout=1200):
    t0 = time.time()
    while time.time() - t0 < timeout:
        jobs = [j for j in api(f"/api/jobs?project={pid}") if j["kind"] in kinds]
        if jobs and jobs[0]["status"] in ("done", "failed", "cancelled"):
            assert jobs[0]["status"] == "done", f"job failed: {jobs[0]['error']}"
            return jobs[0]
        time.sleep(2)
    raise TimeoutError(kinds)


def step(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


errors = []
with sync_playwright() as p:
    b = p.chromium.launch(args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
    page = b.new_page(viewport={"width": 1440, "height": 900}, accept_downloads=True)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: m.type == "error" and errors.append(m.text))

    step("create project")
    page.goto(BASE + "/new")
    page.get_by_placeholder("e.g. Oslo 3-seat sofa, grey").fill("E2E test item")
    page.get_by_role("button", name="Create project & upload photos").click()
    page.wait_for_url("**/upload")
    pid = page.url.split("/p/")[1].split("/")[0]

    step(f"upload {len(photos)} photos (project {pid})")
    page.locator('input[type=file][multiple]').set_input_files(photos)
    wait_job(pid, ["analyze"])
    page.reload(wait_until="networkidle")
    expect(page.get_by_text("used for 3D").first).to_be_visible()
    page.screenshot(path=str(shots / "1_upload.png"))
    views = {i["filename"]: i["view"] for i in api(f"/api/projects/{pid}")["images"]}
    step(f"auto views: {views}")

    step("generate (draft quality)")
    page.goto(BASE + f"/p/{pid}/generate", wait_until="networkidle")
    page.get_by_role("button", name="draft", exact=True).click()
    page.get_by_role("button", name="Generate 3D model").click()
    page.wait_for_timeout(4000)
    page.screenshot(path=str(shots / "2_generating.png"))
    job = wait_job(pid, ["generate"])
    step(f"generated in {job['finished'] - job['started']:.0f}s")
    page.goto(BASE + f"/p/{pid}/viewer", wait_until="networkidle")
    page.wait_for_timeout(4000)
    expect(page.locator("canvas")).to_be_visible()
    page.get_by_role("button", name="Wire").click()
    page.get_by_role("button", name="Front", exact=True).click()
    page.wait_for_timeout(1500)
    page.screenshot(path=str(shots / "3_viewer_wire_front.png"))

    step("change a material zone (Texture studio)")
    page.goto(BASE + f"/p/{pid}/texture", wait_until="networkidle")
    sel = page.locator("select").nth(1)
    sel.select_option("metal")
    page.get_by_role("button", name="Apply materials & rebuild maps").click()
    wait_job(pid, ["materials"])
    zones = api(f"/api/projects/{pid}")["data"]["materials"]["zones"]
    assert any(z["material"] == "metal" and z["material_source"] == "manual" for z in zones), zones

    step("calibrate width = 50 cm")
    page.goto(BASE + f"/p/{pid}/dimensions", wait_until="networkidle")
    page.get_by_placeholder("120").fill("50")
    page.get_by_role("button", name="Calibrate model").click()
    page.wait_for_timeout(1500)
    wait_job(pid, ["export"])
    m = api(f"/api/projects/{pid}")["data"]["measurements"]
    assert m["calibrated"] and abs(m["width"] - 0.5) < 1e-6, m
    step(f"calibrated: W {m['width']*100:.1f} H {m['height']*100:.1f} D {m['depth']*100:.1f} cm, volume {m['volume']*1000:.1f} L ({m['volume_method']})")
    page.reload(wait_until="networkidle")
    page.wait_for_timeout(3000)
    page.screenshot(path=str(shots / "4_dimensions.png"))

    step("export all formats")
    page.goto(BASE + f"/p/{pid}/export", wait_until="networkidle")
    page.get_by_role("button", name="Build selected formats").click()
    page.wait_for_timeout(1500)
    wait_job(pid, ["export"])
    page.reload(wait_until="networkidle")
    page.wait_for_timeout(3000)
    page.screenshot(path=str(shots / "5_export.png"))
    ex = api(f"/api/projects/{pid}")["data"]["exports"]
    assert {"glb", "web_glb", "gltf", "obj", "fbx", "stl"} <= set(ex), ex
    with page.expect_download() as dl:
        page.locator(f'a[href="/api/projects/{pid}/download/web_glb"]').click()
    d = dl.value
    path = shots / d.suggested_filename
    d.save_as(path)
    assert path.stat().st_size > 50_000 and path.read_bytes()[:4] == b"glTF"
    step(f"downloaded {d.suggested_filename} ({path.stat().st_size/1e6:.2f} MB); formats: {sorted(ex)}")
    b.close()

print("console/page errors:", errors[:10])
print("E2E PASSED" if not errors else "E2E PASSED with console errors")
