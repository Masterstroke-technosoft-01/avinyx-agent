"""Held-out fire/smoke test: live app fire alerts vs live app + SigLIP fire verifier.
Sets (never trained on): cctv_test (fire/smoke/clean/garbage), video_fire_test (fire/normal frames),
citizen photos from hazard_realworld_test / flood_street_v5 / underpass_v7 / hazard_user_floods (no fire in them).
Live results: runs/flood_rule/pipe_copy_*.jsonl (full pipeline) + full-pipeline run on video_fire_test (cached).
Usage: .venv\\Scripts\\python.exe scripts\\eval_fire_siglip.py  -> runs/kaggle_fire_siglip/test_scores.json"""
import json, logging, os, sys
from pathlib import Path
import torch, torch.nn as nn
from PIL import Image
from torchvision import transforms as T
from transformers import SiglipVisionConfig, SiglipVisionModel

ROOT = Path(__file__).resolve().parents[1]; D = ROOT / "datasets"; R = ROOT / "runs/kaggle_fire_siglip"
sys.path.insert(0, str(ROOT)); os.environ.setdefault("YOLO_CONFIG_DIR", str(ROOT / ".ultralytics")); logging.disable(logging.WARNING)
torch.set_num_threads(8)
FIRE = "hazardous_emergency"

# ---- test items: (set, name, path, label in fire/smoke/none) + live fire alert (True/False/None)
items, live = [], {}
dirs = {"realworld": "hazard_realworld_test", "street": "flood_street_v5/test", "underpass": "underpass_v7/test", "user": "hazard_user_floods"}
for x in map(json.loads, open(ROOT / "runs/flood_rule/pipe_copy_citizen.jsonl")):
    p = str(next((D / dirs[x[0]]).rglob(x[2])))
    items.append(("citizen_" + x[0], x[2], p, "none")); live[p] = FIRE in x[5]
cl = json.loads((D / "cctv_test/labels.json").read_text())
for x in map(json.loads, open(ROOT / "runs/flood_rule/pipe_copy_cctv.jsonl")):
    p = str(D / "cctv_test" / x[2]); lab = cl[x[2]]
    items.append(("cctv", x[2], p, lab if lab in ("fire", "smoke") else "none")); live[p] = FIRE in x[5]
VL = R / "video_live.json"
vl = json.loads(VL.read_text()) if VL.exists() else {}
vlab = json.loads((D / "video_fire_test/labels.json").read_text())
todo = [n for n in vlab if n not in vl]
if todo:
    from app.services.orchestrator import orchestrator
    for i, n in enumerate(sorted(todo)):
        r = orchestrator.dispatch_and_orchestrate(str(D / "video_fire_test" / n), "")
        vl[n] = FIRE in ({h["intent"] for h in r.get("hazards") or []} | {r.get("intent")})
        if i % 20 == 0: VL.write_text(json.dumps(vl)); print("video live", i, len(todo), flush=True)
    VL.write_text(json.dumps(vl))
for n, lab in sorted(vlab.items()):
    p = str(D / "video_fire_test" / n); items.append(("video", n, p, "fire" if lab == "fire" else "none")); live[p] = vl[n]

# ---- SigLIP scores (prob of fire + smoke), cached
ck = torch.load(R / "fire_siglip_best.pt", map_location="cpu", weights_only=False)
cls = ck["classes"]; thr = ck["threshold"]
net = nn.Module(); net.enc = SiglipVisionModel(SiglipVisionConfig.from_pretrained(ck["model_id"])); net.head = nn.Linear(768, len(cls))
net.load_state_dict({k: v.float() for k, v in ck["state_dict"].items()}); net.eval()
tf = T.Compose([T.Resize((224, 224), interpolation=T.InterpolationMode.BICUBIC), T.ToTensor(), T.Normalize([0.5] * 3, [0.5] * 3)])
OUT = R / "test_scores.json"
sc = json.loads(OUT.read_text()) if OUT.exists() else {}
for i, (_, _, p, _) in enumerate(items):
    if p in sc: continue
    with torch.no_grad():
        pr = torch.softmax(net.head(net.enc(pixel_values=tf(Image.open(p).convert("RGB")).unsqueeze(0)).pooler_output), 1)[0]
    sc[p] = {c: float(pr[j]) for j, c in enumerate(cls)}
    if i % 100 == 0: OUT.write_text(json.dumps(sc)); print("siglip", i, len(items), flush=True)
OUT.write_text(json.dumps(sc))

def fs(p): return sc[p]["fire"] + sc[p]["smoke"]
print(f"classes {cls}, validation threshold {thr:.3f}")
for t in (thr, 0.5):
    print(f"\n== SigLIP threshold {t:.3f}")
    print(f"{'set':<20}{'label':<7}{'n':>5}{'live':>7}{'SigLIP':>8}{'live AND SigLIP':>17}{'live OR SigLIP':>16}")
    for st in ("cctv", "video", "citizen_realworld", "citizen_street", "citizen_underpass", "citizen_user"):
        for lab in ("fire", "smoke", "none"):
            rr = [p for s, _, p, l in items if s == st and l == lab]
            if not rr: continue
            a = sum(live[p] for p in rr); s_ = sum(fs(p) >= t for p in rr)
            print(f"{st:<20}{lab:<7}{len(rr):>5}{a:>7}{s_:>8}{sum(live[p] and fs(p) >= t for p in rr):>17}{sum(live[p] or fs(p) >= t for p in rr):>16}")
