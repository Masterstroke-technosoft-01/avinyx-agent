import argparse
import os
import shutil
from datetime import datetime
from pathlib import Path

os.environ["YOLO_CONFIG_DIR"] = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".ultralytics"))
os.makedirs(os.environ["YOLO_CONFIG_DIR"], exist_ok=True)

import torch
import ultralytics.utils.git as ugit
ugit.GitRepo.is_repo = property(lambda self: False)
ugit.GitRepo.branch = property(lambda self: None)
ugit.GitRepo.commit = property(lambda self: None)
ugit.GitRepo.origin = property(lambda self: None)

from ultralytics import YOLO

BASE_DIR = Path(__file__).resolve().parent.parent
DS_DIR = BASE_DIR / "datasets"
WEIGHTS_DIR = BASE_DIR / "app" / "models" / "weights"


def resolve_device(requested: str) -> str:
    if requested != "auto":
        return requested
    return "0" if torch.cuda.is_available() else "cpu"


def backup_existing_weight(target_name: str):
    target_path = WEIGHTS_DIR / target_name
    if target_path.exists():
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_path = WEIGHTS_DIR / f"{target_path.stem}.backup_{stamp}.pt"
        shutil.copy2(target_path, backup_path)
        print(f"[BACKUP] Saved {target_name} -> {backup_path.name}")


def train_detector(
    name: str,
    data_yaml: Path,
    target_name: str,
    epochs: int,
    imgsz: int,
    model_size: str,
    device: str,
    patience: int,
):
    print(f"\n================ RETRAINING {name.upper()} DETECTOR ({model_size}, {imgsz}px, {epochs}ep, dev={device}) ================")
    base_weight = WEIGHTS_DIR / f"yolov8{model_size}.pt"
    model = YOLO(str(base_weight) if base_weight.exists() else f"yolov8{model_size}.pt")
    res = model.train(
        data=str(data_yaml),
        epochs=epochs,
        imgsz=imgsz,
        batch=16 if device != "cpu" else 8,
        patience=patience,
        device=device,
        workers=2 if device != "cpu" else 0,
        hsv_h=0.015,
        hsv_s=0.7,
        hsv_v=0.4,
        fliplr=0.5,
        mosaic=1.0,
        project=str(BASE_DIR / "runs" / "detect"),
        name=f"{name}_retrained",
        exist_ok=True,
        verbose=True,
    )
    best_pt = Path(res.save_dir) / "weights" / "best.pt"
    if best_pt.exists():
        backup_existing_weight(target_name)
        shutil.copy2(best_pt, WEIGHTS_DIR / target_name)
        print(f"[SUCCESS] Saved {target_name}")


def train_classifier(
    name: str,
    data_dir: Path,
    target_name: str,
    epochs: int,
    model_size: str,
    device: str,
    patience: int,
):
    print(f"\n================ RETRAINING {name.upper()} CLASSIFIER ({model_size}-cls, {epochs}ep, dev={device}) ================")
    base_weight = WEIGHTS_DIR / f"yolov8{model_size}-cls.pt"
    model = YOLO(str(base_weight) if base_weight.exists() else f"yolov8{model_size}-cls.pt")
    res = model.train(
        data=str(data_dir),
        epochs=epochs,
        imgsz=224,
        batch=32 if device != "cpu" else 16,
        patience=patience,
        device=device,
        workers=2 if device != "cpu" else 0,
        hsv_h=0.015,
        hsv_s=0.4,
        hsv_v=0.4,
        fliplr=0.5,
        scale=0.3,
        erasing=0.2,
        project=str(BASE_DIR / "runs" / "classify"),
        name=f"{name}_retrained",
        exist_ok=True,
        verbose=True,
    )
    best_pt = Path(res.save_dir) / "weights" / "best.pt"
    if best_pt.exists():
        backup_existing_weight(target_name)
        shutil.copy2(best_pt, WEIGHTS_DIR / target_name)
        print(f"[SUCCESS] Saved {target_name}")


def main():
    parser = argparse.ArgumentParser(description="Retrain local YOLOv8 specialist detectors and classifiers.")
    parser.add_argument("mode", nargs="?", default="all", choices=["all", "detectors", "classifiers", "fire", "garbage", "manhole", "waterlogging", "pothole"])
    parser.add_argument("--size", default="s" if torch.cuda.is_available() else "n", choices=["n", "s", "m"])
    parser.add_argument("--epochs", type=int, default=80 if torch.cuda.is_available() else 10)
    parser.add_argument("--imgsz", type=int, default=640 if torch.cuda.is_available() else 416)
    parser.add_argument("--patience", type=int, default=20)
    parser.add_argument("--device", default="auto")
    args = parser.parse_args()

    device = resolve_device(args.device)
    detectors = {
        "fire": (DS_DIR / "fire_detection" / "data.yaml", "fire_best.pt"),
        "garbage": (DS_DIR / "garbage" / "garbage.yaml", "garbage_best.pt"),
        "manhole": (DS_DIR / "manhole_detection" / "manhole.yaml", "manhole_best.pt"),
    }
    classifiers = {
        "waterlogging": (DS_DIR / "waterlogging", "waterlogging_best.pt"),
        "pothole": (DS_DIR / "pothole", "pothole_best.pt"),
    }

    if args.mode in ("all", "detectors"):
        for name, (yaml_path, target) in detectors.items():
            train_detector(name, yaml_path, target, args.epochs, args.imgsz, args.size, device, args.patience)
    elif args.mode in detectors:
        yaml_path, target = detectors[args.mode]
        train_detector(args.mode, yaml_path, target, args.epochs, args.imgsz, args.size, device, args.patience)

    cls_epochs = min(args.epochs, 50) if device != "cpu" else min(args.epochs, 8)
    if args.mode in ("all", "classifiers"):
        for name, (data_dir, target) in classifiers.items():
            train_classifier(name, data_dir, target, cls_epochs, args.size, device, args.patience)
    elif args.mode in classifiers:
        data_dir, target = classifiers[args.mode]
        train_classifier(args.mode, data_dir, target, cls_epochs, args.size, device, args.patience)

    print("\nRetraining step completed successfully!")


if __name__ == "__main__":
    main()
