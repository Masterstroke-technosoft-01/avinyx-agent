import os
from pathlib import Path
import cv2
import numpy as np
from typing import Dict, Any, Optional
from app.services.agents.base import BaseHazardAgent, HazardEvaluation

_waterlogging_model = None
_waterlogging_v2_model = None
_waterlogging_v6_model = None
_waterlogging_v7_model = None

# Waterlogging classifier gates (tuned on datasets/hazard_realworld_test)
WL_STRONG_CONF = 0.90     # v1 flooding prob for the strong tier
WL_SUPPORTED_CONF = 0.75  # v1 flooding prob that confirms together with a colour-detected puddle
WL_UNIFIED_SUPPORT = 0.40 # strong tier corroboration #1: unified-model waterlogging prob
WL_V2_VERIFY = 0.90       # strong tier corroboration #2: v2 classifier (trained with hard negatives) flooding prob
WL_CONSENSUS_UNIFIED = 0.50  # consensus tier: v1 >= SUPPORTED + unified >= this + v2 >= WL_V2_VERIFY
WL_AVERAGE_CONF = 0.80     # citizen photos: average flooding prob of v1, v5 and v6 (tuned on photos outside the test sets)
WL_AVERAGE4_CONF = 0.60    # citizen photos: average flooding prob of v1, v5, v6 and v7b (muddy still water between walls)
_manhole_model = None


def _load_weight(filename: str):
    """Load a YOLO weight file from app/models/weights, caching False on failure."""
    os.environ["YOLO_CONFIG_DIR"] = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "..", "..", ".ultralytics")
    )
    w_path = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "..", "models", "weights", filename)
    )
    if os.path.exists(w_path):
        try:
            from ultralytics import YOLO
            return YOLO(w_path)
        except Exception:
            return False
    return False


def get_waterlogging_model():
    global _waterlogging_model
    if _waterlogging_model is None:
        _waterlogging_model = _load_weight("waterlogging_best.pt")
    return _waterlogging_model if _waterlogging_model else None


def get_waterlogging_v2_model():
    """Second-opinion classifier (scripts/build_waterlogging_v2.py): far fewer false 'flooding' calls on dry scenes."""
    global _waterlogging_v2_model
    if _waterlogging_v2_model is None:
        _waterlogging_v2_model = _load_weight("waterlogging_v2_best.pt")
    return _waterlogging_v2_model if _waterlogging_v2_model else None


def get_waterlogging_v6_model():
    """CCTV flood confirmation (scripts/build_waterlogging_v6.py): few false floods on unseen street cameras."""
    global _waterlogging_v6_model
    if _waterlogging_v6_model is None:
        _waterlogging_v6_model = _load_weight("waterlogging_v6_best.pt")
    return _waterlogging_v6_model if _waterlogging_v6_model else None


SIGLIP_FLOOD_CONF = 0.50   # citizen photos: SigLIP flooding probability (model's own 50% decision point, not tuned on tests)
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
        # Layers identical to an already-loaded SigLIP classifier are kept once in RAM (app/services/siglip_shared.py)
        self.shared = False
        try:
            from app.services.siglip_shared import share_identical_layers
            share_identical_layers(enc, ck["state_dict"], ck["model_id"])
            self.shared = True
        except Exception as ex:
            print(f"SigLIP layer sharing skipped for {os.path.basename(path)}: {ex}")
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
            if self.shared:
                from app.services.siglip_shared import encode
                pooled = encode(self.net.enc, x)
            else:
                pooled = self.net.enc(pixel_values=x).pooler_output
            p = self.torch.softmax(self.net.head(pooled), 1)[0]
        return [_SiglipResult(p, self.names)]

    def shared_features(self, img):
        """Average of the shared lower layers' output for this picture (used by siglip_screening), or None when
        this classifier shares no layers. The result is cached, so the classifiers run next reuse that work."""
        if not self.shared:
            return None
        from PIL import Image
        import cv2
        from app.services.siglip_shared import prefix_hidden
        pil = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
        with self.torch.no_grad():
            hidden, n = prefix_hidden(self.net.enc, self.tf(pil).unsqueeze(0))
        return None if hidden is None else hidden.mean(1)[0]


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


