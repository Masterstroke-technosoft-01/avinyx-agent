"""
Civic System AI - Garbage Detection Fine-Tuning Pipeline
Trains YOLOv8 on the merged garbage dataset (existing + Vishvas repo CCTV samples).
Exports best fine-tuned weights to app/models/weights/garbage_best.pt.
"""

import os
import sys
import shutil

# 1. Environment and configuration setups
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.append(PROJECT_ROOT)
os.environ["YOLO_CONFIG_DIR"] = os.path.join(PROJECT_ROOT, ".ultralytics")
os.environ["MPLCONFIGDIR"] = os.path.join(PROJECT_ROOT, ".matplotlib")
os.makedirs(os.environ["YOLO_CONFIG_DIR"], exist_ok=True)
os.makedirs(os.environ["MPLCONFIGDIR"], exist_ok=True)

# 2. Neutralize GitRepo permission issues in restricted parent directories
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

from ultralytics import YOLO

def main():
    data_yaml = os.path.join(PROJECT_ROOT, "datasets", "garbage", "garbage.yaml")
    weights_path = os.path.join(PROJECT_ROOT, "app", "models", "weights", "garbage_best.pt")
    base_model = weights_path if os.path.exists(weights_path) else "yolov8n.pt"
    
    print(f"Starting garbage model training on {data_yaml} with {base_model}...")
    model = YOLO(base_model)
    
    results = model.train(
        data=data_yaml,
        epochs=3,
        imgsz=640,
        batch=4,
        device="cpu",
        project=os.path.join(PROJECT_ROOT, "runs", "train"),
        name="garbage_model",
        workers=0,
        plots=False,
        exist_ok=True
    )
    
    # Copy best weights to app/models/weights/garbage_best.pt
    best_pt = os.path.join(PROJECT_ROOT, "runs", "train", "garbage_model", "weights", "best.pt")
    if os.path.exists(best_pt):
        shutil.copy(best_pt, weights_path)
        print(f"Successfully exported fine-tuned weights to: {weights_path}")
    else:
        last_pt = os.path.join(PROJECT_ROOT, "runs", "train", "garbage_model", "weights", "last.pt")
        if os.path.exists(last_pt):
            shutil.copy(last_pt, weights_path)
            print(f"Exported last weights to: {weights_path}")

if __name__ == "__main__":
    main()
