"""
Civic System AI - Expanded Garbage Dataset Merger & Trainer
Merges datasets/garbage_roboflow.zip (1 unique sample per base in train, full val/test,
remapping classes 0..4 -> 0: garbage) + datasets/sanitation into datasets/garbage
with SHA-256 deduplication and backups, then trains garbage_best.pt.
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

DS_DIR = PROJECT_ROOT / "datasets" / "garbage"
SAN_DIR = PROJECT_ROOT / "datasets" / "sanitation"
ZIP_PATH = PROJECT_ROOT / "datasets" / "garbage_roboflow.zip"
WEIGHTS_DIR = PROJECT_ROOT / "app" / "models" / "weights"


def backup_existing():
    ds_backup = PROJECT_ROOT / "datasets" / "garbage_backup_pre_rf"
    if not ds_backup.exists():
        shutil.copytree(DS_DIR, ds_backup)
        print(f"Backed up dataset to: {ds_backup}")

    gb_weights = WEIGHTS_DIR / "garbage_best.pt"
    gb_backup = WEIGHTS_DIR / "garbage_best.backup_pre_rf.pt"
    if gb_weights.exists() and not gb_backup.exists():
        shutil.copy2(gb_weights, gb_backup)
        print(f"Backed up weights to: {gb_backup}")


def merge_datasets():
    backup_existing()
    for sub in ("images/train", "images/val", "images/test", "labels/train", "labels/val", "labels/test"):
        (DS_DIR / sub).mkdir(parents=True, exist_ok=True)

    existing_hashes = {
        hashlib.sha256(p.read_bytes()).hexdigest()
        for p in (DS_DIR / "images").rglob("*")
        if p.is_file()
    }

    if ZIP_PATH.exists():
        rng = random.Random(42)
        with zipfile.ZipFile(ZIP_PATH) as z:
            names = set(z.namelist())
            for zip_sp, target_sp, one_per_base in [
                ("train", "train", True),
                ("valid", "val", False),
                ("test", "test", False),
            ]:
                imgs = sorted(n for n in names if n.startswith(f"{zip_sp}/images/") and not n.endswith("/"))
                if one_per_base:
                    by_base = {}
                    for img_p in imgs:
                        base_key = Path(img_p).name.split(".rf.")[0]
                        by_base.setdefault(base_key, []).append(img_p)
                    selected = []
                    for _, items in sorted(by_base.items()):
                        items_copy = list(items)
                        rng.shuffle(items_copy)
                        selected.append(items_copy[0])
                else:
                    selected = imgs

                added = skipped_dup = skipped_empty = 0
                for idx, img_p in enumerate(selected):
                    raw = z.read(img_p)
                    h = hashlib.sha256(raw).hexdigest()
                    if h in existing_hashes:
                        skipped_dup += 1
                        continue
                    lbl_p = f"{zip_sp}/labels/{Path(img_p).stem}.txt"
                    if lbl_p not in names:
                        continue
                    remapped = []
                    for line in z.read(lbl_p).decode("utf-8", "ignore").splitlines():
                        parts = line.strip().split()
                        if len(parts) >= 5:
                            remapped.append(" ".join(["0"] + parts[1:5]))
                    if not remapped:
                        skipped_empty += 1
                        continue
                    existing_hashes.add(h)
                    ext = Path(img_p).suffix.lower() or ".jpg"
                    stem = f"rf_gb_{target_sp}_{idx:04d}"
                    (DS_DIR / "images" / target_sp / f"{stem}{ext}").write_bytes(raw)
                    (DS_DIR / "labels" / target_sp / f"{stem}.txt").write_text("\n".join(remapped) + "\n", encoding="utf-8")
                    added += 1
                print(f"ZIP {zip_sp} -> {target_sp}: added={added}, skipped_dup={skipped_dup}, skipped_empty={skipped_empty}")

    # Merge datasets/sanitation (train, val)
    for sp in ("train", "val"):
        img_dir = SAN_DIR / "images" / sp
        lbl_dir = SAN_DIR / "labels" / sp
        if not img_dir.exists():
            continue
        san_added = 0
        for img_p in sorted(img_dir.iterdir()):
            if not img_p.is_file():
                continue
            h = hashlib.sha256(img_p.read_bytes()).hexdigest()
            lbl_p = lbl_dir / f"{img_p.stem}.txt"
            if h in existing_hashes or not lbl_p.exists():
                continue
            existing_hashes.add(h)
            stem = f"san_{img_p.stem}"
            shutil.copy2(img_p, DS_DIR / "images" / sp / f"{stem}{img_p.suffix}")
            shutil.copy2(lbl_p, DS_DIR / "labels" / sp / f"{stem}.txt")
            san_added += 1
        print(f"Sanitation {sp}: added={san_added}")

    for sp in ("train", "val", "test"):
        lbls = list((DS_DIR / "labels" / sp).glob("*.txt"))
        neg = sum(1 for f in lbls if not f.read_text(encoding="utf-8", errors="ignore").strip())
        pos = len(lbls) - neg
        print(f"Final garbage {sp}: total={len(lbls)} | positive={pos} | negative_empty={neg}")


def train(epochs: int = 10, imgsz: int = 416, batch: int = 16):
    import ultralytics.utils.git as ugit
    ugit.GitRepo.is_repo = property(lambda self: False)
    ugit.GitRepo.branch = property(lambda self: None)
    ugit.GitRepo.commit = property(lambda self: None)
    ugit.GitRepo.origin = property(lambda self: None)
    from ultralytics import YOLO

    model = YOLO(str(WEIGHTS_DIR / "yolov8n.pt"))
    res = model.train(
        data=str(DS_DIR / "garbage.yaml"),
        epochs=epochs,
        imgsz=imgsz,
        batch=batch,
        device="cpu",
        workers=0,
        hsv_h=0.015,
        hsv_s=0.4,
        hsv_v=0.4,
        fliplr=0.5,
        mosaic=1.0,
        project=str(PROJECT_ROOT / "runs" / "detect"),
        name="garbage_expanded",
        exist_ok=True,
        plots=False,
    )
    best_pt = Path(res.save_dir) / "weights" / "best.pt"
    if best_pt.exists():
        shutil.copy2(best_pt, WEIGHTS_DIR / "garbage_best.pt")
        print(f"[SUCCESS] Saved expanded weights to: {WEIGHTS_DIR / 'garbage_best.pt'}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--merge-only", action="store_true")
    parser.add_argument("--epochs", type=int, default=10)
    parser.add_argument("--imgsz", type=int, default=416)
    parser.add_argument("--batch", type=int, default=16)
    args = parser.parse_args()
    merge_datasets()
    if not args.merge_only:
        train(epochs=args.epochs, imgsz=args.imgsz, batch=args.batch)