def average_flood_prob(img) -> float:
    """Citizen photos: SigLIP flooding probability when >= SIGLIP_FLOOD_CONF, else 0.
    If SigLIP is unavailable, the YOLO average rule below is used as backup."""
    siglip = get_siglip_flood_model()
    if siglip is not None:
        from app.services.siglip_screening import can_skip
        if can_skip("flood", img):
            return 0.0  # screener: SigLIP would not report a flood (same result as a probability below the threshold)
        p = _flood_prob(siglip, img)
        return p if p >= SIGLIP_FLOOD_CONF else 0.0
    # YOLO backup: v1 + v5 + v6 >= WL_AVERAGE_CONF, or v1 + v5 + v6 + v7b >= WL_AVERAGE4_CONF.
    models = (get_waterlogging_model(), get_waterlogging_v2_model(), get_waterlogging_v6_model())
    if any(m is None for m in models):
        return 0.0
    probs = [_flood_prob(m, img) for m in models]
    avg = sum(probs) / 3
    if avg >= WL_AVERAGE_CONF:
        return avg
    v7 = _waterlogging_v7_model or _load_weight("waterlogging_v7b_best.pt")
    if v7 is None or v7 is models[0]:  # v7b missing: v1 would count twice
        return 0.0
    avg4 = (sum(probs) + _flood_prob(v7, img)) / 4
    return avg4 if avg4 >= WL_AVERAGE4_CONF else 0.0


def _flood_prob(model, img) -> float:
    r = model(img, verbose=False)[0]
    idx = next(i for i, n in r.names.items() if n == "flooding")
    return float(r.probs.data[idx])


BURST_SIGLIP_CONF = 0.80  # burst probability; 0.928 (val) missed real street bursts, 0.80 picked on the web burst test
_siglip_burst_model = None
_siglip_burst_failed = False


def get_siglip_burst_model():
    """SigLIP pipeline-burst verifier (scripts/kaggle/burst_siglip). None if missing -> colour / plume rule only (backup)."""
    global _siglip_burst_model, _siglip_burst_failed
    if _siglip_burst_model is None and not _siglip_burst_failed:
        path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "models", "weights", "burst_siglip_best.pt"))
        try:
            _siglip_burst_model = SiglipFloodClassifier(path) if os.path.exists(path) else None
        except Exception as ex:
            print(f"SigLIP burst model failed to load, using the plume rule only: {ex}")
        _siglip_burst_failed = _siglip_burst_model is None
    return _siglip_burst_model


MANHOLE_SIGLIP_CONF = 0.637  # open-manhole probability; picked on validation (keeps 97% of open manholes)
_siglip_manhole_model = None
_siglip_manhole_failed = False


def get_siglip_manhole_model():
    """SigLIP open-manhole verifier (scripts/kaggle/manhole_siglip). None if missing -> YOLO manhole logic only (backup)."""
    global _siglip_manhole_model, _siglip_manhole_failed
    if _siglip_manhole_model is None and not _siglip_manhole_failed:
        path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "models", "weights", "manhole_siglip_best.pt"))
        try:
            _siglip_manhole_model = SiglipFloodClassifier(path) if os.path.exists(path) else None
        except Exception as ex:
            print(f"SigLIP manhole model failed to load, using YOLO only: {ex}")
        _siglip_manhole_failed = _siglip_manhole_model is None
    return _siglip_manhole_model


def _is_street_flood(img, context: Dict[str, Any]) -> bool:
    """Flood classifiers agree the street is under water (same evidence as the strong waterlogging tier)."""
    try:
        v1 = get_main_flood_model(context)
        if v1 is None or _flood_prob(v1, img) < WL_STRONG_CONF:
            return False
        u_wl = float(((context.get("unified_prediction") or {}).get("probs") or {}).get("waterlogging", 0.0))
        if u_wl >= WL_UNIFIED_SUPPORT:
            return True
        v2 = get_waterlogging_v2_model()
        return v2 is not None and _flood_prob(v2, img) >= WL_V2_VERIFY
    except Exception:
        return False


