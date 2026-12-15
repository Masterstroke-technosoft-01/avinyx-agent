"""SigLIP pipeline-burst verifier data (burst = water spraying / gushing from a pipe or the ground; other = everything else).
Positives: Wikimedia Commons water-main-break photos picked by eye (datasets/burst_v1/raw_commons, free licences, meta.json)
           + Roboflow zzi-driha/pipe-burst (CC BY 4.0) images that show spraying water (top of a SigLIP text ranking, checked by eye).
Negatives: flood_street_v5/train (cameras disjoint from the test cameras), Commons flooded-street / repair photos,
           and the leak-checked garbage SigLIP list (street, flood, garbage, pothole, manhole, fire, normal).
Leak control: drops dHash (<= 4 bits) near-duplicates of every test set. -> datasets/_kaggle_upload/civic-burst-siglip"""
import json, random, re, shutil, sys
from pathlib import Path
from PIL import Image
ROOT = Path(__file__).resolve().parents[3]; D = ROOT / "datasets"; sys.path.insert(0, str(ROOT / "scripts"))
from garbage_siglip import dhash  # noqa: E402
SP = Path(sys.argv[1])  # folder with commons_order.json + rf_ranked.json (contact-sheet order used for picking)
random.seed(0)
UP = D / "_kaggle_upload/civic-burst-siglip"; shutil.rmtree(UP, ignore_errors=True); (UP / "extra").mkdir(parents=True)

# test hashes
test = []
for sub in ("hazard_realworld_test", "flood_street_v5/test", "underpass_v7/test", "hazard_user_floods", "cctv_test",
            "garbage_realworld_test", "video_fire_test"):
    for p in (D / sub).rglob("*"):
        if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"):
            try: test.append(dhash(Image.open(p)))
            except Exception: pass
print("test hashes", len(test))
def leak(p):
    h = dhash(Image.open(p)); return any(bin(h ^ t).count("1") <= 4 for t in test)

co = json.loads((SP / "commons_order.json").read_text())
POS_C = [5, 6, 7, 12, 20, 23, 27, 31, 39, 40, 41, 45, 47, 49, 50, 51, 52, 54, 55, 63, 65, 73, 101, 102, 103, 110, 111, 120, 121]
NEG_C = [1, 13, 21, 25, 26, 28, 29, 32, 33, 34, 35, 37, 38, 80, 81, 82, 83, 84, 87]
rf = json.loads((SP / "rf_ranked.json").read_text())[:170]
items = []  # (local path, label, src)
items += [(str(D / "burst_v1/raw_commons" / co[i]), "burst", "commons") for i in POS_C]
items += [(str(D / "burst_v1/raw_commons" / co[i]), "other", "commons_neg") for i in NEG_C]
items += [(p, "burst", "rf_spray") for p in rf]
items += [(str(p), "other", "street_train") for p in (D / "flood_street_v5/train").rglob("*") if p.suffix.lower() in (".jpg", ".png", ".jpeg")]
keep, drop = [], 0
for p, lab, src in items:
    if leak(p): drop += 1; continue
    keep.append((p, lab, src))
print("dropped near-duplicates of test", drop)

out = []
for p, lab, src in keep:
    dst = UP / "extra" / src / (re.sub(r"[^A-Za-z0-9._-]", "_", Path(p).stem)[:100] + ".jpg")
    if not dst.exists():
        dst.parent.mkdir(parents=True, exist_ok=True); im = Image.open(p).convert("RGB"); im.thumbnail((640, 640)); im.save(dst, quality=92)
    # Commons positives are few: 30% to validation; others 15%
    val = random.random() < (0.3 if src == "commons" else 0.15)
    out.append({"path": f"civic-burst-siglip/extra/{src}/{dst.name}", "label": lab, "src": src, "split": "val" if val else "train"})

# leak-checked garbage SigLIP list as extra negatives (already on Kaggle)
MAP = [(D / "garbage_v4", "civic-garbage-v4"), (D / "unified_v4", "civic-unified-v4b/unified_v4"), (D / "waterlogging_v8", "civic-flood-v8/waterlogging_v8")]
g = [it for it in json.loads((ROOT / "runs/garbage_siglip/train_items.json").read_text()) if not it["crop"]]
random.shuffle(g); n = 0
for it in g:
    p = Path(it["path"])
    for base, kg in MAP:
        if p.is_relative_to(base):
            out.append({"path": kg + "/" + p.relative_to(base).as_posix(), "label": "other", "src": "civic_" + it["src"], "split": it["split"]}); n += 1; break
    if n >= 3000: break
(UP / "train_items.json").write_text(json.dumps(out))
(UP / "dataset-metadata.json").write_text(json.dumps({"title": "civic-burst-siglip", "id": "vipul0001/civic-burst-siglip",
    "licenses": [{"name": "other"}], "subtitle": "SigLIP pipe-burst verifier: Commons + Roboflow CC BY 4.0 + street negatives"}))
shutil.copy2(D / "burst_v1/raw_commons/meta.json", UP / "commons_licences.json")
from collections import Counter
print(Counter((o["label"], o["split"]) for o in out)); print(Counter(o["src"] for o in out))
