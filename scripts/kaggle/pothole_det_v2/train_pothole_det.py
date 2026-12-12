"""YOLOv8s pothole detector (1 class). Data: vipul0001/civic-pothole-det-v2 (v1 + hard negatives, see build_upload.py).
Outputs pothole_det_best.pt + pothole_det_report.json (mAP on held-out rdd_india_test and urban-issues test)."""
import glob, json, shutil, subprocess, sys
from pathlib import Path
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "ultralytics"], check=True)
from ultralytics import YOLO
WORK = Path("/kaggle/working")
src = Path(sorted(glob.glob("/kaggle/input/**/images/train", recursive=True), key=len)[0]).parents[1]
print("data", src)
y = WORK / "data.yaml"
y.write_text(f"path: {src}\ntrain: images/train\nval: images/val\nnames:\n  0: pothole\n")
HYP = dict(imgsz=640, batch=32, device=0, workers=4, cos_lr=True, close_mosaic=10, mixup=0.05, degrees=3, scale=0.5,
           hsv_s=0.5, fliplr=0.5, project=str(WORK / "runs"), exist_ok=True, seed=42)
YOLO("yolov8s.pt").train(data=str(y), epochs=60, patience=15, name="pothole_det", **HYP)
best = WORK / "runs/pothole_det/weights/best.pt"; shutil.copy2(best, WORK / "pothole_det_best.pt")
m = YOLO(str(best)); rep = {}
for t in ("val", "test_rdd", "test_ui"):
    ty = WORK / f"{t}.yaml"; ty.write_text(f"path: {src}\ntrain: images/train\nval: images/{t}\nnames:\n  0: pothole\n")
    r = m.val(data=str(ty), split="val", conf=0.001, plots=False)
    rep[t] = {"mAP50": round(float(r.box.map50), 4), "mAP50_95": round(float(r.box.map), 4),
              "precision": round(float(r.box.mp), 4), "recall": round(float(r.box.mr), 4)}
print("FINAL_REPORT", rep); (WORK / "pothole_det_report.json").write_text(json.dumps(rep, indent=1))
