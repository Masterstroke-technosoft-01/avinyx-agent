"""
Civic System AI - Pothole Detection Model Training Pipeline
Fine-tunes YOLOv8-cls on the extracted Pothole Dataset (Pothole vs Plain).
Exports fine-tuned classifier to app/models/weights/pothole_best.pt.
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

logging.basicConfig(level=logging.INFO, format="%(asctime)s - [POTHOLE_TRAIN] - %(message)s")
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

def train_pothole_model(
    epochs: int = 3,
    batch: int = 16,
    imgsz: int = 224,
    device: str = "cpu"
):
    from ultralytics import YOLO
    import torch

    weights_dir = os.path.join(PROJECT_ROOT, "app", "models", "weights")
    os.makedirs(weights_dir, exist_ok=True)

    base_weights = os.path.join(weights_dir, "yolov8n-cls.pt")
    if not os.path.exists(base_weights):
        base_weights = "yolov8n-cls.pt"

    data_dir = os.path.join(PROJECT_ROOT, "datasets", "pothole")
    if not os.path.exists(data_dir):
        raise FileNotFoundError(f"Pothole dataset not found at: {data_dir}")

    logger.info(f"Loading Classification Base Weights: {base_weights}")
    model = YOLO(base_weights)

    actual_device = 0 if (torch.cuda.is_available() and device != "cpu") else "cpu"
    logger.info(f"Execution Device: {actual_device}")
    logger.info(f"Training Parameters: Epochs={epochs}, BatchSize={batch}, ImgSize={imgsz}")

    # Launch Training
    results = model.train(
        data=data_dir,
        epochs=epochs,
        batch=batch,
        imgsz=imgsz,
        device=actual_device,
        project=os.path.join(PROJECT_ROOT, "runs", "classify"),
        name="pothole_model",
        workers=0,
        plots=False,
        exist_ok=True
    )

    # Export best weights
    best_weights_path = os.path.join(PROJECT_ROOT, "runs", "classify", "pothole_model", "weights", "best.pt")
    target_weights_path = os.path.join(weights_dir, "pothole_best.pt")

    if os.path.exists(best_weights_path):
        shutil.copy(best_weights_path, target_weights_path)
        logger.info(f"Successfully exported fine-tuned pothole weights to: {target_weights_path}")
    else:
        last_weights_path = os.path.join(PROJECT_ROOT, "runs", "classify", "pothole_model", "weights", "last.pt")
        if os.path.exists(last_weights_path):
            shutil.copy(last_weights_path, target_weights_path)
            logger.info(f"Exported last weights to: {target_weights_path}")

    return target_weights_path

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--epochs", type=int, default=3, help="Training epochs")
    parser.add_argument("--batch", type=int, default=16, help="Batch size")
    parser.add_argument("--imgsz", type=int, default=224, help="Image size")
    parser.add_argument("--device", type=str, default="cpu", help="Device (cpu or 0)")
    args = parser.parse_args()

    train_pothole_model(
        epochs=args.epochs,
        batch=args.batch,
        imgsz=args.imgsz,
        device=args.device
    )
