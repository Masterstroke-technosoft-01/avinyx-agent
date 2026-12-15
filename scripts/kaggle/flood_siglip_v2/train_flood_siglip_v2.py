# Flood SigLIP v2 (2026-12-12): + dashcam windscreen-glare frames as "normal" (user's dashcam gave 0.59-0.75 flood on glare).
# Kaggle GPU: flood classifier on a large pretrained image model (SigLIP base) instead of YOLOv8n-cls.
# Same data and splits as v8 (civic-flood-v8). Stage 1 trains only a linear head on frozen features;
# stage 2 unfreezes the last vision blocks with a small learning rate. Nothing is deployed automatically.
import glob, json, random, time
from pathlib import Path
import numpy as np, torch, torch.nn as nn
from PIL import Image
from torch.utils.data import DataLoader, Dataset
from torchvision import transforms as T
from transformers import SiglipVisionModel

MODEL_ID = "google/siglip-base-patch16-224"
CLASSES = ["flooding", "normal"]          # same order as the YOLO models (index 0 = flooding)
SEED, IMG = 42, 224
WORK = Path("/kaggle/working")
random.seed(SEED); np.random.seed(SEED); torch.manual_seed(SEED)
dev = "cuda"

root = Path(next(p for p in glob.glob("/kaggle/input/**/train/flooding", recursive=True) if "dashglare" not in p)).parent.parent
glare = Path(next(p for p in glob.glob("/kaggle/input/**/civic-flood-dashglare", recursive=True) if Path(p, "train").is_dir()))
def items(split):
    out = []
    for ci, c in enumerate(CLASSES):
        out += [(p, ci) for p in sorted((root / split / c).iterdir()) if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")]
    return out
S = {s: items(s) for s in ("train", "val", "test")}
GLARE_REPEAT = 3  # few frames from one camera: count each 3x so they matter against thousands of normal photos
for s in ("train", "val"):
    g = [(p, 1) for p in sorted((glare / s / "normal").glob("*.jpg"))]
    S[s] += g * (GLARE_REPEAT if s == "train" else 1)
    print("dashcam glare", s, len(g))
print({s: {c: sum(1 for _, y in v if y == i) for i, c in enumerate(CLASSES)} for s, v in S.items()})
assert any(p.name.startswith("ov8_") for p, _ in S["train"]), "old dataset version"

norm = T.Normalize([0.5] * 3, [0.5] * 3)  # SigLIP preprocessing
t_eval = T.Compose([T.Resize((IMG, IMG), interpolation=T.InterpolationMode.BICUBIC), T.ToTensor(), norm])
t_train = T.Compose([
    T.RandomResizedCrop(IMG, scale=(0.6, 1.0), interpolation=T.InterpolationMode.BICUBIC),
    T.RandomHorizontalFlip(),
    T.ColorJitter(0.4, 0.4, 0.4, 0.08),   # water is not always brown: vary colour strongly
    T.RandomGrayscale(0.05),
    T.ToTensor(), norm])

class DS(Dataset):
    def __init__(s, it, tf): s.it, s.tf = it, tf
    def __len__(s): return len(s.it)
    def __getitem__(s, i):
        p, y = s.it[i]
        return s.tf(Image.open(p).convert("RGB")), y

class Net(nn.Module):
    def __init__(s):
        super().__init__()
        s.enc = SiglipVisionModel.from_pretrained(MODEL_ID)
        s.head = nn.Linear(s.enc.config.hidden_size, len(CLASSES))
    def forward(s, x):
        return s.head(s.enc(pixel_values=x).pooler_output)

net = Net().to(dev)
def loader(split, train):
    return DataLoader(DS(S[split], t_train if train else t_eval), batch_size=32, shuffle=train, num_workers=4, pin_memory=True, drop_last=train)

@torch.no_grad()
def predict(split):
    net.eval(); P = []
    for x, _ in loader(split, False):
        with torch.autocast("cuda", dtype=torch.float16):
            P.append(torch.softmax(net(x.to(dev)).float(), 1)[:, 0].cpu())
    return torch.cat(P).numpy()

def acc(split):
    p = predict(split); y = np.array([yy for _, yy in S[split]])
    return float(((p >= 0.5) == (y == 0)).mean()), p

# class weights against imbalance
cnt = np.bincount([y for _, y in S["train"]], minlength=2)
crit = nn.CrossEntropyLoss(weight=torch.tensor(cnt.sum() / (2 * cnt), dtype=torch.float32, device=dev), label_smoothing=0.05)
scaler = torch.amp.GradScaler("cuda")

def run(stage, epochs, params, lr):
    opt = torch.optim.AdamW(params, lr=lr, weight_decay=0.05)
    steps = epochs * len(loader("train", True))
    sch = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=[g["lr"] for g in opt.param_groups], total_steps=steps, pct_start=0.1)
    best, best_state = -1, None
    for ep in range(epochs):
        net.train(); t0 = time.time(); tot = 0
        for x, y in loader("train", True):
            with torch.autocast("cuda", dtype=torch.float16):
                loss = crit(net(x.to(dev)), y.to(dev))
            opt.zero_grad(set_to_none=True); scaler.scale(loss).backward(); scaler.step(opt); scaler.update(); sch.step()
            tot += loss.item()
        va, _ = acc("val")
        print(f"{stage} ep{ep+1}/{epochs} loss={tot/len(loader('train', True)):.4f} val={va:.4f} {time.time()-t0:.0f}s", flush=True)
        if va > best:
            best, best_state = va, {k: v.detach().cpu().clone() for k, v in net.state_dict().items()}
    net.load_state_dict(best_state)
    return best

