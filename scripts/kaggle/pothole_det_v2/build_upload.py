"""YOLO pothole DETECTOR v2 data = v1 data + HARD NEGATIVES -> datasets/_kaggle_upload/civic-pothole-det-v2
Hard negatives (runs/pothole_hardneg/hardneg.json, from mine_hard_negatives.py): training-safe frames with no pothole label
where v1 fired (>= 0.30) and the SigLIP v2 close-up said < 0.10 for every box -> added as background (empty labels).
Gives real boxes (the classifiers only say yes/no) and is fast enough to pre-screen every video frame.
Train/val:
  * urban-issues "Potholes and RoadCracks" train+valid (polygons -> boxes, class 1 = pothole; cracks dropped).
    Photos whose Roboflow base name is in its test split are dropped (augmented copies).
  * RDD2022 India (CC BY-SA 4.0) D40 boxes, blocks NOT held out to rdd_india_test; clean frames as background.
  * Lorenzo dashcam (CC BY 4.0) class 0, frames >90 s / >20 idx away from any test frame (same rule as pothole_siglip).
  * Background (no boxes): flood_street_v5/train, fire-video normal frames (test videos excluded).
Test (never trained): rdd_india_test (boxes from VOC xml), urban-issues test split.
Leak control: dHash <= 4 vs every test set."""
import json, random, re, shutil, sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from xml.etree import ElementTree as ET
from PIL import Image
ROOT = Path(__file__).resolve().parents[3]; D = ROOT / "datasets"; KD = D / "_kaggle_downloads"; sys.path.insert(0, str(ROOT / "scripts"))
from garbage_siglip import dhash  # noqa: E402
random.seed(0)
UP = D / "_kaggle_upload/civic-pothole-det-v2"; shutil.rmtree(UP, ignore_errors=True)
EXT = (".jpg", ".jpeg", ".png", ".webp", ".bmp")
test = []
for sub in ("hazard_realworld_test", "flood_street_v5/test", "underpass_v7/test", "hazard_user_floods", "cctv_test", "garbage_realworld_test",
            "video_fire_test", "manhole_v2/images/test", "pothole_v2/test", "burst_realworld_test", "rdd_india_test"):
    for p in (D / sub).rglob("*"):
        if p.suffix.lower() in EXT:
            try: test.append(dhash(Image.open(p)))
            except Exception: pass
print("test hashes", len(test))
def leak(p):
    h = dhash(Image.open(p)); return any(bin(h ^ t).count("1") <= 4 for t in test)
