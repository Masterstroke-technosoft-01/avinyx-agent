"""Build fire+smoke v5 data from the DBA-Fire zip (flame=0, smoke=1, YOLO boxes).

- Drops images that duplicate our existing fire data (dHash <= 4 bits), so our fire test set stays clean.
- Groups near-identical video frames (dHash <= 10 bits) and splits by group 80/10/10, so no
  frame of the same clip lands in both train and test.
- Writes datasets/fire_smoke_v5/dba5 and the Kaggle upload folder datasets/_kaggle_upload/civic-fire-smoke-v5
  (dba5 + current live fire model as weights/fire_v4_best.pt). fire_v4 itself is reused from civic-fire-unified-v4.
Licence: README says "research purposes" only -> keep the trained model research-only until cleared.
"""
import glob, io, json, os, random, re, shutil, sys, zipfile
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ZIP = Path(sys.argv[1] if len(sys.argv) > 1 else r"C:/Users/Masterstroke/Downloads/fire & smoke.zip")
OUT = ROOT / "datasets" / "fire_smoke_v5" / "dba5"
UP = ROOT / "datasets" / "_kaggle_upload" / "civic-fire-smoke-v5"
OURS = ["fire_v4/images", "fire_detection", "unified_v4/train/fire", "unified_v4/val/fire", "video_frames/fire", "video_fire_test"]
EXT = (".jpg", ".jpeg", ".png", ".webp")

def dh(im):
    px = list(im.convert("L").resize((9, 8), Image.BILINEAR).tobytes())
    return sum(1 << i for i in range(64) if px[(i // 8) * 9 + i % 8] > px[(i // 8) * 9 + i % 8 + 1])

def hamming(a, b): return (a ^ b).bit_count()

mine = []
for rel in OURS:
    for p in glob.glob(str(ROOT / "datasets" / rel / "**" / "*"), recursive=True):
        if p.lower().endswith(EXT):
            try: mine.append(dh(Image.open(p)))
            except Exception: pass
mine_set = set(mine)
print("our fire images:", len(mine))

z = zipfile.ZipFile(ZIP)
imgs = sorted(n for n in z.namelist() if "/JPEGImages/" in n and n.lower().endswith(EXT))
items, dropped = [], 0
for n in imgs:
    stem = Path(n).stem
    lab = n.replace("/JPEGImages/", "/txt/").rsplit(".", 1)[0] + ".txt"
    data = z.read(n)
    h = dh(Image.open(io.BytesIO(data)))
    if h in mine_set or any(hamming(h, k) <= 4 for k in mine):
        dropped += 1; continue
    rows = [l.split() for l in z.read(lab).decode().splitlines() if l.strip()]
    assert all(r[0] in ("0", "1") and len(r) == 5 for r in rows), lab
    items.append((stem, n, lab, h))
print("kept", len(items), "dropped as duplicates of our data:", dropped)

# union-find groups of near-identical frames
par = list(range(len(items)))
def f(i):
    while par[i] != i: par[i] = par[par[i]]; i = par[i]
    return i
for i in range(len(items)):
    for j in range(i + 1, len(items)):
        if hamming(items[i][3], items[j][3]) <= 10: par[f(i)] = f(j)
groups = {}
for i in range(len(items)): groups.setdefault(f(i), []).append(i)
g = list(groups.values()); random.Random(42).shuffle(g)
split, tot, acc = {}, len(items), 0
for grp in g:
    sp = "train" if acc < 0.8 * tot else "val" if acc < 0.9 * tot else "test"
    for i in grp: split[i] = sp
    acc += len(grp)
print("groups:", len(g))

shutil.rmtree(OUT, ignore_errors=True)
count = {s: [0, 0, 0] for s in ("train", "val", "test")}  # images, flame boxes, smoke boxes
for i, (stem, n, lab, _) in enumerate(items):
    stem = re.sub(r"[^A-Za-z0-9._-]", "_", stem)  # Kaggle rejects spaces / brackets in file names
    sp = split[i]
    for k in ("images", "labels"): (OUT / k / sp).mkdir(parents=True, exist_ok=True)
    (OUT / "images" / sp / f"dba5_{stem}.jpg").write_bytes(z.read(n))
    txt = z.read(lab).decode()
    (OUT / "labels" / sp / f"dba5_{stem}.txt").write_text(txt)
    count[sp][0] += 1
    for l in txt.splitlines():
        if l.strip(): count[sp][1 + int(l.split()[0])] += 1
print("images / flame boxes / smoke boxes:", count)
(OUT.parent / "index.json").write_text(json.dumps({"source": "DBA-Fire (DBA-YOLO-Dataset-main)", "licence": "research purposes only (README)",
    "classes": {"0": "flame", "1": "smoke"}, "dropped_duplicates": dropped, "counts": count}, indent=2))

shutil.rmtree(UP, ignore_errors=True)
shutil.copytree(OUT, UP / "dba5")
(UP / "weights").mkdir(parents=True)
shutil.copy2(ROOT / "app" / "models" / "weights" / "fire_best.pt", UP / "weights" / "fire_v4_best.pt")
(UP / "dataset-metadata.json").write_text(json.dumps({"title": "civic-fire-smoke-v5", "id": "vipul0001/civic-fire-smoke-v5",
    "licenses": [{"name": "other"}], "subtitle": "DBA-Fire flame+smoke boxes (research only) + live fire model"}))
print("upload folder:", UP)
