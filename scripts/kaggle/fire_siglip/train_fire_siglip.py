# Kaggle GPU: SigLIP fire / smoke verifier (fire, smoke, other), used with the YOLO fire detector; also adds smoke.
# Same recipe as the flood model: linear head on frozen SigLIP, then the last 4 blocks at a small learning rate.
# Training list = civic-fire-siglip/train_items.json (leak-checked locally against all test sets and test videos).
# Test sets stay on the laptop; this only reports validation. Nothing is deployed automatically.
import glob, json, random, time
from pathlib import Path
import numpy as np, torch, torch.nn as nn
from PIL import Image
from torch.utils.data import DataLoader, Dataset
from torchvision import transforms as T
from transformers import SiglipVisionModel

MODEL_ID, CLASSES, IMG, SEED = "google/siglip-base-patch16-224", ["fire", "smoke", "other"], 224, 42
WORK = Path("/kaggle/working"); dev = "cuda"
random.seed(SEED); np.random.seed(SEED); torch.manual_seed(SEED)

roots = {}
for slug in ("civic-fire-siglip", "civic-garbage-siglip", "civic-fire-unified-v4", "civic-unified-v4b", "civic-flood-v8"):
    hits = sorted((h for h in glob.glob(f"/kaggle/input/**/{slug}", recursive=True) if Path(h).is_dir()), key=len)
    roots[slug] = Path(hits[0]) if hits else None
print(roots)
items = json.loads(roots["civic-fire-siglip"].joinpath("train_items.json").read_text())
def real(rel):
    slug, _, rest = rel.partition("/")
    return roots[slug] / rest
S = {"train": [], "val": []}; missing = 0
for it in items:
    p = real(it["path"])
    if not p.exists():
        missing += 1; continue
    S[it["split"]].append((p, CLASSES.index(it["label"]), it["crop"], it["src"]))
print("missing", missing, {s: [sum(1 for x in v if x[1] == c) for c in range(3)] for s, v in S.items()})
assert missing < 0.02 * len(items)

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
        super().__init__(); s.enc = SiglipVisionModel.from_pretrained(MODEL_ID); s.head = nn.Linear(s.enc.config.hidden_size, len(CLASSES))
    def forward(s, x): return s.head(s.enc(pixel_values=x).pooler_output)

net = Net().to(dev)
def loader(split, train): return DataLoader(DS(S[split], t_train if train else t_eval), batch_size=32, shuffle=train, num_workers=4, pin_memory=True, drop_last=train)

@torch.no_grad()
def predict(split):
    net.eval(); P = []
    for x, _ in loader(split, False):
        with torch.autocast("cuda", dtype=torch.float16): P.append(torch.softmax(net(x.to(dev)).float(), 1).cpu())
    return torch.cat(P).numpy()
def acc(split):  # mean per-class recall (smoke is the small class)
    p = predict(split); y = np.array([t[1] for t in S[split]]); pr = p.argmax(1)
    return float(np.mean([(pr[y == c] == c).mean() for c in range(len(CLASSES))])), p

cnt = np.bincount([t[1] for t in S["train"]], minlength=3)
crit = nn.CrossEntropyLoss(weight=torch.tensor(cnt.sum() / (3 * cnt), dtype=torch.float32, device=dev), label_smoothing=0.05)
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

va, pv = acc("val"); yv = np.array([t[1] for t in S["val"]])
hz = pv[:, 0] + pv[:, 1]  # fire-or-smoke probability
thr = float(np.quantile(hz[yv < 2], 0.03))  # keep >= 97% of validation fire + smoke
srcs = sorted({t[3] for t in S["val"]})
per_src = {s: f"{int(sum(hz[i] >= thr for i, t in enumerate(S['val']) if t[3] == s))}/{sum(1 for t in S['val'] if t[3] == s)}" for s in srcs}
conf = {CLASSES[a]: {CLASSES[b]: int(((yv == a) & (pv.argmax(1) == b)).sum()) for b in range(3)} for a in range(3)}
rep = {"stage1_val_mean_recall": round(b1, 4), "stage2_val_mean_recall": round(b2, 4), "val_confusion_true_to_pred": conf,
       "val_threshold_fire_or_smoke_keep97": round(thr, 4), "val_other_passed_at_thr": round(float(np.mean(hz[yv == 2] >= thr)), 4),
       "val_passed_per_source_at_thr": per_src}
torch.save({"model_id": MODEL_ID, "classes": CLASSES, "img": IMG, "threshold": thr,
            "state_dict": {k: v.half() for k, v in net.state_dict().items()}}, WORK / "fire_siglip_best.pt")
(WORK / "fire_siglip_report.json").write_text(json.dumps(rep, indent=2)); print("FINAL_REPORT", rep)
