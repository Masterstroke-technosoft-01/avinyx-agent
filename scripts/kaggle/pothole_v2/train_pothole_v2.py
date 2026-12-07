# Kaggle GPU: fine-tune pothole classifier (Plain / Pothole) on expanded real-photo data.
import glob, json, shutil, subprocess, sys
from pathlib import Path
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "ultralytics"], check=True)
from ultralytics import YOLO

WORK = Path("/kaggle/working")
train_dirs = [Path(p) for p in glob.glob("/kaggle/input/**/train", recursive=True) if (Path(p) / "Pothole").is_dir()]
assert train_dirs, "dataset not found"
src = train_dirs[0].parent
data = WORK / "pothole"
for sp in ("train", "val", "test"):
    shutil.copytree(src / sp, data / sp, dirs_exist_ok=True)
print("classes:", {sp: {c.name: len(list(c.iterdir())) for c in sorted((data / sp).iterdir())} for sp in ("train", "val", "test")})
w = glob.glob("/kaggle/input/**/weights/pothole_v1_best.pt", recursive=True)
MODEL = w[0] if w else "yolov8s-cls.pt"
print("Starting weights:", MODEL)
YOLO(MODEL).train(data=str(data), epochs=40, patience=10, imgsz=320, batch=32, device=0, workers=4,
                  cos_lr=True, project=str(WORK / "runs"), name="pothole_v2", exist_ok=True, seed=42)
best = WORK / "runs" / "pothole_v2" / "weights" / "best.pt"
shutil.copy2(best, WORK / "pothole_v2_best.pt")
m = YOLO(str(best))
rep = {"model": MODEL, "val_top1": round(float(m.val(data=str(data), split="val", imgsz=320).top1), 4),
       "test_top1": round(float(m.val(data=str(data), split="test", imgsz=320).top1), 4)}
(WORK / "pothole_v2_report.json").write_text(json.dumps(rep, indent=2)); print("FINAL_REPORT", rep)
shutil.rmtree(data, ignore_errors=True)
