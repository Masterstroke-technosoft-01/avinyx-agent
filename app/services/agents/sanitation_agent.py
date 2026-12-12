import cv2
import os
import numpy as np
from typing import Dict, Any, Optional
from app.services.agents.base import BaseHazardAgent, HazardEvaluation

_garbage_model = None
_yolov5_garbage_model = None

def get_garbage_model():
    global _garbage_model
    if _garbage_model is None:
        gb_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "models", "weights", "garbage_best.pt"))
        if os.path.exists(gb_path):
            try:
                from ultralytics import YOLO
                _garbage_model = YOLO(gb_path)
            except Exception:
                _garbage_model = False
        else:
            _garbage_model = False
    return _garbage_model if _garbage_model else None

def get_yolov5_garbage_model():
    global _yolov5_garbage_model
    if _yolov5_garbage_model is None:
        b1000_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "models", "weights", "best1000.pt"))
        yolo5_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "datasets", "yolov5"))
        if os.path.exists(b1000_path) and os.path.exists(yolo5_dir):
            try:
                import torch
                m1000 = torch.hub.load(yolo5_dir, "custom", path=b1000_path, source="local")
                m1000.conf = 0.25
                _yolov5_garbage_model = m1000
            except Exception:
                _yolov5_garbage_model = False
        else:
            _yolov5_garbage_model = False
    return _yolov5_garbage_model if _yolov5_garbage_model else None

GARBAGE_SIGLIP_AGREE = 0.70   # v2 (2026-12-12); YOLO / colour garbage is kept only if SigLIP gives garbage at least this
GARBAGE_SIGLIP_ALONE = 0.874  # SigLIP alone reports garbage from this (validation threshold keeping 97% of garbage)
_siglip_garbage_model = None
_siglip_garbage_failed = False


def get_siglip_garbage_model():
    """SigLIP garbage verifier (scripts/kaggle/garbage_siglip). None if missing -> YOLO-only garbage logic (backup)."""
    global _siglip_garbage_model, _siglip_garbage_failed
    if _siglip_garbage_model is None and not _siglip_garbage_failed:
        import os
        path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "models", "weights", "garbage_siglip_best.pt"))
        try:
            from app.services.agents.water_drainage_agent import SiglipFloodClassifier  # generic SigLIP + linear head
            _siglip_garbage_model = SiglipFloodClassifier(path) if os.path.exists(path) else None
        except Exception as ex:
            print(f"SigLIP garbage model failed to load, using YOLO backup: {ex}")
        _siglip_garbage_failed = _siglip_garbage_model is None
    return _siglip_garbage_model


