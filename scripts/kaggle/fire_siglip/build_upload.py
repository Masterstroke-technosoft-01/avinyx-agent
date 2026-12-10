"""SigLIP fire / smoke verifier data (classes: fire, smoke, other) -> Kaggle upload datasets/_kaggle_upload/civic-fire-siglip.

Positives: fire_v4 boxes (fire), DBA-Fire train/val (flame -> fire, smoke-only -> smoke; research-only licence),
unified_v4 fire class (cctvsmoke_* -> smoke, rest -> fire), video_frames/fire/labeled/fire. Close-up crops of boxes.
Negatives: fire_v4 frames without boxes (incl. Diwali / sunset / headlight hard negatives), video_frames labeled normal,
unified_v4 normal / garbage / pothole / manhole / waterlogging, waterlogging_v8 normal, urban-issues negatives.
Leak control: drops near-duplicates (dHash <= 4) of every test set and every frame of a video used in video_fire_test.
Images already on Kaggle are referenced there; only DBA (resized to 640 px) and video frames are uploaded.
"""
import glob, json, random, re, shutil, sys
from collections import Counter
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[3]; D = ROOT / "datasets"
UP = D / "_kaggle_upload/civic-fire-siglip"
EXT = (".jpg", ".jpeg", ".png", ".webp")
rng = random.Random(42)
sys.path.insert(0, str(ROOT / "scripts"))
from garbage_siglip import dhash  # noqa: E402

def imgs(d): return sorted(p for p in glob.glob(str(d / "**" / "*"), recursive=True) if p.lower().endswith(EXT))

# ---- test sets (never trained on)
test = imgs(D / "cctv_test") + imgs(D / "video_fire_test") + imgs(D / "hazard_realworld_test") + imgs(D / "garbage_realworld_test") \
    + imgs(D / "fire_smoke_v5/dba5/images/test") + imgs(D / "fire_v4/images/test")
th = []
for p in test:
    try: th.append(dhash(Image.open(p)))
    except Exception: pass
test_videos = {Path(p).name.split("__")[0] for p in imgs(D / "video_fire_test")}
print("test images", len(th), "test videos", len(test_videos))

items = []  # (local path, kaggle rel path or None (= upload), label, src, crop)
def boxes(lab):
    return [l.split() for l in lab.read_text().splitlines() if l.strip()] if lab.exists() else []
def add_crops(p, rel, rows, src):
    big = [r for r in rows if float(r[3]) * float(r[4]) >= 0.02]
    if big and rng.random() < 0.5:
        c, x, y, w, h = rng.choice(big); x, y, w, h = map(float, (x, y, w, h)); m = 0.2
        items.append((p, rel, "smoke" if c == "1" else "fire", src + "_crop",
                      [max(0, x - w / 2 - m * w), max(0, y - h / 2 - m * h), min(1, x + w / 2 + m * w), min(1, y + h / 2 + m * h)]))

f4 = D / "fire_v4"
for sp in ("train", "val"):
    for p in sorted((f4 / "images" / sp).iterdir()):
        rows = boxes(f4 / "labels" / sp / (p.stem + ".txt")); rel = f"civic-fire-unified-v4/fire_v4/images/{sp}/{p.name}"
        src = "f4_" + p.name.split("_")[0]
        items.append((str(p), rel, "fire" if rows else "other", src, None))
        add_crops(str(p), rel, rows, src)
dba = D / "fire_smoke_v5/dba5"
for sp in ("train", "val"):
    for p in sorted((dba / "images" / sp).iterdir()):
        rows = boxes(dba / "labels" / sp / (p.stem + ".txt"))
        lab = "fire" if any(r[0] == "0" for r in rows) else "smoke" if rows else "other"
        items.append((str(p), None, lab, "dba", None)); add_crops(str(p), None, rows, "dba")
u = D / "unified_v4"
for c, cap in (("fire", 2000), ("normal", 1200), ("garbage", 400), ("pothole", 300), ("manhole", 300), ("waterlogging", 300)):
    ps = imgs(u / "train" / c) + imgs(u / "val" / c)
    for p in rng.sample(ps, min(cap, len(ps))):
        rel = "civic-unified-v4b/unified_v4/" + Path(p).relative_to(u).as_posix()
        lab = ("smoke" if Path(p).name.startswith("cctvsmoke") else "fire") if c == "fire" else "other"
        items.append((p, rel, lab, "u4_" + c + ("_smoke" if lab == "smoke" else ""), None))
for c in ("fire", "normal"):
    for p in imgs(D / "video_frames/fire/labeled" / c):
        items.append((p, None, "fire" if c == "fire" else "other", "vid_" + c, None))
for p in rng.sample(imgs(D / "waterlogging_v8/train/normal"), 300):
    items.append((p, "civic-flood-v8/waterlogging_v8/" + Path(p).relative_to(D / "waterlogging_v8").as_posix(), "other", "wl8_normal", None))
gs = json.loads((D / "_kaggle_upload/civic-garbage-siglip/train_items.json").read_text())
for it in rng.sample([x for x in gs if x["src"].startswith("ui_") and not x["crop"]], 600):
    items.append((None, it["path"], "other", it["src"], None))

# ---- leak control
keep, drop_dup, drop_vid, hc = [], 0, 0, {}
for it in items:
    p = it[0]
    if p is None: keep.append(it); continue  # already leak-checked in civic-garbage-siglip
    if Path(p).name.split("__")[0] in test_videos or any(v in Path(p).name for v in test_videos if len(v) > 6):
        drop_vid += 1; continue
    if p not in hc:
        try: hc[p] = dhash(Image.open(p))
        except Exception: hc[p] = None
    if hc[p] is None or any((hc[p] ^ t).bit_count() <= 4 for t in th):
        drop_dup += 1; continue
    keep.append(it)
print("dropped: near-duplicate of test", drop_dup, "| same video as test", drop_vid)

# ---- upload folder
shutil.rmtree(UP, ignore_errors=True); (UP / "extra").mkdir(parents=True)
paths = sorted({it[1] or it[0] for it in keep}); rng.shuffle(paths); val = set(paths[: int(0.15 * len(paths))])
out, done = [], {}
for p, rel, lab, src, crop in keep:
    if rel is None:
        if p not in done:
            dst = UP / "extra" / src.replace("_crop", "") / (re.sub(r"[^A-Za-z0-9._-]", "_", Path(p).stem) + ".jpg"); dst.parent.mkdir(parents=True, exist_ok=True)  # safe names: Kaggle rejects spaces / brackets
            im = Image.open(p).convert("RGB"); im.thumbnail((640, 640)); im.save(dst, quality=88)
            done[p] = "civic-fire-siglip/extra/" + dst.relative_to(UP / "extra").as_posix()
        rel = done[p]
    out.append({"path": rel, "label": lab, "src": src, "crop": crop, "split": "val" if (p or rel) in val or rel in val else "train"})
(UP / "train_items.json").write_text(json.dumps(out))
(UP / "dataset-metadata.json").write_text(json.dumps({"title": "civic-fire-siglip", "id": "vipul0001/civic-fire-siglip",
    "licenses": [{"name": "other"}], "subtitle": "SigLIP fire/smoke verifier list + DBA-Fire (research only) + video frames"}))
print(Counter((o["split"], o["label"]) for o in out))
print(Counter(o["src"] for o in out).most_common(40))
