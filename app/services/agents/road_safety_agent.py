import cv2
import os
import numpy as np
from typing import Dict, Any, Optional
from app.core.logging import logger
from app.services.agents.base import BaseHazardAgent, HazardEvaluation

_pothole_model = None

def get_pothole_model():
    global _pothole_model
    if _pothole_model is None:
        ph_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "models", "weights", "pothole_best.pt"))
        if os.path.exists(ph_path):
            try:
                from ultralytics import YOLO
                _pothole_model = YOLO(ph_path)
            except Exception:
                _pothole_model = False
        else:
            _pothole_model = False
    return _pothole_model if _pothole_model else None


# ---- pothole detector (scripts/kaggle/pothole_det, YOLOv8s boxes) + SigLIP v2 crop check (scripts/kaggle/pothole_siglip)
POTHOLE_DET_BOX_CONF = 0.25   # boxes drawn for a confirmed pothole
POTHOLE_DET_CONF = 0.35       # a detector box this strong can report a pothole on its own ...
POTHOLE_CROP_CONF = 0.30      # ... if the SigLIP v2 pothole model also sees a pothole in the zoomed box
VIDEO_ROAD_Y = (0.40, 0.92)   # video frames: box centre must be on the road (not sky / bonnet)
POTHOLE_V2_AGREE = 0.15       # photos: the old whole-photo classifier must be backed by SigLIP v2 (whole photo) >= this.
                              # Full-pipeline test photos: street false potholes 19 -> 3 / 213, citizen potholes 102 -> 93 / 126
_pothole_det = None
_pothole_siglip = None


def get_pothole_detector():
    global _pothole_det
    if _pothole_det is None:
        p = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "models", "weights", "pothole_det_best.pt"))
        try:
            from ultralytics import YOLO
            _pothole_det = YOLO(p) if os.path.exists(p) else False
        except Exception:
            _pothole_det = False
    return _pothole_det or None


def get_pothole_siglip():
    global _pothole_siglip
    if _pothole_siglip is None:
        p = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "models", "weights", "pothole_siglip_best.pt"))
        try:
            from app.services.agents.water_drainage_agent import SiglipFloodClassifier
            _pothole_siglip = SiglipFloodClassifier(p) if os.path.exists(p) else False
        except Exception:
            _pothole_siglip = False
    return _pothole_siglip or None


def pothole_boxes(img, video: bool = False):
    """[(conf, [x1, y1, x2, y2] normalised)] from the pothole detector, strongest first (>= POTHOLE_DET_BOX_CONF)."""
    m = get_pothole_detector()
    if m is None or img is None:
        return []
    r = m.predict(img, conf=POTHOLE_DET_BOX_CONF, imgsz=640, verbose=False)[0]
    out = [(round(float(c), 3), [round(float(v), 4) for v in b]) for c, b in zip(r.boxes.conf.tolist(), r.boxes.xyxyn.tolist())]
    if video:
        out = [o for o in out if VIDEO_ROAD_Y[0] <= (o[1][1] + o[1][3]) / 2 <= VIDEO_ROAD_Y[1]]
    return sorted(out, key=lambda o: -o[0])


def merge_overlapping_boxes(boxes, iou: float = 0.40):
    """One box per pothole: a large pothole is sometimes found twice with partly overlapping boxes."""
    out = []
    for conf, bb in boxes:  # strongest first
        bb, i = list(bb), 0
        while i < len(out):
            c2, b2 = out[i]
            inter = max(0.0, min(bb[2], b2[2]) - max(bb[0], b2[0])) * max(0.0, min(bb[3], b2[3]) - max(bb[1], b2[1]))
            union = (bb[2] - bb[0]) * (bb[3] - bb[1]) + (b2[2] - b2[0]) * (b2[3] - b2[1]) - inter
            if union > 0 and inter / union >= iou:
                bb = [min(bb[0], b2[0]), min(bb[1], b2[1]), max(bb[2], b2[2]), max(bb[3], b2[3])]
                conf = max(conf, c2)
                out.pop(i)
                i = 0  # the larger box may now overlap another one
            else:
                i += 1
        out.append((conf, bb))
    return sorted(out, key=lambda o: -o[0])


def crop_pothole_prob(img, box) -> float:
    """SigLIP v2 pothole probability on the box, zoomed out x2 so the model sees some road around it."""
    m = get_pothole_siglip()
    if m is None:
        return 0.0
    h, w = img.shape[:2]
    x1, y1, x2, y2 = box[0] * w, box[1] * h, box[2] * w, box[3] * h
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    s = max(x2 - x1, y2 - y1, 96) * 1.0
    a, b = int(max(0, cx - s)), int(max(0, cy - s))
    c, d = int(min(w, cx + s)), int(min(h, cy + s))
    if c - a < 16 or d - b < 16:
        return 0.0
    r = m(img[b:d, a:c])[0]
    return float(r.probs.data[[k for k, v in r.names.items() if v == "pothole"][0]])


