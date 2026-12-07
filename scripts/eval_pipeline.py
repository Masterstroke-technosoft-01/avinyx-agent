import os
import sys
import time
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from app.services.orchestrator import orchestrator, get_unified_civic_model
from app.services.agents.sanitation_agent import get_garbage_model, get_yolov5_garbage_model
from app.services.agents.water_drainage_agent import get_waterlogging_model
from app.services.agents.road_safety_agent import get_pothole_model
from app.services.agents.fire_agent import get_fire_model

CLASSES = ["fire", "garbage", "waterlogging", "pothole", "manhole", "normal"]
IMG_EXTS = {".jpg", ".jpeg", ".png", ".webp"}


def map_result_to_class(res: dict) -> str:
    tags = set(res.get("tags", []))
    intent = res.get("intent", "")
    dept = res.get("department", "")

    if "active_fire_outbreak" in tags or dept == "Fire Department":
        return "fire"
    if "open_manhole_hazard" in tags or intent == "open_manhole_hazard":
        return "manhole"
    if "street_flooding" in tags or "waterlogging_risk" in tags or intent in ("water_drainage_issue", "pipeline_burst_drainage"):
        return "waterlogging"
    if "pothole_cavity_detected" in tags or intent == "road_hazard_pothole":
        return "pothole"
    if "waste_overflow" in tags or "garbage_litter" in tags or intent == "sanitation_waste_overflow" or dept == "Sanitation":
        return "garbage"
    return "normal"


def main():
    val_dir = BASE_DIR / "datasets" / "unified_civic" / "val"
    if not val_dir.exists():
        print(f"Validation directory not found: {val_dir}")
        return

    # Preload models once
    get_unified_civic_model()
    get_garbage_model()
    get_yolov5_garbage_model()
    get_waterlogging_model()
    get_pothole_model()
    get_fire_model()

    y_true = []
    y_pred = []
    t_start = time.perf_counter()

    for cls_name in CLASSES:
        cls_dir = val_dir / cls_name
        if not cls_dir.exists():
            continue
        imgs = [p for p in cls_dir.iterdir() if p.is_file() and p.suffix.lower() in IMG_EXTS]
        for img_path in imgs:
            res = orchestrator.dispatch_and_orchestrate(str(img_path))
            pred = map_result_to_class(res)
            y_true.append(cls_name)
            y_pred.append(pred)

    elapsed = time.perf_counter() - t_start
    total = len(y_true)
    correct = sum(1 for t, p in zip(y_true, y_pred) if t == p)
    print(f"\nEvaluated {total} validation images in {elapsed:.1f}s ({(elapsed / max(1, total)) * 1000:.1f} ms/img)")
    print(f"Overall Pipeline Accuracy: {correct}/{total} ({(correct / max(1, total)) * 100:.2f}%)\n")

    # Per-class metrics
    print(f"{'Class':14s} {'Precision':>10s} {'Recall':>10s} {'F1-Score':>10s} {'Support':>9s}")
    print("-" * 57)
    for c in CLASSES:
        tp = sum(1 for t, p in zip(y_true, y_pred) if t == c and p == c)
        fp = sum(1 for t, p in zip(y_true, y_pred) if t != c and p == c)
        fn = sum(1 for t, p in zip(y_true, y_pred) if t == c and p != c)
        sup = sum(1 for t in y_true if t == c)
        prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
        print(f"{c:14s} {prec:10.3f} {rec:10.3f} {f1:10.3f} {sup:9d}")

    # Confusion Matrix
    print("\nConfusion Matrix (rows = Actual, cols = Predicted):")
    header = f"{'Actual \\ Pred':14s} " + " ".join(f"{c[:8]:>8s}" for c in CLASSES)
    print(header)
    print("-" * len(header))
    for t_cls in CLASSES:
        row_counts = [sum(1 for t, p in zip(y_true, y_pred) if t == t_cls and p == p_cls) for p_cls in CLASSES]
        print(f"{t_cls:14s} " + " ".join(f"{cnt:8d}" for cnt in row_counts))


if __name__ == "__main__":
    main()
