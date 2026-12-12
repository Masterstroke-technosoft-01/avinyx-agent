import os
import cv2
import numpy as np
from typing import Dict, Any, Optional
from app.services.agents.base import BaseHazardAgent, HazardEvaluation

_fire_model = None
_siglip_fire_model = None
_siglip_fire_failed = False
FIRE_SIGLIP_CONF = 0.95  # fire+smoke probability; picked on validation (keeps 97% of fire/smoke)


def get_siglip_fire_model():
    """SigLIP fire/smoke/other verifier (scripts/kaggle/fire_siglip). None if missing -> YOLO-only fire logic (backup)."""
    global _siglip_fire_model, _siglip_fire_failed
    if _siglip_fire_model is None and not _siglip_fire_failed:
        path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "models", "weights", "fire_siglip_best.pt"))
        try:
            from app.services.agents.water_drainage_agent import SiglipFloodClassifier  # generic SigLIP + linear head
            _siglip_fire_model = SiglipFloodClassifier(path) if os.path.exists(path) else None
        except Exception as ex:
            print(f"SigLIP fire model failed to load, using YOLO backup: {ex}")
        _siglip_fire_failed = _siglip_fire_model is None
    return _siglip_fire_model

def get_fire_model():
    global _fire_model
    if _fire_model is None:
        os.environ["YOLO_CONFIG_DIR"] = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".ultralytics"))
        f_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "models", "weights", "fire_best.pt"))
        if os.path.exists(f_path):
            try:
                from ultralytics import YOLO
                _fire_model = YOLO(f_path)
            except Exception:
                _fire_model = False
        else:
            _fire_model = False
    return _fire_model if _fire_model else None

