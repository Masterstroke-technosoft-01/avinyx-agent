r"""
Build datasets/waterlogging_v5 = waterlogging_v2 data + train split of flood_street_v5 (Asian street floods and
normal streets, many CCTV / night; see datasets/flood_street_v5/labels.json), and the Kaggle upload folder.
New val images are whole cameras / blocks of neighbouring photos. Images matching a benchmark are dropped.
Usage: .venv\Scripts\python.exe scripts\build_waterlogging_v5.py
"""
import hashlib, json, shutil, sys
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_waterlogging_v2 import DS, dh, imgs, orb, orb_match  # noqa: E402

SRC, OUT = DS / "flood_street_v5", DS / "waterlogging_v5"
UP = DS / "_kaggle_upload" / "civic-flood-v5"
VAL = {"bkk_PK028", "bkk_PT086", "jkt_cempaka", "jkt_menteng"}


def main():
    rows = json.loads((SRC / "labels.json").read_text(encoding="utf-8"))
    user = imgs(DS / "hazard_user_floods")
    held = imgs(DS / "hazard_realworld_test") + imgs(DS / "cctv_test") + user + imgs(SRC / "test")
    H, UO = np.stack([dh(p) for p in held]), [o for o in map(orb, user) if o is not None]

    def leak(p):
        if (H != dh(p)).sum(1).min() <= 20:
            return True
        o = orb(p)
        return o is not None and any(orb_match(o, u) >= 25 for u in UO)

    for d in (OUT, UP):
        if d.exists():
            shutil.rmtree(d)
    st = Counter()
    for sp in ("train", "val", "test"):
        for c in ("flooding", "normal"):
            (OUT / sp / c).mkdir(parents=True)
            for p in imgs(DS / "waterlogging_v2" / sp / c):
                if sp != "test" and (H != dh(p)).sum(1).min() <= 10:
                    st["old_leak_dropped"] += 1
                    continue
                shutil.copy2(p, OUT / sp / c / p.name)
    for r in rows:
        if r["split"] != "train":
            continue
        p = SRC / r["file"]
        if leak(p):
            st["new_leak_dropped"] += 1
            continue
        block = int(p.stem.rsplit("__", 1)[1]) // 12
        val = r["group"] in VAL or (r["group"] == "ph_train" and int(hashlib.md5(str(block).encode()).hexdigest(), 16) % 7 == 0)
        c, sp = ("flooding" if r["label"] == "flood" else "normal"), ("val" if val else "train")
        shutil.copy2(p, OUT / sp / c / f"st5_{p.name}")
        st[f"new_{sp}_{c}"] += 1
    print(dict(st), {f"{s}/{c}": len(imgs(OUT / s / c)) for s in ("train", "val", "test") for c in ("flooding", "normal")})
    shutil.copytree(OUT, UP / "waterlogging_v5")
    (UP / "weights").mkdir()
    shutil.copy2(DS.parent / "app/models/weights/waterlogging_v2_best.pt", UP / "weights")
    (UP / "dataset-metadata.json").write_text(json.dumps({"title": "civic-flood-v5", "id": "vipul0001/civic-flood-v5",
                                                          "licenses": [{"name": "other"}]}))


if __name__ == "__main__":
    main()
