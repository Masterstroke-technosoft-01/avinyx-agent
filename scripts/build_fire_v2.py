"""
Build datasets/fire_v2 — leakage-free fire detection (0: fire).

Fixes vs fire_detection:
  - video frames grouped by video (CarThree674 -> CarThree), Img_N grouped in blocks of 50,
    plus perceptual-hash (dHash) near-duplicate union  -> a group never spans two splits
  - frames per video capped (FRAMES_PER_VIDEO, evenly spaced) to cut near-identical copies
  - polygons -> boxes; boxes < MIN_BOX_AREA dropped; image dropped if all its boxes were tiny
  - barbecue images excluded (controlled flame, not a civic hazard; ambiguous label)
  - negatives in EVERY split: existing hardneg_* + unified normal/garbage/pothole/waterlogging/manhole
Split 70/15/15 by hash of group id.

Usage: .venv\\Scripts\\python.exe scripts\\build_fire_v2.py [--dry-run]
"""
import argparse
import hashlib
import re
import shutil
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
DS = ROOT / "datasets"
SRC = DS / "fire_detection"
UNI = DS / "unified_civic"
OUT = DS / "fire_v2"
IMG_EXT = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
MIN_BOX_AREA = 0.0005
FRAMES_PER_VIDEO = 80
DHASH_THR = 20
NEG_PER_CLASS = {"normal": 250, "garbage": 120, "pothole": 120, "waterlogging": 120, "manhole": 120}


def split_by_hash(key, val=0.15, test=0.15):
    r = int(hashlib.md5(key.encode()).hexdigest()[:8], 16) / 0xFFFFFFFF
    return "test" if r < test else "val" if r < test + val else "train"


def dhash(p: Path):
    im = Image.open(p).convert("L").resize((17, 16))
    a = np.asarray(im, dtype=np.int16)
    return np.packbits((a[:, 1:] > a[:, :-1]).flatten())