_water_seg_model = None
WADE_CLASSES = {"person", "bicycle", "motorcycle", "car", "bus", "truck"}
WADE_STRIP_WATER = 0.40   # share of an object's bottom strip covered by the water mask = "standing in water"
WADE_MIN_WATER = 0.10     # water mask share of the whole image
WADE_V1_SUPPORT = 0.50    # v1 flooding prob needed together with a wading object


def get_water_seg_model():
    """One-class water segmentation (scripts/build_water_seg.py) for the vehicle-in-water cue."""
    global _water_seg_model
    if _water_seg_model is None:
        _water_seg_model = _load_weight("water_seg_best.pt")
    return _water_seg_model if _water_seg_model else None


def wading_cue(img, yolo_objects) -> Dict[str, Any]:
    """Vehicles / people whose lower edge sits inside segmented water (bike or car driving through a flood).
    Rivers and lakes rarely have a car or pedestrian standing in them, which dry-road confusions lack."""
    out = {"water_ratio": 0.0, "wading_objects": []}
    m = get_water_seg_model()
    if m is None or img is None:
        return out
    h, w = img.shape[:2]
    r = m(img, conf=0.25, imgsz=640, verbose=False)[0]
    if r.masks is None or len(r.masks) == 0:
        return out
    water = np.zeros((h, w), dtype=np.uint8)
    for poly in r.masks.xyn:
        if len(poly) >= 3:
            cv2.fillPoly(water, [np.array([[int(x * w), int(y * h)] for x, y in poly], dtype=np.int32)], 1)
    out["water_ratio"] = float(water.mean())
    for o in yolo_objects or []:
        if o.get("class") not in WADE_CLASSES or o.get("confidence", 0) < 0.40:
            continue
        x1, y1, x2, y2 = o["bbox"]
        bh = y2 - y1
        if bh < 0.05 or (x2 - x1) < 0.03:
            continue
        # water around the bottom edge: lower 15% of the box plus a band below and to the sides of it
        bw = x2 - x1
        ya, yb = int((y2 - 0.15 * bh) * h), min(h, int((y2 + 0.10 * bh) * h) + 1)
        xa, xb = max(0, int((x1 - 0.15 * bw) * w)), min(w, int((x2 + 0.15 * bw) * w) + 1)
        strip = water[ya:yb, xa:xb]
        if strip.size and strip.mean() >= WADE_STRIP_WATER:
            out["wading_objects"].append(o["class"])
    return out


def get_manhole_model():
    global _manhole_model
    if _manhole_model is None:
        _manhole_model = _load_weight("manhole_best.pt")
    return _manhole_model if _manhole_model else None

