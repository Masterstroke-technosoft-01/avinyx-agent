"""
Build datasets/_kaggle_upload/civic-unified-v3 = unified v2b data + CCTV frames.

  normal += street CCTV (road-accidents NonAccident: day/night/IR, timestamps, traffic) + shop CCTV "default" (train split)
  fire   += CCTV fire frames (fire_v3 train images from Roboflow cctv-fire / fire-wrpgm that have fire boxes)
Excluded: anything near-identical (dHash) to datasets/cctv_test, garbage/hazard real-world tests.
Starting weights: current deployed unified_civic_best.pt (v2b).

Usage: .venv\\Scripts\\python.exe scripts\\build_unified_v3.py
"""
import random
import shutil
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
DS = ROOT / "datasets"
BASE = DS / "_kaggle_upload" / "civic-unified-v2" / "data"
OUT = DS / "_kaggle_upload" / "civic-unified-v3"
CC = DS / "_kaggle_downloads" / "cctv"
EXT = {".jpg", ".jpeg", ".png"}
ADD = {"street": 450, "shop": 150, "fire": 300}
VAL_FRAC = 0.12
THR = 20
random.seed(0)


def dh(p):
    a = np.asarray(Image.open(p).convert("L").resize((17, 16)), dtype=np.int16)
    return (a[:, 1:] > a[:, :-1]).flatten()


def imgs(d):
    return sorted(p for p in Path(d).rglob("*") if p.suffix.lower() in EXT)


def main():
    held = imgs(DS / "cctv_test") + imgs(DS / "garbage_realworld_test") + imgs(DS / "hazard_realworld_test")
    HH = np.stack([dh(p) for p in held])
    stats = Counter()

    def take(paths, n, tag):
        random.shuffle(paths)
        out, hs = [], []
        for p in paths:
            try:
                h = dh(p)
            except Exception:
                continue
            if (HH != h).sum(1).min() <= THR:
                stats[f"{tag}_excluded_like_test"] += 1
                continue
            if any((h != k).sum() <= 8 for k in hs):  # near-identical consecutive frames
                stats[f"{tag}_near_dup"] += 1
                continue
            out.append(p)
            hs.append(h)
            if len(out) >= n:
                break
        return out

    street = take(imgs(CC / "road-accidents-from-cctv-footages-dataset" / "NonAccident"), ADD["street"], "street")
    shop = take(imgs(CC / "fire-detection-from-cctv" / "data" / "img_data" / "train" / "default"), ADD["shop"], "shop")
    fv3 = DS / "fire_v3"
    fire_c = [p for p in imgs(fv3 / "images" / "train") if p.name.startswith("rf_")
              and (fv3 / "labels" / "train" / f"{p.stem}.txt").read_text().strip()]
    fire = take(fire_c, ADD["fire"], "fire")

    if OUT.exists():
        shutil.rmtree(OUT)
    shutil.copytree(BASE, OUT / "data")
    (OUT / "weights").mkdir(parents=True)
    shutil.copy2(ROOT / "app" / "models" / "weights" / "unified_civic_best.pt", OUT / "weights" / "unified_v2b_best.pt")
    for cls, group, tag in (("normal", street, "cctvstreet"), ("normal", shop, "cctvshop"), ("fire", fire, "cctvfire")):
        for i, p in enumerate(group):
            sp = "val" if random.random() < VAL_FRAC else "train"
            dst = OUT / "data" / sp / cls / f"{tag}_{i:04d}.jpg"
            im = Image.open(p).convert("RGB")
            im.thumbnail((640, 640))
            im.save(dst, quality=92)
            stats[f"{tag}_{sp}"] += 1
    (OUT / "dataset-metadata.json").write_text(
        '{"title": "civic-unified-v3", "id": "vipul0001/civic-unified-v3", "licenses": [{"name": "CC-BY-NC-SA-4.0"}], '
        '"subtitle": "Unified 6-class civic classifier + CCTV normal and fire frames"}')
    print(dict(stats))
    for sp in ("train", "val"):
        print(sp, {c.name: len(list(c.iterdir())) for c in sorted((OUT / "data" / sp).iterdir())})


if __name__ == "__main__":
    main()
