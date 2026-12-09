# Kaggle GPU: waterlogging classifier v8 = v7 data + more underpass / reflection photos (Wikimedia, Openverse, one CCTV set).
# v8b starts from v7b (live main classifier for citizen photos), v8a from v5 (verifier). Nothing is deployed automatically.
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
assert list((data / "train" / "flooding").glob("ov8_*")), "old dataset version"
W = {v: glob.glob(f"/kaggle/input/**/waterlogging_{v}_best.pt", recursive=True)[0] for v in ("v1", "v5", "v6", "v7b")}
M = dict(W)
for name, start, seed in (("v8a", "v5", 42), ("v8b", "v7b", 7)):
    YOLO(W[start]).train(data=str(data), epochs=40, patience=12, imgsz=224, batch=64, device=0, workers=4, cos_lr=True,
                         project=str(WORK / "runs"), name=name, exist_ok=True, seed=seed)
    M[name] = str(WORK / f"waterlogging_{name}_best.pt")
    shutil.copy2(WORK / "runs" / name / "weights" / "best.pt", M[name])
rep = {}
for k, w in M.items():
    m = YOLO(w)
    rep[k] = {s: round(float(m.val(data=str(data), split=s, imgsz=224).top1), 4) for s in ("val", "test")}
    up = {}
    for pre, c in ((a, b) for a in ("up7", "kr7", "wm8", "ov8") for b in ("flooding", "normal")):  # validation underpasses only
        ps = sorted(str(p) for p in (data / "val" / c).glob(pre + "_*"))
        assert ps, "old dataset version without " + pre
        i = next(i for i, n in m.names.items() if n == "flooding")
        up[f"{pre}_{c}"] = f"{sum(float(r.probs.data[i]) >= .9 for p in ps for r in m.predict(p, imgsz=224, verbose=False))}/{len(ps)}"
    rep[k]["val_underpass_flood>=0.9"] = up
shutil.rmtree(data, ignore_errors=True)
(WORK / "flood_v8_report.json").write_text(json.dumps(rep, indent=2)); print("FINAL_REPORT", rep)
