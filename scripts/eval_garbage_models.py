"""
Garbage model benchmark (Step 1 of the garbage-accuracy plan).

Evaluates every candidate garbage detector on the SAME test split with the SAME metric code,
so numbers are directly comparable (the metrics stored inside each .pt came from different
val sets and cannot be compared).

Reports per model:
  - box-level AP50, and P / R / F1 at the production threshold (0.35) and at the best-F1 threshold
  - image-level: % of garbage images with >= 1 detection, % of clean images falsely flagged
  - recall broken down by data source (filename prefix)

Optional --e2e runs the full CivicHazardOrchestrator pipeline (what citizens actually get)
and reports image-level hit / false-alarm rates for the sanitation route.

Usage:
  .venv\\Scripts\\python.exe scripts\\eval_garbage_models.py [--split test] [--e2e] [--limit N]
"""

import argparse
import hashlib
import json
import os
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("YOLO_CONFIG_DIR", str(ROOT / ".ultralytics"))
os.environ.setdefault("MPLCONFIGDIR", str(ROOT / ".matplotlib"))

DS = ROOT / "datasets" / "garbage"
W = ROOT / "app" / "models" / "weights"
IMG_EXT = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}

CANDIDATES = {
    "A_deployed_kaggle_v8m": (W / "garbage_best.pt", "v8", 640),
    "B_expanded_v8n": (ROOT / "runs/detect/garbage_expanded/weights/best.pt", "v8", 416),
    "C_retrained_v8n_pre_rf": (ROOT / "runs/detect/garbage_retrained/weights/best.pt", "v8", 416),
    "D_old_3epoch": (W / "garbage_best.backup.pt", "v8", 640),
    "E_best1000_yolov5": (W / "best1000.pt", "v5", 640),
}
PROD_CONF = 0.35


def source_of(name: str) -> str:
    s = re.sub(r"\.(rf\.)?.*$", "", name)
    s = re.sub(r"_(train|val|test)?_?\d+$", "", s)
    s = re.sub(r"\d+$", "", s).rstrip("_")
    return s or "other"


def load_split(split):
    items = []
    for img in sorted((DS / "images" / split).iterdir()):
        if img.suffix.lower() not in IMG_EXT:
            continue
        lbl = DS / "labels" / split / f"{img.stem}.txt"
        boxes = []
        if lbl.exists():
            for line in lbl.read_text(encoding="utf-8", errors="ignore").splitlines():
                p = line.split()
                if len(p) >= 5:
                    cx, cy, bw, bh = map(float, p[1:5])
                    boxes.append([cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2])
        items.append((img, np.array(boxes, dtype=float).reshape(-1, 4)))
    return items


def leakage_check(split):
    def hashes(sp):
        d = DS / "images" / sp
        return {hashlib.sha256(p.read_bytes()).hexdigest(): p.name for p in d.iterdir() if p.is_file()} if d.exists() else {}
    test_h = hashes(split)
    other = {}
    for sp in ("train", "val", "test"):
        if sp != split:
            other.update(hashes(sp))
    dup = [test_h[h] for h in test_h if h in other]
    return len(test_h), dup


def iou(a, b):
    x1 = np.maximum(a[:, None, 0], b[None, :, 0]); y1 = np.maximum(a[:, None, 1], b[None, :, 1])
    x2 = np.minimum(a[:, None, 2], b[None, :, 2]); y2 = np.minimum(a[:, None, 3], b[None, :, 3])
    inter = np.clip(x2 - x1, 0, None) * np.clip(y2 - y1, 0, None)
    aa = (a[:, 2] - a[:, 0]) * (a[:, 3] - a[:, 1]); ab = (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1])
    return inter / (aa[:, None] + ab[None, :] - inter + 1e-9)


def match(preds, gts, thr=0.5):
    """preds: (N,5) xyxyn+conf sorted desc. Returns tp flags."""
    tp = np.zeros(len(preds), dtype=bool)
    if len(preds) == 0 or len(gts) == 0:
        return tp
    ious = iou(preds[:, :4], gts)
    used = np.zeros(len(gts), dtype=bool)
    for i in range(len(preds)):
        j = int(np.argmax(np.where(used, -1, ious[i])))
        if not used[j] and ious[i, j] >= thr:
            tp[i] = True; used[j] = True
    return tp


