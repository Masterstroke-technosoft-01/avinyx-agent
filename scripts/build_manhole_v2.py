"""
Build datasets/manhole_v2 — real-photo manhole detection (0: intact_manhole, 1: open_manhole).

  - DROPPED: synthetic generator images (manhole_*: flat grey canvas + black ellipses)
  + rf_om_* (Roboflow open manhole) — 1 image per base photo (drops augmented copies)
  + hardneg_mh_* (existing hard negatives)
  + cubeai/manhole-for-yolov8 (Kaggle, CC0): 0 cover closed -> 0, 1 cover open -> 1
  + lorenzoarcioni road-damage (Kaggle, MIT): class 2 manhole cover -> 0 (dashcam roads; potholes/cracks unlabeled = negatives)
  + negatives: unified_civic pothole / waterlogging / normal
SHA-256 de-dup across everything; split 70/15/15 by hash of the base photo.

Usage: .venv\\Scripts\\python.exe scripts\\build_manhole_v2.py [--dry-run]
"""
import argparse
import hashlib
import shutil
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DS = ROOT / "datasets"
OLD = DS / "manhole_detection"
CUBE = DS / "_kaggle_downloads" / "mh_cubeai"
LOR = DS / "_kaggle_downloads" / "mh_lorenzo" / "data"
UNI = DS / "unified_civic"
OUT = DS / "manhole_v2"
IMG_EXT = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
LOR_MAX = 450
NEG_PER_CLASS = {"pothole": 150, "waterlogging": 100, "normal": 150}
MIN_COVER_AREA = 0.0015


def split_by_hash(key, val=0.15, test=0.15):
    r = int(hashlib.md5(key.encode()).hexdigest()[:8], 16) / 0xFFFFFFFF
    return "test" if r < test else "val" if r < test + val else "train"


def read_lines(t: Path, remap=None, min_area=0.0):
    out = []
    if not t.exists():
        return out
    for line in t.read_text(encoding="utf-8", errors="ignore").splitlines():
        p = line.split()
        if len(p) != 5:
            continue
        c = p[0] if remap is None else remap.get(p[0])
        if c is None or float(p[3]) * float(p[4]) < min_area:
            continue
        out.append(" ".join([c] + p[1:]))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    items, stats = [], Counter()

    # 1. existing real data: rf_om (one per base) + hard negatives
    seen_base = set()
    for sp in ("train", "val", "test"):
        for img in sorted((OLD / "images" / sp).iterdir()):
            if img.suffix.lower() not in IMG_EXT:
                continue
            n = img.name
            if n.startswith("manhole_"):
                stats["synthetic_dropped"] += 1
                continue
            base = n.split(".rf.")[0]
            if n.startswith("rf_om"):
                if base in seen_base:
                    stats["rf_aug_dup"] += 1
                    continue
                seen_base.add(base)
            lines = read_lines(OLD / "labels" / sp / f"{img.stem}.txt")
            src = "rf_open_manhole" if n.startswith("rf_om") else "hardneg_mh"
            items.append((split_by_hash(f"old::{base}"), f"old_{img.stem}", img, lines, src))

    # 2. cubeai
    for sp in ("train", "valid", "test"):
        for img in sorted((CUBE / sp / "images").glob("*")):
            if img.suffix.lower() in IMG_EXT:
                lines = read_lines(CUBE / sp / "labels" / f"{img.stem}.txt", {"0": "0", "1": "1"})
                items.append((split_by_hash(f"cube::{img.stem.split('.rf.')[0]}"), f"cube_{img.stem}", img, lines, "cubeai"))

    # 3. lorenzo dashcam manhole covers (class 2 -> intact 0)
    n_l = 0
    for img in sorted((LOR / "images").glob("*.jpg")):
        lines = read_lines(LOR / "labels-YOLO" / f"{img.stem}.txt", {"2": "0"}, MIN_COVER_AREA)
        if not lines or n_l >= LOR_MAX:
            continue
        items.append((split_by_hash(f"lor::{img.stem}"), f"lor_{img.stem}", img, lines, "lorenzo_cover"))
        n_l += 1

    # 4. negatives from unified (pothole / waterlogging / normal)
    for cls, cap in NEG_PER_CLASS.items():
        k = 0
        for usp in ("train", "val"):
            for img in sorted((UNI / usp / cls).glob("*")):
                if img.suffix.lower() in IMG_EXT and k < cap:
                    items.append((split_by_hash(f"neg::{img.stem}"), f"neg{cls}_{img.stem}", img, [], f"neg_{cls}"))
                    k += 1

    # de-dup
    seen, final = set(), []
    for it in sorted(items, key=lambda x: {"test": 0, "val": 1, "train": 2}[x[0]]):
        h = hashlib.sha256(it[2].read_bytes()).hexdigest()
        if h in seen:
            stats["dup_removed"] += 1
            continue
        seen.add(h)
        final.append(it)

    tab = defaultdict(Counter)
    for sp, _, _, lines, src in final:
        tab[src][sp] += 1
        for l in lines:
            tab[src]["intact" if l[0] == "0" else "open"] += 1
    print("stats", dict(stats))
    print(f"{'source':<18}{'train':>6}{'val':>5}{'test':>5}{'intact':>7}{'open':>6}")
    for s, c in sorted(tab.items()):
        print(f"{s:<18}{c['train']:>6}{c['val']:>5}{c['test']:>5}{c['intact']:>7}{c['open']:>6}")
    print("TOTAL", dict(Counter(x[0] for x in final)))
    if a.dry_run:
        return
    if OUT.exists():
        shutil.rmtree(OUT)
    for sp, name, img, lines, _ in final:
        safe = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in name)[:90]
        for k in ("images", "labels"):
            (OUT / k / sp).mkdir(parents=True, exist_ok=True)
        shutil.copy2(img, OUT / "images" / sp / f"{safe}{img.suffix.lower()}")
        (OUT / "labels" / sp / f"{safe}.txt").write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    (OUT / "data.yaml").write_text("path: .\ntrain: images/train\nval: images/val\ntest: images/test\nnames:\n  0: intact_manhole\n  1: open_manhole\n")
    print("Written ->", OUT)


if __name__ == "__main__":
    main()
