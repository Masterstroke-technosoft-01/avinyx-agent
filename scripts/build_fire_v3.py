"""
Build datasets/fire_v3 = fire_v2 (leak-free, citizen-style) + CCTV fire + CCTV no-fire negatives.

Added (class 0 = fire only; smoke / nonfire boxes dropped, frames without fire become negatives):
  + Roboflow project-eyep8/cctv-fire (BY-NC-SA 4.0)      -- real CCTV fire/smoke incidents
  + Roboflow custom-thxhn/fire-wrpgm (CC BY 4.0)          -- CCTV fire
  + CCTV negatives: street CCTV (road-accidents NonAccident) + shop CCTV "default" (ritupande train split)
Excluded: anything near-identical (dHash) to datasets/cctv_test or fire_v2/test.
New CCTV images are grouped by near-duplicate clusters (frames of one video stay together), split 80/10/10.

Usage: .venv\\Scripts\\python.exe scripts\\build_fire_v3.py
"""
import hashlib
import io
import shutil
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
DS = ROOT / "datasets"
V2 = DS / "fire_v2"
OUT = DS / "fire_v3"
RF = DS / "_roboflow_downloads"
CC = DS / "_kaggle_downloads" / "cctv"
EXT = {".jpg", ".jpeg", ".png"}
MIN_BOX_AREA = 0.0005
NEG_STREET = 600
THR = 20  # 256-bit dHash distance for "same scene"


def dh_img(im):
    a = np.asarray(im.convert("L").resize((17, 16)), dtype=np.int16)
    return (a[:, 1:] > a[:, :-1]).flatten()


def split(key):
    r = int(hashlib.md5(key.encode()).hexdigest()[:8], 16) / 0xFFFFFFFF
    return "test" if r < 0.10 else "val" if r < 0.20 else "train"


class UF:
    def __init__(s, n): s.p = list(range(n))
    def f(s, x):
        while s.p[x] != x:
            s.p[x] = s.p[s.p[x]]; x = s.p[x]
        return x
    def u(s, a, b): s.p[s.f(a)] = s.f(b)


def fire_lines(txt):
    out = []
    for l in txt.splitlines():
        p = l.split()
        if len(p) < 5 or p[0] != "0":
            continue
        v = list(map(float, p[1:]))
        if len(v) == 4:
            cx, cy, w, h = v
        else:
            xs, ys = v[0::2], v[1::2]
            x0, x1, y0, y1 = max(0, min(xs)), min(1, max(xs)), max(0, min(ys)), min(1, max(ys))
            cx, cy, w, h = (x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0
        if w * h >= MIN_BOX_AREA:
            out.append(f"0 {cx:.6f} {cy:.6f} {w:.6f} {h:.6f}")
    return out


def main():
    stats = Counter()
    # exclusion index: CCTV benchmark + fire_v2 test
    excl = [p for p in (DS / "cctv_test").iterdir() if p.suffix.lower() in EXT] + \
           [p for p in (V2 / "images" / "test").iterdir() if p.suffix.lower() in EXT]
    EX = np.stack([dh_img(Image.open(p)) for p in excl])
    print("exclusion index:", len(excl))

    new = []  # (name, PIL bytes, lines, src, hash)
    for zname, src in (("project-eyep8__cctv-fire.zip", "rf_cctvfire"), ("custom-thxhn__fire-wrpgm.zip", "rf_firewrpgm")):
        zf = zipfile.ZipFile(RF / zname)
        seen_base = set()
        for x in sorted(n for n in zf.namelist() if "/images/" in n):
            base = x.split("/")[-1].split(".rf.")[0]
            if base in seen_base:
                stats["rf_aug_dup"] += 1
                continue
            seen_base.add(base)
            lp = x.replace("/images/", "/labels/").rsplit(".", 1)[0] + ".txt"
            lines = fire_lines(zf.read(lp).decode(errors="ignore")) if lp in zf.namelist() else []
            new.append((f"{src}_{hashlib.md5(base.encode()).hexdigest()[:10]}", zf.read(x), lines, src))
    neg_dirs = [
        (CC / "fire-detection-from-cctv" / "data" / "img_data" / "train" / "default", "cctv_shop_neg", 10_000),
        (CC / "road-accidents-from-cctv-footages-dataset" / "NonAccident" / "NonAccident", "cctv_street_neg", NEG_STREET * 3),
    ]
    for d, src, cap in neg_dirs:
        for p in sorted(d.iterdir())[:cap]:
            if p.suffix.lower() in EXT:
                new.append((f"{src}_{p.stem}", p.read_bytes(), [], src))

    # hash, exclude test-like, cluster
    items, H = [], []
    for name, data, lines, src in new:
        try:
            im = Image.open(io.BytesIO(data))
            h = dh_img(im)
        except Exception:
            stats["unreadable"] += 1
            continue
        if (EX != h).sum(1).min() <= THR:
            stats[f"excluded_like_test_{src}"] += 1
            continue
        items.append((name, data, lines, src))
        H.append(h)
    H = np.stack(H)
    uf = UF(len(items))
    for i in range(len(items)):
        d = (H[i + 1:] != H[i]).sum(1)
        for j in np.nonzero(d <= THR)[0]:
            uf.u(i, i + 1 + int(j))
    # drop near-identical frames inside a cluster beyond 15 per cluster; cap street negatives
    per_cluster = defaultdict(int)
    street = 0
    final = []
    for i, it in enumerate(items):
        r = uf.f(i)
        if per_cluster[r] >= 15:
            stats["cluster_cap"] += 1
            continue
        if it[3] == "cctv_street_neg":
            if street >= NEG_STREET:
                continue
            street += 1
        per_cluster[r] += 1
        final.append((split(f"c{r}_{items[r][0]}"), it))

    if OUT.exists():
        shutil.rmtree(OUT)
    shutil.copytree(V2, OUT)  # fire_v2 kept exactly (same test set => comparable)
    tab = defaultdict(Counter)
    for sp, (name, data, lines, src) in final:
        for k in ("images", "labels"):
            (OUT / k / sp).mkdir(parents=True, exist_ok=True)
        Image.open(io.BytesIO(data)).convert("RGB").save(OUT / "images" / sp / f"{name}.jpg", quality=92)
        (OUT / "labels" / sp / f"{name}.txt").write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
        tab[src][sp] += 1
        tab[src]["boxes"] += len(lines)
        tab[src]["neg"] += 0 if lines else 1
    print(dict(stats))
    print(f"{'source':<18}{'train':>6}{'val':>5}{'test':>5}{'boxes':>7}{'neg':>5}")
    for s, c in sorted(tab.items()):
        print(f"{s:<18}{c['train']:>6}{c['val']:>5}{c['test']:>5}{c['boxes']:>7}{c['neg']:>5}")
    for sp in ("train", "val", "test"):
        print(sp, len(list((OUT / "images" / sp).iterdir())))


if __name__ == "__main__":
    main()
