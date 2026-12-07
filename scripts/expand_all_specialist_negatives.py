import hashlib
import random
import shutil
from pathlib import Path
import cv2

BASE_DIR = Path(__file__).resolve().parent.parent
DS_DIR = BASE_DIR / "datasets"
UNIFIED_DIR = DS_DIR / "unified_civic"
IMG_EXTS = {".jpg", ".jpeg", ".png", ".webp"}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def collect_hashes(root: Path) -> set:
    hashes = set()
    if root.exists():
        for p in root.rglob("*"):
            if p.is_file() and p.suffix.lower() in IMG_EXTS:
                hashes.add(sha256_file(p))
    return hashes


def gather_pool(folders_and_prefixes):
    """Collect verified readable images from given (Path, optional_prefix_tuple) sources."""
    items = []
    for folder, prefixes in folders_and_prefixes:
        if not folder.exists():
            continue
        for p in folder.rglob("*"):
            if not (p.is_file() and p.suffix.lower() in IMG_EXTS):
                continue
            if prefixes and not p.name.startswith(prefixes):
                continue
            img = cv2.imread(str(p))
            if img is None or img.shape[0] < 80 or img.shape[1] < 80:
                continue
            items.append(p)
    return items


def dedup_and_split(pool: list, existing_hashes: set, max_total: int, seed: int = 42):
    rng = random.Random(seed)
    shuffled = list(pool)
    rng.shuffle(shuffled)
    unique = []
    for p in shuffled:
        if len(unique) >= max_total:
            break
        h = sha256_file(p)
        if h in existing_hashes:
            continue
        existing_hashes.add(h)
        unique.append(p)
    n = len(unique)
    n_train = int(n * 0.70)
    n_val = int(n * 0.15)
    return {
        "train": unique[:n_train],
        "val": unique[n_train:n_train + n_val],
        "test": unique[n_train + n_val:],
    }


def expand_garbage():
    print("\n=== 1. Expanding Garbage Dataset (datasets/garbage) ===")
    g_dir = DS_DIR / "garbage"
    existing = collect_hashes(g_dir)

    # Create clean test/ split for garbage by moving 35 positive samples out of train (no leakage)
    # + keeping val intact
    (g_dir / "images" / "test").mkdir(parents=True, exist_ok=True)
    (g_dir / "labels" / "test").mkdir(parents=True, exist_ok=True)
    train_pos = [
        p for p in (g_dir / "images" / "train").iterdir()
        if p.is_file() and (g_dir / "labels" / "train" / f"{p.stem}.txt").exists()
        and (g_dir / "labels" / "train" / f"{p.stem}.txt").stat().st_size > 0
    ]
    random.Random(42).shuffle(train_pos)
    moved_test = 0
    for p in train_pos[:35]:
        lbl = g_dir / "labels" / "train" / f"{p.stem}.txt"
        shutil.move(str(p), str(g_dir / "images" / "test" / p.name))
        shutil.move(str(lbl), str(g_dir / "labels" / "test" / lbl.name))
        moved_test += 1
    print(f"  Created held-out test split: moved {moved_test} positive samples from train -> test")

    # Update garbage.yaml to include test: images/test
    yaml_path = g_dir / "garbage.yaml"
    yaml_path.write_text(
        "path: d:\\Civic_System_agent\\datasets\\garbage\n"
        "train: images/train\n"
        "val: images/val\n"
        "test: images/test\n"
        "names:\n"
        "  0: garbage\n",
        encoding="utf-8"
    )

    # Hard negatives for garbage: traffic cones, tree-lined streets, parked vehicles, plain roads, normal dry roads
    neg_pool = gather_pool([
        (UNIFIED_DIR / "train" / "normal", ("roadneg_",)),
        (UNIFIED_DIR / "val" / "normal", ("roadneg_",)),
        (DS_DIR / "pothole" / "train" / "Plain", None),
        (DS_DIR / "waterlogging" / "train" / "normal", None),
    ])
    splits = dedup_and_split(neg_pool, existing, max_total=160, seed=101)
    for split, files in splits.items():
        img_out = g_dir / "images" / split
        lbl_out = g_dir / "labels" / split
        for i, src in enumerate(files):
            stem = f"hardneg_gb_{split}_{i:04d}"
            shutil.copy2(src, img_out / f"{stem}{src.suffix.lower()}")
            (lbl_out / f"{stem}.txt").write_text("", encoding="utf-8")
        print(f"  {split}: +{len(files)} empty-label negatives")


