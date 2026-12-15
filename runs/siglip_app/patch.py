"""Apply SigLIP as the citizen-photo flood model to an app folder (YOLO flood code kept as backup, commented).
Usage: python patch.py <app_root>   (folder that contains app/)"""
import io, sys
from pathlib import Path
F = Path(sys.argv[1]) / "app/services/agents/water_drainage_agent.py"
s = io.open(F, encoding="utf-8", newline="").read()
nl = "\r\n" if "\r\n" in s else "\n"
def rep(old, new):
    global s
    old, new = old.replace("\n", nl), new.replace("\n", nl)
    assert s.count(old) == 1, old[:80]
    s = s.replace(old, new)

rep('''def get_main_flood_model(context: Dict[str, Any]):
    """Citizen photos: v7b (more underpass floods, fewer false alarms). CCTV, or v7b missing: v1, as before."""
    global _waterlogging_v7_model
    if context.get("source", "citizen") != "cctv":
        if _waterlogging_v7_model is None:
            _waterlogging_v7_model = _load_weight("waterlogging_v7b_best.pt")
        if _waterlogging_v7_model:
            return _waterlogging_v7_model
    return get_waterlogging_model()
''', '''SIGLIP_FLOOD_CONF = 0.50   # citizen photos: SigLIP flooding probability (model's own 50% decision point, not tuned on tests)
_siglip_flood_model = None
_siglip_failed = False


class _SiglipProbs:
    def __init__(self, data):
        self.data = data
        self.top1 = int(data.argmax())
        self.top1conf = float(data[self.top1])


class _SiglipResult:
    def __init__(self, data, names):
        self.probs = _SiglipProbs(data)
        self.names = names


class SiglipFloodClassifier:
    """SigLIP-base image encoder + linear head (scripts/kaggle/flood_siglip). Called like a YOLO classifier:
    model(bgr_image, verbose=False)[0].probs / .names, so the existing flood logic works unchanged."""

    def __init__(self, path: str):
        import torch
        from torch import nn
        from torchvision import transforms as T
        from transformers import SiglipVisionConfig, SiglipVisionModel
        ck = torch.load(path, map_location="cpu", weights_only=False)
        enc = SiglipVisionModel(SiglipVisionConfig.from_pretrained(ck["model_id"]))
        head = nn.Linear(enc.config.hidden_size, len(ck["classes"]))
        net = nn.Module(); net.enc, net.head = enc, head
        net.load_state_dict({k: v.float() for k, v in ck["state_dict"].items()})
        self.net = net.eval()
        self.names = dict(enumerate(ck["classes"]))
        self.tf = T.Compose([T.Resize((ck["img"], ck["img"]), interpolation=T.InterpolationMode.BICUBIC),
                             T.ToTensor(), T.Normalize([0.5] * 3, [0.5] * 3)])
        self.torch = torch

    def __call__(self, img, verbose=False, **_):
        from PIL import Image
        import cv2
        pil = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB)) if not isinstance(img, (str, Path)) else Image.open(img).convert("RGB")
        with self.torch.no_grad():
            x = self.tf(pil).unsqueeze(0)
            p = self.torch.softmax(self.net.head(self.net.enc(pixel_values=x).pooler_output), 1)[0]
        return [_SiglipResult(p, self.names)]


def get_siglip_flood_model():
    global _siglip_flood_model, _siglip_failed
    if _siglip_flood_model is None and not _siglip_failed:
        path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "models", "weights", "waterlogging_siglip_best.pt"))
        try:
            _siglip_flood_model = SiglipFloodClassifier(path) if os.path.exists(path) else None
        except Exception as ex:
            print(f"SigLIP flood model failed to load, using YOLO backup: {ex}")
        _siglip_failed = _siglip_flood_model is None
    return _siglip_flood_model


def get_main_flood_model(context: Dict[str, Any]):
    """Citizen photos: SigLIP (falls back to YOLO v7b if SigLIP is missing). CCTV: YOLO v1, as before."""
    global _waterlogging_v7_model
    if context.get("source", "citizen") != "cctv":
        siglip = get_siglip_flood_model()
        if siglip is not None:
            return siglip
        # YOLO backup (previous citizen main model):
        if _waterlogging_v7_model is None:
            _waterlogging_v7_model = _load_weight("waterlogging_v7b_best.pt")
        if _waterlogging_v7_model:
            return _waterlogging_v7_model
    return get_waterlogging_model()
''')

rep('''def average_flood_prob(img) -> float:
    """Confidence that the flood classifiers agree on average, 0 when they do not or one is missing:
    v1 + v5 + v6 >= WL_AVERAGE_CONF, or v1 + v5 + v6 + v7b >= WL_AVERAGE4_CONF."""
    models =''', '''def average_flood_prob(img) -> float:
    """Citizen photos: SigLIP flooding probability when >= SIGLIP_FLOOD_CONF, else 0.
    If SigLIP is unavailable, the YOLO average rule below is used as backup."""
    siglip = get_siglip_flood_model()
    if siglip is not None:
        p = _flood_prob(siglip, img)
        return p if p >= SIGLIP_FLOOD_CONF else 0.0
    # YOLO backup: v1 + v5 + v6 >= WL_AVERAGE_CONF, or v1 + v5 + v6 + v7b >= WL_AVERAGE4_CONF.
    models =''')
rep('''    v7 = get_main_flood_model({})
    if v7 is models[0]:''', '''    v7 = _waterlogging_v7_model or _load_weight("waterlogging_v7b_best.pt")
    if v7 is None or v7 is models[0]:''')
if "from pathlib import Path" not in s:
    s = s.replace("import os" + nl, "import os" + nl + "from pathlib import Path" + nl, 1)
io.open(F, "w", encoding="utf-8", newline="").write(s)
print("patched", F)
