# Kaggle GPU: unified 6-class classifier v4b = v3 fine-tuned with CC video fire / normal frames (smoke & steam
# frames removed from "normal") + 258 CCTV smoke images as "fire" (v4a dropped CCTV smoke 84% -> 40%).
import glob, json, shutil, subprocess, sys
from pathlib import Path
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "ultralytics"], check=True)
from ultralytics import YOLO

WORK = Path("/kaggle/working")
usrc = Path(sorted(glob.glob("/kaggle/input/**/unified_v4", recursive=True), key=len)[0])
data = WORK / "unified"
for sp in ("train", "val"):
    shutil.copytree(usrc / sp, data / sp)
print("classes:", {sp: {c.name: len(list(c.iterdir())) for c in sorted((data / sp).iterdir())} for sp in ("train", "val")})
ustart = sorted(glob.glob("/kaggle/input/**/weights/unified_v3_best.pt", recursive=True))[0]
YOLO(ustart).train(data=str(data), epochs=30, patience=8, imgsz=224, batch=32, device=0, workers=4,
                   cos_lr=True, project=str(WORK / "runs"), name="unified_v4b", exist_ok=True, seed=42)
ub = WORK / "runs" / "unified_v4b" / "weights" / "best.pt"
shutil.copy2(ub, WORK / "unified_v4b_best.pt")
rep = {"val_top1_v4b": round(float(YOLO(str(ub)).val(data=str(data), split="val", imgsz=224).top1), 4),
       "val_top1_v3": round(float(YOLO(ustart).val(data=str(data), split="val", imgsz=224).top1), 4)}
shutil.rmtree(data, ignore_errors=True)
(WORK / "unified_v4b_report.json").write_text(json.dumps(rep, indent=2)); print("FINAL_REPORT", rep)
