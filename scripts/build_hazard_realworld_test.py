"""
Build datasets/hazard_realworld_test — held-out REAL photos for pothole / flood (never train on it).
labels.json: {filename: "pothole" | "flood" | "none"}

Sources (all de-duplicated against pothole, waterlogging and unified_civic train+val by SHA-256 + dHash):
  pothole: urban-issues "Potholes and RoadCracks" test (class 1, colour only) + Lorenzo dashcam (class 0, box >= 1%)
  flood:   roadway-flooding-image-dataset, street-level (flood mask >= 15% of image).
           Aerial flood-area-segmentation is excluded: out of scope for street waterlogging.
  none:    urban-issues FallenTrees / Graffitti / DamagedRoadSigns / IllegalParking test
           + cctv_test clean scenes + datasets/hazard_negatives_extra (known false alarms, e.g. car on dry tarmac)
           + WaterNet (gvclsu/water-segmentation-dataset) held-out river webcams, ADE20K lakes / sea, beach cam
  + the 89 hand-labelled uploads in garbage_realworld_test (pothole/flood ids below; ambiguous leaks skipped)

Usage: .venv\\Scripts\\python.exe scripts\\build_hazard_realworld_test.py <urban_issues_extract_dir>
"""
import hashlib
import json
import random
import shutil
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
DS = ROOT / "datasets"
KD = DS / "_kaggle_downloads"
OUT = DS / "hazard_realworld_test"
EXT = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
PER_SRC = 60
NEG_PER_SRC = 30
CCTV_NEG = 40
WATERNET_TEST_CAMS = ("dublin", "worcester", "galway-city", "keswick_greta")  # never used for training
CAPS = {"cctv_clean": CCTV_NEG, "waternet_river": 40, "waternet_lake_sea": 30, "waternet_beach": 10}
GW_POTHOLE = {"008", "014", "018", "050", "052", "075"}
GW_FLOOD = {"031", "049"}
GW_SKIP = {"029", "036", "064", "074"}  # water leak / burst / puddle — ambiguous for "flood"
random.seed(0)


def dh(p):
    a = np.asarray(Image.open(p).convert("L").resize((17, 16)), dtype=np.int16)
    return (a[:, 1:] > a[:, :-1]).flatten()


def imgs(d):
    return sorted(p for p in Path(d).rglob("*") if p.suffix.lower() in EXT)


def mask_frac(m):
    a = np.asarray(Image.open(m).convert("L"))
    # roadway-flooding masks are 0/1, flood-area-segmentation masks are 0/255
    return (a > (127 if a.max() > 1 else 0)).mean()


