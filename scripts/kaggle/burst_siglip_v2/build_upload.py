"""Burst v2 extra data: Openverse / Commons candidates (datasets/burst_v2/_candidates) picked by eye on contact sheets
ordered by v1 burst score (order.json). burst = water spraying / gushing; other = everything else incl. waterfalls / rapids
(the v1 model's look-alikes). Unclear photos (water on a road after a break, sprinklers) are left out.
Leak check: dHash <= 4 bits vs every test set incl. burst_realworld_test. -> datasets/_kaggle_upload/civic-burst-v2-extra
Usage: python build_upload.py <order.json>"""
import json, random, re, shutil, sys
from pathlib import Path
from PIL import Image
ROOT = Path(__file__).resolve().parents[3]; D = ROOT / "datasets"; sys.path.insert(0, str(ROOT / "scripts"))
from garbage_siglip import dhash  # noqa: E402
random.seed(1)
order = json.loads(Path(sys.argv[1]).read_text())
POS = [0, 1, 2, 3, 4, 5, 6, 8, 9, 10, 11, 13, 15, 16, 20, 23, 123, 138, 270, 430]
SKIP = [7, 12, 48, 262, 36, 201, 209, 225, 249, 268, 273, 275, 302, 308, 309, 310, 311, 323, 324, 335, 348, 361, 392,
        404, 415, 423, 437, 473, 480, 485, 494, 498, 502, 508, 510, 516, 538, 18, 28, 40, 47]
test = []
for sub in ("hazard_realworld_test", "flood_street_v5/test", "underpass_v7/test", "hazard_user_floods", "cctv_test",
            "garbage_realworld_test", "video_fire_test", "burst_realworld_test", "traffic_test", "traffic_india_test", "flood_seg_test"):
    for p in (D / sub).rglob("*"):
        if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"):
            try: test.append(dhash(Image.open(p)))
            except Exception: pass
print("test hashes", len(test))
# v1 training images too (avoid exact repeats)
v1 = [dhash(Image.open(p)) for p in (D / "_kaggle_upload/civic-burst-siglip/extra").rglob("*.jpg")]
UP = D / "_kaggle_upload/civic-burst-v2-extra"; shutil.rmtree(UP, ignore_errors=True); (UP / "img").mkdir(parents=True)
out, drop, dup = [], 0, 0
for i, n in enumerate(order):
    if i in SKIP: continue
    lab = "burst" if i in POS else "other"
    p = D / "burst_v2/_candidates" / n; h = dhash(Image.open(p))
    if any(bin(h ^ t).count("1") <= 4 for t in test): drop += 1; continue
    if any(bin(h ^ t).count("1") <= 4 for t in v1): dup += 1; continue
    dst = UP / "img" / (re.sub(r"[^A-Za-z0-9._-]", "_", Path(n).stem)[:80] + ".jpg")
    im = Image.open(p).convert("RGB"); im.thumbnail((640, 640)); im.save(dst, quality=92)
    val = random.random() < (0.3 if lab == "burst" else 0.15)
    out.append({"path": f"civic-burst-v2-extra/img/{dst.name}", "label": lab, "src": "ov_burst" if lab == "burst" else "ov_other", "split": "val" if val else "train"})
print("dropped test near-duplicates", drop, "dropped v1 duplicates", dup)
(UP / "train_items.json").write_text(json.dumps(out))
shutil.copy2(D / "burst_v2/_candidates/meta.json", UP / "licences.json")
(UP / "dataset-metadata.json").write_text(json.dumps({"title": "civic-burst-v2-extra", "id": "vipul0001/civic-burst-v2-extra",
    "licenses": [{"name": "other"}], "subtitle": "Burst v2 extra: Openverse/Commons burst photos + look-alike negatives"}))
from collections import Counter
print(Counter((o["label"], o["split"]) for o in out))
