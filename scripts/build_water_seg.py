"""
Build datasets/water_seg — one-class ("water") YOLOv8 segmentation data for the vehicle-in-water cue
(water_drainage_agent: a bike / car / person standing in a water mask = street flooding).

  roadway-flooding-image-dataset  street floods, pixel masks -> polygons (held-out ids 254-441 skipped)
  Roboflow yolo-and-car-accident-detection-xaltb/waterlogging   Indian street floods, class "waterlogging"
  Roboflow digital-meter-recognisation/water-logging-detection  canal / river / road CCTV, class "water"
  background (empty labels): unified normal, classified-road Dry / Wet roads, urban-issues, Lorenzo dashcam
All CC BY 4.0 except roadway-flooding (Kaggle). Images that match the held-out benchmarks
(hazard_realworld_test, cctv_test, hazard_user_floods) by SHA-256 / dHash / ORB are dropped.

Usage: .venv\\Scripts\\python.exe scripts\\build_water_seg.py   (run from the scripts folder or repo root)
"""
import hashlib
import random
import shutil
import sys
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_waterlogging_v2 import DS, KD, RF, dh, imgs, orb, orb_match, rf_items  # noqa: E402

OUT = DS / "water_seg"
CAP = {"rf_wading": 600, "rf_canal": 700, "neg_dry": 450, "neg_wet": 250, "neg_urban": 120, "neg_lorenzo": 250}


def split(key):
    return "val" if int(hashlib.md5(key.encode()).hexdigest()[:8], 16) / 0xFFFFFFFF < 0.15 else "train"


def mask_polys(mp):
    a = cv2.imread(str(mp), cv2.IMREAD_GRAYSCALE)
    m = (a > (127 if a.max() > 1 else 0)).astype(np.uint8)
    h, w = m.shape
    out = []
    for c in cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
        if cv2.contourArea(c) < 0.002 * h * w:
            continue
        c = cv2.approxPolyDP(c, 0.003 * (h + w), True).reshape(-1, 2)
        if len(c) >= 3:
            out.append("0 " + " ".join(f"{x / w:.5f} {y / h:.5f}" for x, y in c))
    return out


def rf_seg(z, keep):
    """one variant per original photo (prefer valid/test copies), labels remapped to class 0"""
    by = {}
    for im in sorted((RF / z).glob("*/images/*"), key=lambda q: (q.parts[-3] == "train", q.name)):
        by.setdefault(im.stem.split("_")[0], im)
    res = []
    for im in by.values():
        lb = im.parent.parent / "labels" / f"{im.stem}.txt"
        rows = [r.split() for r in lb.read_text().splitlines() if r.strip()] if lb.exists() else []
        rows = ["0 " + " ".join(r[1:]) for r in rows if int(r[0]) in keep and len(r) >= 7]
        if rows:
            res.append((im, rows))
    return sorted(res)


def main():
    rfd = KD / "roadway-flooding-image-dataset" / "Dataset"
    held = imgs(DS / "hazard_realworld_test") + imgs(DS / "cctv_test") + imgs(DS / "hazard_user_floods")
    hsha = {hashlib.sha256(p.read_bytes()).hexdigest() for p in held}
    HH = np.stack([dh(p) for p in held])
    HO = [o for o in (orb(p) for p in held if "roadway" in p.name or p.name.startswith("upload_0")) if o is not None]

    def heldout(p, web):
        if hashlib.sha256(p.read_bytes()).hexdigest() in hsha or (HH != dh(p)).sum(1).min() <= 20:
            return True
        o = orb(p) if web else None
        return o is not None and any(orb_match(o, h) >= 25 for h in HO)

    items = []  # (src, image, label rows, web)
    for p in imgs(rfd / "images"):
        n = int(p.stem.split("_")[1])
        mp = rfd / "labels" / p.name.replace("image_", "label_").replace(".jpg", ".png")
        if 254 <= n <= 441 or not mp.exists():
            continue
        items.append(("roadway", p, mask_polys(mp), False))
    rv = random.Random(6)
    for z, key, keep in (("ex_yolo-and-car-accident-detection-xaltb__waterlogging", "rf_wading", {2}),
                         ("ex_digital-meter-recognisation__water-logging-detection", "rf_canal", {0})):
        l = rf_seg(z, keep)
        items += [(key, im, rows, True) for im, rows in rv.sample(l, min(len(l), CAP[key]))]
    # v2: "no water" background images (empty label files). v1 had none and segmented dry roads /
    # CCTV tarmac as water (up to 95% of a clean CCTV frame), which broke the wading cue.
    rn = random.Random(7)
    neg = [("neg_uni_normal", p, False) for p in imgs(DS / "unified_civic" / "train" / "normal")]
    cr = rf_items("ex_team-ox0y1__classified-road", ["DryRoad", "FloodRoad", "WetRoad"])
    for cls, cap in (("DryRoad", CAP["neg_dry"]), ("WetRoad", CAP["neg_wet"])):
        l = sorted(im for im, c in cr.values() if c == {cls})
        neg += [(f"neg_{cls}", p, True) for p in rn.sample(l, min(len(l), cap))]
    for cat in ("Graffitti", "DamagedRoadSigns", "FallenTrees"):
        l = imgs(KD / "ui_train" / cat / "images")
        neg += [(f"neg_{cat}", p, False) for p in rn.sample(l, min(len(l), CAP["neg_urban"]))]
    lor = KD / "mh_lorenzo" / "data"
    l = [im for im in sorted((lor / "images").glob("*.jpg"))
         if not (t := lor / "labels-YOLO" / f"{im.stem}.txt").exists() or not t.read_text().strip()]
    neg += [("neg_lorenzo", p, False) for p in rn.sample(l, min(len(l), CAP["neg_lorenzo"]))]
    items += [(src, p, [], web) for src, p, web in neg]

    if OUT.exists():
        shutil.rmtree(OUT)
    st = Counter()
    for src, p, rows, web in items:
        if heldout(p, web):
            st[f"heldout_{src}"] += 1
            continue
        sp = split(src + p.stem)
        name = f"{src}_{hashlib.md5(str(p).encode()).hexdigest()[:10]}"
        for d in ("images", "labels"):
            (OUT / d / sp).mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, OUT / "images" / sp / f"{name}{p.suffix.lower()}")
        (OUT / "labels" / sp / f"{name}.txt").write_text("\n".join(rows))
        st[f"{sp}"] += 1
        st[src] += 1
    (OUT / "data.yaml").write_text("path: .\ntrain: images/train\nval: images/val\nnames:\n  0: water\n")
    print(dict(sorted(st.items())))


if __name__ == "__main__":
    main()
