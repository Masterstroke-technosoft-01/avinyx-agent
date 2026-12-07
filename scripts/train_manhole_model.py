"""
Civic System AI - Manhole Detection Training Pipeline
Fine-tunes YOLOv8 for real-time manhole cover and open cavity detection.
Exports optimized model to app/models/weights/manhole_best.pt.
"""

import os
import sys
import argparse
import logging
import shutil

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.append(PROJECT_ROOT)

os.environ["YOLO_CONFIG_DIR"] = os.path.join(PROJECT_ROOT, ".ultralytics")
os.environ["MPLCONFIGDIR"] = os.path.join(PROJECT_ROOT, ".matplotlib")
os.makedirs(os.environ["YOLO_CONFIG_DIR"], exist_ok=True)
os.makedirs(os.environ["MPLCONFIGDIR"], exist_ok=True)

logging.basicConfig(level=logging.INFO, format="%(asctime)s - [MANHOLE_TRAIN] - %(message)s")
logger = logging.getLogger(__name__)

# Neutralize GitRepo permission issues on Windows
try:
    import ultralytics.utils
    from ultralytics.utils import git
    class SafeGitRepo:
        root = None
        gitdir = None
        refdir = None
        head = None
        branch = None
        commit = None
        message = None
        origin = None
        is_repo = False
    ultralytics.utils.GIT = SafeGitRepo()
    git.GitRepo = SafeGitRepo
    ultralytics.utils.GitRepo = SafeGitRepo
except Exception:
    pass

def train_manhole_model(
    epochs: int = 3,
    batch: int = 8,
    imgsz: int = 480,
    device: str = "cpu"
):
    from ultralytics import YOLO
    import torch

    weights_dir = os.path.join(PROJECT_ROOT, "app", "models", "weights")
    os.makedirs(weights_dir, exist_ok=True)

    base_weights = os.path.join(weights_dir, "yolov8n.pt")
    if not os.path.exists(base_weights):
        base_weights = "yolov8n.pt"

    dataset_yaml = os.path.join(PROJECT_ROOT, "datasets", "manhole_detection", "manhole.yaml")
    if not os.path.exists(dataset_yaml):
        raise FileNotFoundError(f"Manhole dataset YAML not found at: {dataset_yaml}")

    logger.info(f"Loading Base Weights: {base_weights}")
    model = YOLO(base_weights)

    actual_device = 0 if (torch.cuda.is_available() and device != "cpu") else "cpu"
    logger.info(f"Execution Device: {actual_device}")
    logger.info(f"Training Parameters: Epochs={epochs}, BatchSize={batch}, ImgSize={imgsz}")

    results = model.train(
        data=dataset_yaml,
        epochs=epochs,
        batch=batch,
        imgsz=imgsz,
        device=actual_device,
        project=os.path.join(PROJECT_ROOT, "runs", "train"),
        name="manhole_detection_model",
        workers=0,
        plots=False,
        exist_ok=True
    )

    best_weights = os.path.join(PROJECT_ROOT, "runs", "train", "manhole_detection_model", "weights", "best.pt")
    last_weights = os.path.join(PROJECT_ROOT, "runs", "train", "manhole_detection_model", "weights", "last.pt")

    target_weights = best_weights if os.path.exists(best_weights) else last_weights

    if os.path.exists(target_weights):
        dest_manhole = os.path.join(weights_dir, "manhole_best.pt")
        shutil.copy2(target_weights, dest_manhole)
        logger.info(f"Successfully exported fine-tuned manhole model to: {dest_manhole}")
    else:
        logger.warning(f"Could not locate output weights at {best_weights}")

    return results

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Train Manhole Detection Model")
    parser.add_argument("--epochs", type=int, default=3, help="Number of training epochs")
    parser.add_argument("--batch", type=int, default=8, help="Batch size")
    parser.add_argument("--imgsz", type=int, default=480, help="Image resolution")
    parser.add_argument("--device", type=str, default="cpu", help="Device (cpu or 0)")
    args = parser.parse_args()

    train_manhole_model(
        epochs=args.epochs,
        batch=args.batch,
        imgsz=args.imgsz,
        device=args.device
    )
