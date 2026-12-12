"""Hard negatives for pothole detector v2: training-safe frames with NO pothole label where v1 fires (box >= 0.30)
and the SigLIP v2 close-up check clearly says "not a pothole" (< 0.10 for every such box). Test sets are never touched:
RDD hold-out blocks, Lorenzo near-test drives, fire test videos, traffic test sets are skipped. -> runs/pothole_hardneg/hardneg.json"""
import json, os, random, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]; sys.path.insert(0, str(ROOT)); os.environ["YOLO_CONFIG_DIR"] = str(ROOT / ".ultralytics")
import cv2
from app.services.agents.road_safety_agent import pothole_boxes, crop_pothole_prob
D = ROOT / "datasets"; KD = D / "_kaggle_downloads"; OUT = ROOT / "runs/pothole_hardneg"; EXT = (".jpg", ".jpeg", ".png", ".webp")
from xml.etree import ElementTree as ET
pool = []
RDD = KD / "rdd_india/India/train"
for x in sorted((RDD / "annotations/xmls").glob("*.xml")):
    blk = int(re.sub(r"\D", "", x.stem)) // 100
    if random.Random(blk).random() < 0.15: continue  # rdd_india_test blocks
    if len(ET.parse(x).getroot().findall("object")) == 0: pool.append((RDD / "images" / f"{x.stem}.jpg", "rdd_clean", f"rdd_{blk}"))
LOR = KD / "mh_lorenzo/data"
for p in sorted((LOR / "images").glob("*.jpg")):
    t = LOR / "labels-YOLO" / f"{p.stem}.txt"
    rows = [r.split() for r in t.read_text().splitlines() if r.strip()] if t.exists() else []
    if not any(r[0] == "0" for r in rows): pool.append((p, "lorenzo_clean", "lor"))  # near-test drives dropped by build leak/near rules
tv = {p.name.split("__")[0] for p in (D / "video_fire_test").iterdir()}
pool += [(p, "street", str(p)) for p in (D / "flood_street_v5/train").rglob("*") if p.suffix.lower() in EXT]
pool += [(p, "vid_normal", p.name.split("__")[0]) for p in sorted((D / "video_frames/fire/labeled/normal").iterdir()) if p.name.split("__")[0] not in tv]
pool += [(p, "plain_road", str(p)) for sp in ("train", "val") for p in sorted((D / "pothole_v2" / sp / "Plain").iterdir()) if not p.name.startswith("lorenzo")]
TN = KD / "trafficnet/trafficnet_dataset_v1/train"
pool += [(p, "traffic", str(p)) for c in ("sparse_traffic", "dense_traffic") for p in sorted((TN / c).iterdir())]
print("pool", len(pool), flush=True)
done = json.loads((OUT / "scan.json").read_text()) if (OUT / "scan.json").exists() else {}
for i, (p, src, g) in enumerate(pool):
    k = str(p)
    if k in done: continue
    im = cv2.imread(k)
    if im is None: done[k] = None; continue
    det = [d for d in pothole_boxes(im) if d[0] >= 0.30]
    done[k] = [src, g, [[c, b, round(crop_pothole_prob(im, b), 3)] for c, b in det[:5]]]
    if i % 500 == 0: (OUT / "scan.json").write_text(json.dumps(done)); print(i, flush=True)
(OUT / "scan.json").write_text(json.dumps(done))
hard = {k: v for k, v in done.items() if v and v[2] and all(x[2] < 0.10 for x in v[2])}
amb = sum(1 for v in done.values() if v and v[2] and not all(x[2] < 0.10 for x in v[2]))
(OUT / "hardneg.json").write_text(json.dumps(hard)); print("hard negatives", len(hard), "ambiguous (skipped)", amb)
from collections import Counter; print(Counter(v[0] for v in hard.values()))
