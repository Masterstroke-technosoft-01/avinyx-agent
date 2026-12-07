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
TEST_DIR = BASE_DIR / "datasets" / "unified_civic" / "test"
IMG_EXTS = {".jpg", ".jpeg", ".png", ".webp"}


def evaluate(weights_path: str, label: str):
    print(f"\n=== Evaluating {label}: {weights_path} ===")
    model = YOLO(weights_path)
    classes = sorted([d.name for d in TEST_DIR.iterdir() if d.is_dir() and any(d.iterdir())])

    y_true = []
    y_pred = []
    normal_fp = 0
    normal_total = 0
    normal_fp_examples = []

    for cls_name in classes:
        cls_dir = TEST_DIR / cls_name
        imgs = [p for p in cls_dir.iterdir() if p.is_file() and p.suffix.lower() in IMG_EXTS]
        for img_p in imgs:
            res = model(str(img_p), imgsz=224, verbose=False)
            top_idx = int(res[0].probs.top1)
            pred_cls = res[0].names[top_idx]
            conf = float(res[0].probs.top1conf)
            y_true.append(cls_name)
            y_pred.append(pred_cls)
            if cls_name == "normal":
                normal_total += 1
                if pred_cls != "normal":
                    normal_fp += 1
                    normal_fp_examples.append((img_p.name, pred_cls, round(conf, 3)))

    total = len(y_true)
    correct = sum(1 for t, p in zip(y_true, y_pred) if t == p)
    fpr = (normal_fp / normal_total) if normal_total > 0 else 0.0
    print(f"  Test Overall Accuracy: {correct}/{total} ({(correct / max(1, total)) * 100:.2f}%)")
    print(f"  Normal-Road False-Positive Rate: {normal_fp}/{normal_total} ({fpr * 100:.1f}%)")
    if normal_fp_examples:
        print(f"  Sample Normal Misclassifications: {normal_fp_examples[:8]}")

    for c in classes:
        tp = sum(1 for t, p in zip(y_true, y_pred) if t == c and p == c)
        sup = sum(1 for t in y_true if t == c)
        print(f"    {c:14s}: {tp}/{sup} ({(tp / max(1, sup)) * 100:.1f}%)")


if __name__ == "__main__":
    w = sys.argv[1] if len(sys.argv) > 1 else str(BASE_DIR / "app" / "models" / "weights" / "unified_civic_best.backup.pt")
    lbl = sys.argv[2] if len(sys.argv) > 2 else "BASELINE"
    evaluate(w, lbl)