def parse(t: Path):
    """-> (boxes, n_tiny). Polygons converted to bounding boxes."""
    out, tiny = [], 0
    if not t.exists():
        return out, tiny
    for line in t.read_text(encoding="utf-8", errors="ignore").splitlines():
        p = line.split()
        if len(p) < 5:
            continue
        v = list(map(float, p[1:]))
        if len(v) == 4:
            cx, cy, w, h = v
        else:
            xs, ys = v[0::2], v[1::2]
            x0, x1, y0, y1 = max(0, min(xs)), min(1, max(xs)), max(0, min(ys)), min(1, max(ys))
            cx, cy, w, h = (x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0
        if w * h < MIN_BOX_AREA:
            tiny += 1
            continue
        out.append(f"0 {cx:.6f} {cy:.6f} {w:.6f} {h:.6f}")
    return out, tiny


VID_RE = re.compile(r"^(.*?)(\d+)_(png|jpg|jpeg)\.rf\.", re.I)
IMG_RE = re.compile(r"^Img_(\d+)_", re.I)


def group_of(name: str):
    """-> (group_id, source, frame_index or None)"""
    if name.startswith("rf_fire_v"):
        return f"rf::{name}", "rf_fire_v2", None
    if name.startswith("hardneg_"):
        return f"hn::{name}", "hardneg_" + re.sub(r"_\d+\..*$", "", name)[8:], None
    m = IMG_RE.match(name)
    if m:
        return f"img::{int(m.group(1)) // 50}", "Img", None
    m = VID_RE.match(name)
    if m and m.group(1):
        return f"vid::{m.group(1)}", "video", int(m.group(2))
    return f"misc::{name.split('.rf.')[0]}", "misc", None


class UF:
    def __init__(s, n): s.p = list(range(n))
    def f(s, x):
        while s.p[x] != x:
            s.p[x] = s.p[s.p[x]]; x = s.p[x]
        return x
    def u(s, a, b): s.p[s.f(a)] = s.f(b)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    stats = Counter()
    raw = []  # (group, src, frame, img, lines)
    for sp in ("train", "valid", "test", "test_v2_holdout"):
        d = SRC / sp / "images"
        if not d.exists():
            continue
        for img in sorted(d.iterdir()):
            if img.suffix.lower() not in IMG_EXT:
                continue
            if img.name.startswith("barbecue"):
                stats["barbecue_excluded"] += 1
                continue
            g, src, fr = group_of(img.name)
            lines, tiny = parse(SRC / sp / "labels" / f"{img.stem}.txt")
            stats["tiny_boxes_dropped"] += tiny
            if tiny and not lines:
                stats["img_only_tiny_dropped"] += 1
                continue
            raw.append([g, src, fr, img, lines])

    # cap frames per video (evenly spaced)
    byvid = defaultdict(list)
    for r in raw:
        if r[2] is not None:
            byvid[r[0]].append(r)
    drop = set()
    for g, rs in byvid.items():
        if len(rs) > FRAMES_PER_VIDEO:
            rs.sort(key=lambda r: r[2])
            keep = set(np.linspace(0, len(rs) - 1, FRAMES_PER_VIDEO).round().astype(int))
            for i, r in enumerate(rs):
                if i not in keep:
                    drop.add(id(r))
    stats["video_frames_capped"] = len(drop)
    raw = [r for r in raw if id(r) not in drop]

    # negatives from unified
    for cls, cap in NEG_PER_CLASS.items():
        k = 0
        for usp in ("train", "val"):
            for img in sorted((UNI / usp / cls).glob("*")):
                if img.suffix.lower() in IMG_EXT and k < cap:
                    raw.append([f"neg::{cls}::{img.stem}", f"neg_{cls}", None, img, []])
                    k += 1

    # exact de-dup
    seen, items = set(), []
    for r in raw:
        h = hashlib.sha256(r[3].read_bytes()).hexdigest()
        if h in seen:
            stats["exact_dup"] += 1
            continue
        seen.add(h)
        items.append(r)

    # near-dup union (dHash)
    print("hashing", len(items))
    H = np.stack([dhash(r[3]) for r in items])
    bits = np.unpackbits(H, axis=1).astype(np.uint8)
    uf = UF(len(items))
    gid = {}
    for i, r in enumerate(items):
        if r[0] in gid:
            uf.u(i, gid[r[0]])
        else:
            gid[r[0]] = i
    for i in range(len(items)):
        d = (bits[i + 1:] != bits[i]).sum(1)
        for j in np.nonzero(d <= DHASH_THR)[0]:
            uf.u(i, i + 1 + j)
            stats["near_dup_links"] += 1

    comp = Counter(uf.f(i) for i in range(len(items)))
    print("largest groups", sorted(comp.values(), reverse=True)[:8])
    roots = {}
    final = []
    for i, r in enumerate(items):
        root = uf.f(i)
        key = roots.setdefault(root, items[root][0])
        final.append((split_by_hash(key), r))

    tab = defaultdict(Counter)
    for sp, r in final:
        tab[r[1]][sp] += 1
        tab[r[1]]["boxes"] += len(r[4])
    print("stats", dict(stats))
    print(f"{'source':<28}{'train':>6}{'val':>5}{'test':>5}{'boxes':>7}")
    for s, c in sorted(tab.items()):
        print(f"{s:<28}{c['train']:>6}{c['val']:>5}{c['test']:>5}{c['boxes']:>7}")
    tot = Counter(sp for sp, _ in final)
    neg = Counter(sp for sp, r in final if not r[4])
    print("TOTAL", dict(tot), "negatives", dict(neg))
    if a.dry_run:
        return
    if OUT.exists():
        shutil.rmtree(OUT)
    for sp, (g, src, fr, img, lines) in final:
        name = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in f"{src}_{img.stem}")[:100]
        for k in ("images", "labels"):
            (OUT / k / sp).mkdir(parents=True, exist_ok=True)
        shutil.copy2(img, OUT / "images" / sp / f"{name}{img.suffix.lower()}")
        (OUT / "labels" / sp / f"{name}.txt").write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    (OUT / "data.yaml").write_text("path: .\ntrain: images/train\nval: images/val\ntest: images/test\nnames:\n  0: fire\n")
    print("Written ->", OUT)


if __name__ == "__main__":
    main()
