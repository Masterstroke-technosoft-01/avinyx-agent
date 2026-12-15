# Kaggle GPU: SigLIP garbage verifier v2 = v1 data + SMALL ROADSIDE LITTER in wide street / CCTV scenes.
# v1 saw mostly photos where garbage fills the frame, so a CCTV frame with a little litter at the roadside scored 0.30 (vetoed).
# Added here, all built on Kaggle:
#  * real CCTV garbage frames (ashishsahu0001/garbage-detection-using-cctv, Roboflow; licence UNKNOWN on Kaggle -> clear before
#    commercial use). Roboflow made 3 rotated copies per photo: one kept per source photo, split by source photo.
#  * synthetic small litter: garbage boxes cut from civic-garbage-v4 (train split) pasted at 1.5-8% of the frame on the
#    lower half of clean road / street frames (civic-traffic-siglip). The same clean frames are kept as "other" (paired).
# Every new image is dropped if its dHash is within 4 bits of a local test photo (civic-test-hashes).
import glob, json, random, time
from pathlib import Path
import numpy as np, torch, torch.nn as nn
from PIL import Image
from torch.utils.data import DataLoader, Dataset
from torchvision import transforms as T
from transformers import SiglipVisionModel

MODEL_ID, CLASSES, IMG, SEED = "google/siglip-base-patch16-224", ["garbage", "other"], 224, 42
WORK = Path("/kaggle/working"); dev = "cuda"
random.seed(SEED); np.random.seed(SEED); torch.manual_seed(SEED)

roots = {}
for slug in ("civic-garbage-siglip", "civic-garbage-v4", "civic-unified-v4b", "civic-flood-v8", "civic-traffic-siglip", "civic-test-hashes"):
    hits = sorted((h for h in glob.glob(f"/kaggle/input/**/{slug}", recursive=True) if Path(h).is_dir()), key=len)
    roots[slug] = Path(hits[0]) if hits else None
print(roots)
items = json.loads(next(Path(r) for r in [roots["civic-garbage-siglip"]]).joinpath("train_items.json").read_text())
def real(rel):
    slug, _, rest = rel.partition("/")
    return roots[slug] / rest
S = {"train": [], "val": []}; missing = 0
for it in items:
    p = real(it["path"])
    if not p.exists():
        missing += 1; continue
    S[it["split"]].append((p, 0 if it["y"] == 1 else 1, it["crop"], it["src"]))
print("missing", missing, {s: (len(v), sum(1 for x in v if x[1] == 0)) for s, v in S.items()})
assert missing < 0.02 * len(items)

