"""Garbage SigLIP v1 vs v2 on held-out tests (model scores + live-pipeline AGREE/ALONE rules).
Usage: .venv\\Scripts\\python.exe scripts\\eval_garbage_siglip_v2.py   -> runs/kaggle_garbage_siglip_v2/test_scores.json"""
import json, sys
from pathlib import Path
import torch, torch.nn as nn
from PIL import Image
from torchvision import transforms as T
from transformers import SiglipVisionConfig, SiglipVisionModel
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT / "scripts"))
from garbage_siglip import test_items  # noqa: E402
torch.set_num_threads(8)
USER = "C:/Users/Masterstroke/AppData/Local/Temp/claude/s/562716574915/scratchpad/user_garbage.png"
def load(p):
    ck = torch.load(p, map_location="cpu", weights_only=False)
    net = nn.Module(); net.enc = SiglipVisionModel(SiglipVisionConfig.from_pretrained(ck["model_id"])); net.head = nn.Linear(768, 2)
    net.load_state_dict({k: v.float() for k, v in ck["state_dict"].items()}); net.eval(); return net, ck
tf = T.Compose([T.Resize((224, 224), interpolation=T.InterpolationMode.BICUBIC), T.ToTensor(), T.Normalize([0.5] * 3, [0.5] * 3)])
items = list(test_items())
paths = [p for _, _, p, _ in items] + [USER]
scores = {}
for tag, w, outf in (("v1", "runs/kaggle_garbage_siglip/garbage_siglip_best.pt", "runs/kaggle_garbage_siglip/test_scores.json"),
                     ("v2", "runs/kaggle_garbage_siglip_v2/garbage_siglip_v2_best.pt", "runs/kaggle_garbage_siglip_v2/test_scores.json")):
    OUT = ROOT / outf; sc = json.loads(OUT.read_text()) if OUT.exists() else {}
    todo = [p for p in paths if p not in sc]
    if todo:
        net, ck = load(ROOT / w)
        for i, p in enumerate(todo):
            with torch.no_grad():
                sc[p] = float(torch.softmax(net.head(net.enc(pixel_values=tf(Image.open(p).convert("RGB")).unsqueeze(0)).pooler_output), 1)[0, 0])
            if i % 100 == 0: OUT.write_text(json.dumps(sc)); print(tag, i, len(todo), flush=True)
        OUT.write_text(json.dumps(sc)); del net
    scores[tag] = sc
G = "sanitation_waste_overflow"; pipe = {}
for f, k in (("runs/flood_rule/pipe_copy_citizen.jsonl", "cit"), ("runs/flood_rule/pipe_copy_cctv.jsonl", "cctv")):
    for x in map(json.loads, open(ROOT / f)): pipe[(k, x[2])] = G in x[5]
e2e = json.loads((ROOT / "runs/garbage_siglip/garbage_e2e_live.json").read_text())
def live(st, n): return pipe.get(("cctv", n)) if st == "cctv" else e2e.get(n) if st == "citizen_garbage_test" else pipe.get(("cit", n))
print("\nuser photo: v1 %.3f  v2 %.3f" % (scores["v1"][USER], scores["v2"][USER]))
ALONE = {"v1": 0.874, "v2": None}
ALONE["v2"] = torch.load(ROOT / "runs/kaggle_garbage_siglip_v2/garbage_siglip_v2_best.pt", map_location="cpu", weights_only=False)["threshold"]
print("v2 val threshold", ALONE["v2"])
print(f"\n{'set':<22}{'label':<12}{'n':<5}| model>=0.5 v1/v2 | pipeline+AGREE0.5 v1/v2 | ALONE v1/v2 | either v1/v2")
for st in ("citizen_garbage_test", "street_no_garbage", "cctv"):
    for y in (1, 0):
        rr = [(n, p) for s, n, p, yy in items if s == st and yy == y]
        if not rr: continue
        row = [len(rr)]
        for k in ("v1", "v2"): row.append(sum(scores[k][p] >= 0.5 for _, p in rr))
        for k in ("v1", "v2"): row.append(sum(bool(live(st, n)) and scores[k][p] >= 0.5 for n, p in rr))
        for k in ("v1", "v2"): row.append(sum(scores[k][p] >= ALONE[k] for _, p in rr))
        for k in ("v1", "v2"): row.append(sum((bool(live(st, n)) and scores[k][p] >= 0.5) or scores[k][p] >= ALONE[k] for n, p in rr))
        print(f"{st:<22}{'GARBAGE' if y else 'no garbage':<12}{row[0]:<5}| {row[1]}/{row[2]:<12}| {row[3]}/{row[4]:<20}| {row[5]}/{row[6]:<8}| {row[7]}/{row[8]}")
