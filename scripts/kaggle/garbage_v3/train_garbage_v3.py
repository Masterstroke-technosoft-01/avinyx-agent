# Kaggle GPU training script for the civic garbage detector (garbage_v3 dataset).
# Pushed with:  kaggle kernels push -p scripts/kaggle/garbage_v3
import glob
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

subprocess.run([sys.executable, "-m", "pip", "install", "-q", "ultralytics"], check=True)

import numpy as np
from ultralytics import YOLO

WORK = Path("/kaggle/working")

def find_dir(kind, sp):
    # skip the weights/ folder
    hits = [Path(p) for p in glob.glob(f"/kaggle/input/**/{kind}/**/{sp}", recursive=True) + glob.glob(f"/kaggle/input/**/{kind}/{sp}", recursive=True)]
    hits = [h for h in hits if h.is_dir() and any(h.iterdir())]
    assert hits, f"{kind}/{sp} not found under /kaggle/input: {list(Path('/kaggle/input').rglob('*'))[:20]}"
    return sorted(hits, key=lambda h: len(str(h)))[0]


# Re-assemble a clean images/ + labels/ tree (Kaggle may nest unzipped folders)
ds_root = WORK / "ds"
for kind in ("images", "labels"):
    for sp in ("train", "val", "test"):
        dst = ds_root / kind / sp
        if not dst.exists():
            shutil.copytree(find_dir(kind, sp), dst)
data_yaml = WORK / "garbage_v3.yaml"
data_yaml.write_text(
    f"path: {ds_root}\ntrain: images/train\nval: images/val\ntest: images/test\nnames:\n  0: garbage\n")
print("Dataset:", ds_root, {sp: len(os.listdir(ds_root / 'images' / sp)) for sp in ("train", "val", "test")})

_w = glob.glob("/kaggle/input/**/weights/garbage_v2_best.pt", recursive=True)
MODEL = _w[0] if _w else "yolov8s.pt"  # fine-tune from v2
print("Starting weights:", MODEL)
model = YOLO(MODEL)
model.train(
    data=str(data_yaml), epochs=60, patience=15, imgsz=640, batch=16, device=0, workers=4,
    cos_lr=True, close_mosaic=15, mosaic=1.0, mixup=0.1, degrees=5, scale=0.5,
    hsv_h=0.015, hsv_s=0.6, hsv_v=0.4, fliplr=0.5,
    project=str(WORK / "runs"), name="garbage_v3", exist_ok=True, plots=True, seed=42,
)

best = WORK / "runs" / "garbage_v3" / "weights" / "best.pt"
shutil.copy2(best, WORK / "garbage_v3_best.pt")

# ---- Held-out TEST split evaluation ----
m = YOLO(str(best))
met = m.val(data=str(data_yaml), split="test", imgsz=640, conf=0.001, plots=False)
box = {"P": float(met.box.mp), "R": float(met.box.mr), "mAP50": float(met.box.map50), "mAP50-95": float(met.box.map)}

# Image-level: does the model flag garbage images and stay quiet on clean ones?
test_imgs = sorted((ds_root / "images" / "test").iterdir())
img_conf, is_pos = [], []
for p in test_imgs:
    lbl = ds_root / "labels" / "test" / (p.stem + ".txt")
    is_pos.append(lbl.exists() and lbl.read_text().strip() != "")
    r = m(str(p), conf=0.05, imgsz=640, verbose=False)[0]
    img_conf.append(float(r.boxes.conf.max()) if len(r.boxes) else 0.0)
img_conf, is_pos = np.array(img_conf), np.array(is_pos)
img_level = {}
for thr in (0.25, 0.35, 0.5):
    flag = img_conf >= thr
    img_level[str(thr)] = {"garbage_hit": round(float(flag[is_pos].mean()), 3),
                           "clean_false_alarm": round(float(flag[~is_pos].mean()), 3)}

report = {"model": MODEL, "test_box": {k: round(v, 4) for k, v in box.items()}, "test_image_level": img_level}
(WORK / "garbage_v3_report.json").write_text(json.dumps(report, indent=2))
print("FINAL_REPORT", json.dumps(report))
shutil.rmtree(ds_root, ignore_errors=True)  # keep Kaggle outputs small
