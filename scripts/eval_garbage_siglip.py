"""Held-out garbage test: live app vs live app + SigLIP garbage verifier (garbage only if YOLO pipeline AND SigLIP agree).
Usage: .venv\\Scripts\\python.exe scripts\\eval_garbage_siglip.py   -> runs/kaggle_garbage_siglip/test_scores.json"""
import json, sys
from pathlib import Path
import torch, torch.nn as nn
from PIL import Image
from torchvision import transforms as T
from transformers import SiglipVisionConfig, SiglipVisionModel
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT / "scripts"))
from garbage_siglip import test_items  # noqa: E402
torch.set_num_threads(8)
ck = torch.load(ROOT / "runs/kaggle_garbage_siglip/garbage_siglip_best.pt", map_location="cpu", weights_only=False)
net = nn.Module(); net.enc = SiglipVisionModel(SiglipVisionConfig.from_pretrained(ck["model_id"])); net.head = nn.Linear(768, 2)
net.load_state_dict({k: v.float() for k, v in ck["state_dict"].items()}); net.eval()
tf = T.Compose([T.Resize((224, 224), interpolation=T.InterpolationMode.BICUBIC), T.ToTensor(), T.Normalize([0.5] * 3, [0.5] * 3)])
OUT = ROOT / "runs/kaggle_garbage_siglip/test_scores.json"
sc = json.loads(OUT.read_text()) if OUT.exists() else {}
items = list(test_items())
for i, (_, n, p, _) in enumerate(items):
    if p in sc: continue
    with torch.no_grad():
        sc[p] = float(torch.softmax(net.head(net.enc(pixel_values=tf(Image.open(p).convert("RGB")).unsqueeze(0)).pooler_output), 1)[0, 0])
    if i % 100 == 0: OUT.write_text(json.dumps(sc))
OUT.write_text(json.dumps(sc))
G = "sanitation_waste_overflow"; pipe = {}
for f, k in (("runs/flood_rule/pipe_copy_citizen.jsonl", "cit"), ("runs/flood_rule/pipe_copy_cctv.jsonl", "cctv")):
    for x in map(json.loads, open(ROOT / f)): pipe[(k, x[2])] = G in x[5]
e2e = json.loads((ROOT / "runs/garbage_siglip/garbage_e2e_live.json").read_text())
def live(st, n): return pipe.get(("cctv", n)) if st == "cctv" else e2e.get(n) if st == "citizen_garbage_test" else pipe.get(("cit", n))
for thr in (ck["threshold"], 0.5):
    print(f"\n== SigLIP threshold {thr:.3f}" + (" (picked on validation)" if thr == ck["threshold"] else " (plain 50%)"))
    for st in ("citizen_garbage_test", "street_no_garbage", "cctv"):
        for y in (1, 0):
            rr = [(n, p) for s, n, p, yy in items if s == st and yy == y and live(st, n) is not None]
            if not rr: continue
            l = sum(live(st, n) for n, p in rr); b = sum(live(st, n) and sc[p] >= thr for n, p in rr)
            print(f"{st:<22}{'GARBAGE' if y else 'no garbage':<12}n={len(rr):<4} live={l:<4} live+SigLIP={b}")