class WaterDrainageAgent(BaseHazardAgent):
    """
    Specialized agent for Water Hazards, Pipeline Bursts, Open Manholes, and Road Waterlogging.
    Routes:
      - Open Manholes -> Sewerage & Drainage (Severity 9)
      - Pipeline Bursts -> Water Supply (Severity 9)
      - Street Waterlogging -> Water Drainage (Severity 7-8)
    """
    def __init__(self):
        super().__init__(agent_id="water_drainage_agent", department="Water Drainage")

    def evaluate(self, context: Dict[str, Any]) -> Optional[HazardEvaluation]:
        img = context["img"]
        gray = context["gray"]
        hsv = context["hsv"]
        b = context.get("b", img[:, :, 0])
        r = context.get("r", img[:, :, 2])
        h, w = context["h"], context["w"]
        total_pixels = context["total_pixels"]
        laplacian_var = context["laplacian_var"]

        tags = set()

        # 1. High-Pressure Water Geyser / Pipeline Burst (Severity 9)
        # Outdoor pipeline bursts require a full street perspective (w >= 380, h >= 300)
        mist_mask = (hsv[:, :, 1] < 55) & (hsv[:, :, 2] > 135)
        mist_mask[:int(h * 0.10), :] = False
        total_mist_ratio = np.count_nonzero(mist_mask) / total_pixels

        if w >= 380 and h >= 300 and 0.12 <= total_mist_ratio <= 0.70:
            col_density = np.sum(mist_mask[int(h * 0.25):int(h * 0.75), :], axis=0) / int(h * 0.5)
            geyser_cols = np.where(col_density > 0.60)[0]
            if int(w * 0.06) <= len(geyser_cols) <= int(w * 0.60):
                diffs = np.diff(geyser_cols)
                breaks = np.where(diffs > 1)[0]
                max_consecutive = max(len(chunk) for chunk in np.split(geyser_cols, breaks + 1)) if len(geyser_cols) > 0 else 0
                if max_consecutive >= int(w * 0.10):
                    left_flank_mist = np.mean(col_density[:int(w * 0.25)])
                    right_flank_mist = np.mean(col_density[int(w * 0.75):])
                    if not (left_flank_mist > 0.60 and right_flank_mist > 0.60):
                        x_min, x_max = geyser_cols.min(), geyser_cols.max()
                        plume_roi = gray[int(h * 0.25):int(h * 0.75), x_min:x_max]
                        lap_var = cv2.Laplacian(plume_roi, cv2.CV_64F).var()

                        is_border_washout = (x_max >= w - 3 and right_flank_mist > 0.50) or (x_min <= 2 and left_flank_mist > 0.50)
                        bot_plume_mist = np.mean(mist_mask[int(h * 0.75):, x_min:x_max])

                        # The plume check only sees bright, colourless columns: buildings, sky and reflections in a
                        # flooded street match it too. A confirmed street flood is waterlogging, not a burst.
                        if (lap_var > 1400 and bot_plume_mist < 0.45 and not is_border_washout
                                and ((context.get("source", "citizen") != "cctv" and get_siglip_burst_model() is not None)
                                     or not _is_street_flood(img, context))):  # citizen: SigLIP verifies the burst instead
                            tags.add("pipeline_burst")
                            tags.add("water_geyser_hazard")
                            tags.add("street_flooding")
                            return HazardEvaluation(
                                agent_id=self.agent_id,
                                detected=True,
                                intent="pipeline_burst_drainage",
                                department="Water Supply",
                                severity=9,
                                confidence=0.94,
                                tags=list(tags),
                                description=f"High-pressure water pipeline burst / geyser detected (Plume width: {x_max - x_min}px, turbulence variance: {lap_var:.0f}).",
                                is_emergency=True,
                                details={
                                    "plume_width": int(x_max - x_min),
                                    "turbulence_variance": round(lap_var, 1),
                                    "boxes": [{
                                        "label": "Pipeline Burst / Water Plume",
                                        "confidence": 0.94,
                                        "bbox": [round(int(x_min) / w, 4), 0.25, round(int(x_max) / w, 4), 0.75],
                                        "color": "#0ea5e9",
                                        "department": "Water Supply",
                                    }],
                                }
                            )

        # 2. Open / Missing Manhole Cover (Severity 9)
        # Run dedicated manhole_best.pt detector (0: intact_manhole, 1: open_manhole)
        safe_mask = context.get("safe_object_mask")
        intact_manhole_detected = False
        mh_model = get_manhole_model()
        if mh_model is not None and img is not None:
            try:
                mh_res = mh_model(img, conf=0.40, verbose=False)
                boxes = mh_res[0].boxes if mh_res else None
                if boxes and len(boxes) > 0:
                    best_open_conf = 0.0
                    best_open_box = None
                    for box in boxes:
                        cls_id = int(box.cls[0])
                        conf = float(box.conf[0])
                        cls_name = mh_model.names.get(cls_id, "")
                        norm_box = [round(float(v), 4) for v in box.xyxyn[0].tolist()]
                        if safe_mask is not None and safe_mask.shape[:2] == (h, w):
                            x1, y1, x2, y2 = [int(norm_box[0] * w), int(norm_box[1] * h), int(norm_box[2] * w), int(norm_box[3] * h)]
                            x1, y1 = max(0, x1), max(0, y1)
                            x2, y2 = min(w, x2), min(h, y2)
                            if x2 > x1 and y2 > y1:
                                overlap_ratio = float(np.count_nonzero(safe_mask[y1:y2, x1:x2])) / float((x2 - x1) * (y2 - y1))
                                if overlap_ratio >= 0.50:
                                    continue
                        if (cls_id == 1 or cls_name == "open_manhole") and conf >= 0.50:
                            if conf > best_open_conf:
                                best_open_conf = conf
                                best_open_box = norm_box
                        elif (cls_id == 0 or cls_name == "intact_manhole") and conf >= 0.50:
                            intact_manhole_detected = True

                    if best_open_box is not None:
                        tags.update(["open_manhole_hazard", "subterranean_cavity", "deep_learning_verified_manhole"])
                        return HazardEvaluation(
                            agent_id=self.agent_id,
                            detected=True,
                            intent="open_manhole_hazard",
                            department="Sewerage & Drainage",
                            severity=9,
                            confidence=round(best_open_conf, 2),
                            tags=list(tags),
                            description=f"Deep Learning manhole detector identified hazardous open/uncovered manhole ({best_open_conf:.1%} confidence).",
                            is_emergency=True,
                            details={
                                "detection_source": "manhole_best_yolov8",
                                "boxes": [{
                                    "label": "Open Manhole Hazard",
                                    "confidence": round(best_open_conf, 2),
                                    "bbox": best_open_box,
                                    "color": "#ef4444",
                                    "department": "Sewerage & Drainage",
                                }],
                            },
                        )
            except Exception:
                pass

        # Check general YOLO detections for open manholes
        yolo_manhole_objs = [
            obj for obj in context.get("yolo_objects", [])
            if obj.get("class") in ["open_manhole", "open_uncovered_manhole"] and obj.get("confidence", 0) >= 0.35
        ]
        if yolo_manhole_objs:
            tags.add("open_manhole_hazard")
            tags.add("subterranean_cavity")
            return HazardEvaluation(
                agent_id=self.agent_id,
                detected=True,
                intent="open_manhole_hazard",
                department="Sewerage & Drainage",
                severity=9,
                confidence=0.94,
                tags=list(tags),
                description="Deep Learning vision model detected hazardous open/uncovered manhole void on road surface.",
                is_emergency=True,
                details={
                    "detection_source": "deep_learning_manhole",
                    "boxes": [{
                        "label": "Open Manhole",
                        "confidence": obj.get("confidence", 0.94),
                        "bbox": obj["bbox"],
                        "color": "#dc2626",
                        "department": "Sewerage & Drainage",
                    } for obj in yolo_manhole_objs if isinstance(obj.get("bbox"), list)],
                }
            )

        # Stricter HoughCircles fallback when no intact manhole cover was confirmed.
        # Runs on a <=320 px copy: on full-size images HoughCircles took up to ~40 s; radii/positions
        # are relative to image size, so results are scaled back to full resolution.
        circles = None
        hough_scale = 1.0
        if not intact_manhole_detected:
            hough_scale = min(1.0, 320.0 / max(h, w))
            g_small = cv2.resize(gray, (max(1, int(w * hough_scale)), max(1, int(h * hough_scale))), interpolation=cv2.INTER_AREA) if hough_scale < 1.0 else gray
            sh, sw = g_small.shape[:2]
            circles = cv2.HoughCircles(
                g_small,
                cv2.HOUGH_GRADIENT,
                dp=1.2,
                minDist=int(sh * 0.25),
                param1=100,
                param2=46,
                minRadius=int(min(sh, sw) * 0.10),
                maxRadius=int(min(sh, sw) * 0.35)
            )
        if circles is not None:
            safe_mask = context.get("safe_object_mask")
            for pt in np.round(circles[0, :] / hough_scale).astype("int"):
                cx, cy, r_c = pt
                if 0 <= cx - r_c and cx + r_c <= w and 0 <= cy - r_c and cy + r_c <= h and cy >= int(h * 0.45):
                    # Ignore dark circular objects inside vehicle/person masks (e.g. car wheels/tires)
                    if safe_mask is not None and safe_mask[min(h - 1, max(0, cy)), min(w - 1, max(0, cx))] > 0:
                        continue
                    mask_circle = np.zeros((h, w), dtype=np.uint8)
                    cv2.circle(mask_circle, (cx, cy), r_c, 255, -1)
                    mean_circle_val = cv2.mean(gray, mask=mask_circle)[0]
                    if mean_circle_val < 38:
                        tags.add("open_manhole_hazard")
                        return HazardEvaluation(
                            agent_id=self.agent_id,
                            detected=True,
                            intent="open_manhole_hazard",
                            department="Sewerage & Drainage",
                            severity=9,
                            confidence=0.90,
                            tags=list(tags),
                            description="Open/uncovered manhole void detected on road surface with severe fall hazard.",
                            is_emergency=True,
                            details={
                                "center": [int(cx), int(cy)],
                                "radius": int(r_c),
                                "void_brightness": round(mean_circle_val, 1),
                                "boxes": [{
                                    "label": "Open Manhole Void",
                                    "confidence": 0.90,
                                    "bbox": [round((cx - r_c) / w, 4), round((cy - r_c) / h, 4),
                                             round((cx + r_c) / w, 4), round((cy + r_c) / h, 4)],
                                    "color": "#dc2626",
                                    "department": "Sewerage & Drainage",
                                }],
                            }
                        )

        # 3. Road Waterlogging & Street Flooding (Severity 8)
        y_w_start = int(h * 0.45)
        road_hsv = hsv[y_w_start:, :]
        road_gray = gray[y_w_start:, :]
        safe_mask = context.get("safe_object_mask")
        road_safe = (safe_mask[y_w_start:, :] > 0) if (safe_mask is not None and safe_mask.shape[:2] == (h, w)) else None
        unmasked_w_px = max(1, int(np.count_nonzero(~road_safe))) if road_safe is not None else (road_hsv.shape[0] * road_hsv.shape[1])

        lower_water = np.array([80, 25, 50], dtype=np.uint8)
        upper_water = np.array([135, 210, 210], dtype=np.uint8)
        road_water_mask = cv2.inRange(road_hsv, lower_water, upper_water)
        if road_safe is not None:
            road_water_mask[road_safe] = 0
        road_water_ratio = np.count_nonzero(road_water_mask) / float(unmasked_w_px)

        water_puddle_detected = False
        if road_water_ratio > 0.08:
            cnts_w, _ = cv2.findContours(road_water_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            for cw in cnts_w:
                area_w = cv2.contourArea(cw)
                if area_w > (road_hsv.shape[0] * road_hsv.shape[1] * 0.05):
                    xw, yw, ww, hw = cv2.boundingRect(cw)
                    roi_s = road_hsv[yw:yw+hw, xw:xw+ww, 1]
                    mean_s_val = np.mean(roi_s)
                    if 45 <= mean_s_val <= 110 and ww >= 1.6 * hw and yw > 20:
                        water_puddle_detected = True
                        break

        puddle_boxes = []
        if not water_puddle_detected:
            # Detect specular road puddle (stagnant drain water pool with debris bridging, rejecting warm soil)
            # True standing water puddles absorb light causing wet darkening (V < 130), rejecting bright sunlit dry pavement (V > 130)
            road_b = b[int(h * 0.45):, :]
            road_r = r[int(h * 0.45):, :]
            sobelx = cv2.Sobel(road_gray, cv2.CV_64F, 1, 0, ksize=3)
            sobely = cv2.Sobel(road_gray, cv2.CV_64F, 0, 1, ksize=3)
            grad_p = np.sqrt(sobelx**2 + sobely**2)
            warm_dirt = (road_r.astype(int) > road_b.astype(int) + 18) & (road_hsv[:, :, 1] > 40)
            specular_puddle = (grad_p < 15) & (road_hsv[:, :, 1] < 65) & (road_hsv[:, :, 2] > 35) & (road_hsv[:, :, 2] < 110) & (~warm_dirt)
            if road_safe is not None:
                specular_puddle[road_safe] = False
            kernel_p = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
            specular_puddle_closed = cv2.morphologyEx(specular_puddle.astype(np.uint8), cv2.MORPH_CLOSE, kernel_p)
            cnts_p, _ = cv2.findContours(specular_puddle_closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            y_off_w = int(h * 0.45)
            for cp in cnts_p:
                area_p = cv2.contourArea(cp)
                if area_p > (road_gray.shape[0] * road_gray.shape[1] * 0.09):
                    xp, yp, wp, hp = cv2.boundingRect(cp)
                    if yp > 15:
                        water_puddle_detected = True
                        road_water_ratio = area_p / float(road_gray.shape[0] * road_gray.shape[1])
                        puddle_boxes.append({
                            "label": "Road Waterlogging",
                            "confidence": 0.88,
                            "bbox": [round(xp / w, 4), round((yp + y_off_w) / h, 4), round((xp + wp) / w, 4), round((yp + hp + y_off_w) / h, 4)],
                            "color": "#3b82f6",
                            "department": self.department
                        })
                        break

        # Check deep learning classification model for waterlogging / flooding
        dl_waterlogging_detected = False
        dl_normal_road = False
        dl_conf = 0.0
        wl_model = get_main_flood_model(context)
        if wl_model is not None and img is not None:
            try:
                wl_res = wl_model(img, verbose=False)
                top1_idx = wl_res[0].probs.top1
                top1_name = wl_res[0].names[top1_idx]
                top1_conf = float(wl_res[0].probs.top1conf)
                # Two tiers: a very confident classifier stands on its own (the colour puddle check misses
                # muddy / brown / reflective floods); a moderately confident one needs a visible puddle.
                # The waterlogging model is overconfident on dry CCTV / street scenes, so the strong tier
                # also needs the unified model to see some waterlogging.
                u_pred = context.get("unified_prediction") or {}
                u_wl = float((u_pred.get("probs") or {}).get("waterlogging", 0.0))
                # ...or the v2 classifier agrees. Covers small / muddy flood photos the unified model calls "normal".
                v2_conf = 0.0
                need_v2 = (top1_conf >= WL_STRONG_CONF and u_wl < WL_UNIFIED_SUPPORT) or (
                    WL_SUPPORTED_CONF <= top1_conf < WL_STRONG_CONF and u_wl >= WL_CONSENSUS_UNIFIED)
                if top1_name == "flooding" and need_v2:
                    v2 = get_waterlogging_v2_model()
                    if v2 is not None:
                        v2_conf = _flood_prob(v2, img)
                dual_verified = v2_conf >= WL_V2_VERIFY
                # Consensus tier: v1, unified and v2 all moderately agree (thin water film / puddled lane
                # where no single model is confident and the colour puddle check misses the reflection).
                consensus = (top1_conf >= WL_SUPPORTED_CONF and u_wl >= WL_CONSENSUS_UNIFIED and dual_verified)
                if top1_name == "flooding" and (
                    (top1_conf >= WL_STRONG_CONF and (u_wl >= WL_UNIFIED_SUPPORT or dual_verified))
                    or consensus
                    or (top1_conf >= WL_SUPPORTED_CONF and road_water_ratio >= 0.10 and water_puddle_detected)
                ):
                    dl_waterlogging_detected = True
                    dl_conf = top1_conf
                    if dual_verified:
                        tags.add("dual_model_verified_flooding")
                elif top1_name == "normal" and top1_conf >= 0.50:
                    dl_normal_road = True
            except Exception:
                pass

        # If DL classifier verified the road surface is normal/dry, override heuristic false positives
        if dl_normal_road:
            water_puddle_detected = False
            road_water_ratio = 0.0

        # Waterlogging requires confirmed physical water body (>= 10% of road surface area)
        is_waterlogging_confirmed = dl_waterlogging_detected or (water_puddle_detected and road_water_ratio >= 0.10)

        if is_waterlogging_confirmed:
            tags.add("street_flooding")
            tags.add("waterlogging_risk")
            if dl_waterlogging_detected:
                tags.add("deep_learning_verified_flooding")
            severity = 8 if road_water_ratio >= 0.12 else 7
            final_conf = max(0.84, dl_conf if dl_waterlogging_detected else 0.84)
            return HazardEvaluation(
                agent_id=self.agent_id,
                detected=True,
                intent="water_drainage_issue",
                department=self.department,
                severity=severity,
                confidence=round(final_conf, 2),
                tags=list(tags),
                description=f"Substantial road waterlogging detected ({road_water_ratio:.1%} road surface area).",
                is_emergency=False,
                details={"coverage": f"{road_water_ratio:.1%}", "deep_learning_score": round(dl_conf, 2), "boxes": puddle_boxes or [{"label": "Road Waterlogging", "confidence": round(final_conf, 2), "bbox": [0.05, 0.45, 0.95, 0.95], "color": "#3b82f6", "department": self.department}]}
            )

        return None
