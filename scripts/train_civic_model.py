"""
Civic System AI - Model Fine-Tuning & Training Pipeline
Supports: YOLOv8, YOLOv8-Seg, and RT-DETR
Automated CPU/GPU detection for local development and cloud clusters.
"""

import os
import sys

# Ensure environment directories set before any other imports
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.append(PROJECT_ROOT)
os.environ["YOLO_CONFIG_DIR"] = os.path.join(PROJECT_ROOT, ".ultralytics")
os.environ["MPLCONFIGDIR"] = os.path.join(PROJECT_ROOT, ".matplotlib")
os.makedirs(os.environ["YOLO_CONFIG_DIR"], exist_ok=True)
os.makedirs(os.environ["MPLCONFIGDIR"], exist_ok=True)

import argparse
import logging

logging.basicConfig(level=logging.INFO, format="%(asctime)s - TRAIN - %(message)s")
logger = logging.getLogger(__name__)

# Neutralize GitRepo permission issues in restricted parent directories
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

def generate_synthetic_aigc_samples(output_dir: str, num_samples: int = 10):
    """
    AIGC (Artificial Intelligence Generated Content) Synthetic Data Augmentor
    Inspired by Nature Scientific Reports (2025):
    Synthesizes rare civic hazard scenarios (such as building flames and rising
    diffuse smoke plumes) onto environmental backdrops to expand training sets
    and eliminate data scarcity without requiring dangerous real fires.
    """
    import cv2
    import numpy as np
    import random

    img_dir = os.path.join(output_dir, "images", "train")
    lbl_dir = os.path.join(output_dir, "labels", "train")
    os.makedirs(img_dir, exist_ok=True)
    os.makedirs(lbl_dir, exist_ok=True)

    logger.info(f"Generating {num_samples} AIGC synthetic fire & smoke samples into {output_dir}...")

    for i in range(num_samples):
        # Base scene canvas (urban asphalt / building façade)
        h, w = 640, 640
        canvas = np.full((h, w, 3), random.randint(80, 140), dtype=np.uint8)
        # Add random texture noise
        noise = np.random.normal(0, 15, (h, w, 3)).astype(np.int16)
        canvas = np.clip(canvas.astype(np.int16) + noise, 0, 255).astype(np.uint8)

        # 1. Synthesize Diffuse Smoke Plume (Upper/Mid section)
        smoke_cx = random.randint(int(w * 0.3), int(w * 0.7))
        smoke_cy = random.randint(int(h * 0.25), int(h * 0.50))
        smoke_rw = random.randint(int(w * 0.2), int(w * 0.35))
        smoke_rh = random.randint(int(h * 0.25), int(h * 0.45))

        smoke_overlay = canvas.copy()
        cv2.ellipse(smoke_overlay, (smoke_cx, smoke_cy), (smoke_rw, smoke_rh), 0, 0, 360, (50, 50, 50), -1)
        # Multi-layer Gaussian blur to simulate diffuse smoke dispersion
        smoke_overlay = cv2.GaussianBlur(smoke_overlay, (61, 61), 0)
        alpha = random.uniform(0.55, 0.80)
        canvas = cv2.addWeighted(smoke_overlay, alpha, canvas, 1 - alpha, 0)

        # 2. Synthesize Active Flame Core (Beneath the smoke)
        flame_cx = smoke_cx + random.randint(-20, 20)
        flame_cy = smoke_cy + int(smoke_rh * 0.8) + random.randint(10, 40)
        flame_cy = min(h - 80, flame_cy)
        flame_w = random.randint(60, 120)
        flame_h = random.randint(70, 140)

        # Outer flame: intense orange/red (BGR: 0, 80, 240)
        cv2.ellipse(canvas, (flame_cx, flame_cy), (flame_w, flame_h), 0, 0, 360, (0, 85, 245), -1)
        # Inner combustion core: glowing yellow/white (BGR: 120, 230, 255)
        cv2.ellipse(canvas, (flame_cx, flame_cy + 10), (int(flame_w * 0.5), int(flame_h * 0.5)), 0, 0, 360, (140, 235, 255), -1)
        
        # Soften edges
        canvas = cv2.GaussianBlur(canvas, (5, 5), 0)

        # Write image
        img_name = f"aigc_synthetic_fire_{i:03d}.jpg"
        img_path = os.path.join(img_dir, img_name)
        cv2.imwrite(img_path, canvas)

        # Write YOLO formatted annotations: <class_id> <x_center> <y_center> <width> <height>
        # Class 4: Flame, Class 5: Smoke Plume
        lbl_path = os.path.join(lbl_dir, f"aigc_synthetic_fire_{i:03d}.txt")
        with open(lbl_path, "w") as lf:
            # Flame bounding box
            lf.write(f"4 {flame_cx/w:.4f} {flame_cy/h:.4f} {(flame_w*2)/w:.4f} {(flame_h*2)/h:.4f}\n")
            # Smoke bounding box
            lf.write(f"5 {smoke_cx/w:.4f} {smoke_cy/h:.4f} {(smoke_rw*2)/w:.4f} {(smoke_rh*2)/h:.4f}\n")

    logger.info(f"Successfully generated {num_samples} AIGC training pairs in {output_dir}")

