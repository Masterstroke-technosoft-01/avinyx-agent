"""Photo pothole decision: current YOLO classifier (pothole_best.pt, Pothole >= 0.75) vs SigLIP v2 (whole photo)."""
import json, os, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT)); os.environ["YOLO_CONFIG_DIR"] = str(ROOT / ".ultralytics")
import cv2
from ultralytics import YOLO
from app.services.agents.water_drainage_agent import SiglipFloodClassifier
D = ROOT / "datasets"; old = YOLO(str(ROOT / "app/models/weights/pothole_best.pt")); new = SiglipFloodClassifier(str(ROOT / "app/models/weights/pothole_siglip_best.pt"))
rl = json.loads((D / "hazard_realworld_test/labels.json").read_text()); vf = json.loads((D / "video_fire_test/labels.json").read_text())
rt = json.loads((D / "rdd_india_test/labels.json").read_text())
sets = {"realworld_pothole": [D / "hazard_realworld_test" / n for n, l in rl.items() if l == "pothole"],
        "realworld_none": [D / "hazard_realworld_test" / n for n, l in rl.items() if l == "none"],
        "realworld_flood": [D / "hazard_realworld_test" / n for n, l in rl.items() if l == "flood"],
        "pothole_v2_test_pothole": sorted((D / "pothole_v2/test/Pothole").iterdir()), "pothole_v2_test_plain": sorted((D / "pothole_v2/test/Plain").iterdir()),
        "street_other": sorted((D / "flood_street_v5/test/normal").rglob("*.*")), "video_normal": [D / "video_fire_test" / n for n, l in vf.items() if l == "normal"],
        "garbage_test": sorted(p for p in (D / "garbage_realworld_test").rglob("*") if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"))}
out = {}
for s, ps in sets.items():
    for p in ps:
        im = cv2.imread(str(p))
        if im is None: continue
        r = old(im, verbose=False)[0]; po = float(r.probs.data[[k for k, v in r.names.items() if v == "Pothole"][0]])
        q = new(im)[0]; pn = float(q.probs.data[0])
        out[f"{s}|{p.name}"] = [round(po, 3), round(pn, 3)]
(ROOT / "runs/kaggle_pothole_siglip_v2/photo_compare.json").write_text(json.dumps(out))
for s in sets:
    v = [x for k, x in out.items() if k.startswith(s + "|")]
    print(f"{s:24s} n={len(v):4d} old>=0.75: {sum(x[0] >= 0.75 for x in v):4d}  v2>=0.513: {sum(x[1] >= 0.513 for x in v):4d}  v2>=0.3: {sum(x[1] >= 0.3 for x in v):4d}  v2>=0.7: {sum(x[1] >= 0.7 for x in v):4d}")