class FireHazardAgent(BaseHazardAgent):
    """
    Specialized agent for Critical Fire, Flame, and Smoke Emergencies.
    Domain: Fire Department (Fire Outbreak) (Severity 10)
    """
    def __init__(self):
        super().__init__(agent_id="fire_emergency_agent", department="Fire Department")

    def evaluate(self, context: Dict[str, Any]) -> Optional[HazardEvaluation]:
        img = context["img"]
        gray = context["gray"]
        hsv = context["hsv"]
        h, w = context["h"], context["w"]
        total_pixels = context["total_pixels"]
        b, g, r = context["b"], context["g"], context["r"]
        traffic_cones_detected = context.get("traffic_cones_detected", 0)
        safe_mask = context.get("safe_object_mask")

        tags = set()

        # Robust Flame Physics: Red, orange combustion colors
        # Exclude pixels inside YOLO-segmented safe urban objects (red cars, orange T-shirts, etc.)
        rule_rgb = (r.astype(float) > g.astype(float) * 1.35 + 20) & (g.astype(int) >= b.astype(int)) & (r > 185)
        rule_hsv = ((hsv[:, :, 0] <= 14) | (hsv[:, :, 0] >= 172)) & (hsv[:, :, 1] >= 120) & (hsv[:, :, 2] > 175)
        raw_flame_mask = (rule_rgb & rule_hsv).astype(np.uint8) * 255
        if safe_mask is not None and safe_mask.shape[:2] == raw_flame_mask.shape[:2]:
            raw_flame_mask[safe_mask > 0] = 0

        # Filter flame contours: reject vertical architectural strips (aspect > 2.8 and height >= 35)
        flame_contours, _ = cv2.findContours(raw_flame_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        flame_mask = np.zeros_like(raw_flame_mask)
        valid_flame_areas = []
        for c in flame_contours:
            a = cv2.contourArea(c)
            if a >= 10:
                xf, yf, wf, hf = cv2.boundingRect(c)
                aspect = hf / float(max(1, wf))
                if aspect > 2.8 and hf >= 35:
                    continue
                valid_flame_areas.append(a)
                cv2.drawContours(flame_mask, [c], -1, 255, -1)

        total_flame_px = np.count_nonzero(flame_mask)
        flame_ratio = total_flame_px / total_pixels
        max_flame_area = max(valid_flame_areas) if valid_flame_areas else 0

        # Incandescent glowing combustion core (white-hot emission center)
        hot_white = (hsv[:, :, 1] < 70) & (hsv[:, :, 2] > 235)
        kernel_core = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
        flame_dilated = cv2.dilate(flame_mask, kernel_core)
        core_inside_flame = cv2.bitwise_and(flame_dilated, hot_white.astype(np.uint8) * 255)
        core_px = np.count_nonzero(core_inside_flame)
        core_ratio = core_px / float(max(1, total_flame_px))

        # Rising smoke column in upper 65% (atmospheric height)
        upper_smoke_h = int(h * 0.65)
        smoke_mask = (hsv[:upper_smoke_h, :, 1] < 62) & (hsv[:upper_smoke_h, :, 2] < 135) & (hsv[:upper_smoke_h, :, 2] > 25)
        smoke_px = np.count_nonzero(smoke_mask)
        smoke_ratio = smoke_px / float(upper_smoke_h * w)

        min_flame_area = max(15, int(total_pixels * 0.0005))
        has_combustion_core = (core_px >= 30 and core_ratio >= 0.08 and total_flame_px >= 300)
        has_rising_smoke = (smoke_ratio >= 0.20)
        
        # Check YOLO deep learning detections for fire/flame (foundation + dedicated fire_best.pt)
        yolo_fire_detected = any(
            obj.get("class") in ["fire", "flame"] and obj.get("confidence", 0) >= 0.35
            for obj in context.get("yolo_objects", [])
        )
        dl_fire_conf = 0.0
        f_model = get_fire_model()
        if f_model is not None and img is not None:
            try:
                f_res = f_model(img, verbose=False, conf=0.35)
                if f_res and len(f_res[0].boxes) > 0:
                    for fb in f_res[0].boxes:
                        fc = float(fb.conf[0])
                        # Ignore fire detections whose center lies inside a safe person/car segmentation mask unless very high conf
                        if safe_mask is not None and fc < 0.78:
                            x1, y1, x2, y2 = fb.xyxyn[0].tolist()
                            cx_px = min(w - 1, max(0, int(((x1 + x2) * 0.5) * w)))
                            cy_px = min(h - 1, max(0, int(((y1 + y2) * 0.5) * h)))
                            if safe_mask[cy_px, cx_px] > 0:
                                continue
                        dl_fire_conf = max(dl_fire_conf, fc)
                    if dl_fire_conf >= 0.40:
                        yolo_fire_detected = True
            except Exception:
                pass
        # shared with the orchestrator: unified-model fire alerts below its fast-path need this corroboration
        context["fire_dl_conf"] = dl_fire_conf

        is_active_fire = False
        if traffic_cones_detected == 0:
            # Multi-Modal Fusion: Dedicated fire_best.pt corroborated with optical combustion physics
            if dl_fire_conf >= 0.45 and (flame_ratio >= 0.001 or has_combustion_core or has_rising_smoke):
                is_active_fire = True
            elif yolo_fire_detected and (flame_ratio >= 0.001 or has_combustion_core or has_rising_smoke):
                is_active_fire = True
            elif flame_ratio >= 0.0020 and max_flame_area >= min_flame_area and (has_combustion_core or has_rising_smoke):
                is_active_fire = True
            elif smoke_ratio >= 0.25 and flame_ratio >= 0.0010 and max_flame_area >= min_flame_area:
                is_active_fire = True

        if is_active_fire:
            tags.add("active_fire_outbreak")
            tags.add("critical_emergency")
            tags.add("flame_detected")
            if smoke_ratio > 0.10:
                tags.add("heavy_smoke_plume")

            flame_conf = round(min(0.99, max(0.85, 0.72 + core_ratio * 0.25 + min(0.2, flame_ratio * 3.0))), 2)
            flame_boxes = []
            sorted_fc = sorted(
                [c for c in flame_contours if cv2.contourArea(c) >= 10],
                key=cv2.contourArea,
                reverse=True
            )[:3]
            for fc in sorted_fc:
                xf, yf, wf, hf = cv2.boundingRect(fc)
                if hf / float(max(1, wf)) > 2.8 and hf >= 35:
                    continue
                flame_boxes.append({
                    "label": "Active Fire / Flame",
                    "confidence": flame_conf,
                    "bbox": [round(xf / w, 4), round(yf / h, 4), round((xf + wf) / w, 4), round((yf + hf) / h, 4)],
                    "color": "#ef4444",
                    "department": "Fire Department"
                })
            return HazardEvaluation(
                agent_id=self.agent_id,
                detected=True,
                intent="hazardous_emergency",
                department="Fire Department",
                severity=10,
                confidence=flame_conf,
                tags=list(tags),
                description=f"Active combustion fire & smoke plume detected (Flame: {flame_ratio:.1%}, Core: {core_ratio:.1%}, Smoke: {smoke_ratio:.1%}).",
                is_emergency=True,
                details={
                    "flame_coverage": f"{flame_ratio:.2%}",
                    "smoke_coverage": f"{smoke_ratio:.2%}",
                    "hsv_flame_confirmed": bool(flame_ratio >= 0.002 and (has_combustion_core or has_rising_smoke)),
                    "dl_fire_confidence": round(dl_fire_conf, 3),
                    "boxes": flame_boxes,
                }
            )

        return None
