# Kaggle GPU: fine-tune the 6-class unified civic classifier with CCTV normal + fire frames (fire/garbage/manhole/normal/pothole/waterlogging).
import glob, json, shutil, subprocess, sys
from pathlib import Path
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "ultralytics"], check=True)
from ultralytics import YOLO

WORK = Path("/kaggle/working")
train_dirs = [Path(p) for p in glob.glob("/kaggle/input/**/train", recursive=True) if (Path(p) / "garbage").is_dir()]
assert train_dirs, "dataset not found"
src = train_dirs[0].parent
data = WORK / "unified"
for sp in ("train", "val"):
    shutil.copytree(src / sp, data / sp, dirs_exist_ok=True)
print("classes:", {sp: {c.name: len(list(c.iterdir())) for c in sorted((data / sp).iterdir())} for sp in ("train", "val")})

w = glob.glob("/kaggle/input/**/weights/unified_v2b_best.pt", recursive=True)
MODEL = w[0] if w else "yolov8m-cls.pt"
print("Starting weights:", MODEL)
YOLO(MODEL).train(data=str(data), epochs=30, patience=8, imgsz=224, batch=32, device=0, workers=4,
                  cos_lr=True, project=str(WORK / "runs"), name="unified_v3", exist_ok=True, seed=42)
best = WORK / "runs" / "unified_v3" / "weights" / "best.pt"
shutil.copy2(best, WORK / "unified_v3_best.pt")
m = YOLO(str(best)); met = m.val(data=str(data), split="val", imgsz=224)
report = {"model": MODEL, "val_top1": round(float(met.top1), 4)}
(WORK / "unified_v3_report.json").write_text(json.dumps(report, indent=2)); print("FINAL_REPORT", report)
shutil.rmtree(data, ignore_errors=True)
