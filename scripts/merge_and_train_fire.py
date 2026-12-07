"""
Civic System AI - Deduplicated Fire Dataset Merger & Anti-Overfit Trainer
Merges unique base images from fire.v2i.yolov8.zip (1 image per .rf. base,
remapping fire & fire+smoke -> 0: fire and dropping smoke-only samples) into
datasets/fire_detection alongside existing hard negatives and extra normal-road
negatives, then trains YOLOv8 with regularization and early stopping.
"""

import argparse
import hashlib
import os
import random
import shutil
import zipfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
os.environ["YOLO_CONFIG_DIR"] = str(PROJECT_ROOT / ".ultralytics")
os.environ["MPLCONFIGDIR"] = str(PROJECT_ROOT / ".matplotlib")
os.makedirs(os.environ["YOLO_CONFIG_DIR"], exist_ok=True)
os.makedirs(os.environ["MPLCONFIGDIR"], exist_ok=True)

DS_DIR = PROJECT_ROOT / "datasets" / "fire_detection"
DEFAULT_ZIP = Path(r"C:\Users\Masterstroke\Downloads\fire.v2i.yolov8.zip")
WEIGHTS_DIR = PROJECT_ROOT / "app" / "models" / "weights"
HOLDOUT_DIR = DS_DIR / "test_v2_holdout"
HOLDOUT_YAML = DS_DIR / "data_v2_holdout.yaml"


def backup_existing():
    ds_backup = PROJECT_ROOT / "datasets" / "fire_detection_backup_pre_v2"
    if not ds_backup.exists():
        shutil.copytree(DS_DIR, ds_backup)
        print(f"Backed up dataset to: {ds_backup}")

    fb_weights = WEIGHTS_DIR / "fire_best.pt"
    fb_backup = WEIGHTS_DIR / "fire_best.backup_pre_v2.pt"
    if fb_weights.exists() and not fb_backup.exists():
        shutil.copy2(fb_weights, fb_backup)
        print(f"Backed up weights to: {fb_backup}")


def add_zip_split(z: zipfile.ZipFile, names: set, zip_sp: str, target_imgs: Path, target_lbls: Path,
                  existing_hashes: set, max_add: int, seed: int = 42, prefix: str = "rf_fire_v2") -> dict:
    rng = random.Random(seed)
    imgs = sorted(n for n in names if n.startswith(f"{zip_sp}/images/") and not n.endswith("/"))

    by_base = {}
    for img_p in imgs:
        base_key = Path(img_p).name.split(".rf.")[0]
        by_base.setdefault(base_key, []).append(img_p)

    selected = []
    for _, items in sorted(by_base.items()):
        items_copy = list(items)
        rng.shuffle(items_copy)
        selected.append(items_copy[0])

    rng.shuffle(selected)

    added = skipped_dup = skipped_smoke_only = skipped_missing = 0
    for idx, img_p in enumerate(selected):
        if added >= max_add:
            break
        lbl_p = f"{zip_sp}/labels/{Path(img_p).stem}.txt"
        if lbl_p not in names:
            skipped_missing += 1
            continue

        # Remap classes 0 ('fire') & 1 ('fire and smoke') -> 0 ('fire'); skip class 2 ('smoke'-only)
        remapped = []
        for line in z.read(lbl_p).decode("utf-8", "ignore").splitlines():
            parts = line.strip().split()
            if len(parts) >= 5 and parts[0] in ("0", "1"):
                remapped.append(" ".join(["0"] + parts[1:5]))
        if not remapped:
            skipped_smoke_only += 1
            continue

        raw = z.read(img_p)
        h = hashlib.sha256(raw).hexdigest()
        if h in existing_hashes:
            skipped_dup += 1
            continue

        existing_hashes.add(h)
        ext = Path(img_p).suffix.lower() or ".jpg"
        stem = f"{prefix}_{zip_sp}_{idx:04d}"
        (target_imgs / f"{stem}{ext}").write_bytes(raw)
        (target_lbls / f"{stem}.txt").write_text("\n".join(remapped) + "\n", encoding="utf-8")
        added += 1

    return {
        "unique_bases": len(by_base),
        "added": added,
        "skipped_dup": skipped_dup,
        "skipped_smoke_only": skipped_smoke_only,
        "skipped_missing": skipped_missing,
    }


def add_normal_road_negatives(existing_hashes: set, max_neg: int = 200, seed: int = 42) -> int:
    candidates = []
    for folder in (
        PROJECT_ROOT / "datasets" / "pothole" / "train" / "Plain",
        PROJECT_ROOT / "datasets" / "waterlogging" / "train" / "normal",
    ):
        if folder.exists():
            candidates.extend(sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in (".jpg", ".jpeg", ".png")))

    rng = random.Random(seed)
    rng.shuffle(candidates)

    added = 0
    train_imgs = DS_DIR / "train" / "images"
    train_lbls = DS_DIR / "train" / "labels"
    for p in candidates:
        if added >= max_neg:
            break
        raw = p.read_bytes()
        h = hashlib.sha256(raw).hexdigest()
        if h in existing_hashes:
            continue
        existing_hashes.add(h)
        stem = f"hardneg_street_{p.parent.name.lower()}_{added:04d}"
        shutil.copy2(p, train_imgs / f"{stem}{p.suffix.lower()}")
        (train_lbls / f"{stem}.txt").write_text("", encoding="utf-8")
        added += 1
    return added


