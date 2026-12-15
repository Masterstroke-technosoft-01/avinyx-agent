"""SigLIP pothole verifier data (pothole vs other).
Positives: pothole_v2 train+val Pothole (urban-issues + original; Lorenzo dashcam frames EXCLUDED: same videos as the
           lorenzo_pothole photos in hazard_realworld_test).
Negatives: pothole_v2 Plain (Lorenzo excluded), flood_street_v5/train (cameras disjoint from test), intact manhole-cover crops
           (manhole_v2 train+val, non-Lorenzo), fire video normal frames (test videos excluded), garbage SigLIP list roads/streets.
v2 adds dashcam frames: raw Lorenzo (drive-window leak control) + RDD2022 India (block hold-out -> rdd_india_test).
pothole_v2/test is NOT used (kept as an extra held-out test). Leak control: dHash <= 4 vs every test set.
-> datasets/_kaggle_upload/civic-pothole-siglip"""
import json, random, re, shutil, sys
from collections import Counter
from pathlib import Path
from PIL import Image
ROOT = Path(__file__).resolve().parents[3]; D = ROOT / "datasets"; sys.path.insert(0, str(ROOT / "scripts"))
from garbage_siglip import dhash  # noqa: E402
random.seed(0)
UP = D / "_kaggle_upload/civic-pothole-siglip"; shutil.rmtree(UP, ignore_errors=True); (UP / "extra").mkdir(parents=True)
EXT = (".jpg", ".jpeg", ".png", ".webp", ".bmp")
test = []
for sub in ("hazard_realworld_test", "flood_street_v5/test", "underpass_v7/test", "hazard_user_floods", "cctv_test",
            "garbage_realworld_test", "video_fire_test", "manhole_v2/images/test", "pothole_v2/test", "burst_realworld_test"):
    for p in (D / sub).rglob("*"):
        if p.suffix.lower() in EXT:
            try: test.append(dhash(Image.open(p)))
            except Exception: pass
test_videos = {p.name.split("__")[0] for p in (D / "video_fire_test").iterdir()}
print("test hashes", len(test))
def leak(p):
    h = dhash(Image.open(p)); return any(bin(h ^ t).count("1") <= 4 for t in test)

items = []  # (path, label, src, crop, group)
for sp in ("train", "val"):
    for c, lab in (("Pothole", "pothole"), ("Plain", "other")):
        for p in sorted((D / "pothole_v2" / sp / c).iterdir()):
            if p.name.startswith("lorenzo"): continue
            src = "ph2_" + re.sub(r"_[0-9a-f]{12}.*", "", p.stem)
            items.append((str(p), lab, src, None, str(p)))
for p in sorted((D / "flood_street_v5/train").rglob("*")):
    if p.suffix.lower() in EXT: items.append((str(p), "other", "street_train", None, str(p)))
M = D / "manhole_v2"
for sp in ("train", "val"):
    for p in sorted((M / "images" / sp).iterdir()):
        if p.name.startswith("lor"): continue
        t = M / "labels" / sp / (p.stem + ".txt")
        for c, x, y, w, h in ([l.split() for l in t.read_text().splitlines() if l.strip()] if t.exists() else []):
            if c != "0": continue
            x, y, w, h = map(float, (x, y, w, h)); pw, ph = w * 0.6 + 0.02, h * 0.6 + 0.02
            items.append((str(p), "other", "mh_cover_crop", [max(0, x - w / 2 - pw), max(0, y - h / 2 - ph), min(1, x + w / 2 + pw), min(1, y + h / 2 + ph)], str(p)))
for p in sorted((D / "video_frames/fire/labeled/normal").iterdir()):
    v = p.name.split("__")[0]
    if v not in test_videos: items.append((str(p), "other", "vid_normal", None, v))

# ---- v2: dashcam frames
# Lorenzo raw frames (CC BY 4.0). The realworld / manhole_v2 test sets hold Lorenzo frames too, so every raw frame
# within +-90 s (timestamped names) or +-20 indices (vlcsnap-NNNNN) of a test frame is dropped: same drive.
from datetime import datetime  # noqa: E402
LOR = D / "_kaggle_downloads/mh_lorenzo/data"
def lor_key(n):
    for pat, fmt in ((r"(\d{8}_\d{6})", "%Y%m%d_%H%M%S"), (r"(\d{4}-\d{2}-\d{2}-\d{2}h\d{2}m\d{2})s", "%Y-%m-%d-%Hh%Mm%S")):
        m = re.search(pat, n)
        if m: return ("t", datetime.strptime(m.group(1), fmt).timestamp())
    m = re.fullmatch(r"vlcsnap-(\d+)", n)
    return ("i", int(m.group(1))) if m else ("x", n)
raw = sorted((LOR / "images").glob("*.jpg")); rawh = {p: dhash(Image.open(p)) for p in raw}
lor_test = [p for p in (D / "hazard_realworld_test").glob("lorenzo_*")] + [p for p in (D / "manhole_v2/images/test").glob("lor*")]
test_keys = []
for tp in lor_test:
    h = dhash(Image.open(tp)); best = min(raw, key=lambda r: bin(rawh[r] ^ h).count("1"))
    if bin(rawh[best] ^ h).count("1") <= 8: test_keys.append(lor_key(best.stem))
