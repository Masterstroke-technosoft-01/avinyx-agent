import os
import shutil
from pathlib import Path

os.environ["YOLO_CONFIG_DIR"] = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".ultralytics"))
os.makedirs(os.environ["YOLO_CONFIG_DIR"], exist_ok=True)

import ultralytics.utils.git as ugit
ugit.GitRepo.is_repo = property(lambda self: False)
ugit.GitRepo.branch = property(lambda self: None)
ugit.GitRepo.commit = property(lambda self: None)
ugit.GitRepo.origin = property(lambda self: None)

from ultralytics import YOLO

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_YAML = BASE_DIR / "datasets" / "fire_detection" / "data.yaml"
BASE_YOLO = BASE_DIR / "app" / "models" / "weights" / "yolov8n.pt"
TARGET_WEIGHTS = BASE_DIR / "app" / "models" / "weights" / "fire_best.pt"


def main():
    print(f"Starting Fire Detection retraining on {DATA_YAML}...")
    model = YOLO(str(BASE_YOLO))

    results = model.train(
        data=str(DATA_YAML),
        epochs=8,
        imgsz=416,
        batch=16,
        device="cpu",
        workers=0,
        hsv_h=0.015,
        hsv_s=0.4,
        hsv_v=0.4,
        fliplr=0.5,
        mosaic=1.0,
        project=str(BASE_DIR / "runs" / "detect"),
        name="fire_retrained",
        exist_ok=True,
        verbose=True,
    )

    best_pt = Path(results.save_dir) / "weights" / "best.pt"
    if best_pt.exists():
        shutil.copy2(best_pt, TARGET_WEIGHTS)
        print(f"\n[SUCCESS] Updated fire_best.pt at: {TARGET_WEIGHTS}")
    else:
        print(f"\n[ERROR] best.pt not found at {best_pt}")


if __name__ == "__main__":
    main()
