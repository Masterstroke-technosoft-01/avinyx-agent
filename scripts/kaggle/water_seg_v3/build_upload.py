"""Water segmentation v3 data (one class "water", YOLOv8-seg polygons).
= datasets/water_seg (v2 data: roadway-flooding, Roboflow waterlogging / canal, dry / wet road backgrounds)
+ Flood Amateur Video (warcoder, CC BY 4.0): phone videos of muddy / night street floods, class colour (255,221,51) = water.
  Every 3rd annotated frame; split BY VIDEO: 3 videos -> datasets/flood_seg_test (test-only), 2 -> val, rest train.
Leak control: dHash <= 4 vs every test set. -> datasets/_kaggle_upload/civic-water-seg-v3"""
import json, random, re, shutil, sys
from collections import Counter
from pathlib import Path
import cv2, numpy as np
from PIL import Image
ROOT = Path(__file__).resolve().parents[3]; D = ROOT / "datasets"; sys.path.insert(0, str(ROOT / "scripts"))
from garbage_siglip import dhash  # noqa: E402
random.seed(0)
UP = D / "_kaggle_upload/civic-water-seg-v3"; shutil.rmtree(UP, ignore_errors=True)
for s in ("train", "val"):
    (UP / "images" / s).mkdir(parents=True); (UP / "labels" / s).mkdir(parents=True)
W = D / "_kaggle_downloads/seg_warcoder/Flood Amateur Video for Semantic Segmentation Dataset/flood_dataset"
TT = D / "flood_seg_test"; shutil.rmtree(TT, ignore_errors=True); (TT / "images").mkdir(parents=True); (TT / "masks").mkdir()
EXT = (".jpg", ".jpeg", ".png", ".webp")
test = []
for sub in ("hazard_realworld_test", "flood_street_v5/test", "underpass_v7/test", "hazard_user_floods", "cctv_test", "video_fire_test"):
    for p in (D / sub).rglob("*"):
        if p.suffix.lower() in EXT:
            try: test.append(dhash(Image.open(p)))
            except Exception: pass
def leak(p):
    h = dhash(Image.open(p)); return any(bin(h ^ t).count("1") <= 4 for t in test)

def polys(mask):
    """binary mask -> YOLO polygon lines (normalised), small blobs dropped"""
    h, w = mask.shape; out = []
    cs, _ = cv2.findContours(mask.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    for c in cs:
        if cv2.contourArea(c) < 0.003 * h * w: continue
        c = cv2.approxPolyDP(c, 0.002 * (h + w), True).reshape(-1, 2)
        if len(c) < 3: continue
        out.append("0 " + " ".join(f"{x / w:.5f} {y / h:.5f}" for x, y in c))
    return out

vids = sorted(p.name for p in (W / "annotations").iterdir() if p.is_dir())
rv = random.Random(7); order = vids[:]; rv.shuffle(order)
split = {v: "test" for v in order[:3]}; split.update({v: "val" for v in order[3:5]})
c = Counter(); drop = 0
for v in vids:
    sp = split.get(v, "train")
    anns = sorted((W / "annotations" / v).glob("*.png"))
    for i, a in enumerate(anns):
        if sp != "test" and i % 3: continue
        if sp == "test" and i % 6: continue
        ims = [p for p in (W / "images" / v).glob(a.stem + ".*")]
        if not ims: continue
        m = cv2.imread(str(a)); im = cv2.imread(str(ims[0]))
        if m is None or im is None: continue
        water = np.all(m == (51, 221, 255), -1) | np.all(m == (255, 221, 51), -1)
        if im.shape[:2] != m.shape[:2]: water = cv2.resize(water.astype(np.uint8), (im.shape[1], im.shape[0]), interpolation=cv2.INTER_NEAREST) > 0
        s = max(im.shape[:2]) / 960.0
        if s > 1:
            im = cv2.resize(im, (int(im.shape[1] / s), int(im.shape[0] / s)), interpolation=cv2.INTER_AREA)
            water = cv2.resize(water.astype(np.uint8), (im.shape[1], im.shape[0]), interpolation=cv2.INTER_NEAREST) > 0
        name = f"fav_{v}_{a.stem[-3:]}"
        if sp == "test":
            cv2.imwrite(str(TT / "images" / f"{name}.jpg"), im, [cv2.IMWRITE_JPEG_QUALITY, 92]); cv2.imwrite(str(TT / "masks" / f"{name}.png"), water.astype(np.uint8) * 255)
            c["test"] += 1; continue
        cv2.imwrite(str(UP / "images" / sp / f"{name}.jpg"), im, [cv2.IMWRITE_JPEG_QUALITY, 92])
        if leak(UP / "images" / sp / f"{name}.jpg"):
            (UP / "images" / sp / f"{name}.jpg").unlink(); drop += 1; continue
        (UP / "labels" / sp / f"{name}.txt").write_text("\n".join(polys(water))); c["fav_" + sp] += 1
print("flood amateur video", c, "leak-dropped", drop, "test videos", order[:3], "val videos", order[3:5])

# v2 data (already leak-checked when built)
for sp in ("train", "val"):
    for p in sorted((D / "water_seg/images" / sp).iterdir()):
        shutil.copy2(p, UP / "images" / sp / p.name)
        lb = D / "water_seg/labels" / sp / (p.stem + ".txt")
        (UP / "labels" / sp / (p.stem + ".txt")).write_text(lb.read_text() if lb.exists() else ""); c["v2_" + sp] += 1
(UP / "data.yaml").write_text("path: .\ntrain: images/train\nval: images/val\nnames:\n  0: water\n")
(UP / "dataset-metadata.json").write_text(json.dumps({"title": "civic-water-seg-v3", "id": "vipul0001/civic-water-seg-v3",
    "licenses": [{"name": "other"}], "subtitle": "Water segmentation v3: v2 data + Flood Amateur Video street floods"}))
print(c)