print("lorenzo test frames mapped", len(test_keys), "of", len(lor_test))
def near_test(k):
    return any(k[0] == t[0] and (abs(k[1] - t[1]) <= (90 if k[0] == "t" else 20) if k[0] != "x" else k[1] == t[1]) for t in test_keys)
lc = Counter()
for p in raw:
    k = lor_key(p.stem)
    if near_test(k): lc["near_test"] += 1; continue
    t = LOR / "labels-YOLO" / f"{p.stem}.txt"
    rows = [x.split() for x in t.read_text().splitlines() if x.strip()] if t.exists() else []
    ph = [float(r[3]) * float(r[4]) for r in rows if r[0] == "0"]
    if ph and max(ph) >= 0.01: lab = "pothole"
    elif not ph: lab = "other"
    else: lc["small_pothole_skipped"] += 1; continue
    g = "lor_" + (str(int(k[1] // 600)) if k[0] == "t" else str(k[1] // 50) if k[0] == "i" else k[1])
    lc[lab] += 1; items.append((str(p), lab, "lorenzo_dash", None, g))
print("lorenzo", lc)
# RDD2022 India (CC BY-SA 4.0, Arya et al.): smartphone dashcam on Delhi / Gurugram roads.
# Blocks of 100 consecutive ids; 15% of blocks are held out to datasets/rdd_india_test (test-only, never trained).
RDD = D / "_kaggle_downloads/rdd_india/India/train"; RT = D / "rdd_india_test"; rt_labels = {}; shutil.rmtree(RT, ignore_errors=True)
from xml.etree import ElementTree as ET  # noqa: E402
rr = random.Random(7); rc = Counter()
for x in sorted((RDD / "annotations/xmls").glob("*.xml")):
    r = ET.parse(x).getroot(); W = float(r.find("size/width").text); H = float(r.find("size/height").text); ob = r.findall("object")
    a = [(float(o.find("bndbox/xmax").text) - float(o.find("bndbox/xmin").text)) * (float(o.find("bndbox/ymax").text) - float(o.find("bndbox/ymin").text)) / (W * H)
         for o in ob if o.find("name").text == "D40"]
    if a and max(a) >= 0.01: lab = "pothole"
    elif not ob: lab = "other"
    else: continue  # tiny potholes / cracks only: ambiguous for a pothole verifier
    blk = int(re.sub(r"\D", "", x.stem)) // 100; im = RDD / "images" / f"{x.stem}.jpg"
    if random.Random(blk).random() < 0.15:
        rt_labels[im.name] = lab; RT.mkdir(exist_ok=True); shutil.copy2(im, RT / im.name); rc["test_" + lab] += 1; continue
    if lab == "other" and rr.random() > 0.35: continue  # ~1000 clean dashcam frames is enough
    rc[lab] += 1; items.append((str(im), lab, "rdd_india", None, f"rdd_{blk}"))
(RT / "labels.json").write_text(json.dumps(rt_labels, indent=0))
print("rdd india", rc)

hc, keep, drop = {}, [], 0
for it in items:
    if it[0] not in hc: hc[it[0]] = leak(it[0])
    if hc[it[0]]: drop += 1; continue
    keep.append(it)
print("dropped near-duplicates of test", drop)
out, up, groups = [], {}, {}
for p, lab, src, crop, g in keep:
    if g not in groups: groups[g] = "val" if random.random() < 0.15 else "train"
    if p not in up:
        dst = UP / "extra" / src / (re.sub(r"[^A-Za-z0-9._-]", "_", Path(p).stem)[:100] + ".jpg"); dst.parent.mkdir(parents=True, exist_ok=True)
        im = Image.open(p).convert("RGB"); im.thumbnail((800, 800)); im.save(dst, quality=92)
        up[p] = "civic-pothole-siglip/" + dst.relative_to(UP).as_posix()
    out.append({"path": up[p], "label": lab, "src": src, "crop": crop, "split": groups[g]})
MAP = [(D / "garbage_v4", "civic-garbage-v4"), (D / "unified_v4", "civic-unified-v4b/unified_v4"), (D / "waterlogging_v8", "civic-flood-v8/waterlogging_v8")]
NEG = {"g4_road", "g4_urban", "g4_normal", "u4_normal", "wl8_normal", "u4_waterlogging", "u4_manhole", "ui_concrete", "g4_gini"}
g = [it for it in json.loads((ROOT / "runs/garbage_siglip/train_items.json").read_text()) if not it["crop"] and it["src"] in NEG]
random.shuffle(g); cap = Counter()
for it in g:
    s = it["src"]
    if cap[s] >= 200: continue
    p = Path(it["path"])
    for base, kg in MAP:
        if p.is_relative_to(base): rel = kg + "/" + p.relative_to(base).as_posix(); break
    else:
        rel = f"civic-garbage-siglip/extra/{s}/{p.name}"
    if p.exists() and leak(str(p)): continue
    cap[s] += 1
    out.append({"path": rel, "label": "other", "src": "civic_" + s, "crop": None, "split": it["split"]})
(UP / "train_items.json").write_text(json.dumps(out))
(UP / "dataset-metadata.json").write_text(json.dumps({"title": "civic-pothole-siglip", "id": "vipul0001/civic-pothole-siglip",
    "licenses": [{"name": "other"}], "subtitle": "SigLIP pothole verifier v2: pothole_v2 + Lorenzo/RDD2022 India dashcam"}))
print(Counter((o["label"], o["split"]) for o in out)); print(Counter(o["src"] for o in out).most_common(30))