def merge_datasets(zip_path: Path, max_train: int = 1600, max_val: int = 400, max_holdout: int = 400, extra_neg: int = 200):
    backup_existing()
    for sp in ("train", "valid", "test"):
        (DS_DIR / sp / "images").mkdir(parents=True, exist_ok=True)
        (DS_DIR / sp / "labels").mkdir(parents=True, exist_ok=True)
    (HOLDOUT_DIR / "images").mkdir(parents=True, exist_ok=True)
    (HOLDOUT_DIR / "labels").mkdir(parents=True, exist_ok=True)

    existing_hashes = set()
    for sp in ("train", "valid", "test"):
        for p in (DS_DIR / sp / "images").iterdir():
            if p.is_file():
                existing_hashes.add(hashlib.sha256(p.read_bytes()).hexdigest())
    for p in (HOLDOUT_DIR / "images").iterdir():
        if p.is_file():
            existing_hashes.add(hashlib.sha256(p.read_bytes()).hexdigest())

    if zip_path.exists():
        with zipfile.ZipFile(zip_path) as z:
            names = set(z.namelist())
            tr_stats = add_zip_split(z, names, "train", DS_DIR / "train" / "images", DS_DIR / "train" / "labels", existing_hashes, max_train, seed=42)
            va_stats = add_zip_split(z, names, "valid", DS_DIR / "valid" / "images", DS_DIR / "valid" / "labels", existing_hashes, max_val, seed=42)
            ho_stats = add_zip_split(z, names, "test", HOLDOUT_DIR / "images", HOLDOUT_DIR / "labels", existing_hashes, max_holdout, seed=42)
            print("ZIP train -> train:", tr_stats)
            print("ZIP valid -> valid:", va_stats)
            print("ZIP test  -> test_v2_holdout:", ho_stats)
    else:
        print(f"ZIP not found at {zip_path}, skipping external merge.")

    neg_added = add_normal_road_negatives(existing_hashes, max_neg=extra_neg, seed=42)
    print(f"Added extra clean-street hard negatives to train: {neg_added}")

    HOLDOUT_YAML.write_text(
        f"path: {DS_DIR.as_posix()}\n"
        f"train: train/images\n"
        f"val: valid/images\n"
        f"test: test_v2_holdout/images\n\n"
        f"nc: 1\n"
        f"names:\n"
        f"  0: fire\n",
        encoding="utf-8",
    )

    for sp, lbl_dir in [("train", DS_DIR / "train" / "labels"), ("valid", DS_DIR / "valid" / "labels"), ("test", DS_DIR / "test" / "labels"), ("test_v2_holdout", HOLDOUT_DIR / "labels")]:
        lbls = list(lbl_dir.glob("*.txt"))
        neg = sum(1 for f in lbls if not f.read_text(encoding="utf-8", errors="ignore").strip())
        pos = len(lbls) - neg
        print(f"Final {sp}: total={len(lbls)} | positive={pos} | negative_empty={neg}")


def train(epochs: int = 10, imgsz: int = 416, batch: int = 16, base_weights: str = "fire_best.backup_pre_v2.pt"):
    import ultralytics.utils.git as ugit
    ugit.GitRepo.is_repo = property(lambda self: False)
    ugit.GitRepo.branch = property(lambda self: None)
    ugit.GitRepo.commit = property(lambda self: None)
    ugit.GitRepo.origin = property(lambda self: None)
    from ultralytics import YOLO

    init_w = WEIGHTS_DIR / base_weights
    if not init_w.exists():
        init_w = WEIGHTS_DIR / "yolov8n.pt"

    print(f"Starting anti-overfit Fire training from {init_w} on {DS_DIR / 'data.yaml'}...")
    model = YOLO(str(init_w))
    res = model.train(
        data=str(DS_DIR / "data.yaml"),
        epochs=epochs,
        patience=4,
        imgsz=imgsz,
        batch=batch,
        device="cpu",
        workers=0,
        lr0=0.002,
        lrf=0.01,
        cos_lr=True,
        weight_decay=0.0005,
        hsv_h=0.015,
        hsv_s=0.4,
        hsv_v=0.4,
        scale=0.5,
        erasing=0.15,
        fliplr=0.5,
        mosaic=1.0,
        close_mosaic=3,
        project=str(PROJECT_ROOT / "runs" / "detect"),
        name="fire_v2_retrained",
        exist_ok=True,
        verbose=True,
    )
    best_pt = Path(res.save_dir) / "weights" / "best.pt"
    print(f"\n[DONE] Best checkpoint saved at: {best_pt}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--zip", type=str, default=str(DEFAULT_ZIP))
    parser.add_argument("--max-train", type=int, default=1600)
    parser.add_argument("--max-val", type=int, default=400)
    parser.add_argument("--max-holdout", type=int, default=400)
    parser.add_argument("--extra-neg", type=int, default=200)
    parser.add_argument("--epochs", type=int, default=10)
    parser.add_argument("--imgsz", type=int, default=416)
    parser.add_argument("--batch", type=int, default=16)
    parser.add_argument("--merge-only", action="store_true")
    parser.add_argument("--train-only", action="store_true")
    args = parser.parse_args()

    if not args.train_only:
        merge_datasets(
            zip_path=Path(args.zip),
            max_train=args.max_train,
            max_val=args.max_val,
            max_holdout=args.max_holdout,
            extra_neg=args.extra_neg,
        )
    if not args.merge_only:
        train(epochs=args.epochs, imgsz=args.imgsz, batch=args.batch)


if __name__ == "__main__":
    main()