def predict_fn(path, kind, imgsz):
    if kind == "v8":
        from ultralytics import YOLO
        m = YOLO(str(path))
        def f(img):
            r = m(str(img), conf=0.001, imgsz=imgsz, verbose=False, max_det=100)[0]
            if len(r.boxes) == 0:
                return np.zeros((0, 5))
            return np.hstack([r.boxes.xyxyn.cpu().numpy(), r.boxes.conf.cpu().numpy()[:, None]])
        return f
    import torch
    m = torch.hub.load(str(ROOT / "datasets" / "yolov5"), "custom", path=str(path), source="local", verbose=False)
    m.conf = 0.001; m.iou = 0.45; m.max_det = 100
    def f(img):
        r = m(str(img), size=imgsz)
        return r.xyxyn[0].cpu().numpy()[:, :5] if len(r.xyxyn[0]) else np.zeros((0, 5))
    return f


def evaluate_model(name, fn, items):
    all_conf, all_tp, n_gt = [], [], 0
    per_img = []  # (source, n_gt, preds, tp)
    t0 = time.time()
    for img, gts in items:
        p = fn(img)
        p = p[np.argsort(-p[:, 4])] if len(p) else p
        tp = match(p, gts)
        all_conf += list(p[:, 4]); all_tp += list(tp); n_gt += len(gts)
        per_img.append((source_of(img.name), gts, p, tp))
    ms = (time.time() - t0) / max(1, len(items)) * 1000

    order = np.argsort(-np.array(all_conf)); conf = np.array(all_conf)[order]; tps = np.array(all_tp)[order]
    ctp = np.cumsum(tps); cfp = np.cumsum(~tps)
    rec = ctp / max(1, n_gt); prec = ctp / np.maximum(1, ctp + cfp)
    mrec = np.concatenate([[0], rec, [1]]); mpre = np.concatenate([[1], prec, [0]])
    mpre = np.flip(np.maximum.accumulate(np.flip(mpre)))
    ap50 = float(np.sum((mrec[1:] - mrec[:-1]) * mpre[1:]))

    def at(th):
        k = int(np.sum(conf >= th))
        P = float(ctp[k - 1] / k) if k else 0.0
        R = float(ctp[k - 1] / max(1, n_gt)) if k else 0.0
        F = 2 * P * R / (P + R + 1e-9)
        pos = [x for x in per_img if len(x[1])]; neg = [x for x in per_img if not len(x[1])]
        img_hit = np.mean([bool((x[2][:, 4] >= th).any()) if len(x[2]) else False for x in pos]) if pos else 0
        img_fa = np.mean([bool((x[2][:, 4] >= th).any()) if len(x[2]) else False for x in neg]) if neg else 0
        return dict(thr=round(th, 3), P=round(P, 3), R=round(R, 3), F1=round(F, 3),
                    img_hit=round(float(img_hit), 3), img_false_alarm=round(float(img_fa), 3))

    f1 = 2 * prec * rec / (prec + rec + 1e-9)
    best_thr = float(conf[int(np.argmax(f1))]) if len(conf) else PROD_CONF

    by_src = defaultdict(lambda: [0, 0, 0])  # gt, tp@prod, images
    for src, gts, p, tp in per_img:
        by_src[src][0] += len(gts); by_src[src][2] += 1
        by_src[src][1] += int(np.sum(tp & (p[:, 4] >= PROD_CONF))) if len(p) else 0

    return dict(model=name, AP50=round(ap50, 3), ms_per_img=round(ms, 1),
                at_prod=at(PROD_CONF), at_best=at(best_thr),
                recall_by_source={k: f"{v[1]}/{v[0]} ({v[1]/max(1,v[0]):.0%}) imgs={v[2]}" for k, v in sorted(by_src.items())})


