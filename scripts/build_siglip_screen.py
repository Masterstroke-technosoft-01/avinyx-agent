"""Build app/models/weights/siglip_screen.pt, the optional screener used by app/services/siglip_screening.py.

For every photo it records the shared SigLIP layers' output and what the full garbage / burst / flood classifiers
answer (their own "report on its own" thresholds). A linear model learns to predict those answers.

  * training photos: folders the hazard models were trained on (split into train and calibration)
  * test photos: the real-world test sets
A target is switched on only if, at its threshold, it misses no photo the full classifier reports, on both the
calibration and the test photos, and it skips at least MIN_SKIP_RATE of the other test photos.

Usage:  .venv\\Scripts\\python.exe scripts\\build_siglip_screen.py [--cache features.pt]
"""
import argparse
import glob
import os
import random
import sys
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

import cv2  # noqa: E402
import torch  # noqa: E402

from app.services.agents.sanitation_agent import GARBAGE_SIGLIP_ALONE, get_siglip_garbage_model  # noqa: E402
from app.services.agents.water_drainage_agent import (  # noqa: E402
    BURST_SIGLIP_CONF,
    SIGLIP_FLOOD_CONF,
    get_siglip_burst_model,
    get_siglip_flood_model,
)
from app.services.siglip_screening import SCREEN_PATH, features  # noqa: E402

IMG_EXT = (".jpg", ".jpeg", ".png", ".webp", ".bmp")
TRAIN_SETS = {  # folder: photos used (random sample)
    "datasets/burst_v2": 350,
    "datasets/garbage": 450,
    "datasets/flood_street_v5": 350,
    "datasets/fire_smoke_v5": 250,
    "datasets/manhole_v2": 250,
    "datasets/rdd_india_test": 250,
    "datasets/cctv_test": 200,
}
TEST_SETS = [
    "datasets/hazard_realworld_test",
    "datasets/garbage_realworld_test",
    "datasets/burst_realworld_test",
    "datasets/flood_seg_test",
    "datasets/traffic_india_test",
    "frontend/public/demo",
]
TARGETS = {  # name: (classifier getter, class name, threshold at which it reports the hazard on its own)
    "garbage": (get_siglip_garbage_model, "garbage", GARBAGE_SIGLIP_ALONE),
    "burst": (get_siglip_burst_model, "burst", BURST_SIGLIP_CONF),
    "flood": (get_siglip_flood_model, "flooding", SIGLIP_FLOOD_CONF),
}
SAFETY = 0.5  # threshold = SAFETY x the lowest score any calibration positive got
MIN_SKIP_RATE = 0.30


def images(folder):
    return sorted(p for p in glob.glob(os.path.join(folder, "**", "*"), recursive=True) if p.lower().endswith(IMG_EXT))


def collect(paths, tag):
    feats, probs, kept, fingerprint = [], [], [], None
    models = {t: (g(), c) for t, (g, c, _) in TARGETS.items()}
    t0 = time.time()
    for i, p in enumerate(paths):
        img = cv2.imread(p)
        if img is None or min(img.shape[:2]) < 16:
            continue
        row = []
        for m, cls in models.values():  # load every classifier first, so the layers are shared
            r = m(img)[0]
            row.append(float(r.probs.data[next(k for k, n in r.names.items() if n == cls)]))
        got = features(img)
        if got is None:
            raise SystemExit("Shared SigLIP layers not available; check app/services/siglip_shared.py")
        f, fingerprint = got
        feats.append(f.float())
        probs.append(row)
        kept.append(p)
        if (i + 1) % 100 == 0:
            print(f"  {tag}: {i + 1}/{len(paths)} photos ({time.time() - t0:.0f}s)", flush=True)
    return torch.stack(feats), torch.tensor(probs), kept, fingerprint