class RoadSafetyAgent(BaseHazardAgent):
    """
    Specialized agent for Potholes, Road Fractures, Traffic Safety Equipment, and Road Signs.
    Domain: Roads & Infrastructure (Severity 3-7)
    """
    def __init__(self):
        super().__init__(agent_id="road_safety_agent", department="Roads & Infrastructure")

    def evaluate(self, context: Dict[str, Any]) -> Optional[HazardEvaluation]:
        img = context["img"]
        gray = context["gray"]
        hsv = context["hsv"]
        h, w = context["h"], context["w"]
        total_pixels = context["total_pixels"]
        laplacian_var = context["laplacian_var"]
        mean_brightness = context["mean_brightness"]
        traffic_cones = context.get("traffic_cones_detected", 0)

        tags = set()
        details = {}

        # 1. Traffic Safety Cones (Road Demarcation - NOT an emergency)
        if traffic_cones > 0:
            tags.add("traffic_cones_present")
            tags.add("road_work_in_progress")
            return HazardEvaluation(
                agent_id=self.agent_id,
                detected=True,
                intent="road_safety_equipment",
                department=self.department,
                severity=3,
                confidence=0.88,
                tags=list(tags),
                description=f"Road demarcation / traffic safety cones identified ({traffic_cones} cones detected). Road work zone active.",
                is_emergency=False,
                details={
                    "traffic_cones_count": traffic_cones,
                    "boxes": [{
                        "label": "Traffic Cone",
                        "confidence": 0.88,
                        "bbox": bb,
                        "color": "#f97316",
                        "department": self.department,
                    } for bb in context.get("traffic_cone_boxes", [])],
                }
            )

        # 2. Potholes & Structural Asphalt Cavities (Severity 7)
        # Deep Learning Evaluation (requires high confidence >= 0.92 or verified cavity presence)
        dl_pothole_detected = False
        dl_plain_road = False
        dl_conf = 0.0
        ph_model = get_pothole_model()
        if ph_model is not None and img is not None:
            try:
                ph_res = ph_model(img, verbose=False)
                top1_idx = ph_res[0].probs.top1
                top1_name = ph_res[0].names[top1_idx]
                top1_conf = float(ph_res[0].probs.top1conf)
                if top1_name == "Pothole" and top1_conf >= 0.75:  # v2 model (real-photo trained): 0.92 -> 0.75
                    dl_pothole_detected = True
                    dl_conf = top1_conf
                    sg = get_pothole_siglip()
                    if sg is not None and not context.get("video_frame"):
                        r2 = sg(img)[0]
                        p2 = float(r2.probs.data[[k for k, v in r2.names.items() if v == "pothole"][0]])
                        details["siglip_v2_pothole"] = round(p2, 3)
                        if p2 < POTHOLE_V2_AGREE:
                            dl_pothole_detected = False  # second model disagrees (road texture, shadows, debris)
                            dl_conf = 0.0
                            details["classifier_vetoed_by_siglip_v2"] = round(top1_conf, 3)
                elif top1_name == "Plain" and top1_conf >= 0.65:
                    dl_plain_road = True
            except Exception:
                pass

        video = bool(context.get("video_frame"))
        det = context.get("pothole_det_boxes")
        if det is None:
            try:
                det = pothole_boxes(img, video=video)
            except Exception as ex:
                logger.warning(f"Pothole detector failed: {ex}")
                det = []
        det_verified, det_crop = None, 0.0
        for conf_b, bb in det[:3]:
            if conf_b < POTHOLE_DET_CONF:
                break
            try:
                p = crop_pothole_prob(img, bb)
            except Exception:
                p = 0.0
            if p >= POTHOLE_CROP_CONF:
                det_verified, det_crop = (conf_b, bb), p
                break
        det_boxes = [{
            "label": "Pothole",
            "confidence": conf_b,
            "bbox": bb,
            "color": "#a855f7",
            "department": self.department,
        } for conf_b, bb in (det if video else merge_overlapping_boxes(det))[:6]]

        if video:
            # Dashcam / phone video: only the detector + crop check reports potholes (whole-frame classifiers
            # and the dark-contour rule gave false alarms on shadows, wet road and snow).
            if det_verified is None:
                return None
            conf_v = round(max(det_verified[0], det_crop), 2)
            return HazardEvaluation(
                agent_id=self.agent_id, detected=True, intent="road_hazard_pothole", department=self.department,
                severity=7, confidence=max(0.86, conf_v),
                tags=["pothole_cavity_detected", "road_cracks_detected", "detector_verified_pothole"],
                description=f"Pothole detector found {len([d for d in det if d[0] >= POTHOLE_DET_CONF])} pothole(s) on the road "
                            f"(box {det_verified[0]:.0%}, close-up check {det_crop:.0%}).",
                is_emergency=False,
                details={"detector_confidence": det_verified[0], "crop_confidence": round(det_crop, 3),
                         "dl_confidence": None, "boxes": det_boxes})

        if mean_brightness > 45:
            road_top = int(h * 0.45)
            road_gray = gray[road_top:, :]
            edges = cv2.Canny(road_gray, 50, 150)
            edge_ratio = np.count_nonzero(edges) / float(road_gray.shape[0] * road_gray.shape[1])

            _, thresh = cv2.threshold(road_gray, 65, 255, cv2.THRESH_BINARY_INV)
            contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

            isolated_cavity_ratio = 0.0
            for c in contours:
                a = cv2.contourArea(c)
                if a > (road_gray.shape[0] * road_gray.shape[1] * 0.025):
                    x_p, y_p, cw_p, ch_p = cv2.boundingRect(c)
                    if x_p > 5 and (x_p + cw_p) < (w - 5):
                        isolated_cavity_ratio = max(isolated_cavity_ratio, a / float(road_gray.shape[0] * road_gray.shape[1]))

            # Cross-check with the unified 6-class scene classifier
            u_pred = context.get("unified_prediction") or {}
            u_pothole_prob = float((u_pred.get("probs") or {}).get("pothole", 0.0)) if u_pred else None
            u_other_strong = (u_pred.get("top_class") in ("garbage", "fire", "manhole", "waterlogging")
                              and float(u_pred.get("confidence", 0.0)) >= 0.85)

            is_pothole = False
            if not dl_plain_road:
                if dl_pothole_detected:
                    is_pothole = True
                elif isolated_cavity_ratio > 0.02 and laplacian_var > 450 and edge_ratio > 0.0015:
                    is_pothole = True
                elif laplacian_var > 10000 and edge_ratio > 0.12:
                    is_pothole = True

            # Heuristic-only (OpenCV cavity) hits need the unified model to see a pothole too —
            # dark car bodies / shadows were triggering false potholes.
            if is_pothole and not dl_pothole_detected and u_pothole_prob is not None and u_pothole_prob < 0.2:
                is_pothole = False
                details["suppressed_by_unified"] = u_pred.get("top_class")
            # Classifier hit, but scene is clearly another hazard and unified sees no pothole
            if is_pothole and dl_pothole_detected and u_other_strong and (u_pothole_prob or 0.0) < 0.1:
                is_pothole = False
                details["suppressed_by_unified"] = u_pred.get("top_class")

            det_only = False
            if not is_pothole and det_verified is not None:
                is_pothole, det_only = True, True
                tags.add("detector_verified_pothole")
            elif is_pothole and det_verified is not None:
                tags.add("detector_verified_pothole")

            if is_pothole:
                tags.add("pothole_cavity_detected")
                tags.add("road_cracks_detected")
                if dl_pothole_detected:
                    tags.add("deep_learning_verified_pothole")
                
                final_conf = max(0.86, round(dl_conf, 2) if dl_pothole_detected else 0.86)
                result_boxes = list(det_boxes)  # real detector boxes first; old contour boxes only if the detector found none
                valid_ph = sorted(
                    [c for c in contours if cv2.contourArea(c) > (total_pixels * 0.015)],
                    key=cv2.contourArea,
                    reverse=True
                )[:2]
                for c in (valid_ph if not result_boxes else []):
                    x_p, y_p, cw_p, ch_p = cv2.boundingRect(c)
                    y_p += road_top  # contours are measured inside the road crop, boxes on the whole photo
                    result_boxes.append({
                        "label": "Pothole / Road Damage",
                        "confidence": final_conf,
                        "bbox": [round(x_p / w, 4), round(y_p / h, 4), round((x_p + cw_p) / w, 4), round((y_p + ch_p) / h, 4)],
                        "color": "#a855f7",
                        "department": self.department
                    })
                if not result_boxes:
                    result_boxes.append({
                        "label": "Pothole / Road Damage",
                        "confidence": final_conf,
                        "bbox": [0.12, 0.25, 0.88, 0.90],
                        "color": "#a855f7",
                        "department": self.department
                    })
                desc = (
                    f"Pothole detector found a pothole on the road (box {det_verified[0]:.0%}, close-up check {det_crop:.0%})."
                    if det_only else
                    f"Deep learning vision model detected hazardous road crater / pothole ({dl_conf:.1%} confidence)."
                    if dl_pothole_detected
                    else f"Road surface crater / pothole detected (Cavity: {isolated_cavity_ratio:.1%}, Edges: {edge_ratio:.1%})."
                )
                return HazardEvaluation(
                    agent_id=self.agent_id,
                    detected=True,
                    intent="road_hazard_pothole",
                    department=self.department,
                    severity=7,
                    confidence=final_conf,
                    tags=list(tags),
                    description=desc,
                    is_emergency=False,
                    details={
                        "cavity_ratio": round(isolated_cavity_ratio, 3),
                        "edge_ratio": round(edge_ratio, 3),
                        "dl_confidence": round(dl_conf, 2) if dl_pothole_detected else None,
                        "detector_confidence": det_verified[0] if det_verified else (det[0][0] if det else None),
                        "crop_confidence": round(det_crop, 3) if det_verified else None,
                        "boxes": result_boxes
                    }
                )

        return None
