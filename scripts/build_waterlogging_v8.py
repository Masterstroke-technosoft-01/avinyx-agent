r"""
Build datasets/waterlogging_v8 = waterlogging_v7 + datasets/underpass_v8 (see build_underpass_v8.py).
Photos matching a benchmark or a user photo are dropped. Wikimedia floods are repeated x3 like the v7 underpass floods.
Usage: .venv\Scripts\python.exe scripts\build_waterlogging_v8.py
"""
import json, shutil, sys
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_waterlogging_v2 import DS, dh, imgs  # noqa: E402

BASE, NEW, OUT = DS / "waterlogging_v7", DS / "underpass_v8", DS / "waterlogging_v8"
UP = DS / "_kaggle_upload" / "civic-flood-v8"
ROOT = DS.parent


def main():
    held = [p for d in ("hazard_realworld_test", "cctv_test", "hazard_user_floods", "flood_street_v5/test", "underpass_v7/test") for p in imgs(DS / d)]
    H = np.stack([dh(p) for p in held])
    old = [p for s in ("train", "val") for c in ("flooding", "normal") for p in imgs(BASE / s / c)]
    O = np.stack([dh(p) for p in old])
    if OUT.exists():
        shutil.rmtree(OUT)
    shutil.copytree(BASE, OUT)
    st = Counter()
    for s in ("train", "val"):
        for c in ("flooding", "normal"):
            for p in imgs(NEW / s / c):
                h = dh(p)
                if (H != h).sum(1).min() <= 20:
                    st["benchmark_match_dropped"] += 1
                    print("dropped, matches", held[int((H != h).sum(1).argmin())].name, p.name)
                    continue
                if (O != h).sum(1).min() <= 10:
                    st["already_in_v7"] += 1
                    print("already in v7:", p.name, old[int((O != h).sum(1).argmin())].name)
                    continue
                shutil.copy2(p, OUT / s / c / p.name)
                st[f"new_{s}_{c}"] += 1
                if s == "train" and c == "flooding" and p.name.startswith(("wm8_", "ov8_")):
                    for k in (2, 3):
                        shutil.copy2(p, OUT / s / c / f"{p.stem}_rep{k}{p.suffix}")
    print(len(held), "held-out photos checked |", dict(st))
    print({f"{s}/{c}": len(imgs(OUT / s / c)) for s in ("train", "val", "test") for c in ("flooding", "normal")})
    if UP.exists():
        shutil.rmtree(UP)
    shutil.copytree(OUT, UP / "waterlogging_v8")
    (UP / "weights").mkdir()
    for v, w in (("v1", "app/models/weights/waterlogging_best.pt"), ("v5", "runs/kaggle_flood_v5/waterlogging_v5_best.pt"),
                 ("v6", "runs/kaggle_flood_v6/waterlogging_v6_best.pt"), ("v7b", "runs/kaggle_flood_v7/waterlogging_v7b_best.pt")):
        shutil.copy2(ROOT / w, UP / "weights" / f"waterlogging_{v}_best.pt")
    (UP / "dataset-metadata.json").write_text(json.dumps(
        {"title": "civic-flood-v8", "id": "vipul0001/civic-flood-v8", "licenses": [{"name": "other"}]}))


if __name__ == "__main__":
    main()