def main():
    ui = Path(sys.argv[1])
    train = []
    for d in ("pothole/train", "pothole/val", "waterlogging/train", "waterlogging/val", "waterlogging/test", "unified_civic/train", "unified_civic/val"):
        train += imgs(DS / d)
    sha = {hashlib.sha256(p.read_bytes()).hexdigest() for p in train}
    H = np.stack([dh(p) for p in train])
    print("training images indexed:", len(train))

    def leaked(p):
        return hashlib.sha256(p.read_bytes()).hexdigest() in sha or (H != dh(p)).sum(1).min() <= 20

    cand = []  # (path, label, src)
    # potholes
    up = KD / "ui_test" / "pothole"
    l = []
    for t in sorted((up / "labels").glob("*.txt")):
        cl = {x.split()[0] for x in t.read_text().splitlines() if x.strip()}
        im = next((up / "images").glob(t.stem + ".*"), None)
        if im and "1" in cl:
            hsv = np.asarray(Image.open(im).convert("HSV"))
            if hsv[..., 1].mean() > 25:  # skip grayscale augmentations
                l.append(im)
    cand += [(p, "pothole", "urban_pothole") for p in random.sample(l, min(len(l), PER_SRC * 2))]
    lor = KD / "mh_lorenzo" / "data"
    l = []
    for t in sorted((lor / "labels-YOLO").glob("*.txt")):
        rows = [x.split() for x in t.read_text().splitlines() if x.strip()]
        if any(r[0] == "0" and float(r[3]) * float(r[4]) >= 0.01 for r in rows) and not any(r[0] == "2" for r in rows):
            im = lor / "images" / f"{t.stem}.jpg"
            if im.exists():
                l.append(im)
    cand += [(p, "pothole", "lorenzo_pothole") for p in random.sample(l, min(len(l), PER_SRC * 2))]
    # floods
    rf = KD / "roadway-flooding-image-dataset" / "Dataset"
    l = [p for p in imgs(rf / "images") if (rf / "labels" / p.name.replace("image_", "label_").replace(".jpg", ".png")).exists()
         and mask_frac(rf / "labels" / p.name.replace("image_", "label_").replace(".jpg", ".png")) >= 0.15]
    # own RNG so the pothole / negative picks below stay identical to earlier builds
    cand += [(p, "flood", "roadway_flooding") for p in random.Random(1).sample(l, min(len(l), PER_SRC * 2))]
    # Aerial regional floods are out of scope (street-level waterlogging only). Sample is still drawn
    # to keep the global RNG sequence unchanged, but the images are not added.
    fa = KD / "flood-area-segmentation"
    l = [p for p in imgs(fa / "Image") if (fa / "Mask" / f"{p.stem}.png").exists() and mask_frac(fa / "Mask" / f"{p.stem}.png") >= 0.15]
    random.sample(l, min(len(l), PER_SRC * 2))
    # negatives
    for cat in ("FallenTrees", "Graffitti", "DamagedRoadSigns", "IllegalParking"):
        l = imgs(ui / cat)
        cand += [(p, "none", f"urban_{cat}") for p in random.sample(l, min(len(l), NEG_PER_SRC * 2))]
    # hard negatives: dry road / traffic CCTV scenes + known false-alarm photos
    l = imgs(DS / "cctv_test")
    l = [p for p in l if p.name.startswith("cctv_clean_")]
    cand += [(p, "none", "cctv_clean") for p in random.Random(2).sample(l, min(len(l), CCTV_NEG))]
    cand += [(p, "none", "hardneg") for p in imgs(DS / "hazard_negatives_extra")]
    # water that is NOT street flooding: held-out WaterNet river webcams (whole cameras never trained on),
    # lakes / sea (ADE20K) and a beach camera — CCTV with a river in view used to alarm 67% of the time
    wn = KD / "fl_water_segmentation" / "water_v2" / "water_v2" / "JPEGImages"
    if wn.exists():
        rw = random.Random(3)
        for cam in WATERNET_TEST_CAMS:
            l = imgs(wn / cam)
            cand += [(p, "none", "waternet_river") for p in l[:: max(1, len(l) // 10)][:10]]
        cand += [(p, "none", "waternet_lake_sea") for p in rw.sample(imgs(wn / "ADE20K"), 40)]
        l = imgs(wn / "mexico_beach_clip0")
        cand += [(p, "none", "waternet_beach") for p in l[:: max(1, len(l) // 10)][:10]]

    labels, count, seen = {}, {}, set()
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    for p, lab, src in cand:
        cap = PER_SRC if lab != "none" else CAPS.get(src, NEG_PER_SRC)
        if count.get(src, 0) >= cap:
            continue
        h = hashlib.sha256(p.read_bytes()).hexdigest()
        if h in seen:
            continue
        if leaked(p):
            count[src + "_leaked"] = count.get(src + "_leaked", 0) + 1
            continue
        seen.add(h)
        name = f"{src}_{hashlib.md5(str(p).encode()).hexdigest()[:8]}{p.suffix.lower()}"
        shutil.copy2(p, OUT / name)
        labels[name] = lab
        count[src] = count.get(src, 0) + 1
    gw = DS / "garbage_realworld_test"
    for p in imgs(gw):
        k = p.name[:3]
        if k in GW_SKIP:
            continue
        lab = "pothole" if k in GW_POTHOLE else "flood" if k in GW_FLOOD else "none"
        name = f"upload_{p.name}"
        shutil.copy2(p, OUT / name)
        labels[name] = lab
        count["uploads"] = count.get("uploads", 0) + 1
    (OUT / "labels.json").write_text(json.dumps(labels, indent=1))
    print(count)
    print({k: sum(v == k for v in labels.values()) for k in ("pothole", "flood", "none")})


if __name__ == "__main__":
    main()
