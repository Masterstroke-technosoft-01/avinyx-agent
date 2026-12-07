"""
Full-pipeline fire benchmark on datasets/video_fire_test (frames of held-out Creative Commons videos,
built by scripts/build_fire_v4.py; never trained on). Reports fire found / false alarms per frame and per video.
Usage: .venv\Scripts\python.exe scripts\eval_video_fire.py [--source cctv]
"""
import json, logging, os, sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("YOLO_CONFIG_DIR", str(ROOT / ".ultralytics"))
logging.disable(logging.WARNING)
D = ROOT / "datasets" / "video_fire_test"


def main():
    from app.services.orchestrator import orchestrator
    src = sys.argv[sys.argv.index("--source") + 1] if "--source" in sys.argv else None
    labels = json.loads((D / "labels.json").read_text())
    res = {}
    for n, lab in sorted(labels.items()):
        kw = {"source": src} if src else {}
        r = orchestrator.dispatch_and_orchestrate(str(D / n), "", **kw)
        found = {h["intent"] for h in r.get("hazards") or []} | {r.get("intent")}
        res[n] = (lab, "hazardous_emergency" in found)
    pos = [n for n, (l, _) in res.items() if l == "fire"]
    neg = [n for n, (l, _) in res.items() if l != "fire"]
    hit = [n for n in pos if res[n][1]]
    fa = [n for n in neg if res[n][1]]
    print(f"fire frames found {len(hit)}/{len(pos)} ({len(hit)/max(1,len(pos)):.0%}) | false alarms {len(fa)}/{len(neg)} ({len(fa)/max(1,len(neg)):.0%})")
    per = defaultdict(lambda: [0, 0])
    for n, (l, f) in res.items():
        per[(n.split("__")[0], l)][0] += f; per[(n.split("__")[0], l)][1] += 1
    for (v, l), (k, t) in sorted(per.items()):
        print(f"  {v:20s} {l:6s} flagged {k}/{t}")
    print("false alarms:", fa[:12])


if __name__ == "__main__":
    main()
