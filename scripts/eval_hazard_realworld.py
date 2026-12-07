"""
Full-pipeline pothole / flood benchmark on datasets/hazard_realworld_test (held-out real photos).
Usage: .venv\\Scripts\\python.exe scripts\\eval_hazard_realworld.py
"""
import json
import os
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("YOLO_CONFIG_DIR", str(ROOT / ".ultralytics"))
D = ROOT / "datasets" / "hazard_realworld_test"
POTHOLE_INTENTS = {"road_hazard_pothole"}
FLOOD_INTENTS = {"water_drainage_issue", "pipeline_burst_drainage", "waterlogging", "street_flooding"}


def main():
    from app.services.orchestrator import orchestrator
    labels = json.loads((D / "labels.json").read_text())
    res = {}
    for n, lab in sorted(labels.items()):
        r = orchestrator.dispatch_and_orchestrate(str(D / n), "")
        # all reported hazards (primary + secondary), not only the primary intent
        found = {h["intent"] for h in r.get("hazards") or []} | {r.get("intent")}
        res[n] = (lab, r.get("intent"), found)
    multi = sum(1 for _, _, f in res.values() if len(f - {None, "no_civic_hazard_detected"}) > 1)
    print(f"multi-hazard reports: {multi}/{len(res)}")
    for cls, intents in (("pothole", POTHOLE_INTENTS), ("flood", FLOOD_INTENTS)):
        pos = [n for n, (l, _, _) in res.items() if l == cls]
        neg = [n for n, (l, _, _) in res.items() if l != cls]
        hit = [n for n in pos if res[n][2] & intents]
        fa = [n for n in neg if res[n][2] & intents]
        print(f"{cls:8s} found {len(hit)}/{len(pos)} ({len(hit)/max(1,len(pos)):.0%}) | false alarm {len(fa)}/{len(neg)} ({len(fa)/max(1,len(neg)):.0%})")
        by = Counter(n.rsplit('_', 1)[0] for n in pos if n not in hit)
        print("   missed by source:", dict(by), "| missed ->", dict(Counter(res[n][1] for n in pos if n not in hit)))
        print("   false alarms:", fa[:10])


if __name__ == "__main__":
    main()