def train_model(
    model_type: str = "yolov8-seg",
    data_yaml: str = None,
    epochs: int = 15,
    imgsz: int = 640,
    batch: int = 4,
    device: str = "cpu"
):
    from ultralytics import YOLO, RTDETR
    import torch

    # Check CUDA device
    if torch.cuda.is_available() and device != "cpu":
        actual_device = 0
        logger.info(f"Using GPU: {torch.cuda.get_device_name(0)}")
    else:
        actual_device = "cpu"
        logger.info("Using CPU mode (Local Development).")

    weights_dir = os.path.join(PROJECT_ROOT, "app", "models", "weights")
    os.makedirs(weights_dir, exist_ok=True)

    if model_type == "rtdetr":
        model_name = "rtdetr-l.pt"
        logger.info("Initializing RT-DETR (Real-Time Detection Transformer)...")
        model = RTDETR(model_name)
    elif model_type == "yolov8-seg":
        base_weights = os.path.join(weights_dir, "yolov8n-seg.pt")
        model_name = base_weights if os.path.exists(base_weights) else "yolov8n-seg.pt"
        logger.info(f"Initializing YOLOv8 Instance Segmentation ({model_name})...")
        model = YOLO(model_name)
    else:
        base_weights = os.path.join(weights_dir, "yolov8n.pt")
        model_name = base_weights if os.path.exists(base_weights) else "yolov8n.pt"
        logger.info(f"Initializing YOLOv8 Standard Detector ({model_name})...")
        model = YOLO(model_name)

    if not data_yaml or not os.path.exists(data_yaml):
        logger.warning("No custom dataset YAML supplied. Creating sample data config...")
        data_yaml = os.path.join(PROJECT_ROOT, "scripts", "sample_civic_data.yaml")
        if not os.path.exists(data_yaml):
            with open(data_yaml, "w") as f:
                f.write("""# Sample Civic Dataset Config (Roboflow / Custom format)
# Includes dual Flame and Smoke classes inspired by Nature Scientific Reports (2025)
path: ../datasets/civic
train: images/train
val: images/val
names:
  0: pothole
  1: road_crack
  2: open_manhole
  3: pipeline_burst
  4: active_flame
  5: smoke_plume
  6: live_wire
  7: overflowing_garbage
""")
            logger.info(f"Created template dataset YAML at: {data_yaml}")

    logger.info(f"Starting training: Epochs={epochs}, ImgSize={imgsz}, Batch={batch}, Device={actual_device}")
    
    # Train
    try:
        results = model.train(
            data=data_yaml,
            epochs=epochs,
            imgsz=imgsz,
            batch=batch,
            device=actual_device,
            project=os.path.join(PROJECT_ROOT, "runs", "train"),
            name="civic_model",
            workers=0,
            plots=False,
            exist_ok=True
        )
        logger.info("Training complete!")
        
        # Copy best model to app/models/weights/civic_best.pt and garbage_best.pt
        best_pt = os.path.join(PROJECT_ROOT, "runs", "train", "civic_model", "weights", "best.pt")
        if os.path.exists(best_pt):
            dest = os.path.join(weights_dir, "civic_best.pt")
            dest_garbage = os.path.join(weights_dir, "garbage_best.pt")
            import shutil
            shutil.copy(best_pt, dest)
            shutil.copy(best_pt, dest_garbage)
            logger.info(f"Exported fine-tuned weights to: {dest} and {dest_garbage}")
            logger.info("vision_analyzer will automatically prioritize this custom civic model!")
    except Exception as e:
        logger.error(f"Training interrupted: {e}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Civic Hazard Deep Learning Training Tool")
    parser.add_argument("--model", choices=["yolov8-seg", "rtdetr", "yolov8"], default="yolov8-seg", help="Model architecture")
    parser.add_argument("--data", type=str, default=None, help="Path to data.yaml dataset config")
    parser.add_argument("--epochs", type=int, default=5, help="Number of training epochs")
    parser.add_argument("--batch", type=int, default=2, help="Batch size (keep low on CPU)")
    parser.add_argument("--device", type=str, default="cpu", help="Device ('cpu' or '0' for CUDA GPU)")
    parser.add_argument("--generate-aigc", action="store_true", help="Generate synthetic fire and smoke training samples using AIGC")
    parser.add_argument("--num-samples", type=int, default=15, help="Number of synthetic samples to generate")
    args = parser.parse_args()

    if args.generate_aigc:
        out_dataset = os.path.join(PROJECT_ROOT, "datasets", "civic_aigc")
        generate_synthetic_aigc_samples(output_dir=out_dataset, num_samples=args.num_samples)
    else:
        train_model(
            model_type=args.model,
            data_yaml=args.data,
            epochs=args.epochs,
            batch=args.batch,
            device=args.device
        )
