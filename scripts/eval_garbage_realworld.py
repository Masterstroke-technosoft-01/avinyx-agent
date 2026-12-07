"""
Image-level garbage benchmark on REAL citizen uploads (datasets/garbage_realworld_test).
labels.json: {filename: 1 (garbage) | 0 (no garbage)} — hand-labelled, never used for training.

Usage:
  .venv\\Scripts\\python.exe scripts\\eval_garbage_realworld.py model1.pt [model2.pt ...] [--e2e]
"""
import argparse
import json
import os
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("YOLO_CONFIG_DIR", str(ROOT / ".ultralytics"))
D = ROOT / "datasets" / "garbage_realworld_test"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("models", nargs="*")
    ap.add_argument("--imgsz", type=int, default=640)
    ap.add_argument("--e2e", action="store_true", help="also run the full orchestrator pipeline")
    a = ap.parse_args()
    labels = json.loads((D / "labels.json").read_text())
    names = sorted(labels)
    y = np.array([labels[n] for n in names], dtype=bool)
    print(f"Real-world set: {len(names)} images ({y.sum()} garbage / {(~y).sum()} clean)")

    from ultralytics import YOLO
    for mp in a.models:
        m = YOLO(mp)
        conf = np.array([max([0.0] + m(str(D / n), conf=0.05, imgsz=a.imgsz, verbose=False)[0].boxes.conf.tolist()) for n in names])
        print(f"\n{mp}")
        for thr in (0.25, 0.35, 0.5):
            f = conf >= thr
            acc = (f == y).mean()
            print(f"  thr={thr}: garbage found {f[y].mean():.0%} | clean false-alarm {f[~y].mean():.0%} | accuracy {acc:.0%}")
        missed = [n for n, c, t in zip(names, conf, y) if t and c < 0.35]
        print("  missed @0.35:", missed[:12])

    if a.e2e:
        from app.services.orchestrator import orchestrator
        flags = []
        for n in names:
            r = orchestrator.dispatch_and_orchestrate(str(D / n), "")
            flags.append("sanitation_agent" in (r.get("assigned_agents") or []) or r.get("intent") == "sanitation_waste_overflow")
        f = np.array(flags)
        print(f"\nEND-TO-END pipeline: garbage found {f[y].mean():.0%} | clean false-alarm {f[~y].mean():.0%} | accuracy {(f == y).mean():.0%}")


if __name__ == "__main__":
    main()