def train_logistic(x, y, steps=300):
    w = torch.zeros(x.shape[1], requires_grad=True)
    b = torch.zeros(1, requires_grad=True)
    pos = y.sum().clamp(min=1)
    weight = torch.where(y > 0, (len(y) - pos) / pos, torch.ones_like(y))  # balance rare positives
    opt = torch.optim.LBFGS([w, b], max_iter=steps, line_search_fn="strong_wolfe")

    def closure():
        opt.zero_grad()
        loss = torch.nn.functional.binary_cross_entropy_with_logits(x @ w + b, y, weight=weight)
        loss = loss + 1e-3 * (w * w).sum()
        loss.backward()
        return loss

    opt.step(closure)
    return w.detach(), b.detach()[0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", help="save / reuse photo features here (a .pt file)")
    args = ap.parse_args()

    if args.cache and os.path.exists(args.cache):
        data = torch.load(args.cache, weights_only=False)
    else:
        rng = random.Random(0)
        train_paths = []
        for folder, n in TRAIN_SETS.items():
            ps = images(folder)
            rng.shuffle(ps)
            train_paths += ps[:n]
        test_paths = [p for folder in TEST_SETS for p in images(folder)]
        print(f"Photos: {len(train_paths)} training, {len(test_paths)} test")
        ftr, ptr, ktr, fp = collect(train_paths, "training")
        fte, pte, kte, fp2 = collect(test_paths, "test")
        assert fp == fp2
        data = dict(ftr=ftr, ptr=ptr, ktr=ktr, fte=fte, pte=pte, kte=kte, fingerprint=fp)
        if args.cache:
            torch.save(data, args.cache)

    ftr, ptr, fte, pte = data["ftr"], data["ptr"], data["fte"], data["pte"]
    idx = list(range(len(ftr)))
    random.Random(1).shuffle(idx)
    cut = int(len(idx) * 0.7)
    tr, ca = torch.tensor(idx[:cut]), torch.tensor(idx[cut:])
    mean, std = ftr[tr].mean(0), ftr[tr].std(0).clamp(min=1e-6)
    norm = lambda f: (f - mean) / std  # noqa: E731

    weights, biases, targets = [], [], {}
    for i, (name, (_, _, thr)) in enumerate(TARGETS.items()):
        y = (ptr[:, i] >= thr).float()
        w, b = train_logistic(norm(ftr[tr]), y[tr])
        score = lambda f: torch.sigmoid(norm(f) @ w + b)  # noqa: E731
        s_ca, y_ca = score(ftr[ca]), y[ca]
        s_te, y_te = score(fte), (pte[:, i] >= thr).float()
        if y_ca.sum() == 0:
            threshold, why = 0.0, "no calibration photo where the classifier reports it"
        else:
            threshold, why = float(s_ca[y_ca > 0].min()) * SAFETY, ""
        miss_ca = int(((s_ca < threshold) & (y_ca > 0)).sum())
        miss_te = int(((s_te < threshold) & (y_te > 0)).sum())
        neg_te = y_te == 0
        skip_te = float((s_te[neg_te] < threshold).float().mean()) if neg_te.any() else 0.0
        enabled = not why and miss_ca == 0 and miss_te == 0 and skip_te >= MIN_SKIP_RATE
        if not why and not enabled:
            why = f"missed {miss_ca} calibration / {miss_te} test positives" if (miss_ca or miss_te) else \
                f"would skip only {skip_te:.0%} of the other test photos"
        targets[name] = dict(index=i, threshold=threshold, enabled=enabled, classifier_threshold=thr,
                             test_positives=int(y_te.sum()), test_misses=miss_te, calib_positives=int(y_ca.sum()),
                             calib_misses=miss_ca, test_skip_rate=round(skip_te, 3), reason=why)
        weights.append(w)
        biases.append(b)
        state = "ON " if enabled else "OFF"
        print(f"{state} {name:8s} positives test {int(y_te.sum()):4d} / calib {int(y_ca.sum()):4d}  "
              f"misses test {miss_te} / calib {miss_ca}  skips {skip_te:.0%} of other test photos  {why}")

    out = dict(version=1, prefix_fingerprint=data["fingerprint"], mean=mean, std=std,
               weight=torch.stack(weights), bias=torch.stack(biases), targets=targets,
               built=time.strftime("%Y-%m-%d %H:%M"), train_photos=len(ftr), test_photos=len(fte))
    torch.save(out, SCREEN_PATH)
    print(f"Saved {SCREEN_PATH}")


if __name__ == "__main__":
    main()
