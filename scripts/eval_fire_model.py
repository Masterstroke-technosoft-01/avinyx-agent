import os
import sys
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
TEST_IMGS = BASE_DIR / "datasets" / "fire_detection" / "test" / "images"
TEST_LBLS = BASE_DIR / "datasets" / "fire_detection" / "test" / "labels"


def evaluate_model(weights_path: str, label: str):
    print(f"\n=== Evaluating {label}: {weights_path} ===")
    model = YOLO(weights_path)

    # 1. Official YOLO validation on test split
    val_res = model.val(data=str(DATA_YAML), split="test", imgsz=416, device="cpu", verbose=False)
    mp = float(val_res.box.mp)
    mr = float(val_res.box.mr)
    map50 = float(val_res.box.map50)
    map50_95 = float(val_res.box.map)
    print(f"  Precision:  {mp:.4f}")
    print(f"  Recall:     {mr:.4f}")
    print(f"  mAP50:      {map50:.4f}")
    print(f"  mAP50-95:   {map50_95:.4f}")

    # 2. Hard-Negative False Positive Rate at conf=0.35 (fire_agent threshold)
    neg_imgs = []
    for lbl in TEST_LBLS.iterdir():
        if lbl.is_file() and lbl.stat().st_size == 0:
            for ext in (".jpg", ".jpeg", ".png", ".webp"):
                cand = TEST_IMGS / f"{lbl.stem}{ext}"
                if cand.exists():
                    neg_imgs.append(cand)
                    break

    fp_count = 0
    fp_samples = []
    for img_p in neg_imgs:
        res = model(str(img_p), conf=0.35, imgsz=416, verbose=False)
        if res and len(res[0].boxes) > 0:
            fp_count += 1
            max_c = float(res[0].boxes.conf.max())
            fp_samples.append((img_p.name, round(max_c, 3)))

    fpr = (fp_count / len(neg_imgs)) if neg_imgs else 0.0
    print(f"  Negative Test Samples: {len(neg_imgs)}")
    print(f"  False Positives (@0.35): {fp_count}/{len(neg_imgs)} (FPR = {fpr * 100:.1f}%)")
    if fp_samples:
        print(f"  Sample False Positives: {fp_samples[:8]}")


if __name__ == "__main__":
    w = sys.argv[1] if len(sys.argv) > 1 else str(BASE_DIR / "app" / "models" / "weights" / "fire_best.backup.pt")
    lbl = sys.argv[2] if len(sys.argv) > 2 else "BASELINE"
    evaluate_model(w, lbl)