class SanitationAgent(BaseHazardAgent):
    """
    Specialized agent for Domestic Waste, Overflowing Garbage, Plastic Litter, and Illegal Dumps.
    Domain: Solid Waste & Sanitation (Severity 6-8)
    """
    def __init__(self):
        super().__init__(agent_id="sanitation_agent", department="Solid Waste & Sanitation")

    def evaluate(self, context: Dict[str, Any]) -> Optional[HazardEvaluation]:
        img = context["img"]
        gray = context["gray"]
        hsv = context["hsv"]
        h, w = context["h"], context["w"]
        total_pixels = context["total_pixels"]
        laplacian_var = context["laplacian_var"]
        mean_brightness = context["mean_brightness"]
        yolo_objects = context.get("yolo_objects", [])

        tags = set()
        details = {}

        # 1. Color Spectrum & Edge Density Analysis on Road Plane (excluding YOLO safe objects: people & vehicles)
        color_std = np.std(img, axis=(0, 1))
        color_dispersion = float(np.mean(color_std))
        y_road_start = int(h * 0.4)
        road_hsv = hsv[y_road_start:, :]
        road_gray = gray[y_road_start:, :]
        safe_mask = context.get("safe_object_mask")
        if safe_mask is not None and safe_mask.shape[:2] == (h, w):
            road_safe = safe_mask[y_road_start:, :] > 0
            unmasked_road_pixels = max(1, int(np.count_nonzero(~road_safe)))
        else:
            road_safe = None
            unmasked_road_pixels = road_gray.shape[0] * road_gray.shape[1]

        edges_road = cv2.Canny(road_gray, 40, 120)
        if road_safe is not None:
            edges_road[road_safe] = 0
        edge_density_road = np.count_nonzero(edges_road) / float(unmasked_road_pixels)
        # Saturated, non-green pixels (green hues = grass/trees, which were being counted as "plastic")
        road_vegetation = (road_hsv[:, :, 0] >= 33) & (road_hsv[:, :, 0] <= 85)
        plastic_hits = (road_hsv[:, :, 1] > 60) & (road_hsv[:, :, 2] > 40) & (~road_vegetation)
        if road_safe is not None:
            plastic_hits = plastic_hits & (~road_safe)
        colored_plastics_ratio = np.count_nonzero(plastic_hits) / float(unmasked_road_pixels)

        # 2. Check for Puddle / Stagnant Drain Water adjacent to garbage
        # Standing water exhibits wet darkening (V < 130), rejecting bright sunlit dry pavement (V > 130)
        road_b = img[int(h * 0.4):, :, 0]
        road_r = img[int(h * 0.4):, :, 2]
        sobelx = cv2.Sobel(road_gray, cv2.CV_64F, 1, 0, ksize=3)
        sobely = cv2.Sobel(road_gray, cv2.CV_64F, 0, 1, ksize=3)
        grad_puddle = np.sqrt(sobelx**2 + sobely**2)
        warm_dirt = (road_r.astype(int) > road_b.astype(int) + 18) & (road_hsv[:, :, 1] > 40)
        specular_puddle = (grad_puddle < 18) & (road_hsv[:, :, 1] < 70) & (road_hsv[:, :, 2] > 50) & (road_hsv[:, :, 2] < 130) & (~warm_dirt)
        cnts_p, _ = cv2.findContours(specular_puddle.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        has_drainage_puddle = any(cv2.contourArea(cp) > (road_gray.shape[0] * road_gray.shape[1] * 0.04) for cp in cnts_p)

        # 3. Check YOLO Object Detection for garbage or litter items
        yolo_garbage_found = False
        yolo_conf = 0.0

        # Dedicated fine-tuned garbage model (garbage_best.pt)
        garbage_boxes = []
        weak_garbage_boxes = []  # 0.18..0.35 boxes that passed the filters; used for burning-waste scenes
        weak_box_conf = 0.0  # best garbage-detector box even below the alert threshold (used as corroboration)
        gb_model = get_garbage_model()
        if gb_model is not None and img is not None:
            try:
                gb_res = gb_model(img, verbose=False, conf=0.15)
                if gb_res and len(gb_res[0].boxes) > 0:
                    weak_box_conf = max(float(b.conf[0]) for b in gb_res[0].boxes)
                    for b in sorted(gb_res[0].boxes, key=lambda x: float(x.conf[0]), reverse=True)[:8]:
                        b_conf = round(float(b.conf[0]), 2)
                        xyxyn = [round(float(v), 4) for v in b.xyxyn[0].tolist()]
                        box_w = xyxyn[2] - xyxyn[0]
                        box_h = xyxyn[3] - xyxyn[1]
                        # Reject degenerate full-frame/sky-spanning false boxes (street waste lies below sky line)
                        if xyxyn[1] < 0.08 and (box_w * box_h) >= 0.65:
                            continue
                        if safe_mask is not None:
                            x1_px = max(0, int(xyxyn[0] * w))
                            y1_px = max(0, int(xyxyn[1] * h))
                            x2_px = min(w, int(xyxyn[2] * w))
                            y2_px = min(h, int(xyxyn[3] * h))
                            box_px_area = max(1, (x2_px - x1_px) * (y2_px - y1_px))
                            safe_overlap = np.count_nonzero(safe_mask[y1_px:y2_px, x1_px:x2_px]) / float(box_px_area)
                            cx_px = min(w - 1, max(0, int(((xyxyn[0] + xyxyn[2]) * 0.5) * w)))
                            cy_px = min(h - 1, max(0, int(((xyxyn[1] + xyxyn[3]) * 0.5) * h)))
                            if b_conf < 0.85 and (safe_mask[cy_px, cx_px] > 0 or safe_overlap >= 0.22):
                                continue
                        if 0.18 <= b_conf < 0.35:
                            weak_garbage_boxes.append({
                                "label": "Garbage / Waste",
                                "confidence": b_conf,
                                "bbox": xyxyn,
                                "color": "#f59e0b",
                                "department": self.department
                            })
                        if b_conf >= 0.35:
                            yolo_garbage_found = True
                            yolo_conf = max(yolo_conf, b_conf)
                            garbage_boxes.append({
                                "label": "Garbage / Waste",
                                "confidence": b_conf,
                                "bbox": xyxyn,
                                "color": "#f59e0b",
                                "department": self.department
                            })
            except Exception:
                pass

        u_pred = context.get("unified_prediction") or {}
        u_garbage_prob = float((u_pred.get("probs") or {}).get("garbage", 0.0))

        # High-accuracy teacher model (best1000.pt cached in memory) — 2-model confirmation; may only act as a
        # standalone backup detector when confident AND the unified classifier also sees some garbage
        # (alone it fired on cars, traffic jams, potholes and wet roads).
        yolov5_confirmed = False
        if img is not None:
            m1000 = get_yolov5_garbage_model()
            if m1000 is not None:
                try:
                    res1000 = m1000(img)
                    df1000 = res1000.pandas().xyxy[0]
                    for _, row in df1000.iterrows():
                        rc = float(row["confidence"])
                        if safe_mask is not None and rc < 0.65:
                            cx_px = min(w - 1, max(0, int((float(row["xmin"]) + float(row["xmax"])) * 0.5)))
                            cy_px = min(h - 1, max(0, int((float(row["ymin"]) + float(row["ymax"])) * 0.5)))
                            if safe_mask[cy_px, cx_px] > 0:
                                continue
                        if rc >= 0.35:
                            yolov5_confirmed = True
                        if not yolo_garbage_found and rc >= 0.5 and u_garbage_prob >= 0.3:
                            yolo_garbage_found = True
                            yolo_conf = max(yolo_conf, rc)
                except Exception:
                    pass
        details["yolov5_confirmed"] = yolov5_confirmed

        # Also check standard foundation objects from orchestrator context (require >= 3 litter items to avoid single-object false positives)
        coco_litter_hits = [
            obj for obj in yolo_objects
            if obj.get("class") in ["garbage", "trash", "waste", "bottle", "cup", "backpack", "handbag"]
        ]
        if any(obj.get("class") in ["garbage", "trash", "waste"] for obj in coco_litter_hits) or len(coco_litter_hits) >= 3:
            yolo_garbage_found = True
            yolo_conf = max(yolo_conf, max(obj.get("confidence", 0.0) for obj in coco_litter_hits))

        # Unified classifier is >= 85% sure this is a different hazard (pothole/manhole/...) -> ignore weak garbage boxes
        # Fire is deliberately not in this list: burning garbage piles are the most common street fire,
        # so a fire scene must still be able to report the waste it is burning.
        u_other_strong = (u_pred.get("top_class") in ("pothole", "manhole", "waterlogging")
                          and float(u_pred.get("confidence", 0.0)) >= 0.85)
        if u_other_strong and yolo_garbage_found and yolo_conf < 0.6:
            yolo_garbage_found = False
            details["suppressed_by_unified"] = u_pred.get("top_class")

        # Burning waste: flames and smoke hide the pile, so the garbage detector's confidence drops well below
        # its normal 0.35 threshold. Accept a located weak box when the unified classifier sees both
        # fire and garbage in the scene (fire alone, e.g. a building or vehicle fire, does not qualify).
        u_probs_all = u_pred.get("probs") or {}
        u_fire_prob = float(u_probs_all.get("fire", 0.0))
        if (not yolo_garbage_found and weak_garbage_boxes
                and u_fire_prob >= 0.25 and u_garbage_prob >= 0.30):
            yolo_garbage_found = True
            yolo_conf = max(yolo_conf, 0.35)
            garbage_boxes.extend(weak_garbage_boxes[:4])
            details["burning_waste_scene"] = True
            tags.add("burning_waste")

        cones_present = context.get("traffic_cones_detected", 0) > 0
        safe_portrait_dominant = context.get("safe_object_ratio", 0.0) >= 0.28 and not yolo_garbage_found
        u_garbage_strong = (u_pred.get("top_class") == "garbage" and float(u_pred.get("confidence", 0.0)) >= 0.65)
        if (cones_present and not yolo_garbage_found) or safe_portrait_dominant:
            is_major_garbage = False
            is_scattered_litter = False
        else:
            # Classifier/colour-only garbage (no detector evidence at all) is not trusted on mostly-green scenes:
            # aerial and rural road footage was classified as garbage with zero garbage boxes.
            detector_evidence = weak_box_conf >= 0.15 or yolov5_confirmed
            mostly_green = float(context.get("vegetation_ratio", 0.0)) >= 0.45
            details["vegetation_ratio"] = round(float(context.get("vegetation_ratio", 0.0)), 3)
            allow_classifier_only = detector_evidence or not mostly_green
            # Require YOLO garbage detection or strong unified garbage classification (blocks color-only false alarms on roads/shirts)
            is_major_garbage = (yolo_garbage_found and yolo_conf >= 0.35) or (
                allow_classifier_only and u_garbage_strong and colored_plastics_ratio > 0.03 and edge_density_road > 0.10
            )
            is_scattered_litter = (
                allow_classifier_only
                and u_garbage_prob >= 0.40
                and context.get("safe_object_ratio", 0.0) < 0.15
                and colored_plastics_ratio > 0.02
                and color_dispersion > 50
                and laplacian_var > 400
                and mean_brightness > 50
            )

        # The puddle check is colour-only (smooth, grey, mid-brightness road). In fire scenes smoke, flame glow
        # and dusk light satisfy it on dry asphalt, so it is not trusted there.
        if has_drainage_puddle and u_fire_prob >= 0.25:
            has_drainage_puddle = False
            details["puddle_ignored_fire_scene"] = True

        if is_major_garbage:
            tags.add("garbage_litter")
            tags.add("waste_overflow")
            details["colored_plastics_ratio"] = round(colored_plastics_ratio, 3)
            details["edge_density"] = round(edge_density_road, 3)
            if not garbage_boxes:
                y_off = int(h * 0.4)
                plastic_mask = ((road_hsv[:, :, 1] > 75) & (road_hsv[:, :, 2] > 45)).astype(np.uint8) * 255
                p_cnts, _ = cv2.findContours(plastic_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                for pc in sorted(p_cnts, key=cv2.contourArea, reverse=True)[:3]:
                    if cv2.contourArea(pc) > (road_gray.shape[0] * road_gray.shape[1] * 0.015):
                        xp, yp, wp, hp = cv2.boundingRect(pc)
                        garbage_boxes.append({
                            "label": "Solid Waste / Clutter",
                            "confidence": 0.88,
                            "bbox": [round(xp / w, 4), round((yp + y_off) / h, 4), round((xp + wp) / w, 4), round((yp + hp + y_off) / h, 4)],
                            "color": "#f59e0b",
                            "department": self.department
                        })
                if not garbage_boxes:
                    garbage_boxes.append({
                        "label": "Solid Waste / Clutter",
                        "confidence": 0.88,
                        "bbox": [0.08, 0.40, 0.92, 0.95],
                        "color": "#f59e0b",
                        "department": self.department
                    })
            details["boxes"] = garbage_boxes

            if has_drainage_puddle:
                tags.add("drainage_waterlogging")
                tags.add("street_flooding")
                details["has_drainage_puddle"] = True
                return HazardEvaluation(
                    agent_id=self.agent_id,
                    detected=True,
                    intent="sanitation_waste_overflow",
                    department=self.department,
                    severity=8,
                    confidence=0.92,
                    tags=list(tags),
                    description="Multi-hazard civic condition: overflowing solid waste accumulation combined with street drainage waterlogging.",
                    is_emergency=False,
                    details=details
                )
            else:
                return HazardEvaluation(
                    agent_id=self.agent_id,
                    detected=True,
                    intent="sanitation_waste_overflow",
                    department=self.department,
                    severity=7,
                    confidence=0.88,
                    tags=list(tags),
                    description="Substantial overflowing solid waste / plastic garbage accumulation on street.",
                    is_emergency=False,
                    details=details
                )
        elif is_scattered_litter:
            tags.add("garbage_litter")
            return HazardEvaluation(
                agent_id=self.agent_id,
                detected=True,
                intent="sanitation_waste_overflow",
                department=self.department,
                severity=6,
                confidence=0.75,
                tags=list(tags),
                description="Scattered solid waste / garbage clutter detected.",
                is_emergency=False,
                details={"colored_plastics_ratio": round(colored_plastics_ratio, 3)}
            )

        return None