# ---------------- v2 additions
import hashlib, re
from collections import Counter
from PIL import ImageFilter
TEST = json.loads((roots["civic-test-hashes"] / "test_dhashes.json").read_text())
def dhash(im):
    px = list(im.convert("L").resize((9, 8), Image.BILINEAR).tobytes())
    return sum(1 << i for i in range(64) if px[(i // 8) * 9 + i % 8] > px[(i // 8) * 9 + i % 8 + 1])
TB = np.array(TEST, dtype=np.uint64)
def leak(im):
    h = np.uint64(dhash(im)); x = np.bitwise_xor(TB, h)
    return bool((np.array([bin(int(v)).count("1") for v in x]) <= 4).any())
def split_of(key): return "val" if int(hashlib.md5(key.encode()).hexdigest(), 16) % 100 < 15 else "train"
add = Counter(); NEW = WORK / "v2_items"; NEW.mkdir(exist_ok=True)

# 1) real CCTV garbage frames
cc = sorted(set(glob.glob("/kaggle/input/**/garbage-detection-using-cctv*/**/images/*.jpg", recursive=True)) |
            set(glob.glob("/kaggle/input/**/train/images/img*_jpg.rf.*.jpg", recursive=True)))
seen = set()
for p in cc:
    base = re.sub(r"_jpg\.rf\..*$", "", Path(p).name)
    if base in seen: continue
    seen.add(base)
    try: im = Image.open(p).convert("RGB")
    except Exception: continue
    if leak(im): add["cctv_leak_dropped"] += 1; continue
    sp = split_of("cctv_" + base); S[sp].append((Path(p), 0, None, "cctv_garbage")); add["cctv_" + sp] += 1
    if add["cctv_train"] + add["cctv_val"] >= 2500: break
print("cctv garbage files", len(cc))

# 2) synthetic small litter on clean road / street frames
G4 = roots["civic-garbage-v4"]; cut = []
for lb in sorted((G4 / "labels/train").glob("*.txt")):
    rows = [r.split() for r in lb.read_text().splitlines() if r.strip()]
    for r in rows:
        x, y, w, h = map(float, r[1:5])
        if 0.01 <= w * h <= 0.30 and w > 0.04 and h > 0.04: cut.append((lb.stem, (x, y, w, h)))
rng = random.Random(7); rng.shuffle(cut); print("garbage cut-outs available", len(cut))
img_of = {}
for p in (G4 / "images/train").iterdir(): img_of[p.stem] = p
TS = roots["civic-traffic-siglip"] / "extra"
bgs = [p for d in ("openverse_clear", "tn_sparse_traffic", "rdd_india", "plain_road", "vid_normal") for p in sorted((TS / d).glob("*.jpg"))]
rng.shuffle(bgs); print("backgrounds", len(bgs))
def paste(bg, k):
    W, H = bg.size; out = bg.copy()
    for _ in range(k):
        stem, (x, y, w, h) = cut[rng.randrange(len(cut))]
        src = Image.open(img_of[stem]).convert("RGB"); sw, sh = src.size
        piece = src.crop((int((x - w / 2) * sw), int((y - h / 2) * sh), int((x + w / 2) * sw), int((y + h / 2) * sh)))
        if piece.width < 8 or piece.height < 8: continue
        area = rng.uniform(0.015, 0.08) * W * H; s = (area / (piece.width * piece.height)) ** 0.5
        piece = piece.resize((max(8, int(piece.width * s)), max(8, int(piece.height * s))), Image.BICUBIC)
        m = Image.new("L", piece.size, 0); b = max(2, min(piece.size) // 6)
        m.paste(255, (b, b, piece.width - b, piece.height - b)); m = m.filter(ImageFilter.GaussianBlur(b / 2))
        px = rng.randrange(0, max(1, W - piece.width)); py = rng.randrange(int(H * 0.45), max(int(H * 0.45) + 1, H - piece.height))
        out.paste(piece, (px, py), m)
    return out
for i, bp in enumerate(bgs[:2200]):
    try: bg = Image.open(bp).convert("RGB")
    except Exception: continue
    if leak(bg): add["bg_leak_dropped"] += 1; continue
    sp = split_of("bg_" + bp.name)
    S[sp].append((bp, 1, None, "clean_bg_pair")); add["bg_" + sp] += 1          # the clean frame = "other"
    syn = paste(bg, rng.choice((1, 1, 2, 3))); q = NEW / f"syn_{i:05d}.jpg"; syn.save(q, quality=92)
    S[sp].append((q, 0, None, "synthetic_litter")); add["syn_" + sp] += 1     # the same frame + small litter = "garbage"
print("v2 added", dict(add)); print({s: (len(v), sum(1 for x in v if x[1] == 0)) for s, v in S.items()})

norm = T.Normalize([0.5] * 3, [0.5] * 3)
t_eval = T.Compose([T.Resize((IMG, IMG), interpolation=T.InterpolationMode.BICUBIC), T.ToTensor(), norm])
t_train = T.Compose([T.RandomResizedCrop(IMG, scale=(0.6, 1.0), interpolation=T.InterpolationMode.BICUBIC), T.RandomHorizontalFlip(),
                     T.ColorJitter(0.3, 0.3, 0.3, 0.05), T.RandomGrayscale(0.1),  # CCTV night / IR frames are grey
                     T.ToTensor(), norm])

class DS(Dataset):
    def __init__(s, it, tf): s.it, s.tf = it, tf
    def __len__(s): return len(s.it)
    def __getitem__(s, i):
        p, y, c, _ = s.it[i]
        im = Image.open(p).convert("RGB")
        if c:
            W, H = im.size
            im = im.crop((int(c[0] * W), int(c[1] * H), max(int(c[2] * W), int(c[0] * W) + 8), max(int(c[3] * H), int(c[1] * H) + 8)))
        return s.tf(im), y

class Net(nn.Module):
    def __init__(s):
        super().__init__(); s.enc = SiglipVisionModel.from_pretrained(MODEL_ID); s.head = nn.Linear(s.enc.config.hidden_size, 2)
    def forward(s, x): return s.head(s.enc(pixel_values=x).pooler_output)

net = Net().to(dev)
def loader(split, train): return DataLoader(DS(S[split], t_train if train else t_eval), batch_size=32, shuffle=train, num_workers=4, pin_memory=True, drop_last=train)

@torch.no_grad()
def predict(split):
    net.eval(); P = []
    for x, _ in loader(split, False):
        with torch.autocast("cuda", dtype=torch.float16): P.append(torch.softmax(net(x.to(dev)).float(), 1)[:, 0].cpu())
    return torch.cat(P).numpy()
def acc(split):
    p = predict(split); y = np.array([t[1] for t in S[split]]); return float(((p >= 0.5) == (y == 0)).mean()), p

cnt = np.bincount([t[1] for t in S["train"]], minlength=2)
crit = nn.CrossEntropyLoss(weight=torch.tensor(cnt.sum() / (2 * cnt), dtype=torch.float32, device=dev), label_smoothing=0.05)
scaler = torch.amp.GradScaler("cuda")
def run(stage, epochs, params):
    opt = torch.optim.AdamW(params, weight_decay=0.05)
    sch = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=[g["lr"] for g in opt.param_groups], total_steps=epochs * len(loader("train", True)), pct_start=0.1)
    best, state = -1, None
    for ep in range(epochs):
        net.train(); t0 = time.time(); tot = 0
        for x, y in loader("train", True):
            with torch.autocast("cuda", dtype=torch.float16): loss = crit(net(x.to(dev)), y.to(dev))
            opt.zero_grad(set_to_none=True); scaler.scale(loss).backward(); scaler.step(opt); scaler.update(); sch.step(); tot += loss.item()
        va, _ = acc("val"); print(f"{stage} ep{ep+1}/{epochs} loss={tot/len(loader('train', True)):.4f} val={va:.4f} {time.time()-t0:.0f}s", flush=True)
        if va > best: best, state = va, {k: v.detach().cpu().clone() for k, v in net.state_dict().items()}
    net.load_state_dict(state); return best

for p in net.enc.parameters(): p.requires_grad = False
b1 = run("stage1", 5, [{"params": list(net.head.parameters()), "lr": 1e-3}])
vm = getattr(net.enc, "vision_model", net.enc)
mods = list(vm.encoder.layers[-4:]) + [getattr(vm, n) for n in ("post_layernorm", "head") if getattr(vm, n, None) is not None]
for m in mods:
    for p in m.parameters(): p.requires_grad = True
b2 = run("stage2", 8, [{"params": [p for m in mods for p in m.parameters()], "lr": 2e-5}, {"params": list(net.head.parameters()), "lr": 2e-4}])

va, pv = acc("val"); yv = np.array([t[1] for t in S["val"]]) == 0
thr = float(np.quantile(pv[yv], 0.03))  # keep >= 97% of validation garbage
srcs = sorted({t[3] for t in S["val"]})
per_src = {s: f"{int(sum((pv[i] >= thr) for i, t in enumerate(S['val']) if t[3] == s))}/{sum(1 for t in S['val'] if t[3] == s)}" for s in srcs}
rep = {"stage1_val": round(b1, 4), "stage2_val": round(b2, 4), "val_threshold_keep97": round(thr, 4),
       "val_nongarbage_passed_at_thr": round(float(np.mean(pv[~yv] >= thr)), 4), "val_passed_per_source_at_thr": per_src}
torch.save({"model_id": MODEL_ID, "classes": CLASSES, "img": IMG, "threshold": thr,
            "state_dict": {k: v.half() for k, v in net.state_dict().items()}}, WORK / "garbage_siglip_v2_best.pt")
(WORK / "garbage_siglip_v2_report.json").write_text(json.dumps(rep, indent=2)); print("FINAL_REPORT", rep)
