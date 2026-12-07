import os
import shutil
import random
from pathlib import Path

# Bypass Windows .git PermissionError in Ultralytics
os.environ["YOLO_CONFIG_DIR"] = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".ultralytics"))
os.makedirs(os.environ["YOLO_CONFIG_DIR"], exist_ok=True)

import ultralytics.utils.git as ugit
ugit.GitRepo.is_repo = property(lambda self: False)
ugit.GitRepo.branch = property(lambda self: None)
ugit.GitRepo.commit = property(lambda self: None)
ugit.GitRepo.origin = property(lambda self: None)

from ultralytics import YOLO

BASE_DIR = Path(__file__).resolve().parent.parent
DS_DIR = BASE_DIR / "datasets"
UNIFIED_DIR = DS_DIR / "unified_civic"
WEIGHTS_DIR = BASE_DIR / "app" / "models" / "weights"

CLASSES = ["fire", "garbage", "waterlogging", "pothole", "manhole", "normal"]
IMG_EXTS = {".jpg", ".jpeg", ".png", ".webp"}


def collect_images(folder: Path, require_nonempty_label_dir: Path = None, required_class_id: int = None):
    if not folder.exists():
        return []
    files = []
    for p in folder.iterdir():
        if p.is_file() and p.suffix.lower() in IMG_EXTS:
            if require_nonempty_label_dir is not None:
                lbl = require_nonempty_label_dir / f"{p.stem}.txt"
                if not lbl.exists() or lbl.stat().st_size == 0:
                    continue
                if required_class_id is not None:
                    cls_ids = {
                        int(line.split()[0])
                        for line in lbl.read_text(encoding="utf-8", errors="ignore").splitlines()
                        if line.strip()
                    }
                    if required_class_id not in cls_ids:
                        continue
            files.append(p)
    return files


def collect_open_manhole_samples(img_dir: Path, lbl_dir: Path, crop_out_dir: Path, max_rf_per_base: int = 3):
    """Collect open_manhole images plus context crops around open_manhole boxes so unified_cls learns manhole features rather than street background."""
    import cv2
    if not img_dir.exists() or not lbl_dir.exists():
        return []
    crop_out_dir.mkdir(parents=True, exist_ok=True)
    selected = []
    rf_counts = {}
    for p in sorted(img_dir.iterdir()):
        if not (p.is_file() and p.suffix.lower() in IMG_EXTS):
            continue
        lbl = lbl_dir / f"{p.stem}.txt"
        if not lbl.exists() or lbl.stat().st_size == 0:
            continue
        open_boxes = []
        for line in lbl.read_text(encoding="utf-8", errors="ignore").splitlines():
            parts = line.strip().split()
            if len(parts) >= 5 and int(parts[0]) == 1:
                open_boxes.append([float(x) for x in parts[1:5]])
        if not open_boxes:
            continue
        # Cap repeated Roboflow augmentations per base photo
        if p.name.startswith("rf_om_"):
            base_idx = p.stem
            # Group by original Roboflow split or stem prefix every ~12 variants
            group_key = p.stem.rsplit("_", 1)[0]
            # Use parent crop plus cap full-frame repeats
            rf_counts[group_key] = rf_counts.get(group_key, 0) + 1
            if rf_counts[group_key] <= 90:
                selected.append(p)
        else:
            selected.append(p)

        # Create tight context crop around the open_manhole box
        img = cv2.imread(str(p))
        if img is not None:
            ih, iw = img.shape[:2]
            cx, cy, bw, bh = open_boxes[0]
            pad = 1.6
            x1 = max(0, int((cx - bw * pad / 2) * iw))
            y1 = max(0, int((cy - bh * pad / 2) * ih))
            x2 = min(iw, int((cx + bw * pad / 2) * iw))
            y2 = min(ih, int((cy + bh * pad / 2) * ih))
            if (x2 - x1) >= 48 and (y2 - y1) >= 48:
                crop_path = crop_out_dir / f"crop_{p.stem}.jpg"
                cv2.imwrite(str(crop_path), img[y1:y2, x1:x2])
                selected.append(crop_path)
    return selected


def copy_sample(files, dest: Path, max_count: int, seed: int = 42):
    dest.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)
    items = list(files)
    rng.shuffle(items)
    items = items[:max_count]
    for idx, src in enumerate(items):
        dst = dest / f"{idx:04d}_{src.name}"
        if not dst.exists():
            shutil.copy2(src, dst)
    return len(items)


