"""SigLIP traffic-congestion verifier data (congested vs other).
Positives: Traffic-Net train dense_traffic (MIT), BanglaNet Traffic Jam (CC0), Openverse "jam" photos with >= 6 YOLO vehicles.
Negatives: Traffic-Net train sparse_traffic + some fire/accident-free street scenes, Openverse "clear" photos with <= 4 vehicles,
           flood_street_v5/train streets, fire-video normal frames (test videos excluded), pothole_v2 Plain roads, RDD India clean frames.
Test-only (never trained): Traffic-Net test split -> datasets/traffic_test, 20% of Openverse photos -> datasets/traffic_india_test.
Leak control: dHash <= 4 vs every test set. -> datasets/_kaggle_upload/civic-traffic-siglip"""
import json, os, random, re, shutil, sys
from collections import Counter
from pathlib import Path
from PIL import Image
ROOT = Path(__file__).resolve().parents[3]; D = ROOT / "datasets"; sys.path.insert(0, str(ROOT / "scripts"))
from garbage_siglip import dhash  # noqa: E402
random.seed(0)
UP = D / "_kaggle_upload/civic-traffic-siglip"; shutil.rmtree(UP, ignore_errors=True); (UP / "extra").mkdir(parents=True)
EXT = (".jpg", ".jpeg", ".png", ".webp", ".bmp")
TN = D / "_kaggle_downloads/trafficnet/trafficnet_dataset_v1"; OV = D / "traffic_openverse"

# ---- test sets (test-only)
TT = D / "traffic_test"; shutil.rmtree(TT, ignore_errors=True); TT.mkdir(); tl = {}
for c, lab in (("dense_traffic", "congested"), ("sparse_traffic", "other")):
    for p in sorted((TN / "test" / c).iterdir()):
        n = f"tn_{c}_{re.sub(r'[^A-Za-z0-9._-]', '_', p.name)}"; shutil.copy2(p, TT / n); tl[n] = lab
(TT / "labels.json").write_text(json.dumps(tl, indent=0))

os.environ["YOLO_CONFIG_DIR"] = str(ROOT / ".ultralytics")
from ultralytics import YOLO  # noqa: E402
veh = YOLO(str(ROOT / "app/models/weights/yolov8n.pt"))
def n_vehicles(p):
    try:
        r = veh.predict(str(p), conf=0.25, imgsz=640, verbose=False, classes=[2, 3, 5, 7])[0]
        return len(r.boxes)
    except Exception:
        return -1
meta = json.loads((OV / "meta.json").read_text()) if (OV / "meta.json").exists() else {}
IT = D / "traffic_india_test"; shutil.rmtree(IT, ignore_errors=True); IT.mkdir(); il = {}
ov_items, oc = [], Counter()
for k, m in sorted(meta.items()):
    p = OV / m["file"]
    if not p.exists(): continue
    nv = n_vehicles(p)
    lab = "congested" if (m["label"] == "jam" and nv >= 6) else "other" if (m["label"] == "clear" and 0 <= nv <= 4) else None
    if lab is None: oc["dropped_" + m["label"]] += 1; continue
    if random.Random(k).random() < 0.2:
        n = "ov_" + p.name; shutil.copy2(p, IT / n); il[n] = lab; oc["test_" + lab] += 1; continue
    ov_items.append((str(p), lab, "openverse_" + m["label"], None, str(p))); oc[lab] += 1
(IT / "labels.json").write_text(json.dumps(il, indent=0))
print("openverse", oc)

test = []
for sub in ("hazard_realworld_test", "flood_street_v5/test", "underpass_v7/test", "hazard_user_floods", "cctv_test",
            "garbage_realworld_test", "video_fire_test", "manhole_v2/images/test", "pothole_v2/test", "burst_realworld_test",
            "rdd_india_test", "traffic_test", "traffic_india_test"):
    for p in (D / sub).rglob("*"):
        if p.suffix.lower() in EXT:
            try: test.append(dhash(Image.open(p)))
            except Exception: pass
test_videos = {p.name.split("__")[0] for p in (D / "video_fire_test").iterdir()}
print("test hashes", len(test))
def leak(p):
    h = dhash(Image.open(p)); return any(bin(h ^ t).count("1") <= 4 for t in test)

items = list(ov_items)
for c, lab in (("dense_traffic", "congested"), ("sparse_traffic", "other")):
    for p in sorted((TN / "train" / c).iterdir()): items.append((str(p), lab, "tn_" + c, None, str(p)))
for p in sorted((TN / "train/fire").iterdir())[:250]: items.append((str(p), "other", "tn_fire", None, str(p)))
for p in sorted((D / "_kaggle_downloads/banglanet/BanglaNet/Train/Traffic Jam").iterdir()):
    if p.suffix.lower() in EXT: items.append((str(p), "congested", "banglanet_jam", None, str(p)))
for p in sorted((D / "flood_street_v5/train").rglob("*")):
    if p.suffix.lower() in EXT and random.random() < 0.5: items.append((str(p), "other", "street_train", None, str(p)))
vn = [p for p in sorted((D / "video_frames/fire/labeled/normal").iterdir()) if p.name.split("__")[0] not in test_videos]
for p in random.sample(vn, min(300, len(vn))): items.append((str(p), "other", "vid_normal", None, p.name.split("__")[0]))
pl = [p for sp in ("train", "val") for p in sorted((D / "pothole_v2" / sp / "Plain").iterdir()) if not p.name.startswith("lorenzo")]
for p in random.sample(pl, min(300, len(pl))): items.append((str(p), "other", "plain_road", None, str(p)))
rdd = D / "_kaggle_downloads/rdd_india/India/train/images"
rt = set(json.loads((D / "rdd_india_test/labels.json").read_text()))
rl = [p for p in sorted(rdd.glob("*.jpg")) if p.name not in rt]
for p in random.sample(rl, min(300, len(rl))): items.append((str(p), "other", "rdd_india", None, str(p)))

keep, drop = [], 0
for it in items:
    try:
        if leak(it[0]): drop += 1; continue
    except Exception:
        continue
    keep.append(it)
print("dropped near-duplicates of test", drop)
out, groups = [], {}
for p, lab, src, crop, g in keep:
    if g not in groups: groups[g] = "val" if random.random() < 0.15 else "train"
    dst = UP / "extra" / src / (re.sub(r"[^A-Za-z0-9._-]", "_", Path(p).stem)[:100] + ".jpg"); dst.parent.mkdir(parents=True, exist_ok=True)
    k = 1
    while dst.exists(): dst = dst.with_name(f"{dst.stem}_{k}.jpg"); k += 1
    im = Image.open(p).convert("RGB"); im.thumbnail((800, 800)); im.save(dst, quality=92)
    out.append({"path": "civic-traffic-siglip/" + dst.relative_to(UP).as_posix(), "label": lab, "src": src, "crop": crop, "split": groups[g]})
(UP / "train_items.json").write_text(json.dumps(out))
(UP / "dataset-metadata.json").write_text(json.dumps({"title": "civic-traffic-siglip", "id": "vipul0001/civic-traffic-siglip",
    "licenses": [{"name": "other"}], "subtitle": "SigLIP traffic congestion verifier: Traffic-Net, BanglaNet, Openverse"}))
print(Counter((o["label"], o["split"]) for o in out)); print(Counter(o["src"] for o in out).most_common(30))
