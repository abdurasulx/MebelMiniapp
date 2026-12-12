"""Browser test: import a video through the Upload page, then generate a draft 3D model.

    .tools/pw/bin/python tests/e2e_video.py /path/to/video.mp4 "Project name"
"""
import json, sys, time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8000"
video, name = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "Video import test")
shots = Path(__file__).resolve().parents[1] / ".tools" / "shots" / "video"
shots.mkdir(parents=True, exist_ok=True)
api = lambda p: json.load(urllib.request.urlopen(BASE + p))

def wait(pid, kind, timeout=1200):
    t0 = time.time()
    while time.time() - t0 < timeout:
        js = [j for j in api(f"/api/jobs?project={pid}") if j["kind"] == kind]
        if js and js[0]["status"] in ("done", "failed"):
            return js[0]
        time.sleep(2)

errors = []
with sync_playwright() as p:
    b = p.chromium.launch(args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
    page = b.new_page(viewport={"width": 1440, "height": 900})
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(BASE + "/new")
    page.get_by_placeholder("e.g. Oslo 3-seat sofa, grey").fill(name)
    page.get_by_role("button", name="Create project & upload photos").click()
    page.wait_for_url("**/upload")
    pid = page.url.split("/p/")[1].split("/")[0]
    t = time.time()
    page.locator('input[type=file][accept*="video"]').set_input_files(video)
    page.wait_for_timeout(6000)
    page.screenshot(path=str(shots / "1_extracting.png"))
    j = wait(pid, "video")
    print("video job:", j["status"], j["error"] or j["message"], f"{time.time()-t:.0f}s")
    page.reload(wait_until="networkidle"); page.wait_for_timeout(1500)
    page.screenshot(path=str(shots / "2_frames.png"), full_page=True)
    for i in api(f"/api/projects/{pid}")["images"]:
        print("  ", i["filename"], i["view"], i["analysis"].get("view_reason"))
    page.goto(BASE + f"/p/{pid}/generate", wait_until="networkidle")
    page.get_by_role("button", name="Generate 3D model").click()
    j = wait(pid, "generate")
    print("generate:", j["status"], j["error"], f"{j['finished'] - j['started']:.0f}s")
    page.goto(BASE + f"/p/{pid}/viewer", wait_until="networkidle"); page.wait_for_timeout(5000)
    page.screenshot(path=str(shots / "3_viewer.png"))
    print("project", pid, "page errors:", errors[:5])
    b.close()