def build_unified_dataset():
    if UNIFIED_DIR.exists():
        shutil.rmtree(UNIFIED_DIR)

    # 1. Fire (non-empty fire labels)
    fire_train = collect_images(DS_DIR / "fire_detection" / "train" / "images", DS_DIR / "fire_detection" / "train" / "labels")
    fire_val = collect_images(DS_DIR / "fire_detection" / "valid" / "images", DS_DIR / "fire_detection" / "valid" / "labels")

    # 2. Garbage (merged garbage + sanitation)
    gb_train = collect_images(DS_DIR / "garbage" / "images" / "train") + collect_images(DS_DIR / "sanitation" / "images" / "train")
    gb_val = collect_images(DS_DIR / "garbage" / "images" / "val") + collect_images(DS_DIR / "sanitation" / "images" / "val")

    # 3. Waterlogging
    wl_train = collect_images(DS_DIR / "waterlogging" / "train" / "flooding")
    wl_val = collect_images(DS_DIR / "waterlogging" / "val" / "flooding")

    # 4. Pothole
    ph_train = collect_images(DS_DIR / "pothole" / "train" / "Pothole")
    ph_val = collect_images(DS_DIR / "pothole" / "val" / "Pothole")

    # 5. Manhole (focused open_manhole full-frames + tight context crops)
    crop_cache = DS_DIR / "manhole_detection" / "_open_crops"
    if crop_cache.exists():
        shutil.rmtree(crop_cache)
    mh_train = collect_open_manhole_samples(
        DS_DIR / "manhole_detection" / "images" / "train",
        DS_DIR / "manhole_detection" / "labels" / "train",
        crop_cache / "train",
    )
    mh_val = collect_open_manhole_samples(
        DS_DIR / "manhole_detection" / "images" / "val",
        DS_DIR / "manhole_detection" / "labels" / "val",
        crop_cache / "val",
    ) + collect_open_manhole_samples(
        DS_DIR / "manhole_detection" / "images" / "test",
        DS_DIR / "manhole_detection" / "labels" / "test",
        crop_cache / "test",
    )

    # 6. Normal / Dry Street (waterlogging normal + pothole Plain + manhole hard-negatives)
    hn_train = [p for p in collect_images(DS_DIR / "manhole_detection" / "images" / "train") if p.name.startswith("hardneg_")]
    hn_val = [p for p in collect_images(DS_DIR / "manhole_detection" / "images" / "val") if p.name.startswith("hardneg_")]
    nm_train = collect_images(DS_DIR / "waterlogging" / "train" / "normal") + collect_images(DS_DIR / "pothole" / "train" / "Plain") + hn_train
    nm_val = collect_images(DS_DIR / "waterlogging" / "val" / "normal") + collect_images(DS_DIR / "pothole" / "val" / "Plain") + hn_val

    splits = {
        "train": {
            "fire": (fire_train, 320),
            "garbage": (gb_train, 320),
            "waterlogging": (wl_train, 320),
            "pothole": (ph_train, 320),
            "manhole": (mh_train, 320),
            "normal": (nm_train, 360),
        },
        "val": {
            "fire": (fire_val, 65),
            "garbage": (gb_val, 65),
            "waterlogging": (wl_val, 65),
            "pothole": (ph_val, 65),
            "manhole": (mh_val, 65),
            "normal": (nm_val, 75),
        },
    }

    print("=== Building Unified Multi-Class Dataset ===")
    for split_name, cls_map in splits.items():
        for cls_name, (files, cap) in cls_map.items():
            copied = copy_sample(files, UNIFIED_DIR / split_name / cls_name, cap)
            print(f"  {split_name}/{cls_name}: {copied} images (pool: {len(files)})")


def train():
    import argparse
    import torch
    from datetime import datetime

    parser = argparse.ArgumentParser(description="Train unified 6-class YOLOv8 arbiter classifier.")
    parser.add_argument("--size", default="s" if torch.cuda.is_available() else "n", choices=["n", "s", "m"])
    parser.add_argument("--epochs", type=int, default=40 if torch.cuda.is_available() else 8)
    parser.add_argument("--patience", type=int, default=15)
    parser.add_argument("--device", default="0" if torch.cuda.is_available() else "cpu")
    args = parser.parse_args()

    build_unified_dataset()
    print(f"\n=== Training Unified 6-Class YOLOv8 Classifier ({args.size}-cls, {args.epochs}ep, dev={args.device}) ===")
    base_cls = WEIGHTS_DIR / f"yolov8{args.size}-cls.pt"
    model = YOLO(str(base_cls) if base_cls.exists() else f"yolov8{args.size}-cls.pt")

    results = model.train(
        data=str(UNIFIED_DIR),
        epochs=args.epochs,
        imgsz=224,
        batch=32 if args.device != "cpu" else 16,
        patience=args.patience,
        device=args.device,
        workers=2 if args.device != "cpu" else 0,
        hsv_h=0.015,
        hsv_s=0.4,
        hsv_v=0.4,
        fliplr=0.5,
        scale=0.3,
        erasing=0.2,
        project=str(BASE_DIR / "runs" / "classify"),
        name="unified_civic",
        exist_ok=True,
        verbose=True,
    )

    best_pt = Path(results.save_dir) / "weights" / "best.pt"
    target_pt = WEIGHTS_DIR / "unified_civic_best.pt"
    if best_pt.exists():
        if target_pt.exists():
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            shutil.copy2(target_pt, WEIGHTS_DIR / f"unified_civic_best.backup_{stamp}.pt")
        shutil.copy2(best_pt, target_pt)
        print(f"\n[SUCCESS] Saved unified multi-class weights to: {target_pt}")
    else:
        print(f"\n[ERROR] Expected best.pt not found at {best_pt}")


if __name__ == "__main__":
    train()
