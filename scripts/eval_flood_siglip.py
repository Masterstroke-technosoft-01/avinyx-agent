"""Model-level flood test: SigLIP vs YOLO flood classifiers on the held-out photo sets of eval_flood_v7.py.
Nothing in app/ is touched. Usage: .venv\\Scripts\\python.exe scripts\\eval_flood_siglip.py
Writes per-photo scores to runs/kaggle_flood_siglip/heldout_scores.json.
"""
import json, sys, time
from pathlib import Path
import torch, torch.nn as nn
from PIL import Image
from torchvision import transforms as T
from transformers import SiglipVisionConfig, SiglipVisionModel
from ultralytics import YOLO

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from eval_flood_v7 import sets  # noqa: E402

W = ROOT / "app/models/weights"
CK = ROOT / "runs/kaggle_flood_siglip/waterlogging_siglip_best.pt"
OUT = ROOT / "runs/kaggle_flood_siglip/heldout_scores.json"
torch.set_num_threads(8)

class SiglipFlood(nn.Module):
    def __init__(self, ck):
        super().__init__()
        self.enc = SiglipVisionModel(SiglipVisionConfig.from_pretrained(ck["model_id"]))
        self.head = nn.Linear(self.enc.config.hidden_size, len(ck["classes"]))
        self.load_state_dict({k: v.float() for k, v in ck["state_dict"].items()})
        self.tf = T.Compose([T.Resize((ck["img"], ck["img"]), interpolation=T.InterpolationMode.BICUBIC), T.ToTensor(), T.Normalize([0.5] * 3, [0.5] * 3)])
        self.flood_idx = ck["classes"].index("flooding")
    @torch.no_grad()
    def prob(self, path):
        x = self.tf(Image.open(path).convert("RGB")).unsqueeze(0)
        return float(torch.softmax(self.head(self.enc(pixel_values=x).pooler_output), 1)[0, self.flood_idx])

ck = torch.load(CK, map_location="cpu", weights_only=False)
sig = SiglipFlood(ck).eval()
yolos = {"v1": W / "waterlogging_best.pt", "v7b": W / "waterlogging_v7b_best.pt", "v8b": ROOT / "runs/kaggle_flood_v8/waterlogging_v8b_best.pt"}
yolos = {k: YOLO(str(p)) for k, p in yolos.items()}
def yprob(m, p):
    r = m.predict(str(p), imgsz=224, verbose=False)[0]
    return float(r.probs.data[next(i for i, n in r.names.items() if n in ("flooding", "waterlogging"))])

rows, t_sig = [], []
for group, lab, p in sets():
    t0 = time.perf_counter(); s = sig.prob(p); t_sig.append(time.perf_counter() - t0)
    rows.append({"set": group, "label": lab, "file": p.name, "siglip": round(s, 4), **{k: round(yprob(m, p), 4) for k, m in yolos.items()}})
OUT.write_text(json.dumps(rows, indent=1))

models = ["siglip", *yolos]
print(f"SigLIP CPU time per photo: median {sorted(t_sig)[len(t_sig)//2]*1000:.0f} ms")
for thr in (0.5, 0.9):
    print(f"\n== flood if score >= {thr}")
    print(f"{'set':<11}{'label':<7}{'n':>4} " + "".join(f"{m:>8}" for m in models))
    for g in ("underpass", "realworld", "street", "user"):
        for lab in ("flood", "other"):
            rs = [r for r in rows if r["set"] == g and r["label"] == lab]
            if rs: print(f"{g:<11}{lab:<7}{len(rs):>4} " + "".join(f"{sum(r[m] >= thr for r in rs):>8}" for m in models))
    fl = [r for r in rows if r["label"] == "flood"]; ot = [r for r in rows if r["label"] == "other"]
    print(f"{'ALL':<11}{'flood':<7}{len(fl):>4} " + "".join(f"{sum(r[m] >= thr for r in fl):>8}" for m in models))
    print(f"{'ALL':<11}{'false':<7}{len(ot):>4} " + "".join(f"{sum(r[m] >= thr for r in ot):>8}" for m in models))
for r in rows:
    if r["set"] == "user": print(r)
