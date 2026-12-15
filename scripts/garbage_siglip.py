"""SigLIP garbage verifier: frozen SigLIP-base image features + logistic-regression head, trained on CPU.

Purpose: confirm or reject the YOLO garbage detector ("is there really garbage here?") so that graffiti,
damaged signs, fallen trees, lakes, traffic and clean CCTV streets stop being reported as garbage.

Steps (each resumes / reuses cached output in runs/garbage_siglip):
  .venv\\Scripts\\python.exe scripts\\garbage_siglip.py build   # list training items, drop near-duplicates of test sets
  .venv\\Scripts\\python.exe scripts\\garbage_siglip.py embed   # SigLIP features for training items + test photos
  .venv\\Scripts\\python.exe scripts\\garbage_siglip.py train   # head; picks threshold on validation only
  .venv\\Scripts\\python.exe scripts\\garbage_siglip.py eval    # test sets, combined with the live pipeline results

Test sets (never trained on): datasets/garbage_realworld_test, datasets/hazard_realworld_test, datasets/cctv_test.
"""
import glob, json, os, random, sys, time
from pathlib import Path
import numpy as np
import torch
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "datasets"
OUT = ROOT / "runs" / "garbage_siglip"
OUT.mkdir(parents=True, exist_ok=True)
MODEL_ID = "google/siglip-base-patch16-224"
EXT = (".jpg", ".jpeg", ".png", ".webp")
rng = random.Random(42)


def imgs(d):
    return sorted(p for p in glob.glob(str(d / "**" / "*"), recursive=True) if p.lower().endswith(EXT))