# Stage 1: frozen encoder, linear head only
for p in net.enc.parameters(): p.requires_grad = False
b1 = run("stage1", 6, list(net.head.parameters()), 1e-3)
# Stage 2: unfreeze last 4 transformer blocks + post-layernorm + attention-pool head
vm = getattr(net.enc, "vision_model", net.enc)  # transformers moved the inner model in newer versions
layers = vm.encoder.layers
train_mods = list(layers[-4:]) + [getattr(vm, n) for n in ("post_layernorm", "head") if getattr(vm, n, None) is not None]
print("stage2 trains", len(train_mods), "modules")
for m in train_mods:
    for p in m.parameters(): p.requires_grad = True
params = [{"params": [p for m in train_mods for p in m.parameters()], "lr": 2e-5}, {"params": list(net.head.parameters()), "lr": 2e-4}]
b2 = run("stage2", 10, params, 2e-5)

rep = {"model": MODEL_ID, "stage1_val": round(b1, 4), "stage2_val": round(b2, 4)}
for s in ("val", "test"):
    a, p = acc(s); rep[s] = round(a, 4)
    up = {}
    if s == "val":
        idx = [i for i, (q, y) in enumerate(S[s]) if q.name.startswith("dc_")]
        rep["val_dashcam_glare_flood>=0.5"] = f"{int((p[idx] >= 0.5).sum())}/{len(idx)}"
        rep["val_dashcam_glare_max"] = round(float(p[idx].max()), 3)
    for pre in ("up7", "kr7", "wm8", "ov8"):
        for ci, c in enumerate(CLASSES):
            idx = [i for i, (q, y) in enumerate(S[s]) if y == ci and q.name.startswith(pre + "_")]
            if idx: up[f"{pre}_{c}"] = f"{int((p[idx] >= 0.9).sum())}/{len(idx)}"
    rep[f"{s}_underpass_flood>=0.9"] = up
torch.save({"model_id": MODEL_ID, "classes": CLASSES, "img": IMG,
            "state_dict": {k: v.half() for k, v in net.state_dict().items()}}, WORK / "waterlogging_siglip_v2_best.pt")
(WORK / "flood_siglip_v2_report.json").write_text(json.dumps(rep, indent=2)); print("FINAL_REPORT", rep)