items = []  # (img path, [(cx,cy,w,h)], src, group)
def poly_box(vals):
    xs, ys = vals[0::2], vals[1::2]
    x0, x1, y0, y1 = max(0, min(xs)), min(1, max(xs)), max(0, min(ys)), min(1, max(ys))
    return ((x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0)
UI = KD / "ui_pothole/Potholes and RoadCracks/Potholes and RoadCracks"
base = lambda n: n.split(".rf.")[0]
ui_test = {base(p.name) for p in (UI / "test/images").iterdir()}
for sp in ("train", "valid"):
    for im in sorted((UI / sp / "images").iterdir()):
        if base(im.name) in ui_test: continue
        lab = UI / sp / "labels" / (im.stem + ".txt")
        rows = [l.split() for l in lab.read_text().splitlines() if l.strip()] if lab.exists() else []
        bx = [poly_box(list(map(float, r[1:]))) if len(r) > 5 else tuple(map(float, r[1:5])) for r in rows if r[0] == "1"]
        bx = [b for b in bx if b[2] > 0.005 and b[3] > 0.005]
        if bx: items.append((im, bx, "ui", "ui_" + base(im.name)))
# RDD India
RDD = KD / "rdd_india/India/train"; rr = random.Random(7)
def voc(x):
    r = ET.parse(x).getroot(); W = float(r.find("size/width").text); H = float(r.find("size/height").text); ob = r.findall("object"); out = []
    for o in ob:
        if o.find("name").text != "D40": continue
        b = [float(o.find(f"bndbox/{k}").text) for k in ("xmin", "ymin", "xmax", "ymax")]
        out.append(((b[0] + b[2]) / 2 / W, (b[1] + b[3]) / 2 / H, (b[2] - b[0]) / W, (b[3] - b[1]) / H))
    return out, len(ob)
rdd_test = []
for x in sorted((RDD / "annotations/xmls").glob("*.xml")):
    blk = int(re.sub(r"\D", "", x.stem)) // 100; im = RDD / "images" / f"{x.stem}.jpg"; bx, nob = voc(x)
    if random.Random(blk).random() < 0.15:  # same hold-out rule as pothole_siglip -> rdd_india_test
        rdd_test.append((im, bx)); continue
    if bx: items.append((im, bx, "rdd", f"rdd_{blk}"))
    elif nob == 0 and rr.random() < 0.3: items.append((im, [], "rdd_bg", f"rdd_{blk}"))
# Lorenzo
LOR = KD / "mh_lorenzo/data"
def lor_key(n):
    for pat, fmt in ((r"(\d{8}_\d{6})", "%Y%m%d_%H%M%S"), (r"(\d{4}-\d{2}-\d{2}-\d{2}h\d{2}m\d{2})s", "%Y-%m-%d-%Hh%Mm%S")):
        m = re.search(pat, n)
        if m: return ("t", datetime.strptime(m.group(1), fmt).timestamp())
    m = re.fullmatch(r"vlcsnap-(\d+)", n)
    return ("i", int(m.group(1))) if m else ("x", n)
raw = sorted((LOR / "images").glob("*.jpg")); rawh = {p: dhash(Image.open(p)) for p in raw}; tk = []
for tp in list((D / "hazard_realworld_test").glob("lorenzo_*")) + list((D / "manhole_v2/images/test").glob("lor*")):
    h = dhash(Image.open(tp)); b = min(raw, key=lambda r: bin(rawh[r] ^ h).count("1"))
    if bin(rawh[b] ^ h).count("1") <= 8: tk.append(lor_key(b.stem))
near = lambda k: any(k[0] == t[0] and (abs(k[1] - t[1]) <= (90 if k[0] == "t" else 20) if k[0] != "x" else k[1] == t[1]) for t in tk)
for p in raw:
    k = lor_key(p.stem)
    if near(k): continue
    t = LOR / "labels-YOLO" / f"{p.stem}.txt"
    rows = [x.split() for x in t.read_text().splitlines() if x.strip()] if t.exists() else []
    bx = [tuple(map(float, r[1:5])) for r in rows if r[0] == "0"]
    g = "lor_" + (str(int(k[1] // 600)) if k[0] == "t" else str(k[1] // 50) if k[0] == "i" else k[1])
    if bx or rr.random() < 0.3: items.append((p, bx, "lorenzo" if bx else "lorenzo_bg", g))
# background
tv = {p.name.split("__")[0] for p in (D / "video_fire_test").iterdir()}
bg = [p for p in (D / "flood_street_v5/train").rglob("*") if p.suffix.lower() in EXT]
bg = random.sample(bg, min(400, len(bg))) + [p for p in sorted((D / "video_frames/fire/labeled/normal").iterdir()) if p.name.split("__")[0] not in tv][::2]
items += [(p, [], "street_bg", str(p)) for p in bg]
# ---- v2: hard negatives (cap 1500; Lorenzo frames near a test drive dropped like above)
HN = json.loads((ROOT / "runs/pothole_hardneg/hardneg.json").read_text()); have = {str(it[0]) for it in items}; hn = Counter()
hlist = sorted(HN.items()); random.Random(3).shuffle(hlist)
for k, (src, g, _) in hlist:
    if hn["all"] >= 1500 or k in have: continue
    p = Path(k)
    if src == "lorenzo_clean":
        kk = lor_key(p.stem)
        if near(kk): continue
        g = "lor_" + (str(int(kk[1] // 600)) if kk[0] == "t" else str(kk[1] // 50) if kk[0] == "i" else kk[1])
    items.append((p, [], "hardneg_" + src, g)); hn["all"] += 1; hn[src] += 1
print("hard negatives added", dict(hn))
keep, drop = [], 0
for it in items:
    if leak(it[0]): drop += 1
    else: keep.append(it)
print("dropped near-duplicates of test", drop)
def save(im, bx, sp, name):
    (UP / "images" / sp).mkdir(parents=True, exist_ok=True); (UP / "labels" / sp).mkdir(parents=True, exist_ok=True)
    pil = Image.open(im).convert("RGB"); pil.thumbnail((1024, 1024)); pil.save(UP / "images" / sp / f"{name}.jpg", quality=90)
    (UP / "labels" / sp / f"{name}.txt").write_text("".join(f"0 {a:.6f} {b:.6f} {c:.6f} {d:.6f}\n" for a, b, c, d in bx))
groups, cnt = {}, Counter()
for i, (im, bx, src, g) in enumerate(keep):
    if g not in groups: groups[g] = "val" if random.random() < 0.12 else "train"
    sp = groups[g]; save(im, bx, sp, f"{src}_{i:05d}"); cnt[(src, sp)] += 1; cnt[("boxes", sp)] += len(bx)
for i, (im, bx) in enumerate(rdd_test): save(im, bx, "test_rdd", f"rddt_{i:04d}")
for i, im in enumerate(sorted((UI / "test/images").iterdir())):
    lab = UI / "test/labels" / (im.stem + ".txt")
    rows = [l.split() for l in lab.read_text().splitlines() if l.strip()] if lab.exists() else []
    save(im, [poly_box(list(map(float, r[1:]))) if len(r) > 5 else tuple(map(float, r[1:5])) for r in rows if r[0] == "1"], "test_ui", f"uit_{i:04d}")
(UP / "dataset-metadata.json").write_text(json.dumps({"title": "civic-pothole-det-v2", "id": "vipul0001/civic-pothole-det-v2",
    "licenses": [{"name": "other"}], "subtitle": "YOLO pothole detector v2: v1 data plus mined hard negatives"}))
print(sorted(cnt.items())); print("test_rdd", len(rdd_test), "boxes", sum(len(b) for _, b in rdd_test))