def dhash(im):
    px = list(im.convert("L").resize((9, 8), Image.BILINEAR).tobytes())
    return sum(1 << i for i in range(64) if px[(i // 8) * 9 + i % 8] > px[(i // 8) * 9 + i % 8 + 1])


# ---------------------------------------------------------------- test sets
def test_items():
    """(set, name, path, garbage 0/1)."""
    g = json.loads((D / "garbage_realworld_test/labels.json").read_text())
    for n, y in sorted(g.items()):
        yield "citizen_garbage_test", n, str(D / "garbage_realworld_test" / n), int(y)
    # street photos labelled for flood/pothole; uploads overlap the garbage test, so only non-upload sources here
    for n, lab in sorted(json.loads((D / "hazard_realworld_test/labels.json").read_text()).items()):
        if not n.startswith("upload"):
            yield "street_no_garbage", n, str(D / "hazard_realworld_test" / n), 0
    for n, lab in sorted(json.loads((D / "cctv_test/labels.json").read_text()).items()):
        yield "cctv", n, str(D / "cctv_test" / n), int(lab == "garbage")


# ---------------------------------------------------------------- training list
def build():
    test_hashes = []
    for *_, p, _ in test_items():
        try:
            test_hashes.append(dhash(Image.open(p)))
        except Exception:
            pass
    items = []  # (path, label, source, crop [x1,y1,x2,y2] normalised or None)
    gv = D / "garbage_v4"
    for sp in ("train", "val"):
        for p in sorted((gv / "images" / sp).iterdir()):
            lab = gv / "labels" / sp / (p.stem + ".txt")
            rows = [l.split() for l in lab.read_text().splitlines() if l.strip()] if lab.exists() else []
            src = "g4_" + p.name.split("_")[0]
            items.append((str(p), int(bool(rows)), src, None))
            big = [r for r in rows if float(r[3]) * float(r[4]) >= 0.03]
            if big and rng.random() < 0.5:  # close-up crop of one garbage box (helps small piles in CCTV)
                _, x, y, w, h = map(float, rng.choice(big))
                m = 0.15
                items.append((str(p), 1, src + "_crop", [max(0, x - w / 2 - m * w), max(0, y - h / 2 - m * h),
                                                          min(1, x + w / 2 + m * w), min(1, y + h / 2 + m * h)]))
    u = D / "unified_v4"
    for c, cap in (("normal", 1500), ("pothole", 500), ("manhole", 500), ("waterlogging", 400), ("fire", 400)):
        ps = imgs(u / "train" / c) + imgs(u / "val" / c)
        for p in rng.sample(ps, min(cap, len(ps))):
            items.append((p, 0, "u4_" + c, None))
    ui = D / "_kaggle_downloads/ui_train"
    for c, cap in (("Graffitti", 500), ("DamagedRoadSigns", 500), ("FallenTrees", 500)):
        ps = imgs(ui / c / "images")
        for p in rng.sample(ps, min(cap, len(ps))):
            items.append((p, 0, "ui_" + c, None))
    conc = imgs(D / "_kaggle_downloads/urban_issues/Damaged concrete structures")
    conc = [p for p in conc if os.sep + "train" + os.sep in p or "/train/" in p]
    for p in rng.sample(conc, min(300, len(conc))):
        items.append((p, 0, "ui_concrete", None))
    wl = imgs(D / "waterlogging_v8/train/normal")
    for p in rng.sample(wl, min(400, len(wl))):
        items.append((p, 0, "wl8_normal", None))
    # random crops of negatives, so a crop alone is not evidence of garbage
    negs = [it for it in items if it[1] == 0]
    for p, _, src, _ in rng.sample(negs, 800):
        w, h = rng.uniform(0.3, 0.6), rng.uniform(0.3, 0.6); x, y = rng.uniform(0, 1 - w), rng.uniform(0, 1 - h)
        items.append((p, 0, src + "_crop", [x, y, x + w, y + h]))

    keep, dropped, hcache = [], 0, {}
    for it in items:
        p = it[0]
        if p not in hcache:
            try:
                hcache[p] = dhash(Image.open(p))
            except Exception:
                hcache[p] = None
        h = hcache[p]
        if h is None:
            continue
        if any((h ^ t).bit_count() <= 4 for t in test_hashes):
            dropped += 1
            continue
        keep.append(it)
    # validation split by image (crops follow their image)
    paths = sorted({it[0] for it in keep}); rng.shuffle(paths)
    val = set(paths[: int(0.15 * len(paths))])
    data = [{"path": p, "y": y, "src": s, "crop": c, "split": "val" if p in val else "train"} for p, y, s, c in keep]
    (OUT / "train_items.json").write_text(json.dumps(data))
    from collections import Counter
    print("dropped near-duplicates of test photos:", dropped)
    print(Counter((d["split"], d["y"]) for d in data))
    print(Counter(d["src"] for d in data).most_common(30))


# ---------------------------------------------------------------- features
def encoder():
    from transformers import SiglipVisionModel
    from torchvision import transforms as T
    torch.set_num_threads(8)
    m = SiglipVisionModel.from_pretrained(MODEL_ID).eval()
    tf = T.Compose([T.Resize((224, 224), interpolation=T.InterpolationMode.BICUBIC), T.ToTensor(), T.Normalize([0.5] * 3, [0.5] * 3)])
    return m, tf


def load(p, crop=None):
    im = Image.open(p).convert("RGB")
    if crop:
        W, H = im.size
        im = im.crop((int(crop[0] * W), int(crop[1] * H), max(int(crop[2] * W), int(crop[0] * W) + 8), max(int(crop[3] * H), int(crop[1] * H) + 8)))
    return im


def embed_list(keys, loader, cache_file, m, tf, bs=16):
    cache = dict(np.load(cache_file, allow_pickle=True).item()) if cache_file.exists() else {}
    todo = [k for k in keys if k not in cache]
    print(cache_file.name, "cached", len(cache), "todo", len(todo), flush=True)
    t0 = time.time()
    for i in range(0, len(todo), bs):
        batch = todo[i:i + bs]
        x = torch.stack([tf(loader(k)) for k in batch])
        with torch.no_grad():
            f = m(pixel_values=x).pooler_output
        f = torch.nn.functional.normalize(f, dim=1).numpy().astype(np.float16)
        for k, v in zip(batch, f):
            cache[k] = v
        if (i // bs) % 25 == 0 or i + bs >= len(todo):
            np.save(cache_file, cache)
            print(f"  {i + len(batch)}/{len(todo)}  {time.time() - t0:.0f}s", flush=True)
    return cache


def embed():
    m, tf = encoder()
    data = json.loads((OUT / "train_items.json").read_text())
    key = lambda d: d["path"] + ("|" + ",".join(f"{c:.4f}" for c in d["crop"]) if d["crop"] else "")
    def ld(k):
        p, _, c = k.partition("|")
        return load(p, [float(v) for v in c.split(",")] if c else None)
    embed_list([key(d) for d in data], ld, OUT / "feat_train.npy", m, tf)
    embed_list([t[2] for t in test_items()], load, OUT / "feat_test.npy", m, tf)


# ---------------------------------------------------------------- head
def train():
    data = json.loads((OUT / "train_items.json").read_text())
    F = np.load(OUT / "feat_train.npy", allow_pickle=True).item()
    key = lambda d: d["path"] + ("|" + ",".join(f"{c:.4f}" for c in d["crop"]) if d["crop"] else "")
    X = {s: torch.tensor(np.stack([F[key(d)] for d in data if d["split"] == s]).astype(np.float32)) for s in ("train", "val")}
    Y = {s: torch.tensor([d["y"] for d in data if d["split"] == s], dtype=torch.float32) for s in ("train", "val")}
    torch.manual_seed(0)
    head = torch.nn.Linear(X["train"].shape[1], 1)
    pos = Y["train"].mean()
    lossf = torch.nn.BCEWithLogitsLoss(pos_weight=torch.tensor((1 - pos) / pos))
    opt = torch.optim.AdamW(head.parameters(), lr=1e-2, weight_decay=1e-3)
    best = (-1, None)
    for ep in range(300):
        opt.zero_grad(); loss = lossf(head(X["train"]).squeeze(1) * 10, Y["train"]); loss.backward(); opt.step()
        with torch.no_grad():
            pv = torch.sigmoid(head(X["val"]).squeeze(1) * 10)
        acc = float(((pv >= 0.5) == (Y["val"] > 0.5)).float().mean())
        if acc > best[0]:
            best = (acc, {k: v.clone() for k, v in head.state_dict().items()})
    head.load_state_dict(best[1])
    with torch.no_grad():
        pv = torch.sigmoid(head(X["val"]).squeeze(1) * 10).numpy()
    yv = Y["val"].numpy() > 0.5
    print(f"val acc {best[0]:.4f}  (n={len(yv)}, garbage {int(yv.sum())})")
    # threshold from validation only: keep >= 97% of validation garbage, as few non-garbage as possible
    thr = float(np.quantile(pv[yv], 0.03))
    print(f"val threshold {thr:.3f}: garbage kept {np.mean(pv[yv] >= thr):.3f}, non-garbage passed {np.mean(pv[~yv] >= thr):.3f}")
    torch.save({"model_id": MODEL_ID, "scale": 10.0, "threshold": thr, "classes": ["garbage"],
                "state_dict": head.state_dict()}, OUT / "garbage_siglip_head.pt")


def eval_():
    ck = torch.load(OUT / "garbage_siglip_head.pt", weights_only=False)
    head = torch.nn.Linear(768, 1); head.load_state_dict(ck["state_dict"])
    F = np.load(OUT / "feat_test.npy", allow_pickle=True).item()
    T = list(test_items())
    with torch.no_grad():
        s = torch.sigmoid(head(torch.tensor(np.stack([F[t[2]] for t in T]).astype(np.float32))).squeeze(1) * ck["scale"]).numpy()
    score = {t[2]: float(v) for t, v in zip(T, s)}
    # live pipeline verdicts (garbage = sanitation_waste_overflow among hazards)
    G = "sanitation_waste_overflow"
    pipe = {}
    for f, setname in (("runs/flood_rule/pipe_copy_citizen.jsonl", "cit"), ("runs/flood_rule/pipe_copy_cctv.jsonl", "cctv")):
        for x in map(json.loads, open(ROOT / f)):
            pipe[(setname, x[2])] = G in x[5]
    ge = ROOT / "runs/garbage_siglip/garbage_e2e_live.json"  # pipeline verdicts on garbage_realworld_test
    e2e = json.loads(ge.read_text()) if ge.exists() else {}
    thr = ck["threshold"]
    rows = []
    for st, n, p, y in T:
        live = pipe.get(("cctv", n)) if st == "cctv" else (pipe.get(("cit", n)) if st == "street_no_garbage" else e2e.get(n))
        rows.append((st, n, y, live, score[p]))
    print(f"threshold (from validation) {thr:.3f}")
    for st in ("citizen_garbage_test", "street_no_garbage", "cctv"):
        R = [r for r in rows if r[0] == st]
        for y in (1, 0):
            rr = [r for r in R if r[2] == y]
            if not rr:
                continue
            have = [r for r in rr if r[3] is not None]
            live = sum(bool(r[3]) for r in have); both = sum(bool(r[3]) and r[4] >= thr for r in have)
            alone = sum(r[4] >= thr for r in rr)
            print(f"{st:<22} {'garbage' if y else 'no garbage':<11} n={len(rr):<4} live={live}/{len(have)}  live+siglip={both}/{len(have)}  siglip alone={alone}/{len(rr)}")
    (OUT / "test_scores.json").write_text(json.dumps(rows))


if __name__ == "__main__":
    {"build": build, "embed": embed, "train": train, "eval": eval_}[sys.argv[1]]()