def expand_manhole():
    print("\n=== 2. Expanding Manhole Detection Dataset (datasets/manhole_detection) ===")
    m_dir = DS_DIR / "manhole_detection"
    existing = collect_hashes(m_dir)

    # Exclude closed manhole covers (since class 0 is intact_manhole!); use shadows, tar patches, cones, vehicles, plain roads
    neg_pool = gather_pool([
        (UNIFIED_DIR / "train" / "normal", ("roadneg_tracon_", "roadneg_road_patches_", "roadneg_parked_vehicles_", "roadneg_pedestrians_", "roadneg_fire_hardneg_")),
        (DS_DIR / "pothole" / "train" / "Plain", None),
        (DS_DIR / "waterlogging" / "train" / "normal", None),
    ])
    splits = dedup_and_split(neg_pool, existing, max_total=140, seed=202)
    for split, files in splits.items():
        img_out = m_dir / "images" / split
        lbl_out = m_dir / "labels" / split
        for i, src in enumerate(files):
            stem = f"hardneg_mh_{split}_{i:04d}"
            shutil.copy2(src, img_out / f"{stem}{src.suffix.lower()}")
            (lbl_out / f"{stem}.txt").write_text("", encoding="utf-8")
        print(f"  {split}: +{len(files)} empty-label non-manhole negatives")


def expand_waterlogging():
    print("\n=== 3. Expanding Waterlogging Dataset (datasets/waterlogging) ===")
    w_dir = DS_DIR / "waterlogging"
    existing = collect_hashes(w_dir)

    # Hard negatives for waterlogging/normal: dry garbage, dry potholes, shaded asphalt patches, traffic cones, street cars
    neg_pool = gather_pool([
        (DS_DIR / "garbage" / "images" / "train", ("datacluster", "vishvas", "img")),
        (DS_DIR / "sanitation" / "images" / "train", None),
        (DS_DIR / "pothole" / "train" / "Pothole", None),
        (UNIFIED_DIR / "train" / "normal", ("roadneg_road_patches_", "roadneg_tracon_", "roadneg_parked_vehicles_")),
    ])
    splits = dedup_and_split(neg_pool, existing, max_total=140, seed=303)
    for split, files in splits.items():
        out_dir = w_dir / split / "normal"
        out_dir.mkdir(parents=True, exist_ok=True)
        for i, src in enumerate(files):
            shutil.copy2(src, out_dir / f"hardneg_wl_{split}_{i:04d}{src.suffix.lower()}")
        print(f"  {split}/normal: +{len(files)} dry/cross-hazard negatives")


def expand_pothole():
    print("\n=== 4. Expanding Pothole Dataset (datasets/pothole) ===")
    p_dir = DS_DIR / "pothole"
    existing = collect_hashes(p_dir)

    # Create clean held-out test/ split by moving 35 Pothole & 35 Plain from train -> test
    for cls_name in ("Pothole", "Plain"):
        (p_dir / "test" / cls_name).mkdir(parents=True, exist_ok=True)
        tr_files = [p for p in (p_dir / "train" / cls_name).iterdir() if p.is_file() and p.suffix.lower() in IMG_EXTS]
        random.Random(42).shuffle(tr_files)
        for p in tr_files[:35]:
            shutil.move(str(p), str(p_dir / "test" / cls_name / p.name))
    print("  Created held-out test split: moved 35 Pothole + 35 Plain from train -> test")

    # Hard negatives for pothole/Plain: garbage piles, shadows/tar patches, closed manholes, traffic cones, crosswalks
    neg_pool = gather_pool([
        (DS_DIR / "sanitation" / "images" / "train", None),
        (UNIFIED_DIR / "train" / "normal", ("roadneg_",)),
        (DS_DIR / "waterlogging" / "train" / "normal", None),
    ])
    splits = dedup_and_split(neg_pool, existing, max_total=160, seed=404)
    for split, files in splits.items():
        out_dir = p_dir / split / "Plain"
        out_dir.mkdir(parents=True, exist_ok=True)
        for i, src in enumerate(files):
            shutil.copy2(src, out_dir / f"hardneg_ph_{split}_{i:04d}{src.suffix.lower()}")
        print(f"  {split}/Plain: +{len(files)} non-pothole negatives")


if __name__ == "__main__":
    expand_garbage()
    expand_manhole()
    expand_waterlogging()
    expand_pothole()
    print("\nAll 4 specialist datasets expanded with SHA-256 deduplication!")
