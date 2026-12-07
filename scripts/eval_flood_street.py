r"""
Full-pipeline flood benchmark on datasets/flood_street_v5/test (flooded / normal Asian streets, split by camera
and place; labels.json lists source, group and split). CCTV images run with source="cctv" like the live cameras,
photos as citizen uploads.
Usage: .venv\Scripts\python.exe scripts\eval_flood_street.py [--all-floods]   (also score the train-split floods;
       only meaningful for models that were not trained on them)
"""
import json, logging, os, sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
os.environ.setdefault("YOLO_CONFIG_DIR", str(ROOT / ".ultralytics"))
logging.disable(logging.WARNING)
D = ROOT / "datasets" / "flood_street_v5"


def main():
    from app.services.orchestrator import orchestrator
    from eval_hazard_realworld import FLOOD_INTENTS
    rows = [r for r in json.loads((D / "labels.json").read_text(encoding="utf-8"))
            if r["split"] == "test" or ("--all-floods" in sys.argv and r["label"] == "flood")]
    agg, per, missed, other = defaultdict(lambda: [0, 0]), defaultdict(lambda: [0, 0]), Counter(), Counter()
    out = []
    for r in rows:
        a = orchestrator.dispatch_and_orchestrate(str(D / r["file"]), "", source="cctv" if r["kind"] == "cctv" else "citizen")
        found = {h["intent"] for h in a.get("hazards") or []} | {a.get("intent")}
        hit = bool(found & FLOOD_INTENTS)
        for d, k in ((agg, (r["split"], r["label"], r["kind"])), (per, (r["split"], r["label"], r["group"]))):
            d[k][0] += hit; d[k][1] += 1
        if r["label"] == "flood" and not hit:
            missed[a.get("intent")] += 1
        if r["label"] == "normal":
            other.update(found - FLOOD_INTENTS - {None, "no_civic_hazard_detected"})
        out.append({"file": r["file"], "flood_alert": hit, "found": sorted(x for x in found if x)})
    for k, (h, n) in sorted(agg.items()):
        print(f"{' / '.join(k):24s} flood alert on {h}/{n} ({h/n:.0%})")
    print("\nby place:")
    for k, (h, n) in sorted(per.items()):
        print(f"  {' / '.join(k):34s} {h}/{n}")
    print("missed floods reported as:", dict(missed), "\nother hazards on normal streets:", dict(other))
    (D / "last_eval.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
