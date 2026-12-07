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
DS_DIR = BASE_DIR / "datasets"
WEIGHTS_DIR = BASE_DIR / "app" / "models" / "weights"
IMG_EXTS = {".jpg", ".jpeg", ".png", ".webp"}


def eval_detector(name: str, weights_path: Path, data_yaml: Path, test_imgs: Path, test_lbls: Path, conf_thresh: float):
    print(f"\n--- {name} ({weights_path.name}) ---")
    model = YOLO(str(weights_path))
    val_res = model.val(data=str(data_yaml), split="test", imgsz=416, device="cpu", verbose=False)
    mp = float(val_res.box.mp)
    mr = float(val_res.box.mr)
    map50 = float(val_res.box.map50)
    map50_95 = float(val_res.box.map)

    # FPR on empty-label test images at deployment confidence threshold
    neg_imgs = []
    for lbl in test_lbls.iterdir():
        if lbl.is_file() and lbl.stat().st_size == 0:
            for ext in IMG_EXTS:
                cand = test_imgs / f"{lbl.stem}{ext}"
                if cand.exists():
                    neg_imgs.append(cand)
                    break

    fp_count = 0
    for img_p in neg_imgs:
        res = model(str(img_p), conf=conf_thresh, imgsz=416, verbose=False)
        if res and len(res[0].boxes) > 0:
            fp_count += 1

    fpr = (fp_count / len(neg_imgs)) if neg_imgs else 0.0
    print(f"  Precision={mp:.4f} | Recall={mr:.4f} | mAP50={map50:.4f} | mAP50-95={map50_95:.4f}")
    print(f"  Negative FPR (@{conf_thresh}): {fp_count}/{len(neg_imgs)} ({fpr * 100:.1f}%)")


def eval_classifier(name: str, weights_path: Path, test_dir: Path, pos_cls: str, neg_cls: str, conf_thresh: float):
    print(f"\n--- {name} ({weights_path.name}) ---")
    model = YOLO(str(weights_path))

    tp = fp = fn = tn = 0
    pos_files = [p for p in (test_dir / pos_cls).iterdir() if p.is_file() and p.suffix.lower() in IMG_EXTS]
    neg_files = [p for p in (test_dir / neg_cls).iterdir() if p.is_file() and p.suffix.lower() in IMG_EXTS]

    for p in pos_files:
        res = model(str(p), imgsz=224, verbose=False)
        pred = res[0].names[int(res[0].probs.top1)]
        conf = float(res[0].probs.top1conf)
        if pred == pos_cls and conf >= conf_thresh:
            tp += 1
        else:
            fn += 1

    for p in neg_files:
        res = model(str(p), imgsz=224, verbose=False)
        pred = res[0].names[int(res[0].probs.top1)]
        conf = float(res[0].probs.top1conf)
        if pred == pos_cls and conf >= conf_thresh:
            fp += 1
        else:
            tn += 1

    prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    acc = (tp + tn) / max(1, tp + tn + fp + fn)
    fpr = fp / max(1, fp + tn)
    print(f"  Accuracy={acc * 100:.2f}% | Precision={prec:.4f} | Recall={rec:.4f}")
    print(f"  Negative FPR (@{conf_thresh}): {fp}/{fp + tn} ({fpr * 100:.1f}%) [TP={tp}, FN={fn}, FP={fp}, TN={tn}]")


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "BASELINE"
    suffix = ".backup.pt" if mode == "BASELINE" else ".pt"
    print(f"================ {mode} EVALUATION ================")

    eval_detector(
        "Garbage Detector",
        WEIGHTS_DIR / f"garbage_best{suffix}",
        DS_DIR / "garbage" / "garbage.yaml",
        DS_DIR / "garbage" / "images" / "test",
        DS_DIR / "garbage" / "labels" / "test",
        conf_thresh=0.25,
    )
    eval_detector(
        "Manhole Detector",
        WEIGHTS_DIR / f"manhole_best{suffix}",
        DS_DIR / "manhole_detection" / "manhole.yaml",
        DS_DIR / "manhole_detection" / "images" / "test",
        DS_DIR / "manhole_detection" / "labels" / "test",
        conf_thresh=0.40,
    )
    eval_classifier(
        "Waterlogging Classifier",
        WEIGHTS_DIR / f"waterlogging_best{suffix}",
        DS_DIR / "waterlogging" / "test",
        pos_cls="flooding",
        neg_cls="normal",
        conf_thresh=0.85,
    )
    eval_classifier(
        "Pothole Classifier",
        WEIGHTS_DIR / f"pothole_best{suffix}",
        DS_DIR / "pothole" / "test",
        pos_cls="Pothole",
        neg_cls="Plain",
        conf_thresh=0.92,
    )


if __name__ == "__main__":
    main()
