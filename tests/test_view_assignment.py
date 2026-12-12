"""Check automatic view assignment on the bundled examples with file-name hints hidden.

    .venv/bin/python tests/test_view_assignment.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.config import *  # noqa: F401,F403  (offline env)
from app.pipeline import images as I  # noqa: E402

TRUTH = {
    "oak_nightstand": {"front.jpg": "front", "left.jpg": "left", "back.jpg": "back", "right.jpg": "right",
                       "top.jpg": "top", "three_quarter.jpg": "detail", "detail_handle.jpg": "detail"},
    "fabric_armchair_room": {"IMG_20261118_1000.jpg": "front", "IMG_20261118_1001.jpg": "left",
                             "IMG_20261118_1002.jpg": "back", "IMG_20261118_1003.jpg": "right",
                             "IMG_20261118_1004.jpg": "detail"},
}
bad = 0
for ex, truth in TRUTH.items():
    names = sorted(truth)
    src = [I.load_rgb(ROOT / "examples" / ex / n, 1536) for n in names]
    rgba = [I.remove_background(s, I.background_type(s)) for s in src]
    res = I.classify_set([s.convert("RGB") for s in src], [r.copy() for r in rgba])
    entries = [{"id": n, "filename": f"IMG_{k:04d}.jpg", "view_probs": res["view_probs"][k], "object": I.object_stats(r),
                "quality": {"score": 50}, "feat": I.silhouette_features(r), "manual_view": None}
               for k, (n, r) in enumerate(zip(names, rgba))]
    I.assign_views(entries)
    print(f"== {ex}: category={res['category']}")
    for e in entries:
        ok = e["auto_view"] == truth[e["id"]]
        bad += not ok
        print(f"  {'OK ' if ok else 'BAD'} {e['id']:24s} -> {e['auto_view']:7s} (true {truth[e['id']]}) {e['view_reason']}")
print("errors:", bad)
sys.exit(1 if bad else 0)
