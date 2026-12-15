# Kaggle GPU: fire + smoke detector v5 (classes 0=fire, 1=smoke). Research-only data (DBA-Fire licence unclear).
# Step 1: teacher trained on DBA-Fire only (it is the only data with smoke boxes).
# Step 2: teacher adds smoke boxes (conf>=0.5) to our fire_v4 train/val images, which never had smoke labelled.
# Step 3: final model = live fire model fine-tuned on fire_v4 (+pseudo smoke) + DBA train, 2 classes.
# Report: fire mAP50 on OUR fire_v4 test (old vs new) and fire/smoke mAP50 on DBA test. Nothing deployed automatically.
import glob, json, shutil, subprocess, sys
from pathlib import Path
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "ultralytics"], check=True)
from ultralytics import YOLO

WORK = Path("/kaggle/working")
def first(pattern):
    hits = sorted(glob.glob(f"/kaggle/input/**/{pattern}", recursive=True), key=len); assert hits, pattern; return Path(hits[0])
dba, fv4, live = first("dba5"), first("fire_v4"), str(first("weights/fire_v4_best.pt"))
NAMES = "names:\n  0: fire\n  1: smoke\n"
HYP = dict(imgsz=640, batch=16, device=0, workers=4, cos_lr=True, close_mosaic=10, mixup=0.1, degrees=5, scale=0.5,
           hsv_s=0.5, fliplr=0.5, project=str(WORK / "runs"), exist_ok=True, seed=42)

def copy(src, dst, splits, prefix=""):
    for sp in splits:
        for k in ("images", "labels"):
            (dst / k / sp).mkdir(parents=True, exist_ok=True)
            for p in (src / k / sp).iterdir():
                shutil.copy2(p, dst / k / sp / (prefix + p.name))

# step 1: teacher on DBA only
t = WORK / "dba"; copy(dba, t, ("train", "val", "test"))
ty = WORK / "dba.yaml"; ty.write_text(f"path: {t}\ntrain: images/train\nval: images/val\ntest: images/test\n{NAMES}")
YOLO("yolov8s.pt").train(data=str(ty), epochs=50, patience=15, name="teacher", **HYP)
teacher = YOLO(str(WORK / "runs/teacher/weights/best.pt"))

# step 2+3: combined set
c = WORK / "combined"
copy(fv4, c, ("train", "val"), "f4_")
copy(dba, c, ("train", "val"), "")
added = 0
for sp in ("train", "val"):
    for img in sorted((c / "images" / sp).glob("f4_*")):
        r = teacher.predict(str(img), conf=0.5, classes=[1], imgsz=640, verbose=False)[0]
        if len(r.boxes):
            lab = c / "labels" / sp / (img.stem + ".txt")
            old = lab.read_text() if lab.exists() else ""
            new = "".join(f"1 {x:.6f} {y:.6f} {w:.6f} {h:.6f}\n" for x, y, w, h in r.boxes.xywhn.tolist())
            lab.write_text(old + ("" if not old or old.endswith("\n") else "\n") + new); added += len(r.boxes)
print("pseudo smoke boxes added to fire_v4:", added)
cy = WORK / "combined.yaml"; cy.write_text(f"path: {c}\ntrain: images/train\nval: images/val\n{NAMES}")
YOLO(live).train(data=str(cy), epochs=60, patience=15, name="fire_smoke_v5", **HYP)
best = WORK / "runs/fire_smoke_v5/weights/best.pt"; shutil.copy2(best, WORK / "fire_smoke_v5_best.pt")

# report (each model is validated on a yaml with its own class list)
def ap(m, name):  # per-class mAP50 by class name
    idx = list(m.box.ap_class_index); names = m.names if hasattr(m, "names") else {}
    for k, i in enumerate(idx):
        if names.get(int(i)) == name: return round(float(m.box.ap50[k]), 4)
    return None
f2 = WORK / "f4test2.yaml"; f2.write_text(f"path: {fv4}\ntrain: images/train\nval: images/test\n{NAMES}")
f1 = WORK / "f4test1.yaml"; f1.write_text(f"path: {fv4}\ntrain: images/train\nval: images/test\nnames:\n  0: fire\n")
d1 = WORK / "dba_fire_only"  # DBA test with smoke boxes removed, for the 1-class live model
for k in ("images", "labels"): (d1 / k / "test").mkdir(parents=True, exist_ok=True)
for p in (t / "images" / "test").iterdir(): shutil.copy2(p, d1 / "images" / "test" / p.name)
for p in (t / "labels" / "test").iterdir():
    (d1 / "labels" / "test" / p.name).write_text("".join(l + "\n" for l in p.read_text().splitlines() if l.startswith("0 ")))
dy1 = WORK / "dba1.yaml"; dy1.write_text(f"path: {d1}\ntrain: images/test\nval: images/test\nnames:\n  0: fire\n")
rep = {"pseudo_smoke_boxes": added}
new, old = YOLO(str(best)), YOLO(live)
v = lambda m, y: m.val(data=str(y), split="val", conf=0.001, plots=False)
mo, mn = v(old, f1), v(new, f2)
rep["our_fire_v4_test_fire_mAP50"] = {"live_v4": round(float(mo.box.map50), 4), "new_v5": ap(mn, "fire")}
md = new.val(data=str(ty), split="test", conf=0.001, plots=False)
rep["dba_test_mAP50_new_v5"] = {"fire": ap(md, "fire"), "smoke": ap(md, "smoke")}
mt = teacher.val(data=str(ty), split="test", conf=0.001, plots=False)
rep["dba_test_mAP50_teacher"] = {"fire": ap(mt, "fire"), "smoke": ap(mt, "smoke")}
rep["dba_test_fire_mAP50_live_v4"] = round(float(v(old, dy1).box.map50), 4)
shutil.rmtree(t, ignore_errors=True); shutil.rmtree(c, ignore_errors=True)
(WORK / "fire_smoke_v5_report.json").write_text(json.dumps(rep, indent=2)); print("FINAL_REPORT", rep)
