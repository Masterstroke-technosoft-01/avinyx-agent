"""
Build datasets/waterlogging_v2 — flooding / normal classifier data with more street-level variety
and hard negatives (the v1 model was ~99% "flooding" on dry CCTV, graffiti and parked-car scenes).

  flooding: waterlogging v1 train/val
            + Roboflow team-ox0y1/classified-road  FloodRoad          (CC BY 4.0, one variant per photo)
            + Roboflow testingforyolo/floods-by-agroudy (2x2 mosaics) (CC BY 4.0, one variant per photo)
  normal:   waterlogging v1 train/val
            + classified-road DryRoad / WetRoad (wet asphalt is NOT a flood)
            + unified_civic normal (incl. CCTV frames) + some garbage / pothole / manhole
            + urban-issues FallenTrees / Graffitti / DamagedRoadSigns train + Lorenzo dashcam plain roads
  test:     waterlogging v1 test (unchanged)

Held out (never trained on): datasets/hazard_realworld_test, datasets/cctv_test and roadway-flooding
images 254-441. Exact / near duplicates are removed by SHA-256 + dHash; web-scraped Roboflow images
are also checked with ORB keypoint matching, which survives the warps / mosaics dHash misses.
jasleenk2727/waterlogging-and-flooding-images is NOT used: it is a re-upload of roadway-flooding.

--v3 also adds WaterNet (gvclsu/water-segmentation-dataset, research licence) river webcams, streams,
lakes / sea (ADE20K) and beach cameras as "normal" -> datasets/waterlogging_v3. Rivers are not
street waterlogging; v1/v2 alarmed on 67% of river-webcam frames. Houston (one bayou camera in a
hurricane) is skipped as ambiguous; the cameras in build_hazard_realworld_test.WATERNET_TEST_CAMS
and mexico_beach_clip0 are held out entirely.

--v4 (after scripts/fetch_flood_extra.py) adds street floods with vehicles / people wading (Roboflow
yolo-and-car-accident-detection-xaltb/waterlogging, sahar-turki-dhamad/flooded-objects,
cityops/water-logging-go16i; CC BY 4.0) and uses 3x fewer WaterNet negatives: v3 (900 water negatives,
no new floods) learned "any water = normal" and lost most street floods.

Usage: .venv\\Scripts\\python.exe scripts\\build_waterlogging_v2.py [--v3 | --v4]
"""
import hashlib
import random
import shutil
import sys
from collections import Counter
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
DS = ROOT / "datasets"
KD = DS / "_kaggle_downloads"
RF = DS / "_roboflow_downloads"
V4 = "--v4" in sys.argv
V3 = "--v3" in sys.argv or V4
OUT = DS / ("waterlogging_v4" if V4 else "waterlogging_v3" if V3 else "waterlogging_v2")
EXT = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
CAP = {"agroudy": 450, "uni_normal": 360, "uni_other": 100, "urban_neg": 100, "lorenzo_plain": 150,
       "wn_cam": 10 if V4 else 30, "wn_ade20k": 150 if V4 else 500,
       "rf_wading": 600, "rf_flooded_obj": 600, "rf_cityops": 200}
WN = KD / "fl_water_segmentation" / "water_v2" / "water_v2" / "JPEGImages"
WN_TRAIN_CAMS = ("aberlour", "auldgirth", "bewdley", "cockermouth", "evesham-lock", "holmrook", "river_segs",
                 "boston_harbor2_small_rois", "buffalo0_small", "canal0", "gulf_crest", "holiday_inn_clip0",
                 "stream0", "stream1", "stream2", "stream3_small")
random.seed(0)


def dh(p):
    a = np.asarray(Image.open(p).convert("L").resize((17, 16)), dtype=np.int16)
    return (a[:, 1:] > a[:, :-1]).flatten()


def imgs(d):
    return sorted(p for p in Path(d).rglob("*") if p.suffix.lower() in EXT)


def split(key):
    return "val" if int(hashlib.md5(key.encode()).hexdigest()[:8], 16) / 0xFFFFFFFF < 0.15 else "train"


ORB = cv2.ORB_create(nfeatures=800)
BF = cv2.BFMatcher(cv2.NORM_HAMMING)


def orb(p):
    g = cv2.imread(str(p), cv2.IMREAD_GRAYSCALE)
    if g is None:
        return None
    s = 640 / max(g.shape)
    if s < 1:
        g = cv2.resize(g, None, fx=s, fy=s)
    kp, des = ORB.detectAndCompute(g, None)
    return (np.float32([k.pt for k in kp]), des) if des is not None and len(kp) >= 20 else None


def orb_match(a, b):
    """Geometrically verified keypoint matches between two images (high = same photo)."""
    pairs = BF.knnMatch(a[1], b[1], k=2)
    good = [m for m, *n in pairs if n and m.distance < 0.75 * n[0].distance]
    if len(good) < 15:
        return 0
    src = a[0][[m.queryIdx for m in good]]
    dst = b[0][[m.trainIdx for m in good]]
    _, mask = cv2.findHomography(src, dst, cv2.RANSAC, 5.0)
    return int(mask.sum()) if mask is not None else 0


def rf_items(z, names):
    """One image per original photo from a short-name Roboflow extract (see ex_* folders)."""
    by = {}
    for im in sorted((RF / z).glob("*/images/*")):
        lb = im.parent.parent / "labels" / f"{im.stem}.txt"
        cl = frozenset(names[int(x.split()[0])] for x in lb.read_text().splitlines() if x.strip()) if lb.exists() else frozenset()
        by.setdefault(im.stem.split("_")[0], (im, cl))
    return by