def run_e2e(items):
    from app.services.orchestrator import orchestrator
    stats = defaultdict(lambda: [0, 0])  # [flagged, total] per (is_pos)
    by_src = defaultdict(lambda: [0, 0])
    misses, false_alarms = [], []
    t0 = time.time()
    for img, gts in items:
        res = orchestrator.dispatch_and_orchestrate(str(img), "")
        flagged = "sanitation_agent" in (res.get("assigned_agents") or []) or res.get("intent") == "sanitation_waste_overflow"
        pos = len(gts) > 0
        stats[pos][0] += flagged; stats[pos][1] += 1
        if pos:
            s = source_of(img.name); by_src[s][0] += flagged; by_src[s][1] += 1
            if not flagged:
                misses.append((img.name, res.get("intent")))
        elif flagged:
            false_alarms.append(img.name)
    return dict(
        garbage_images_detected=f"{stats[True][0]}/{stats[True][1]} ({stats[True][0]/max(1,stats[True][1]):.1%})",
        clean_images_false_alarm=f"{stats[False][0]}/{stats[False][1]} ({stats[False][0]/max(1,stats[False][1]):.1%})",
        ms_per_img=round((time.time() - t0) / max(1, len(items)) * 1000, 1),
        hit_rate_by_source={k: f"{v[0]}/{v[1]} ({v[0]/max(1,v[1]):.0%})" for k, v in sorted(by_src.items())},
        miss_routed_to=_count([m[1] for m in misses]),
        sample_misses=[m[0] for m in misses[:15]],
        false_alarms=false_alarms[:15],
    )


def _count(xs):
    d = defaultdict(int)
    for x in xs:
        d[str(x)] += 1
    return dict(sorted(d.items(), key=lambda kv: -kv[1]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="test")
    ap.add_argument("--e2e", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--models", default="", help="comma-separated subset of candidate names")
    ap.add_argument("--out", default=str(ROOT / "runs" / "garbage_benchmark.json"))
    ap.add_argument("--dataset", default="garbage", help="folder under datasets/ (e.g. garbage_v2)")
    ap.add_argument("--extra", default="", help="extra candidate as name=path.pt (v8)")
    args = ap.parse_args()
    global DS
    DS = ROOT / "datasets" / args.dataset
    if args.extra:
        n, p = args.extra.split("=", 1)
        p, _, sz = p.partition("@")          # name=path.pt[@imgsz]
        CANDIDATES[n] = (Path(p), "v8", int(sz or 640))

    items = load_split(args.split)
    if args.limit:
        items = items[:args.limit]
    n_total, dups = leakage_check(args.split)
    print(f"Split '{args.split}': {len(items)} images, {sum(len(g) for _, g in items)} boxes, "
          f"{sum(1 for _, g in items if not len(g))} clean/negative images")
    print(f"Leakage: {len(dups)} test images are byte-identical to train/val images {dups[:5]}")

    report = {"split": args.split, "n_images": len(items), "leaked_duplicates": len(dups), "models": [], "e2e": None}
    names = [n for n in CANDIDATES if not args.models or n in args.models.split(",")]
    for name in names:
        path, kind, imgsz = CANDIDATES[name]
        if not path.exists():
            print(f"skip {name}: {path} missing"); continue
        print(f"\n=== {name} ({path.name}, imgsz={imgsz}) ===", flush=True)
        r = evaluate_model(name, predict_fn(path, kind, imgsz), items)
        print(json.dumps(r, indent=2), flush=True)
        report["models"].append(r)

    if args.e2e:
        print("\n=== END-TO-END orchestrator (deployed pipeline) ===", flush=True)
        report["e2e"] = run_e2e(items)
        print(json.dumps(report["e2e"], indent=2))

    Path(args.out).write_text(json.dumps(report, indent=2))
    print("\nSUMMARY (box AP50 | P/R/F1 @0.35 | best-F1 thr -> P/R/F1 | img hit / false-alarm @best | ms)")
    for r in report["models"]:
        a, b = r["at_prod"], r["at_best"]
        print(f"{r['model']:<26} AP50={r['AP50']:.3f} | {a['P']:.2f}/{a['R']:.2f}/{a['F1']:.2f} | "
              f"thr={b['thr']:.2f} -> {b['P']:.2f}/{b['R']:.2f}/{b['F1']:.2f} | "
              f"{b['img_hit']:.0%} / {b['img_false_alarm']:.0%} | {r['ms_per_img']}ms")
    print(f"Saved -> {args.out}")


if __name__ == "__main__":
    main()
