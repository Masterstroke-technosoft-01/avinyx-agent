"""Traffic SigLIP vs current yolov8n vehicle-count rule on held-out sets -> runs/kaggle_traffic_siglip/test_scores.json"""
import json, os, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT)); os.environ["YOLO_CONFIG_DIR"] = str(ROOT / ".ultralytics")
import cv2
from app.services.agents.water_drainage_agent import SiglipFloodClassifier
from ultralytics import YOLO
D = ROOT / "datasets"; m = SiglipFloodClassifier(str(ROOT / "runs/kaggle_traffic_siglip/traffic_siglip_best.pt"))
veh = YOLO(str(ROOT / "app/models/weights/yolov8n.pt"))
sets = {}
for s in ("traffic_test", "traffic_india_test"):
    sets[s] = [(D / s / n, l) for n, l in json.loads((D / s / "labels.json").read_text()).items()]
sets["cctv_test"] = [(D / "cctv_test" / n, "other") for n, l in json.loads((D / "cctv_test/labels.json").read_text()).items()]
sets["realworld"] = [(D / "hazard_realworld_test" / n, "other") for n, l in json.loads((D / "hazard_realworld_test/labels.json").read_text()).items()]
vf = json.loads((D / "video_fire_test/labels.json").read_text())
sets["video_normal"] = [(D / "video_fire_test" / n, "other") for n, l in vf.items() if l == "normal"]
out = {}
for s, items in sets.items():
    for p, l in items:
        img = cv2.imread(str(p))
        if img is None: continue
        r = m(img)[0]; pj = float(r.probs.data[0])
        rv = veh.predict(img, conf=0.25, verbose=False, classes=[2, 3, 5, 7])[0]
        out[f"{s}|{p.name}"] = [l, round(pj, 4), len(rv.boxes)]
(ROOT / "runs/kaggle_traffic_siglip/test_scores.json").write_text(json.dumps(out)); print("saved", len(out))