def main():
    stats = Counter()
    rfd = KD / "roadway-flooding-image-dataset" / "Dataset" / "images"
    held = imgs(DS / "hazard_realworld_test") + imgs(DS / "cctv_test") + imgs(DS / "hazard_user_floods") + \
        [rfd / f"image_{n}.jpg" for n in range(254, 442) if (rfd / f"image_{n}.jpg").exists()]
    hsha = {hashlib.sha256(p.read_bytes()).hexdigest() for p in held}
    HH = np.stack([dh(p) for p in held])
    held_flood = [p for p in held if "roadway" in str(p) or p.name.startswith("upload_0")]
    HO = [o for o in (orb(p) for p in held_flood) if o is not None]
    print("held-out images:", len(held), "| ORB-indexed flood photos:", len(HO))

    def heldout(p, web=False):
        if hashlib.sha256(p.read_bytes()).hexdigest() in hsha or (HH != dh(p)).sum(1).min() <= 20:
            return True
        if web:
            o = orb(p)
            return o is not None and any(orb_match(o, h) >= 25 for h in HO)
        return False

    items = []  # (split, cls, path, src, web)
    for sp in ("train", "val"):
        for cls in ("flooding", "normal"):
            for p in imgs(DS / "waterlogging" / sp / cls):
                items.append((sp, cls, p, "orig", False))
    cr = rf_items("ex_team-ox0y1__classified-road", ["DryRoad", "FloodRoad", "WetRoad"])
    for base, (im, cl) in cr.items():
        if cl == {"FloodRoad"}:
            items.append((split("c" + base), "flooding", im, "croad_flood", True))
        elif cl in ({"DryRoad"}, {"WetRoad"}):
            items.append((split("c" + base), "normal", im, "croad_" + next(iter(cl)), True))
    ag = [im for im, cl in rf_items("ex_testingforyolo__floods-by-agroudy", ["Floods", "water_logging", "water_logging"]).values() if cl]
    for im in random.sample(ag, min(len(ag), CAP["agroudy"])):
        items.append((split("a" + im.stem), "flooding", im, "agroudy", True))
    l = imgs(DS / "unified_civic" / "train" / "normal")
    for im in random.sample(l, min(len(l), CAP["uni_normal"])):
        items.append((split("x" + im.stem), "normal", im, "uni_normal", False))
    for cls in ("garbage", "pothole", "manhole"):
        l = imgs(DS / "unified_civic" / "train" / cls)
        for im in random.sample(l, min(len(l), CAP["uni_other"])):
            items.append((split("x" + im.stem), "normal", im, f"uni_{cls}", False))
    for cat in ("FallenTrees", "Graffitti", "DamagedRoadSigns"):
        l = imgs(KD / "ui_train" / cat / "images")
        for im in random.sample(l, min(len(l), CAP["urban_neg"])):
            items.append((split("n" + im.stem), "normal", im, f"urban_{cat}", False))
    lor = KD / "mh_lorenzo" / "data"
    ln = []
    for im in sorted((lor / "images").glob("*.jpg")):
        t = lor / "labels-YOLO" / f"{im.stem}.txt"
        if not t.exists() or not any(x.strip() for x in t.read_text().splitlines()):
            ln.append(im)
    for im in random.sample(ln, min(len(ln), CAP["lorenzo_plain"])):
        items.append((split("l" + im.stem), "normal", im, "lorenzo_plain", False))
    if V3:
        from build_hazard_realworld_test import WATERNET_TEST_CAMS
        assert not set(WN_TRAIN_CAMS) & set(WATERNET_TEST_CAMS)
        rw = random.Random(4)
        for cam in WN_TRAIN_CAMS:
            l = imgs(WN / cam)  # video frames: spread evenly, whole camera goes to one split
            for im in l[:: max(1, len(l) // CAP["wn_cam"])][: CAP["wn_cam"]]:
                items.append((split("w" + cam), "normal", im, "wn_river", False))
        l = imgs(WN / "ADE20K")
        for im in rw.sample(l, min(len(l), CAP["wn_ade20k"])):
            items.append((split("w" + im.stem), "normal", im, "wn_ade20k", False))
    if V4:
        rv = random.Random(5)
        for z, key in (("ex_yolo-and-car-accident-detection-xaltb__waterlogging", "rf_wading"),
                       ("ex_sahar-turki-dhamad__flooded-objects", "rf_flooded_obj"),
                       ("ex_cityops__water-logging-go16i", "rf_cityops")):
            by = {}
            # one variant per original photo; prefer un-augmented valid/test copies
            for im in sorted((RF / z).glob("*/images/*"), key=lambda q: (q.parts[-3] == "train", q.name)):
                by.setdefault(im.stem.split("_")[0], im)
            ims = sorted(by.values())
            for im in rv.sample(ims, min(len(ims), CAP[key])):
                items.append((split(key + im.stem), "flooding", im, key, True))

    if OUT.exists():
        shutil.rmtree(OUT)
    seen = set()
    for sp, cls, p, src, web in items:
        h = hashlib.sha256(p.read_bytes()).hexdigest()
        if h in seen:
            stats["dup"] += 1
            continue
        if heldout(p, web):
            stats[f"heldout_{src}"] += 1
            continue
        seen.add(h)
        d = OUT / sp / cls
        d.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, d / f"{src}_{h[:12]}{p.suffix.lower()}")
        stats[f"{sp}/{cls}"] += 1
        stats[src] += 1
    for cls in ("flooding", "normal"):
        d = OUT / "test" / cls
        d.mkdir(parents=True, exist_ok=True)
        for p in imgs(DS / "waterlogging" / "test" / cls):
            shutil.copy2(p, d / p.name)
            stats[f"test/{cls}"] += 1
    for k, v in sorted(stats.items()):
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
