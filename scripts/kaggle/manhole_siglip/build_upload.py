"""SigLIP open-manhole verifier data (open = uncovered / missing / broken manhole; other = everything else, incl. intact covers).
Positives: manhole_v2 train+val open boxes (full photo + padded crop of each open box).
Negatives: manhole_v2 train+val intact-only / negative photos + intact-cover crops (Lorenzo dashcam covers, CC BY 4.0),
           flood_street_v5/train (cameras disjoint from test), fire video normal frames (test videos excluded),
           leak-checked garbage SigLIP list (street, graffiti, fallen trees, road signs, garbage, flood, pothole, fire, normal).
manhole_v2/test is NOT used (kept as an extra held-out test). Leak control: dHash <= 4 vs every test set.
-> datasets/_kaggle_upload/civic-manhole-siglip"""
import json, random, re, shutil, sys
from collections import Counter
from pathlib import Path
from PIL import Image
ROOT = Path(__file__).resolve().parents[3]; D = ROOT / "datasets"; sys.path.insert(0, str(ROOT / "scripts"))
from garbage_siglip import dhash  # noqa: E402
random.seed(0)
UP = D / "_kaggle_upload/civic-manhole-siglip"; shutil.rmtree(UP, ignore_errors=True); (UP / "extra").mkdir(parents=True)
EXT = (".jpg", ".jpeg", ".png", ".webp")
test = []
for sub in ("hazard_realworld_test", "flood_street_v5/test", "underpass_v7/test", "hazard_user_floods", "cctv_test",
            "garbage_realworld_test", "video_fire_test", "manhole_v2/images/test"):
    for p in (D / sub).rglob("*"):
        if p.suffix.lower() in EXT:
            try: test.append(dhash(Image.open(p)))
            except Exception: pass
test_videos = {p.name.split("__")[0] for p in (D / "video_fire_test").iterdir()}
print("test hashes", len(test))
_hc = {}
def leak(p):
    if p not in _hc:
        h = dhash(Image.open(p)); _hc[p] = any(bin(h ^ t).count("1") <= 4 for t in test)
    return _hc[p]

items = []  # (local path, label, src, crop xyxy normalised or None)
M = D / "manhole_v2"
for sp in ("train", "val"):
    for p in sorted((M / "images" / sp).iterdir()):
        t = M / "labels" / sp / (p.stem + ".txt")
        rows = [l.split() for l in t.read_text().splitlines() if l.strip()] if t.exists() else []
        cls = {r[0] for r in rows}
        src = "mh2_" + p.name.split("_")[0]
        items.append((str(p), "open" if "1" in cls else "other", src, None))
        for c, x, y, w, h in rows:
            x, y, w, h = map(float, (x, y, w, h)); pw, ph = w * 0.6 + 0.02, h * 0.6 + 0.02  # padding: keep road context
            crop = [max(0, x - w / 2 - pw), max(0, y - h / 2 - ph), min(1, x + w / 2 + pw), min(1, y + h / 2 + ph)]
            items.append((str(p), "open" if c == "1" else "other", src + ("_opencrop" if c == "1" else "_coverchop"), crop))
for p in sorted((D / "flood_street_v5/train").rglob("*")):
    if p.suffix.lower() in EXT: items.append((str(p), "other", "street_train", None))
vn = [p for p in sorted((D / "video_frames/fire/labeled/normal").iterdir()) if p.name.split("__")[0] not in test_videos]
items += [(str(p), "other", "vid_normal", None) for p in vn]

keep, drop = [], 0
for it in items:
    if leak(it[0]): drop += 1; continue
    keep.append(it)
print("dropped near-duplicates of test", drop)
out, up = [], {}
groups = {}  # same photo / same video -> same split
for p, lab, src, crop in keep:
    g = Path(p).name.split("__")[0] if src == "vid_normal" else p
    if g not in groups: groups[g] = "val" if random.random() < 0.15 else "train"
    if p not in up:
        dst = UP / "extra" / src.split("_opencrop")[0].split("_coverchop")[0] / (re.sub(r"[^A-Za-z0-9._-]", "_", Path(p).stem)[:100] + ".jpg")
        dst.parent.mkdir(parents=True, exist_ok=True)
        im = Image.open(p).convert("RGB"); im.thumbnail((800, 800)); im.save(dst, quality=92)
        up[p] = "civic-manhole-siglip/" + dst.relative_to(UP).as_posix()
    out.append({"path": up[p], "label": lab, "src": src, "crop": crop, "split": groups[g]})

# Kaggle-hosted pools (already leak-checked in the garbage list): unified manhole = open; the rest = other
MAP = [(D / "garbage_v4", "civic-garbage-v4"), (D / "unified_v4", "civic-unified-v4b/unified_v4"), (D / "waterlogging_v8", "civic-flood-v8/waterlogging_v8")]
g = [it for it in json.loads((ROOT / "runs/garbage_siglip/train_items.json").read_text()) if not it["crop"]]
random.shuffle(g); cap = Counter()
for it in g:
    s = it["src"]
    if s == "u4_manhole" or cap[s] >= 220: continue  # unified manhole class: heavy augmentation / synthetic renders, overlaps manhole_v2
    p = Path(it["path"])
    for base, kg in MAP:
        if p.is_relative_to(base): rel = kg + "/" + p.relative_to(base).as_posix(); break
    else:
        rel = f"civic-garbage-siglip/extra/{s}/{p.name}"
    if leak(str(p)) if p.exists() else False: continue
    cap[s] += 1
    out.append({"path": rel, "label": "open" if s == "u4_manhole" else "other", "src": "civic_" + s, "crop": None, "split": it["split"]})
(UP / "train_items.json").write_text(json.dumps(out))
(UP / "dataset-metadata.json").write_text(json.dumps({"title": "civic-manhole-siglip", "id": "vipul0001/civic-manhole-siglip",
    "licenses": [{"name": "other"}], "subtitle": "SigLIP open-manhole verifier: manhole_v2 open/intact + street negatives"}))
print(Counter((o["label"], o["split"]) for o in out)); print(Counter(o["src"] for o in out).most_common(40))
