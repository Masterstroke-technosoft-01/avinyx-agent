r"""
Full citizen pipeline with the flood models swapped IN MEMORY (live weight files are not touched): live (v1+v5) vs the v7 candidates.
v7a = verifier candidate, v7b = main classifier candidate. All photos are held-out test photos.
Usage: .venv\Scripts\python.exe scripts\eval_flood_v7.py   (resumes; "report" only prints)
"""
import json, logging, os, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("YOLO_CONFIG_DIR", str(ROOT / ".ultralytics"))
from ultralytics import YOLO  # noqa: E402
from app.services.agents import water_drainage_agent as w  # noqa: E402
from app.services.orchestrator import orchestrator  # noqa: E402
from eval_hazard_realworld import FLOOD_INTENTS, POTHOLE_INTENTS  # noqa: E402

DS, R = ROOT / "datasets", ROOT / "runs" / "kaggle_flood_v7"
WT = ROOT / "app" / "models" / "weights"
M = {"v1": WT / "waterlogging_best.pt", "v5": WT / "waterlogging_v2_best.pt",
     "v7a": R / "waterlogging_v7a_best.pt", "v7b": R / "waterlogging_v7b_best.pt"}
COMBOS = (("v1", "v5"), ("v1", "v7a"), ("v7b", "v5"), ("v7b", "v7a"))
EXT = {".jpg", ".jpeg", ".png", ".webp"}


def sets():
    d = DS / "hazard_realworld_test"
    for n, lab in sorted(json.loads((d / "labels.json").read_text()).items()):
        yield "realworld", lab, d / n
    for name, d in (("underpass", DS / "underpass_v7" / "test"), ("street", DS / "flood_street_v5" / "test")):
        for c in sorted(x for x in d.iterdir() if x.is_dir()):
            for p in sorted(c.iterdir()):
                if p.suffix.lower() in EXT:
                    yield name, "flood" if c.name.startswith("flood") else "other", p
    for p in sorted((DS / "hazard_user_floods").iterdir()):
        if p.suffix.lower() in EXT:
            yield "user", "flood", p


def batch(main_, ver, limit):
    """Run up to `limit` not yet done photos. A photo is saved only when no agent failed on it (e.g. out of memory)."""
    f = R / f"pipe_{main_}_{ver}.jsonl"
    done = {tuple(json.loads(x)[:3:2]) for x in f.read_text().splitlines()} if f.exists() else set()
    todo = [x for x in sets() if (x[0], x[2].name) not in done]
    errs = []
    h = logging.Handler(logging.ERROR)
    h.emit = lambda r: errs.append(r.getMessage())
    olog = sys.modules["app.services.orchestrator"].logger
    olog.addHandler(h)
    w._waterlogging_model, w._waterlogging_v2_model = YOLO(M[main_]), YOLO(M[ver])
    with f.open("a") as o:
        for s, lab, p in todo[:limit]:
            r = orchestrator.dispatch_and_orchestrate(str(p), "")
            if errs:
                sys.exit(f"agent error on {p.name}: {errs[0][:200]}")
            k = {x["intent"] for x in r.get("hazards") or []} | {r.get("intent")}
            o.write(json.dumps([s, lab, p.name, bool(k & FLOOD_INTENTS), bool(k & POTHOLE_INTENTS)]) + chr(10))
            o.flush()
    print("LEFT", max(0, len(todo) - limit))


def report():
    n = len(list(sets()))
    for a, b in COMBOS:
        f = R / f"pipe_{a}_{b}.jsonl"
        rows = [json.loads(x) for x in f.read_text().splitlines()] if f.exists() else []
        print(f"== {a}+{b} ({len(rows)}/{n} photos)" + ("" if len(rows) == n else "  INCOMPLETE"))
        for s in ("underpass", "realworld", "street", "user"):
            pos, neg = [x for x in rows if x[0] == s and x[1] == "flood"], [x for x in rows if x[0] == s and x[1] != "flood"]
            print(f"  {s:10s} floods {sum(x[3] for x in pos)}/{len(pos)} | false floods {sum(x[3] for x in neg)}/{len(neg)}")
        ph = [x for x in rows if x[1] == "pothole"]
        print(f"  potholes {sum(x[4] for x in ph)}/{len(ph)} | user:", {x[2]: x[3] for x in rows if x[0] == "user"})


def main():
    if len(sys.argv) > 2:
        return batch(sys.argv[1], sys.argv[2], 100)
    if sys.argv[1:] != ["report"]:
        for a, b in COMBOS:
            fails = 0
            while fails < 5:  # a fresh process per 100 photos keeps memory low
                r = subprocess.run([sys.executable, __file__, a, b], capture_output=True, text=True, errors="replace")
                if r.returncode == 0 and "LEFT 0" in r.stdout:
                    break
                if r.returncode:
                    fails += 1
                    print(a, b, "retry", fails, r.stderr[-300:], flush=True)
                    time.sleep(60)
    report()


if __name__ == "__main__":
    main()
