# Kaggle GPU: one-class water segmentation v3 (YOLOv8s-seg): v2 data + Flood Amateur Video muddy / night street floods
import glob, json, shutil, subprocess, sys
from pathlib import Path
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "ultralytics"], check=True)
from ultralytics import YOLO

WORK = Path("/kaggle/working")
# Kaggle may unpack the folder at the dataset root: locate it by data.yaml next to images/train
cands = [Path(y).parent for y in glob.glob("/kaggle/input/**/data.yaml", recursive=True) if (Path(y).parent / "images" / "train").is_dir()]
print("dataset dirs:", cands)
assert cands, "water_seg dataset not found"
src = cands[0]
seg = WORK / "water_seg"
shutil.copytree(src, seg, dirs_exist_ok=True)
(seg / "data.yaml").write_text(f"path: {seg}\ntrain: images/train\nval: images/val\nnames:\n  0: water\n")
YOLO("yolov8s-seg.pt").train(data=str(seg / "data.yaml"), epochs=80, patience=20, imgsz=640, batch=32, device=0,
                             workers=4, project=str(WORK / "runs"), name="water_seg_v3", exist_ok=True, seed=42)
sb = WORK / "runs" / "water_seg_v3" / "weights" / "best.pt"
shutil.copy2(sb, WORK / "water_seg_v3_best.pt")
r = YOLO(str(sb)).val(data=str(seg / "data.yaml"), imgsz=640)
rep = {"mask_map50": round(float(r.seg.map50), 4), "mask_map50_95": round(float(r.seg.map), 4)}
shutil.rmtree(seg, ignore_errors=True)
(WORK / "water_seg_v3_report.json").write_text(json.dumps(rep, indent=2)); print("FINAL_REPORT", rep)
