"""
Build datasets/garbage_v2 — a clean, single-rule garbage detection dataset.

Labelling rule: ONE BOX PER GARBAGE PILE / LITTER REGION (not per item).

Sources
  + road-garbage-detection (Roboflow zip, project-o3ot9 v3)
      - keep 1 image per (split, base photo) -> drops Roboflow augmented copies
      - polygons -> bbox; nearby item boxes merged into one litter-region box
      - images whose largest region < MIN_REGION_AREA are dropped (single tiny item = ambiguous)
  + Piles-Of-Garbage (Kaggle hammadarshad18/garbage-detection, CC0)
      - only class 0 (garbage pile); class 1 (bins/bags/cups) & 2 (single bottles) dropped
  + datacluster_trash, vishvas (existing datasets/garbage, original split)
  + negatives: hardneg_gb_*, safeobj_* (existing) + unified_civic/normal (clean roads)
  - DROPPED: rf_gb_* (product photos on white background, not street garbage)

All images are SHA-256 de-duplicated across the whole dataset (first split wins: test > val > train).

Usage:
  .venv\\Scripts\\python.exe scripts\\build_garbage_v2.py [--dry-run]
"""

import argparse
import hashlib

import shutil
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DS = ROOT / "datasets"
OUT = DS / "garbage_v2"
ROAD_ZIP = DS / "_roboflow_downloads" / "project-o3ot9__road-garbage-detection-9lh5p.zip"
HAMMAD = DS / "_kaggle_downloads" / "hammad_piles" / "Piles-Of-Garbage" / "obj"
OLD = DS / "garbage"
UNIFIED_NORMAL = DS / "unified_civic"
DHAKA = DS / "_kaggle_downloads" / "dhaka_vispol" / "vispol-dhaka-streets"   # MIT; class 3 = garbage
DHAKA_GARBAGE_CLASS = "3"
DHAKA_HARDNEG_CLASSES = {"1", "2"}   # bricks / construction material — look like piles, are not garbage
DHAKA_MAX_NEG = 300
PSEUDO = DS / "_pseudo_labels"       # optional: <name>/images + <name>/labels (reviewed pseudo-labels)

IMG_EXT = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
MERGE_MARGIN = 0.05      # normalized distance under which item boxes join one region
MIN_REGION_AREA = 0.01   # drop images whose largest litter region is < 1% of the frame
MIN_BOX_AREA = 0.0015    # drop specks when a bigger region exists in the same image
SPLIT_PRIORITY = {"test": 0, "val": 1, "train": 2}


def split_by_hash(key: str, val=0.15, test=0.15) -> str:
    r = int(hashlib.md5(key.encode()).hexdigest()[:8], 16) / 0xFFFFFFFF
    return "test" if r < test else "val" if r < test + val else "train"


def parse_yolo(text: str):
    boxes = []
    for line in text.splitlines():
        p = line.split()
        if len(p) < 5:
            continue
        c, v = p[0], list(map(float, p[1:]))
        if len(v) == 4:
            cx, cy, w, h = v
            boxes.append((c, max(0, cx - w / 2), max(0, cy - h / 2), min(1, cx + w / 2), min(1, cy + h / 2)))
        elif len(v) >= 6:
            xs, ys = v[0::2], v[1::2]
            boxes.append((c, max(0, min(xs)), max(0, min(ys)), min(1, max(xs)), min(1, max(ys))))
    return boxes


def merge_regions(boxes, margin=MERGE_MARGIN):
    """Union item boxes whose margin-expanded extents touch -> pile / litter-region boxes."""
    regs = [list(b) for b in boxes]
    changed = True
    while changed:
        changed = False
        out = []
        while regs:
            a = regs.pop()
            i = 0
            while i < len(regs):
                b = regs[i]
                if not (a[2] + margin < b[0] or b[2] + margin < a[0] or a[3] + margin < b[1] or b[3] + margin < a[1]):
                    a = [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]
                    regs.pop(i)
                    changed = True
                else:
                    i += 1
            out.append(a)
        regs = out
    return regs


def area(b):
    return max(0, b[2] - b[0]) * max(0, b[3] - b[1])


def finalize(boxes):
    if not boxes:
        return []
    big = max(area(b) for b in boxes)
    return [b for b in boxes if area(b) >= MIN_BOX_AREA or area(b) == big]


