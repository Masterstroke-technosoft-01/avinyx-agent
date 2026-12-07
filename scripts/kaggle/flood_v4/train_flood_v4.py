# Kaggle GPU: (1) waterlogging classifier v4 = v2 fine-tuned with street floods incl. vehicles / people wading
#             (2) one-class water segmentation (YOLOv8n-seg) for the vehicle-in-water cue
import glob, json, shutil, subprocess, sys
from pathlib import Path
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "ultralytics"], check=True)
from ultralytics import YOLO

WORK = Path("/kaggle/working")
root = Path(glob.glob("/kaggle/input/**/waterlogging_v4", recursive=True)[0]).parent
rep = {}

data = WORK / "waterlogging"
shutil.copytree(root / "waterlogging_v4", data, dirs_exist_ok=True)
print("cls:", {sp: {c.name: len(list(c.iterdir())) for c in sorted((data / sp).iterdir())} for sp in ("train", "val", "test")})
w = glob.glob(str(root / "weights" / "waterlogging_v2_best.pt"))
start = w[0] if w else "yolov8s-cls.pt"
YOLO(start).train(data=str(data), epochs=30, patience=8, imgsz=224, batch=64, device=0, workers=4,
                  cos_lr=True, project=str(WORK / "runs"), name="waterlogging_v4", exist_ok=True, seed=42)
best = WORK / "runs" / "waterlogging_v4" / "weights" / "best.pt"
shutil.copy2(best, WORK / "waterlogging_v4_best.pt")
m = YOLO(str(best))
rep["cls"] = {"start": start, "val_top1": round(float(m.val(data=str(data), split="val", imgsz=224).top1), 4),
              "test_top1": round(float(m.val(data=str(data), split="test", imgsz=224).top1), 4)}
shutil.rmtree(data, ignore_errors=True)

seg = WORK / "water_seg"
shutil.copytree(root / "water_seg", seg, dirs_exist_ok=True)
(seg / "data.yaml").write_text(f"path: {seg}\ntrain: images/train\nval: images/val\nnames:\n  0: water\n")
YOLO("yolov8n-seg.pt").train(data=str(seg / "data.yaml"), epochs=60, patience=15, imgsz=640, batch=32, device=0,
                             workers=4, project=str(WORK / "runs"), name="water_seg", exist_ok=True, seed=42)
sb = WORK / "runs" / "water_seg" / "weights" / "best.pt"
shutil.copy2(sb, WORK / "water_seg_best.pt")
r = YOLO(str(sb)).val(data=str(seg / "data.yaml"), imgsz=640)
rep["seg"] = {"mask_map50": round(float(r.seg.map50), 4), "mask_map50_95": round(float(r.seg.map), 4)}
shutil.rmtree(seg, ignore_errors=True)
(WORK / "flood_v4_report.json").write_text(json.dumps(rep, indent=2)); print("FINAL_REPORT", rep)
