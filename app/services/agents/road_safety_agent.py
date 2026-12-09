import cv2
import os
import numpy as np
from typing import Dict, Any, Optional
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
                elif top1_name == "Plain" and top1_conf >= 0.65:
                    dl_plain_road = True
            except Exception:
                pass

        if mean_brightness > 45:
            road_gray = gray[int(h * 0.45):, :]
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

            if is_pothole:
                tags.add("pothole_cavity_detected")
                tags.add("road_cracks_detected")
                if dl_pothole_detected:
                    tags.add("deep_learning_verified_pothole")
                
                final_conf = max(0.86, round(dl_conf, 2) if dl_pothole_detected else 0.86)
                pothole_boxes = []
                valid_ph = sorted(
                    [c for c in contours if cv2.contourArea(c) > (total_pixels * 0.015)],
                    key=cv2.contourArea,
                    reverse=True
                )[:2]
                for c in valid_ph:
                    x_p, y_p, cw_p, ch_p = cv2.boundingRect(c)
                    pothole_boxes.append({
                        "label": "Pothole / Road Damage",
                        "confidence": final_conf,
                        "bbox": [round(x_p / w, 4), round(y_p / h, 4), round((x_p + cw_p) / w, 4), round((y_p + ch_p) / h, 4)],
                        "color": "#a855f7",
                        "department": self.department
                    })
                if not pothole_boxes:
                    pothole_boxes.append({
                        "label": "Pothole / Road Damage",
                        "confidence": final_conf,
                        "bbox": [0.12, 0.25, 0.88, 0.90],
                        "color": "#a855f7",
                        "department": self.department
                    })
                desc = (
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
                        "boxes": pothole_boxes
                    }
                )

        return None