def to_lines(boxes):
    lines = []
    for x1, y1, x2, y2 in boxes:
        w, h = x2 - x1, y2 - y1
        if w > 0 and h > 0:
            lines.append(f"0 {x1 + w / 2:.6f} {y1 + h / 2:.6f} {w:.6f} {h:.6f}")
    return lines


def collect():
    """Yield dicts: split, name, ext, data(bytes), lines(list[str]), source."""
    items, stats = [], Counter()

    # 1. Road-garbage (Roboflow) — one image per (split, base), merged regions
    with zipfile.ZipFile(ROAD_ZIP) as z:
        names = set(z.namelist())
        groups = defaultdict(list)
        for n in names:
            for zsp, sp in (("train", "train"), ("valid", "val"), ("test", "test")):
                if n.startswith(f"{zsp}/images/") and Path(n).suffix.lower() in IMG_EXT:
                    groups[(zsp, sp, Path(n).name.split(".rf.")[0])].append(n)
        for (zsp, sp, base), members in sorted(groups.items()):
            n = sorted(members)[0]
            lbl = f"{zsp}/labels/{Path(n).stem}.txt"
            raw = parse_yolo(z.read(lbl).decode("utf-8", "ignore")) if lbl in names else []
            regions = finalize(merge_regions([b[1:] for b in raw]))
            if not regions or max(area(r) for r in regions) < MIN_REGION_AREA:
                stats["road_dropped_tiny_or_empty"] += 1
                continue
            # Roboflow's own split puts ~55% in valid/test; re-split 70/15/15 grouped by base name
            sp = split_by_hash(f"road::{base}")
            items.append(dict(split=sp, name=f"road_{zsp}_{base}", ext=Path(n).suffix.lower(),
                              data=z.read(n), lines=to_lines(regions), source="road_garbage"))
            stats["road_kept"] += 1

    # 2. Piles-Of-Garbage (Kaggle) — class 0 only
    for img in sorted(HAMMAD.iterdir()):
        if img.suffix.lower() not in IMG_EXT:
            continue
        t = img.with_suffix(".txt")
        raw = parse_yolo(t.read_text(encoding="utf-8", errors="ignore")) if t.exists() else []
        piles = [b[1:] for b in raw if b[0] == "0"]
        if not piles:
            stats["hammad_dropped_no_pile_class"] += 1
            continue
        items.append(dict(split=split_by_hash(img.stem), name=f"piles_{img.stem}", ext=img.suffix.lower(),
                          data=img.read_bytes(), lines=to_lines(finalize(merge_regions(piles, 0.0))), source="piles_kaggle"))
        stats["hammad_kept"] += 1

    # 3. Existing datacluster / vishvas positives + hard negatives (original split)
    keep_prefixes = ("datacluster_trash", "vishvas", "hardneg_gb", "safeobj_")
    for sp in ("train", "val", "test"):
        for img in sorted((OLD / "images" / sp).iterdir()):
            if img.suffix.lower() not in IMG_EXT or not img.name.startswith(keep_prefixes):
                continue
            t = OLD / "labels" / sp / f"{img.stem}.txt"
            raw = parse_yolo(t.read_text(encoding="utf-8", errors="ignore")) if t.exists() else []
            src = next(p for p in keep_prefixes if img.name.startswith(p)).rstrip("_")
            lines = to_lines(finalize([b[1:] for b in raw])) if raw else []
            items.append(dict(split=sp, name=f"old_{img.stem}", ext=img.suffix.lower(),
                              data=img.read_bytes(), lines=lines, source=src))
            stats[f"old_{src}"] += 1

    # 3b. Dhaka street visual-pollution (South-Asian streets): class 3 -> garbage, bricks/construction -> hard negatives
    if DHAKA.exists():
        neg_pool = []
        for t in sorted((DHAKA / "annotations").glob("*.txt")):
            img = DHAKA / "images" / f"{t.stem}.jpg"
            if not img.exists():
                continue
            raw = parse_yolo(t.read_text(encoding="utf-8", errors="ignore"))
            g = [b[1:] for b in raw if b[0] == DHAKA_GARBAGE_CLASS]
            sp = split_by_hash(f"dhaka::{t.stem}")
            if g:
                items.append(dict(split=sp, name=f"dhaka_{t.stem}", ext=".jpg", data=img.read_bytes(),
                                  lines=to_lines(finalize(merge_regions(g, 0.0))), source="dhaka_garbage"))
                stats["dhaka_garbage"] += 1
            elif any(b[0] in DHAKA_HARDNEG_CLASSES for b in raw):
                neg_pool.append((sp, t.stem, img))
        for sp, stem, img in neg_pool[:DHAKA_MAX_NEG]:
            items.append(dict(split=sp, name=f"dhakaneg_{stem}", ext=".jpg", data=img.read_bytes(), lines=[], source="neg_dhaka_bricks"))
            stats["neg_dhaka_bricks"] += 1

    # 3c. Reviewed pseudo-labelled sets (e.g. SpotGarbage/GINI)
    if PSEUDO.exists():
        for sub in sorted(p for p in PSEUDO.iterdir() if p.is_dir()):
            for img in sorted((sub / "images").iterdir()):
                if img.suffix.lower() not in IMG_EXT:
                    continue
                t = sub / "labels" / f"{img.stem}.txt"
                raw = parse_yolo(t.read_text(encoding="utf-8", errors="ignore")) if t.exists() else []
                items.append(dict(split=split_by_hash(f"{sub.name}::{img.stem}"), name=f"{sub.name}_{img.stem}",
                                  ext=img.suffix.lower(), data=img.read_bytes(),
                                  lines=to_lines([b[1:] for b in raw]), source=f"pseudo_{sub.name}"))
                stats[f"pseudo_{sub.name}"] += 1

    # 4. Clean-road negatives from unified_civic/normal (train -> train, val -> val/test 50:50)
    for usp in ("train", "val"):
        d = UNIFIED_NORMAL / usp / "normal"
        if not d.exists():
            continue
        for img in sorted(d.iterdir()):
            if img.suffix.lower() not in IMG_EXT:
                continue
            sp = "train" if usp == "train" else ("test" if split_by_hash(img.stem, 0.5, 0.0) == "train" else "val")
            items.append(dict(split=sp, name=f"normal_{img.stem}", ext=img.suffix.lower(),
                              data=img.read_bytes(), lines=[], source="neg_normal_road"))
            stats["neg_normal_road"] += 1
    return items, stats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--out", default="garbage_v2", help="output folder under datasets/")
    args = ap.parse_args()
    global OUT
    OUT = DS / args.out

    items, stats = collect()

    # Global SHA-256 de-dup: an image appears once; test > val > train priority
    items.sort(key=lambda it: SPLIT_PRIORITY[it["split"]])
    seen, final = set(), []
    for it in items:
        h = hashlib.sha256(it["data"]).hexdigest()
        if h in seen:
            stats["dup_removed"] += 1
            continue
        seen.add(h)
        final.append(it)

    table = defaultdict(Counter)
    for it in final:
        table[it["source"]][it["split"]] += 1
        table[it["source"]]["boxes"] += len(it["lines"])
    print("Build stats:", dict(stats))
    print(f"{'source':<20}{'train':>7}{'val':>6}{'test':>6}{'boxes':>7}")
    for src, c in sorted(table.items()):
        print(f"{src:<20}{c['train']:>7}{c['val']:>6}{c['test']:>6}{c['boxes']:>7}")
    tot = Counter(it["split"] for it in final)
    neg = Counter(it["split"] for it in final if not it["lines"])
    print("TOTAL", dict(tot), "| negatives", dict(neg))

    if args.dry_run:
        return
    if OUT.exists():
        shutil.rmtree(OUT)
    for it in final:
        (OUT / "images" / it["split"]).mkdir(parents=True, exist_ok=True)
        (OUT / "labels" / it["split"]).mkdir(parents=True, exist_ok=True)
        safe = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in it["name"])
        (OUT / "images" / it["split"] / f"{safe}{it['ext']}").write_bytes(it["data"])
        (OUT / "labels" / it["split"] / f"{safe}.txt").write_text("\n".join(it["lines"]) + ("\n" if it["lines"] else ""), encoding="utf-8")
    (OUT / "data.yaml").write_text(
        "path: .\ntrain: images/train\nval: images/val\ntest: images/test\nnames:\n  0: garbage\n", encoding="utf-8")
    print(f"Written -> {OUT}")


if __name__ == "__main__":
    main()
