# Kaggle GPU: (1) fire detector v4 = v3 fine-tuned with ~420 fire-free video frames (Diwali, sunsets, headlights)
#             (2) unified 6-class classifier v4 = v3 fine-tuned with ~490 fire + ~420 normal video frames
import glob, json, shutil, subprocess, sys
from pathlib import Path
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "ultralytics"], check=True)
from ultralytics import YOLO

WORK = Path("/kaggle/working")
print("input:", glob.glob("/kaggle/input/*/*")[:20])
def find(marker):
    hits = sorted(glob.glob(f"/kaggle/input/**/{marker}", recursive=True), key=len)
    assert hits, f"{marker} not found"
    return Path(hits[0])
rep = {}

# ---- fire detector ----
fsrc = Path(sorted(glob.glob("/kaggle/input/**/fire_v4", recursive=True), key=len)[0])
ds = WORK / "fire"
for kind in ("images", "labels"):
    for sp in ("train", "val", "test"):
        shutil.copytree(fsrc / kind / sp, ds / kind / sp)
y = WORK / "fire_v4.yaml"
y.write_text(f"path: {ds}\ntrain: images/train\nval: images/val\ntest: images/test\nnames:\n  0: fire\n")
start = str(find("weights/fire_v3_best.pt"))
YOLO(start).train(data=str(y), epochs=40, patience=12, imgsz=640, batch=16, device=0, workers=4,
    cos_lr=True, close_mosaic=10, mixup=0.1, degrees=5, scale=0.5, hsv_s=0.5, fliplr=0.5,
    project=str(WORK / "runs"), name="fire_v4", exist_ok=True, seed=42)
best = WORK / "runs" / "fire_v4" / "weights" / "best.pt"
shutil.copy2(best, WORK / "fire_v4_best.pt")
met = YOLO(str(best)).val(data=str(y), split="test", imgsz=640, conf=0.001, plots=False)
old = YOLO(start).val(data=str(y), split="test", imgsz=640, conf=0.001, plots=False)
rep["fire"] = {"test_mAP50_v4": round(float(met.box.map50), 4), "test_mAP50_v3": round(float(old.box.map50), 4)}
shutil.rmtree(ds, ignore_errors=True)

# ---- unified classifier ----
usrc = Path(sorted(glob.glob("/kaggle/input/**/unified_v4", recursive=True), key=len)[0])
data = WORK / "unified"
for sp in ("train", "val"):
    shutil.copytree(usrc / sp, data / sp)
print("classes:", {sp: {c.name: len(list(c.iterdir())) for c in sorted((data / sp).iterdir())} for sp in ("train", "val")})
ustart = str(find("weights/unified_v3_best.pt"))
YOLO(ustart).train(data=str(data), epochs=30, patience=8, imgsz=224, batch=32, device=0, workers=4,
                   cos_lr=True, project=str(WORK / "runs"), name="unified_v4", exist_ok=True, seed=42)
ub = WORK / "runs" / "unified_v4" / "weights" / "best.pt"
shutil.copy2(ub, WORK / "unified_v4_best.pt")
rep["unified"] = {"val_top1_v4": round(float(YOLO(str(ub)).val(data=str(data), split="val", imgsz=224).top1), 4),
                  "val_top1_v3": round(float(YOLO(ustart).val(data=str(data), split="val", imgsz=224).top1), 4)}
shutil.rmtree(data, ignore_errors=True)
(WORK / "fire_unified_v4_report.json").write_text(json.dumps(rep, indent=2)); print("FINAL_REPORT", rep)
