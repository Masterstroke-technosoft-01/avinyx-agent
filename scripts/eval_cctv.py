"""
CCTV benchmark: how the full pipeline behaves on public CCTV footage (never train on datasets/cctv_test).

Build (once):  .venv\\Scripts\\python.exe scripts\\eval_cctv.py --build
Evaluate:      .venv\\Scripts\\python.exe scripts\\eval_cctv.py
               .venv\\Scripts\\python.exe scripts\\eval_cctv.py --videos   # also the 3 CCTV fire test videos

Groups (labels.json -> {file: group}):
  fire        real CCTV fire frames               (ritupande/fire-detection-from-cctv, test/fire)
  smoke       real CCTV smoke (smoke-bomb robbery) (test/smoke)          -- reported only
  cctv_clean  CCTV with no hazard: shops/ATMs (test/default) + street CCTV, day/night/IR (road-accidents NonAccident)
  garbage     "garbage-detection-using-cctv" valid  -- mostly ordinary photos, not true CCTV
"""
import argparse
import json
import os
import random
import shutil
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("YOLO_CONFIG_DIR", str(ROOT / ".ultralytics"))
SRC = ROOT / "datasets" / "_kaggle_downloads" / "cctv"
OUT = ROOT / "datasets" / "cctv_test"
EXT = {".jpg", ".jpeg", ".png"}

INTENT_GROUP = {
    "hazardous_emergency": "fire",
    "sanitation_waste_overflow": "garbage",
    "road_hazard_pothole": "pothole",
    "open_manhole_hazard": "manhole",
    "water_drainage_issue": "flood",
    "pipeline_burst_drainage": "flood",
    "traffic_congestion": "traffic",
    "road_safety_equipment": "cones",
}


def dh(p):
    a = np.asarray(Image.open(p).convert("L").resize((9, 8)), dtype=np.int16)
    return (a[:, 1:] > a[:, :-1]).flatten()


def pick(paths, n, seed=0):
    """Random sample after dropping near-identical consecutive video frames (dHash <= 4)."""
    random.Random(seed).shuffle(paths)
    kept, hashes = [], []
    for p in paths:
        h = dh(p)
        if any((h != k).sum() <= 4 for k in hashes):
            continue
        kept.append(p)
        hashes.append(h)
        if len(kept) >= n:
            break
    return kept


def build():
    f = SRC / "fire-detection-from-cctv" / "data" / "img_data" / "test"
    groups = {
        "fire": pick(sorted((f / "fire").glob("*")), 57),
        "smoke": pick(sorted((f / "smoke").glob("*")), 30),
        "cctv_clean": pick(sorted((f / "default").glob("*")), 60)
        + pick(sorted((SRC / "road-accidents-from-cctv-footages-dataset" / "NonAccident" / "NonAccident").glob("*")), 200, seed=1),
        "garbage": pick(sorted((SRC / "garbage-detection-using-cctv" / "valid" / "images").glob("*")), 100, seed=2),
    }
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    labels = {}
    for g, ps in groups.items():
        for i, p in enumerate(ps):
            name = f"{g}_{i:03d}{p.suffix.lower()}"
            shutil.copy2(p, OUT / name)
            labels[name] = g
    (OUT / "labels.json").write_text(json.dumps(labels, indent=1))
    print({g: len(v) for g, v in groups.items()})


def evaluate(videos: bool, source: str = "citizen"):
    from app.services.orchestrator import orchestrator
    labels = json.loads((OUT / "labels.json").read_text())
    names = sorted(labels)
    orchestrator.dispatch_and_orchestrate(str(OUT / names[0]), "")  # warm-up
    res, times = {}, []
    for n in names:
        t = time.perf_counter()
        r = orchestrator.dispatch_and_orchestrate(str(OUT / n), "", source=source)
        times.append(time.perf_counter() - t)
        found = {INTENT_GROUP.get(h.get("intent")) for h in (r.get("hazards") or [])} | {INTENT_GROUP.get(r.get("intent"))}
        found.discard(None)
        res[n] = (labels[n], found, r.get("review_status"))

    by = defaultdict(list)
    for n, (g, found, rs) in res.items():
        by[g].append((n, found, rs))
    print(f"\nCCTV benchmark [source={source}] — {len(names)} images, avg {1000*np.mean(times):.0f} ms/image")
    for g in ("fire", "smoke", "garbage"):
        rows = by.get(g, [])
        if not rows:
            continue
        hit = [r for r in rows if (("fire" if g == "smoke" else g) in r[1])]
        print(f"  {g:10s} detected {len(hit)}/{len(rows)} ({len(hit)/len(rows):.0%})  | reported as: "
              f"{dict(Counter(x for r in rows for x in (r[1] or {'nothing'})))}")
    clean = by.get("cctv_clean", [])
    for label, sel in (("shop frames (cut from fire videos)", [r for r in clean if int(r[0][11:14]) < 60]),
                       ("street CCTV", [r for r in clean if int(r[0][11:14]) >= 60])):
        f_ = [r for r in sel if r[1]]
        print(f"  {label}: false alarms {len(f_)}/{len(sel)} ({len(f_)/max(1,len(sel)):.0%}) {dict(Counter(x for r in f_ for x in r[1]))}")
    fa = [r for r in clean if r[1]]
    auto = [r for r in fa if r[2] == "auto_alert"]
    print(f"  cctv_clean false alarms {len(fa)}/{len(clean)} ({len(fa)/max(1,len(clean)):.0%}), "
          f"auto-alerts {len(auto)} | by hazard: {dict(Counter(x for r in fa for x in r[1]))}")
    print("    examples:", [r[0] for r in fa[:12]])

    if videos:
        vd = SRC / "fire-detection-from-cctv" / "data" / "data" / "video_data" / "test_videos"
        for v in sorted(vd.glob("*.mp4")):
            r = orchestrator.analyze_media(str(v), "", source=source)
            print(f"  video {v.name}: {r.get('intent')} ({r.get('review_status')}) {r.get('video_analysis', {}).get('votes')}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--videos", action="store_true")
    ap.add_argument("--source", default="cctv", choices=["cctv", "citizen"], help="cctv = CCTV evidence policy (default)")
    a = ap.parse_args()
    if a.build:
        build()
    else:
        evaluate(a.videos, a.source)
