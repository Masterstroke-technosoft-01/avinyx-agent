"""
Build datasets/pothole_v2 — classification (Plain / Pothole) with many more REAL photos.

  Pothole: existing + urban-issues "Potholes and RoadCracks" train/valid (has class 1, one per base photo)
           + Lorenzo dashcam (class 0 pothole box >= 1%)
  Plain:   existing + Lorenzo roads with only manholes / no labels + unified normal/garbage/fire/manhole/waterlogging
           + urban-issues FallenTrees/Graffitti/DamagedRoadSigns train (non-pothole civic scenes)
Anything near-duplicate (SHA-256 or dHash) of datasets/hazard_realworld_test or pothole/test is EXCLUDED.
Split train/val 85/15 by hash of base photo; test = original pothole/test.

Usage: .venv\\Scripts\\python.exe scripts\\build_pothole_v2.py
"""
import hashlib
import random
import shutil
import zipfile
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
DS = ROOT / "datasets"
KD = DS / "_kaggle_downloads"
OUT = DS / "pothole_v2"
EXT = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
CAP = {"urban_pothole": 1600, "lorenzo_pothole": 600, "lorenzo_plain": 300, "urban_neg": 150, "uni_neg": 150}
random.seed(0)


def dh(p):
    a = np.asarray(Image.open(p).convert("L").resize((17, 16)), dtype=np.int16)
    return (a[:, 1:] > a[:, :-1]).flatten()


def imgs(d):
    return sorted(p for p in Path(d).rglob("*") if p.suffix.lower() in EXT)


def split(key):
    return "val" if int(hashlib.md5(key.encode()).hexdigest()[:8], 16) / 0xFFFFFFFF < 0.15 else "train"


def extract_urban():
    """urban-issues train/valid -> datasets/_kaggle_downloads/ui_train/<cat>/{images,labels} (short names)."""
    out = KD / "ui_train"
    if out.exists():
        return out
    z = zipfile.ZipFile(KD / "urban_issues" / "urban-issues-dataset.zip")
    cats = {"Potholes and RoadCracks": "pothole", "FallenTrees": "FallenTrees", "Graffitti": "Graffitti", "DamagedRoadSigns": "DamagedRoadSigns"}
    for n in z.namelist():
        if n.endswith("/"):
            continue
        top = n.split("/")[0]
        if top not in cats or not any(f"/{s}/" in n for s in ("train", "valid")):
            continue
        kind = "images" if "/images/" in n else "labels" if "/labels/" in n else None
        if kind is None:
            continue
        base = Path(n).stem.split(".rf.")[0]
        key = hashlib.md5(Path(n).stem.encode()).hexdigest()[:10]
        d = out / cats[top] / kind
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{hashlib.md5(base.encode()).hexdigest()[:8]}_{key}{Path(n).suffix}").write_bytes(z.read(n))
    return out


def main():
    stats = Counter()
    # exclusion index: held-out real test + original pothole test
    held = imgs(DS / "hazard_realworld_test") + imgs(DS / "pothole" / "test")
    hsha = {hashlib.sha256(p.read_bytes()).hexdigest() for p in held}
    HH = np.stack([dh(p) for p in held])

    def heldout(p):
        return hashlib.sha256(p.read_bytes()).hexdigest() in hsha or (HH != dh(p)).sum(1).min() <= 20

    items = []  # (split, cls, path, src)
    for sp in ("train", "val"):
        for cls in ("Plain", "Pothole"):
            for p in imgs(DS / "pothole" / sp / cls):
                items.append((sp, cls, p, "orig"))
    ui = extract_urban()
    # urban potholes: one per base photo
    seen_base, l = set(), []
    for t in sorted((ui / "pothole" / "labels").glob("*.txt")):
        base = t.stem.split("_")[0]
        cl = {x.split()[0] for x in t.read_text().splitlines() if x.strip()}
        im = next((ui / "pothole" / "images").glob(t.stem + ".*"), None)
        if im and "1" in cl and base not in seen_base:
            seen_base.add(base)
            l.append((base, im))
    for base, im in random.sample(l, min(len(l), CAP["urban_pothole"])):
        items.append((split("u" + base), "Pothole", im, "urban_pothole"))
    # lorenzo
    lor = KD / "mh_lorenzo" / "data"
    lp, ln = [], []
    for im in sorted((lor / "images").glob("*.jpg")):
        t = lor / "labels-YOLO" / f"{im.stem}.txt"
        rows = [x.split() for x in t.read_text().splitlines() if x.strip()] if t.exists() else []
        if any(r[0] == "0" and float(r[3]) * float(r[4]) >= 0.01 for r in rows):
            lp.append(im)
        elif not any(r[0] in ("0", "1") for r in rows):  # no pothole, no crack
            ln.append(im)
    for im in random.sample(lp, min(len(lp), CAP["lorenzo_pothole"])):
        items.append((split("l" + im.stem), "Pothole", im, "lorenzo_pothole"))
    for im in random.sample(ln, min(len(ln), CAP["lorenzo_plain"])):
        items.append((split("l" + im.stem), "Plain", im, "lorenzo_plain"))
    # negatives
    for cat in ("FallenTrees", "Graffitti", "DamagedRoadSigns"):
        l = imgs(ui / cat / "images")
        for im in random.sample(l, min(len(l), CAP["urban_neg"])):
            items.append((split("n" + im.stem), "Plain", im, f"urban_{cat}"))
    for cls in ("normal", "garbage", "fire", "manhole", "waterlogging"):
        l = imgs(DS / "unified_civic" / "train" / cls)
        for im in random.sample(l, min(len(l), CAP["uni_neg"])):
            items.append((split("x" + im.stem), "Plain", im, f"uni_{cls}"))

    if OUT.exists():
        shutil.rmtree(OUT)
    seen = set()
    tab = Counter()
    for sp, cls, p, src in items:
        h = hashlib.sha256(p.read_bytes()).hexdigest()
        if h in seen:
            stats["dup"] += 1
            continue
        if src != "orig" and heldout(p):
            stats["heldout_excluded"] += 1
            continue
        seen.add(h)
        d = OUT / sp / cls
        d.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, d / f"{src}_{h[:12]}{p.suffix.lower()}")
        tab[(src, sp, cls)] += 1
    for cls in ("Plain", "Pothole"):
        d = OUT / "test" / cls
        d.mkdir(parents=True, exist_ok=True)
        for p in imgs(DS / "pothole" / "test" / cls):
            shutil.copy2(p, d / p.name)
    print(dict(stats))
    for k, v in sorted(tab.items()):
        print(k, v)
    for sp in ("train", "val", "test"):
        print(sp, {c: len(list((OUT / sp / c).iterdir())) for c in ("Plain", "Pothole")})


if __name__ == "__main__":
    main()
