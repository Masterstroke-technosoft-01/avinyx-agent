# Kaggle GPU: train fire detector fine-tuned with CCTV fire + CCTV negatives (0 fire).
import glob, json, os, shutil, subprocess, sys
from pathlib import Path
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "ultralytics"], check=True)
import numpy as np
from ultralytics import YOLO

WORK = Path("/kaggle/working")
def find_dir(kind, sp):
    hits = [Path(p) for p in glob.glob(f"/kaggle/input/**/{kind}/{sp}", recursive=True) + glob.glob(f"/kaggle/input/**/{kind}/**/{sp}", recursive=True)]
    hits = [h for h in hits if h.is_dir() and any(h.iterdir())]
    assert hits, f"{kind}/{sp} missing"
    return sorted(hits, key=lambda h: len(str(h)))[0]
ds = WORK / "ds"
for kind in ("images", "labels"):
    for sp in ("train", "val", "test"):
        shutil.copytree(find_dir(kind, sp), ds / kind / sp)
y = WORK / "fire_v3.yaml"
y.write_text(f"path: {ds}\ntrain: images/train\nval: images/val\ntest: images/test\nnames:\n  0: fire\n")

w = glob.glob("/kaggle/input/**/weights/fire_v1_best.pt", recursive=True)
MODEL = w[0] if w else "yolov8s.pt"
print("Starting weights:", MODEL)
YOLO(MODEL).train(data=str(y), epochs=60, patience=15, imgsz=640, batch=16, device=0, workers=4,
    cos_lr=True, close_mosaic=15, mixup=0.1, degrees=5, scale=0.5, hsv_s=0.5, fliplr=0.5,
    project=str(WORK / "runs"), name="fire_v3", exist_ok=True, seed=42)
best = WORK / "runs" / "fire_v3" / "weights" / "best.pt"
shutil.copy2(best, WORK / "fire_v3_best.pt")
m = YOLO(str(best)); met = m.val(data=str(y), split="test", imgsz=640, conf=0.001, plots=False)
per = {m.names[int(c)]: round(float(met.box.ap50[i]), 4) for i, c in enumerate(met.box.ap_class_index)}
rep = {"test_mAP50": round(float(met.box.map50), 4), "test_AP50_per_class": per, "P": round(float(met.box.mp), 4), "R": round(float(met.box.mr), 4)}
(WORK / "fire_v3_report.json").write_text(json.dumps(rep, indent=2)); print("FINAL_REPORT", rep)
shutil.rmtree(ds, ignore_errors=True)
