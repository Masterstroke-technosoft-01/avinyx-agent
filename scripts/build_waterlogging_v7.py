r"""
Build datasets/waterlogging_v7 = waterlogging_v6 + flooded / dry underpasses (datasets/underpass_v7 train + val, see build_underpass_v7.py)
+ cleaned Korean underpass photos (datasets/underpass_kr7, see build_underpass_kr7.py, not repeated),
and the Kaggle upload folder. Goal: flooded underpasses that the live app misses (11/38 found on underpass_v7/test).
underpass_v7/test is a benchmark and never goes in. Images matching a benchmark or a user photo are dropped.
Underpass floods are repeated (x3, Andheri not: it already has the most frames) because they are few next to the old data.
Usage: .venv\Scripts\python.exe scripts\build_waterlogging_v7.py
"""
import json, shutil, sys
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_waterlogging_v2 import DS, dh, imgs, orb, orb_match  # noqa: E402

ROOT = DS.parent
KR = DS / "underpass_kr7"
BASE, NEW, OUT, UP = DS / "waterlogging_v6", DS / "underpass_v7", DS / "waterlogging_v7", DS / "_kaggle_upload" / "civic-flood-v7"


def main():
    user = imgs(DS / "hazard_user_floods")
    held = (imgs(DS / "hazard_realworld_test") + imgs(DS / "cctv_test") + user + imgs(DS / "flood_street_v5" / "test")
            + imgs(NEW / "test"))
    H, UO = np.stack([dh(p) for p in held]), [o for o in map(orb, user) if o is not None]
    for d in (OUT, UP):
        if d.exists():
            shutil.rmtree(d)
    st = Counter()
    for sp in ("train", "val", "test"):
        for c in ("flooding", "normal"):
            (OUT / sp / c).mkdir(parents=True)
            for p in imgs(BASE / sp / c):
                if sp != "test" and (H != dh(p)).sum(1).min() <= 10:
                    st["old_leak_dropped"] += 1
                    continue
                shutil.copy2(p, OUT / sp / c / p.name)
            if sp == "test":
                continue
            for p in imgs(NEW / sp / c) + imgs(KR / sp / c):
                o = orb(p) if c == "flooding" else None
                if (H != dh(p)).sum(1).min() <= 20 or (o is not None and any(orb_match(o, u) >= 25 for u in UO)):
                    st[f"new_leak_dropped_{sp}_{c}"] += 1
                    print("dropped", p.name)
                    continue
                shutil.copy2(p, OUT / sp / c / p.name)
                st[f"new_{p.name[:3]}_{sp}_{c}"] += 1
                if sp == "train" and c == "flooding" and "_andheri_" not in p.name and not p.name.startswith("kr7_"):
                    for k in (2, 3):
                        shutil.copy2(p, OUT / sp / c / f"{p.stem}_rep{k}{p.suffix}")
    print(dict(st))
    print({f"{s}/{c}": len(imgs(OUT / s / c)) for s in ("train", "val", "test") for c in ("flooding", "normal")})
    shutil.copytree(OUT, UP / "waterlogging_v7")
    (UP / "weights").mkdir()
    for v, w in (("v1", "app/models/weights/waterlogging_best.pt"), ("v5", "runs/kaggle_flood_v5/waterlogging_v5_best.pt"),
                 ("v6", "runs/kaggle_flood_v6/waterlogging_v6_best.pt")):
        shutil.copy2(ROOT / w, UP / "weights" / f"waterlogging_{v}_best.pt")
    (UP / "dataset-metadata.json").write_text(json.dumps(
        {"title": "civic-flood-v7", "id": "vipul0001/civic-flood-v7", "licenses": [{"name": "other"}]}))


if __name__ == "__main__":
    main()
