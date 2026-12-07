# Kaggle GPU: waterlogging classifier v5 = v2 fine-tuned with Asian street / CCTV / night floods + normal CCTV streets
import glob, json, shutil, subprocess, sys
from pathlib import Path
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "ultralytics"], check=True)
from ultralytics import YOLO

WORK = Path("/kaggle/working")
src = Path(next(p for p in glob.glob("/kaggle/input/**/train/flooding", recursive=True))).parent.parent
data = WORK / "waterlogging"
shutil.copytree(src, data, dirs_exist_ok=True,
                ignore=lambda d, n: [x for x in n if Path(d) == src and x not in ("train", "val", "test")])
print("cls:", {sp: {c.name: len(list(c.iterdir())) for c in sorted((data / sp).iterdir())} for sp in ("train", "val", "test")})
start = glob.glob("/kaggle/input/**/waterlogging_v2_best.pt", recursive=True)[0]
YOLO(start).train(data=str(data), epochs=40, patience=10, imgsz=224, batch=64, device=0, workers=4, cos_lr=True,
                  project=str(WORK / "runs"), name="waterlogging_v5", exist_ok=True, seed=42)
best = WORK / "runs" / "waterlogging_v5" / "weights" / "best.pt"
shutil.copy2(best, WORK / "waterlogging_v5_best.pt")
rep = {}
for k, w in (("v2", start), ("v5", str(best))):
    m = YOLO(w)
    rep[k] = {s: round(float(m.val(data=str(data), split=s, imgsz=224).top1), 4) for s in ("val", "test")}
shutil.rmtree(data, ignore_errors=True)
(WORK / "flood_v5_report.json").write_text(json.dumps(rep, indent=2)); print("FINAL_REPORT", rep)
