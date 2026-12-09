r"""
Raw flood scores of every flood model, for tuning the decision rule without retraining.
test = held-out photos of eval_flood_v7.py; tune = underpass photos (v7/kr7/v8) + waterlogging val, never the test photos.
Usage: .venv\Scripts\python.exe scripts\score_flood_rule.py   -> runs/flood_rule/scores.json
"""
import json, os, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
os.environ.setdefault("YOLO_CONFIG_DIR", str(ROOT / ".ultralytics"))
import cv2  # noqa: E402
import torch  # noqa: E402
from ultralytics import YOLO  # noqa: E402
from app.services.image_io import load_image_bgr  # noqa: E402
from eval_flood_v7 import EXT, sets  # noqa: E402

torch.set_num_threads(4)
WT, RU, DS = ROOT / "app/models/weights", ROOT / "runs", ROOT / "datasets"
M = {"v1": WT / "waterlogging_best.pt", "v5": WT / "waterlogging_v2_best.pt", "v6": WT / "waterlogging_v6_best.pt",
     "v7a": RU / "kaggle_flood_v7/waterlogging_v7a_best.pt", "v7b": RU / "kaggle_flood_v7/waterlogging_v7b_best.pt",
     "uni": WT / "unified_civic_best.pt"}


def tune():
    for tag, d in (("up7", "underpass_v7"), ("kr7", "underpass_kr7"), ("up8", "underpass_v8"), ("wl", "waterlogging_v6")):
        for s in (("val",) if tag == "wl" else ("train", "val")):
            for c in ("flooding", "normal"):
                for p in sorted((DS / d / s / c).iterdir()):
                    if p.suffix.lower() in EXT and "_rep" not in p.stem:
                        yield f"tune_{tag}_{s}", "flood" if c == "flooding" else "other", p


def main():
    models = {k: YOLO(v) for k, v in M.items()}
    out = []
    for s, lab, p in [*sets(), *tune()]:
        img = load_image_bgr(str(p))
        m = max(img.shape[:2])
        if m > 960:
            img = cv2.resize(img, (int(img.shape[1] * 960 / m), int(img.shape[0] * 960 / m)), interpolation=cv2.INTER_AREA)
        r = {}
        for k, mod in models.items():
            x = mod(img, verbose=False)[0]
            r[k] = round(float(x.probs.data[next(i for i, n in x.names.items() if n in ("flooding", "waterlogging"))]), 4)
        out.append([s, lab, p.name, r])
    (RU / "flood_rule/scores.json").write_text(json.dumps(out))
    print(len(out), "photos scored")


if __name__ == "__main__":
    main()
