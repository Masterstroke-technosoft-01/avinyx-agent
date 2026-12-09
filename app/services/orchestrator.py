import os
import cv2
import numpy as np
import logging
from concurrent.futures import ThreadPoolExecutor
from typing import Dict, Any, List, Optional

from app.services.agents.base import BaseHazardAgent, HazardEvaluation
from app.services.agents.fire_agent import FireHazardAgent
from app.services.agents.water_drainage_agent import WaterDrainageAgent
from app.services.agents.sanitation_agent import SanitationAgent
from app.services.agents.road_safety_agent import RoadSafetyAgent
from app.services.agents.traffic_congestion_agent import TrafficCongestionAgent
from app.services.vision_analyzer import (
    apply_mlca_attention_weights,
    yolo_model,
    COCO_CIVIC_MAPPING
)

logger = logging.getLogger(__name__)

_unified_civic_model = None

def get_unified_civic_model():
    global _unified_civic_model
    if _unified_civic_model is None:
        os.environ["YOLO_CONFIG_DIR"] = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".ultralytics"))
        u_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "models", "weights", "unified_civic_best.pt"))
        if os.path.exists(u_path):
            try:
                from ultralytics import YOLO
                _unified_civic_model = YOLO(u_path)
            except Exception as e:
                logger.warning(f"Failed to load unified_civic_best.pt: {e}")
                _unified_civic_model = False
        else:
            _unified_civic_model = False
    return _unified_civic_model if _unified_civic_model else None

# CCTV only: both street-trained flood classifiers must agree before flooding is reported without the other models
CCTV_FLOOD_V5_CONF = 0.75
CCTV_FLOOD_V6_CONF = 0.90


class CivicHazardOrchestrator:
    """
    Central AI Multi-Agent Orchestrator for Civic Infrastructure.
    Coordinates specialized domain hazard agents (Fire, Water/Drainage, Sanitation, Road Safety).
    Implements multi-hazard detection, fan-out parallel delegation, and unified dispatch routing.
    """
    def __init__(self):
        self.agents: List[BaseHazardAgent] = [
            FireHazardAgent(),
            WaterDrainageAgent(),
            SanitationAgent(),
            RoadSafetyAgent(),
            TrafficCongestionAgent(),
        ]
        self.agent_map = {agent.agent_id: agent for agent in self.agents}

    def prepare_context(self, image_path: str) -> Optional[Dict[str, Any]]:
        """Extract multi-spectral features once to avoid redundant cv2 computations across agents."""
        if not os.path.exists(image_path):
            return None

        from app.services.image_io import load_image_bgr
        img = load_image_bgr(image_path)  # Pillow fallback for AVIF/HEIC etc.
        if img is None:
            return None

        h, w = img.shape[:2]
        # Downscale oversized smartphone/CCTV images (>960px) to speed up OpenCV & MLCA without hurting small-crop checks
        max_dim = max(h, w)
        if max_dim > 960:
            scale = 960.0 / max_dim
            img = cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
            h, w = img.shape[:2]

        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        b, g, r = cv2.split(img)
        laplacian = cv2.Laplacian(gray, cv2.CV_64F)
        laplacian_var = float(laplacian.var())
        mean_brightness = float(np.mean(gray))

        # MLCA Attention Weights
        mlca_map, mlca_stats = apply_mlca_attention_weights(img)

        # Deep Learning detections + Safe-Object Segmentation Mask (person, vehicles)
        SAFE_URBAN_CLASSES = {"person", "car", "bus", "truck", "motorcycle", "bicycle"}
        safe_object_mask = np.zeros((h, w), dtype=np.uint8)
        yolo_objects = []
        segmentation_polygons = []
        if yolo_model:
            try:
                results = yolo_model(img, verbose=False)
                boxes = results[0].boxes
                masks = getattr(results[0], "masks", None)
                if boxes and len(boxes) > 0:
                    for idx, box in enumerate(boxes):
                        conf = float(box.conf[0])
                        if conf >= 0.25:
                            cls_id = int(box.cls[0])
                            class_name = yolo_model.names.get(cls_id, f"obj_{cls_id}")
                            norm_box = [round(float(v), 4) for v in box.xyxyn[0].tolist()]
                            obj_data = {
                                "class": class_name,
                                "confidence": round(conf, 2),
                                "bbox": norm_box
                            }
                            pts = None
                            if masks is not None and idx < len(masks.xyn):
                                pts = masks.xyn[idx].tolist()
                                obj_data["polygon_points_count"] = len(pts)
                                segmentation_polygons.append({
                                    "class": class_name,
                                    "confidence": round(conf, 2),
                                    "normalized_polygon": pts
                                })
                            if class_name in SAFE_URBAN_CLASSES and conf >= 0.30:
                                if pts and len(pts) >= 3:
                                    poly_px = np.array([[int(px * w), int(py * h)] for px, py in pts], dtype=np.int32)
                                    cv2.fillPoly(safe_object_mask, [poly_px], 255)
                                else:
                                    x1, y1, x2, y2 = norm_box
                                    cv2.rectangle(safe_object_mask, (int(x1 * w), int(y1 * h)), (int(x2 * w), int(y2 * h)), 255, -1)
                            yolo_objects.append(obj_data)
                if np.any(safe_object_mask):
                    # Dilate slightly so polygon edge spillover (e.g. bright shirt sleeves) doesn't leak into color heuristics
                    safe_object_mask = cv2.dilate(safe_object_mask, np.ones((11, 11), np.uint8), iterations=1)
            except Exception as e:
                logger.warning(f"Orchestrator YOLO inference error: {e}")

        # Pre-screen traffic safety cones AFTER safe_object_mask so orange/red shirts on people are excluded
        # Use strict safety-orange hue & high saturation so brown/tan burlap garbage bags are never flagged as cones
        orange_cone_rule = (((hsv[:, :, 0] <= 18) | (hsv[:, :, 0] >= 172)) & (hsv[:, :, 1] >= 125) & (hsv[:, :, 2] >= 115))
        white_band_rule = (hsv[:, :, 1] <= 55) & (hsv[:, :, 2] >= 165)
        raw_cone_mask = orange_cone_rule.astype(np.uint8) * 255
        raw_cone_mask[safe_object_mask > 0] = 0
        # Vertically close across white reflective stripes without merging horizontally
        v_kernel = np.ones((max(9, int(h * 0.08)), 3), np.uint8)
        cone_mask = cv2.morphologyEx(raw_cone_mask, cv2.MORPH_CLOSE, v_kernel)
        cone_contours, _ = cv2.findContours(cone_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        traffic_cones = 0
        traffic_cone_boxes = []
        for c in cone_contours:
            area = cv2.contourArea(c)
            if 400 <= area <= 45000:
                x_c, y_c, w_c, h_c = cv2.boundingRect(c)
                aspect = h_c / float(max(1, w_c))
                fill_ratio = area / float(max(1, w_c * h_c))
                if y_c >= int(h * 0.25) and 1.15 <= aspect <= 3.5 and h_c >= 35 and fill_ratio >= 0.38:
                    roi_c = raw_cone_mask[y_c:y_c+h_c, x_c:x_c+w_c]
                    top_slice = roi_c[:int(h_c * 0.25), :]
                    bottom_slice = roi_c[int(h_c * 0.75):, :]
                    top_w = np.count_nonzero(top_slice) / float(max(1, top_slice.shape[0]))
                    bottom_w = np.count_nonzero(bottom_slice) / float(max(1, bottom_slice.shape[0]))
                    taper = bottom_w / float(max(1, top_w))

                    mid_y1, mid_y2 = int(h_c * 0.20), int(h_c * 0.80)
                    roi_white = white_band_rule[y_c + mid_y1:y_c + mid_y2, x_c:x_c+w_c]
                    white_count = np.count_nonzero(roi_white)
                    if taper >= 1.25 and white_count >= max(30, int(w_c * h_c * 0.06)):
                        traffic_cones += 1
                        traffic_cone_boxes.append([round(x_c / w, 4), round(y_c / h, 4), round((x_c + w_c) / w, 4), round((y_c + h_c) / h, 4)])

        # Unified 6-class civic hazard inference (fire, garbage, manhole, normal, pothole, waterlogging)
        unified_pred = None
        u_model = get_unified_civic_model()
        if u_model is not None:
            try:
                u_res = u_model(img, verbose=False)
                if u_res and u_res[0].probs is not None:
                    probs_tensor = u_res[0].probs.data.tolist()
                    class_probs = {u_res[0].names[i]: round(float(probs_tensor[i]), 4) for i in range(len(probs_tensor))}
                    top_idx = int(u_res[0].probs.top1)
                    unified_pred = {
                        "top_class": u_res[0].names[top_idx],
                        "confidence": round(float(u_res[0].probs.top1conf), 4),
                        "probs": class_probs
                    }
            except Exception as e:
                logger.warning(f"Unified civic model inference error: {e}")

        return {
            "image_path": image_path,
            "img": img,
            "gray": gray,
            "hsv": hsv,
            "b": b,
            "g": g,
            "r": r,
            "h": h,
            "w": w,
            "total_pixels": float(h * w),
            "laplacian_var": laplacian_var,
            "mean_brightness": mean_brightness,
            "mlca_stats": mlca_stats,
            "traffic_cones_detected": traffic_cones,
            "traffic_cone_boxes": traffic_cone_boxes,
            "yolo_objects": yolo_objects,
            "segmentation_polygons": segmentation_polygons,
            "safe_object_mask": safe_object_mask,
            "safe_object_ratio": round(float(np.count_nonzero(safe_object_mask)) / float(max(1, h * w)), 4),
            # Share of green vegetation (grass, trees, fields). Aerial/rural scenes are mostly green;
            # real garbage photos in our test set are <= 40% green.
            # Infrared / night-vision CCTV frames are (almost) colourless
            "is_infrared": bool(float(np.mean(hsv[:, :, 1])) < 12.0),
            "vegetation_ratio": round(float(np.mean((hsv[:, :, 0] >= 33) & (hsv[:, :, 0] <= 85) & (hsv[:, :, 1] > 40))), 4),
            "unified_prediction": unified_pred
        }

    def analyze_media(self, path: str, text: str = "", source: str = "citizen",
                      camera_id: Optional[str] = None) -> Dict[str, Any]:
        """Single entry point: images go straight to the agents, videos are analysed frame by frame.
        source="cctv" applies the stricter CCTV evidence rules (citizen uploads are unaffected)."""
        from app.services.image_io import VIDEO_EXTS
        if path and os.path.splitext(path)[1].lower() in VIDEO_EXTS:
            return self.analyze_video(path, text, source=source, camera_id=camera_id)
        return self.dispatch_and_orchestrate(path, text, source=source, camera_id=camera_id)

    @staticmethod
    def _add_average_flood(hazards: List[HazardEvaluation], context: Dict[str, Any]) -> None:
        """Citizen photos: the main flood classifier alone must not block a flood the other classifiers see together."""
        if any(h.intent in ("water_drainage_issue", "pipeline_burst_drainage") for h in hazards):
            return
        try:
            from app.services.agents.water_drainage_agent import average_flood_prob
            avg = average_flood_prob(context["img"])
        except Exception as ex:
            logger.error(f"Average flood check failed: {ex}")
            return
        if avg <= 0.0:
            return
        hazards.append(HazardEvaluation(
            agent_id="water_drainage_agent",
            detected=True,
            intent="water_drainage_issue",
            department="Water Drainage",
            severity=7,
            confidence=round(avg, 2),
            tags=["street_flooding", "waterlogging_risk", "deep_learning_verified_flooding", "average_model_flooding"],
            description=f"Flood classifiers agree on average on road waterlogging / street flooding ({avg:.1%} confidence).",
            is_emergency=False,
            details={"average_flood_score": round(avg, 3)}
        ))

    @staticmethod
    def _add_cctv_flood(hazards: List[HazardEvaluation], context: Dict[str, Any], camera_id: Optional[str]) -> None:
        """
        CCTV frames: flooding confirmed by the v5 classifier (in waterlogging_v2_best.pt) AND v6 together. The main
        waterlogging classifier and the unified model miss most CCTV floods, so they must not gate this.
        The score must also be unusual for this camera (cctv_flood_baseline): some dry views always look flooded.
        """
        if not camera_id:
            return
        try:
            from app.services import cctv_flood_baseline as baseline
            from app.services.agents.water_drainage_agent import (
                get_waterlogging_v2_model, get_waterlogging_v6_model, _flood_prob)
            v5, v6 = get_waterlogging_v2_model(), get_waterlogging_v6_model()
            if v5 is None or v6 is None:
                return
            p5 = _flood_prob(v5, context["img"])
            if p5 < CCTV_FLOOD_V5_CONF and not baseline.is_learning(camera_id):
                return
            p6 = _flood_prob(v6, context["img"])
            usual = baseline.check(camera_id, min(p5, p6))
        except Exception as ex:
            logger.error(f"CCTV flood check failed: {ex}")
            return
        if p5 < CCTV_FLOOD_V5_CONF or p6 < CCTV_FLOOD_V6_CONF:
            return
        if not usual["unusual"]:
            logger.info(f"CCTV flood ignored for camera {camera_id}: {usual}")
            return
        context["cctv_flood_confirmed"] = True
        if not any(h.intent == "water_drainage_issue" for h in hazards):
            conf = min(p5, p6)
            hazards.append(HazardEvaluation(
                agent_id="water_drainage_agent",
                detected=True,
                intent="water_drainage_issue",
                department="Water Drainage",
                severity=7,
                confidence=round(conf, 2),
                tags=["street_flooding", "waterlogging_risk", "deep_learning_verified_flooding", "cctv_flood_confirmed"],
                description=f"Two CCTV flood classifiers agree on street flooding ({conf:.1%} confidence).",
                is_emergency=False,
                details={"cctv_flood_v5": round(p5, 3), "cctv_flood_v6": round(p6, 3),
                         "camera_usual_score": round(usual["usual"], 3)}
            ))

    @staticmethod
    def _apply_cctv_policy(hazards: List[HazardEvaluation], context: Dict[str, Any]) -> List[HazardEvaluation]:
        """
        Stricter evidence rules for CCTV frames (fixed, high, wide, often night/infrared cameras).
        Derived from datasets/cctv_test: false alarms were mostly classifier-only decisions, infrared frames,
        weak garbage boxes and manhole boxes the scene classifier disagreed with.
        Citizen uploads never go through this.
        """
        u = context.get("unified_prediction") or {}
        probs = u.get("probs") or {}
        is_ir = bool(context.get("is_infrared"))
        kept = []
        for h in hazards:
            d = h.details or {}
            unified_only = any(k.startswith("unified_") for k in d)
            boxes = [float(b.get("confidence", 0) or 0) for b in d.get("boxes", []) if isinstance(b, dict)]
            best_box = max(boxes) if boxes else 0.0
            reason = None
            if h.intent == "water_drainage_issue" and context.get("cctv_flood_confirmed"):
                pass  # both CCTV flood classifiers agree (also valid at night / infrared)
            elif unified_only and (is_ir or float(h.confidence) < 0.85):
                reason = "classifier-only on infrared/low-confidence CCTV frame"
            elif h.intent == "sanitation_waste_overflow":
                det_box = max([float(b.get("confidence", 0) or 0) for b in d.get("boxes", [])
                               if isinstance(b, dict) and b.get("label") == "Garbage / Waste"] or [0.0])
                # thresholds tuned on datasets/cctv_test: keeps 65/86 true garbage, 1/26 false alarm
                if not (det_box >= 0.5 or (det_box >= 0.35 and probs.get("garbage", 0) >= 0.6)
                        or (probs.get("garbage", 0) >= 0.85 and not is_ir)):
                    reason = "weak garbage evidence on CCTV"
            elif h.intent == "open_manhole_hazard":
                if not (best_box >= 0.6 and probs.get("manhole", 0) >= 0.2):
                    reason = "manhole box not supported by scene classifier"
            elif h.intent in ("water_drainage_issue", "pipeline_burst_drainage"):
                if is_ir or probs.get("waterlogging", 0) < 0.85:
                    reason = "water hazard on infrared frame or weak classifier support"
            elif h.intent == "road_hazard_pothole":
                if is_ir or probs.get("pothole", 0) < 0.5:
                    reason = "pothole on infrared frame or weak classifier support"
            if reason:
                logger.info(f"CCTV policy dropped {h.intent}: {reason}")
                continue
            kept.append(h)
        return kept

    def analyze_video(self, video_path: str, text: str = "", n_frames: int = 5, min_agree: int = 3,
                      source: str = "citizen", camera_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Sample `n_frames` frames spread across the video (10%..90%), run the full multi-agent pipeline on each,
        and require `min_agree` frames to agree on the same hazard before auto-alerting.
        The frame with the strongest evidence for the winning hazard is saved as `<video>_keyframe.jpg`.
        """
        import tempfile
        from collections import Counter

        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            return self.dispatch_and_orchestrate(video_path, text, source=source, camera_id=camera_id)  # -> standard "corrupt file" result
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)

        frames: List[np.ndarray] = []
        if total > 0:
            ratios = [0.1 + 0.8 * i / max(1, n_frames - 1) for i in range(n_frames)]
            for idx in sorted({min(total - 1, max(0, int(total * r))) for r in ratios}):
                cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
                ok, fr = cap.read()
                if ok and fr is not None:
                    frames.append(fr)
        if not frames:
            # Some containers report 0 frames: read sequentially and keep evenly spaced frames
            allf = []
            while len(allf) < 3000:
                ok, fr = cap.read()
                if not ok:
                    break
                allf.append(fr)
            if allf:
                step = max(1, len(allf) // n_frames)
                frames = allf[step // 2::step][:n_frames]
        cap.release()
        if not frames:
            return self.dispatch_and_orchestrate(video_path, text, source=source, camera_id=camera_id)

        results: List[Dict[str, Any]] = []
        with tempfile.TemporaryDirectory(prefix="civic_video_") as tmp:
            for i, fr in enumerate(frames):
                fp = os.path.join(tmp, f"frame_{i}.jpg")
                cv2.imwrite(fp, fr)
                results.append(self.dispatch_and_orchestrate(fp, text, source=source, camera_id=camera_id))

        def frame_intents(r: Dict[str, Any]) -> set:
            its = {h.get("intent") for h in (r.get("hazards") or [])} | {r.get("intent")}
            return {i for i in its if i and i != "no_civic_hazard_detected"}

        votes = Counter(i for r in results for i in frame_intents(r))
        n = len(results)
        need = min(min_agree, n) if n >= min_agree else n  # short clips: all sampled frames must agree
        summary = {"frames_analyzed": n, "votes": dict(votes), "required_agreement": need,
                   "duration_s": round(total / fps, 1) if total and fps else None}

        if votes and votes.most_common(1)[0][1] >= need:
            winner = votes.most_common(1)[0][0]
            cands = [(i, r) for i, r in enumerate(results) if winner in frame_intents(r)]
            best_i, best = max(cands, key=lambda x: (x[1].get("severity", 0), x[1].get("confidence", 0.0)))
            out = dict(best)
            # Agreement across independent frames is the second confirmation the gate asks for
            if out.get("review_status") == "needs_manual_review":
                out["review_status"] = "auto_alert"
                out["two_model_confirmed"] = True
            out["description"] = f"[Video: {votes[winner]}/{n} frames agree] {out.get('description', '')}"
            summary["consensus"] = winner
        else:
            hazard_frames = [(i, r) for i, r in enumerate(results) if frame_intents(r)]
            if hazard_frames:
                best_i, best = max(hazard_frames, key=lambda x: (x[1].get("severity", 0), x[1].get("confidence", 0.0)))
                out = dict(best)
                out["review_status"] = "needs_manual_review"
                out["is_emergency"] = False
                top = votes.most_common(1)[0]
                out["description"] = f"[Video: only {top[1]}/{n} frames show {top[0]} — needs review] {out.get('description', '')}"
                summary["consensus"] = None
            else:
                best_i, out = 0, dict(results[0])
                summary["consensus"] = "no_civic_hazard_detected"

        # Keep the key frame next to the video so the hazard can be shown as an image
        key_frame = os.path.splitext(video_path)[0] + "_keyframe.jpg"
        try:
            cv2.imwrite(key_frame, frames[best_i])
            out["key_frame_url"] = key_frame.replace("\\", "/")
        except Exception:
            pass
        out["video_analysis"] = summary
        return out

    def dispatch_and_orchestrate(self, image_path: str, text: str = "", source: str = "citizen",
                                 camera_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Orchestrates multi-agent analysis:
        1. Context Extraction
        2. Fan-Out to Specialized Agents
        3. Multi-Hazard Aggregation
        """
        context = self.prepare_context(image_path)
        if context is None:
            return {
                "severity": 1,
                "intent": "no_civic_hazard_detected",
                "department": "Roads & Infrastructure",
                "confidence": 0.0,
                "tags": ["missing_or_corrupt_file"],
                "description": "Image file could not be decoded.",
                "is_emergency": False,
                "multi_hazard": False,
                "assigned_agents": [],
                "agent_evaluations": []
            }

        context["source"] = source

        # Fan-out to domain agents in parallel (skip redundant specialists when unified model is >= 92% certain)
        confirmed_hazards: List[HazardEvaluation] = []
        all_evaluations: List[Dict[str, Any]] = []
        u_pred = context.get("unified_prediction")
        agents_to_run = self.agents
        if u_pred and u_pred["confidence"] >= 0.92:
            u_cls_fast = u_pred["top_class"]
            if u_cls_fast == "fire":
                # Sanitation stays: a confident fire is very often a burning garbage pile, and both must be reported.
                agents_to_run = [a for a in self.agents if a.agent_id in ("fire_emergency_agent", "sanitation_agent")]
            elif u_cls_fast == "normal":
                # Keep sanitation, traffic and the (cheap) pothole classifier; skip heavy fire/water specialists.
                # road_safety stays so distant / mixed-scene potholes still get reported.
                # water_drainage stays too: small / muddy flood photos get a confident "normal" from the unified model.
                agents_to_run = [a for a in self.agents if a.agent_id in ("sanitation_agent", "traffic_congestion_agent", "road_safety_agent", "water_drainage_agent")]
            elif u_cls_fast == "waterlogging":
                agents_to_run = [a for a in self.agents if a.agent_id in ("water_drainage_agent", "sanitation_agent", "road_safety_agent")]
            elif u_cls_fast == "manhole":
                # Keep road_safety_agent and fire_emergency_agent active so potholes/fire aren't starved
                agents_to_run = [a for a in self.agents if a.agent_id in ("water_drainage_agent", "road_safety_agent", "fire_emergency_agent", "sanitation_agent")]
            elif u_cls_fast == "pothole":
                agents_to_run = [a for a in self.agents if a.agent_id == "road_safety_agent"]
            elif u_cls_fast == "garbage":
                # road_safety kept: litter next to a pothole must report BOTH hazards
                agents_to_run = [a for a in self.agents if a.agent_id in ("sanitation_agent", "water_drainage_agent", "road_safety_agent")]

        def _is_verified_pothole(h: HazardEvaluation) -> bool:
            """Pothole confirmed by the real-photo pothole classifier (not just the OpenCV cavity heuristic).
            These survive cross-hazard suppression so mixed scenes (pothole + garbage / traffic) report both."""
            return (
                h.agent_id == "road_safety_agent"
                and "pothole_cavity_detected" in h.tags
                and float(h.details.get("dl_confidence") or 0.0) >= 0.85
            )

        def _run_agent(agent: BaseHazardAgent) -> Optional[HazardEvaluation]:
            try:
                return agent.evaluate(context)
            except Exception as ex:
                logger.error(f"Agent {agent.agent_id} evaluation failed: {ex}")
                return None

        with ThreadPoolExecutor(max_workers=max(1, len(agents_to_run))) as executor:
            for evaluation in executor.map(_run_agent, agents_to_run):
                if evaluation and evaluation.detected:
                    confirmed_hazards.append(evaluation)
                    all_evaluations.append(evaluation.to_dict())

        # Unified 6-Class Model Arbitration & Cross-Hazard Safeguards
        u_pred = context.get("unified_prediction")
        if u_pred:
            u_cls = u_pred["top_class"]
            u_conf = u_pred["confidence"]
            u_probs = u_pred.get("probs", {})

            # 1. Fire arbitration using unified model:
            #    - Confirm fire when unified model strongly detects fire (>= 70%) AND no traffic cones are present
            #      AND (unified >= 92% OR the dedicated fire detector found a flame/smoke box) — orange walls,
            #      water spray and haze alone fooled the unified model into 'fire'
            #    - Suppress false fire alarms when unified model sees < 15% fire probability
            if u_cls == "fire" and u_conf >= 0.70 and (u_conf >= 0.92 or context.get("fire_dl_conf", 0.0) >= 0.35) and context.get("traffic_cones_detected", 0) == 0 and context.get("safe_object_ratio", 0.0) < 0.20:
                if not any(h.agent_id == "fire_emergency_agent" and "active_fire_outbreak" in h.tags for h in confirmed_hazards):
                    confirmed_hazards.append(HazardEvaluation(
                        agent_id="fire_emergency_agent",
                        detected=True,
                        intent="hazardous_emergency",
                        department="Fire Department",
                        severity=10,
                        confidence=round(u_conf, 2),
                        tags=["active_fire_outbreak", "critical_emergency", "flame_detected"],
                        description=f"Unified Deep Learning Vision detected active fire outbreak ({u_conf:.1%} confidence).",
                        is_emergency=True,
                        details={"unified_fire_confidence": round(u_conf, 3)}
                    ))
            elif u_probs.get("fire", 0.0) < 0.15:
                confirmed_hazards = [
                    h for h in confirmed_hazards
                    if not (h.agent_id == "fire_emergency_agent" and "active_fire_outbreak" in h.tags)
                ]

            # 2. If unified model strongly classifies Garbage (>= 75%) with negligible water/pothole probability
            #    and scene is not dominated by safe objects (person/vehicles), suppress false-positive water/pothole triggers
            if u_cls == "garbage" and u_conf >= 0.75 and context.get("safe_object_ratio", 0.0) < 0.20:
                # Classifier-only garbage is not trusted on mostly-green scenes (drone / rural shots of roads
                # were classified as garbage with no detector box at all)
                if not any(h.agent_id == "sanitation_agent" for h in confirmed_hazards) and context.get("vegetation_ratio", 0.0) < 0.45:
                    confirmed_hazards.append(HazardEvaluation(
                        agent_id="sanitation_agent",
                        detected=True,
                        intent="sanitation_waste_overflow",
                        department="Solid Waste & Sanitation",
                        severity=7,
                        confidence=round(u_conf, 2),
                        tags=["garbage_litter", "waste_overflow"],
                        description=f"Unified Deep Learning Vision detected overflowing solid waste / garbage accumulation ({u_conf:.1%} confidence).",
                        is_emergency=False,
                        details={"unified_garbage_confidence": round(u_conf, 3)}
                    ))
                if u_probs.get("waterlogging", 0.0) < 0.20:
                    confirmed_hazards = [
                        h for h in confirmed_hazards
                        if not (h.agent_id == "water_drainage_agent" and "pipeline_burst" not in h.tags and "open_manhole_hazard" not in h.tags)
                    ]
                if u_probs.get("pothole", 0.0) < 0.15:
                    confirmed_hazards = [
                        h for h in confirmed_hazards
                        if not (h.agent_id == "road_safety_agent" and "pothole_cavity_detected" in h.tags and not _is_verified_pothole(h))
                    ]

            # 3. High-confidence Unified Model confirmation for Waterlogging, Pothole, and Manhole
            if u_cls == "waterlogging" and u_conf >= 0.85:
                # Cross-check with the dedicated waterlogging classifier: the unified model mislabels
                # non-civic scenes (e.g. a car on dry tarmac at sunset) as waterlogging.
                wl_vetoed = False
                try:
                    from app.services.agents.water_drainage_agent import get_main_flood_model
                    wl_model = get_main_flood_model(context)
                    if wl_model is not None and context.get("img") is not None:
                        wl_r = wl_model(context["img"], verbose=False)[0]
                        wl_probs = {wl_r.names[i]: float(c) for i, c in enumerate(wl_r.probs.data)}
                        wl_vetoed = wl_probs.get("normal", 0.0) >= 0.70
                except Exception as ex:
                    logger.error(f"Waterlogging cross-check failed: {ex}")
                if wl_vetoed:
                    logger.info("Unified 'waterlogging' vetoed by dedicated waterlogging classifier (normal road)")
                elif not any(h.agent_id == "water_drainage_agent" for h in confirmed_hazards):
                    confirmed_hazards.append(HazardEvaluation(
                        agent_id="water_drainage_agent",
                        detected=True,
                        intent="water_drainage_issue",
                        department="Water Drainage",
                        severity=8,
                        confidence=round(u_conf, 2),
                        tags=["street_flooding", "waterlogging_risk", "deep_learning_verified_flooding"],
                        description=f"Unified Deep Learning Vision detected road waterlogging / street flooding ({u_conf:.1%} confidence).",
                        is_emergency=False,
                        details={"unified_waterlogging_confidence": round(u_conf, 3)}
                    ))
                if not wl_vetoed and u_probs.get("garbage", 0.0) < 0.15:
                    confirmed_hazards = [h for h in confirmed_hazards if h.agent_id != "sanitation_agent"]

            if u_cls == "pothole" and u_conf >= 0.85:
                if not any(h.agent_id == "road_safety_agent" and "pothole_cavity_detected" in h.tags for h in confirmed_hazards):
                    confirmed_hazards.append(HazardEvaluation(
                        agent_id="road_safety_agent",
                        detected=True,
                        intent="road_hazard_pothole",
                        department="Roads & Infrastructure",
                        severity=7,
                        confidence=round(u_conf, 2),
                        tags=["pothole_cavity_detected", "road_cracks_detected", "deep_learning_verified_pothole"],
                        description=f"Unified Deep Learning Vision detected road crater / pothole ({u_conf:.1%} confidence).",
                        is_emergency=False,
                        details={"unified_pothole_confidence": round(u_conf, 3)}
                    ))
                if u_probs.get("garbage", 0.0) < 0.15:
                    confirmed_hazards = [h for h in confirmed_hazards if h.agent_id != "sanitation_agent"]
                if u_probs.get("fire", 0.0) < 0.10:
                    confirmed_hazards = [h for h in confirmed_hazards if h.agent_id != "fire_emergency_agent"]

            if u_cls == "manhole" and u_conf >= 0.85:
                # Only confirm open_manhole from unified classifier when not contradicted by confirmed pothole/fire/waterlogging
                # and when manhole_best.pt (if available) sees at least a weak open_manhole box or no intact_manhole cover
                other_hazard_found = any(h.agent_id in ("road_safety_agent", "fire_emergency_agent") or "street_flooding" in h.tags for h in confirmed_hazards)
                has_open_mh = any(h.agent_id == "water_drainage_agent" and "open_manhole_hazard" in h.tags for h in confirmed_hazards)
                if not has_open_mh and not other_hazard_found and context.get("safe_object_ratio", 0.0) < 0.15:
                    from app.services.agents.water_drainage_agent import get_manhole_model
                    mh_model = get_manhole_model()
                    mh_confirmed_box = False
                    mh_boxes = []
                    if mh_model is None:
                        mh_confirmed_box = True
                    else:
                        try:
                            mh_r = mh_model(context["img"], conf=0.28, verbose=False)
                            if mh_r and mh_r[0].boxes and len(mh_r[0].boxes) > 0:
                                for b in mh_r[0].boxes:
                                    if int(b.cls[0]) == 1 and float(b.conf[0]) >= 0.28:
                                        mh_boxes.append({
                                            "label": "Open Manhole",
                                            "confidence": round(float(b.conf[0]), 2),
                                            "bbox": [round(float(v), 4) for v in b.xyxyn[0].tolist()],
                                            "color": "#dc2626",
                                            "department": "Sewerage & Drainage",
                                        })
                                mh_confirmed_box = bool(mh_boxes)
                        except Exception:
                            mh_confirmed_box = False
                    if mh_confirmed_box:
                        confirmed_hazards.append(HazardEvaluation(
                            agent_id="water_drainage_agent",
                            detected=True,
                            intent="open_manhole_hazard",
                            department="Sewerage & Drainage",
                            severity=9,
                            confidence=round(u_conf, 2),
                            tags=["open_manhole_hazard", "pedestrian_fall_risk"],
                            description=f"Unified Deep Learning Vision detected uncovered / open manhole hazard ({u_conf:.1%} confidence).",
                            is_emergency=True,
                            details={"unified_manhole_confidence": round(u_conf, 3), "boxes": mh_boxes}
                        ))

            # 4. If unified model strongly classifies Normal / Safe Road (>= 88%),
            #    suppress weak heuristic false alarms while preserving emergencies and strong (>= 0.35) YOLO waste detections
            if u_cls == "normal" and u_conf >= 0.88:
                def _is_strong_sanitation(h: HazardEvaluation) -> bool:
                    if h.agent_id != "sanitation_agent" or "waste_overflow" not in h.tags:
                        return False
                    boxes = h.details.get("boxes", [])
                    max_yolo_box = max((b.get("confidence", 0.0) for b in boxes if b.get("label") == "Garbage / Waste"), default=0.0)
                    return max_yolo_box >= 0.32 or float(h.details.get("colored_plastics_ratio", 0.0)) >= 0.48

                confirmed_hazards = [
                    h for h in confirmed_hazards
                    if h.is_emergency or _is_strong_sanitation(h) or h.agent_id == "traffic_congestion_agent" or _is_verified_pothole(h)
                    or "dual_model_verified_flooding" in h.tags
                ]

        if source == "cctv":
            self._add_cctv_flood(confirmed_hazards, context, camera_id)
        else:
            self._add_average_flood(confirmed_hazards, context)

        # Combine object tags from YOLO
        combined_tags = set()
        for obj in context["yolo_objects"]:
            cls_name = obj["class"]
            if cls_name in COCO_CIVIC_MAPPING:
                tag, _, _ = COCO_CIVIC_MAPPING[cls_name]
                combined_tags.add(tag)

        # Negative sample check (no hazards found by any agent)
        if not confirmed_hazards:
            combined_tags.add("no_hazard_detected")
            has_urban_objects = len(context["yolo_objects"]) > 0
            if has_urban_objects:
                primary_obj = context["yolo_objects"][0]["class"]
                combined_tags.add("urban_scene_verified")
                return {
                    "severity": 2,
                    "intent": "no_civic_hazard_detected",
                    "department": "Roads & Infrastructure",
                    "confidence": 0.90,
                    "review_status": "safe",
                    "tags": list(combined_tags),
                    "description": f"Standard urban context observed ({primary_obj} present). No municipal hazard detected.",
                    "is_emergency": False,
                    "multi_hazard": False,
                    "assigned_agents": ["negative_sample_validator"],
                    "secondary_departments": [],
                    "agent_evaluations": all_evaluations,
                    "detected_objects": context["yolo_objects"],
                    "segmentation_polygons": context["segmentation_polygons"],
                    "mlca_attention": context["mlca_stats"],
                    "dispatch_recommendation": {
                        "priority": "P4",
                        "dispatch_status": "no_action_required",
                        "primary_unit": "Roads & Infrastructure",
                        "target_response_time": "N/A"
                    }
                }
            else:
                return {
                    "severity": 1,
                    "intent": "no_civic_hazard_detected",
                    "department": "Roads & Infrastructure",
                    "confidence": 0.92,
                    "review_status": "safe",
                    "tags": list(combined_tags),
                    "description": "Safe municipal area. No civic hazard, damage, or emergency detected.",
                    "is_emergency": False,
                    "multi_hazard": False,
                    "assigned_agents": ["negative_sample_validator"],
                    "secondary_departments": [],
                    "agent_evaluations": all_evaluations,
                    "detected_objects": context["yolo_objects"],
                    "segmentation_polygons": context["segmentation_polygons"],
                    "mlca_attention": context["mlca_stats"],
                    "dispatch_recommendation": {
                        "priority": "P4",
                        "dispatch_status": "no_action_required",
                        "primary_unit": "Roads & Infrastructure",
                        "target_response_time": "N/A"
                    }
                }

        # Multi-Hazard Aggregation
        # When an active fire outbreak is confirmed, it supersedes subordinate street clutter
        has_active_fire = any(h.agent_id == "fire_emergency_agent" and "active_fire_outbreak" in h.tags for h in confirmed_hazards)
        if has_active_fire:
            # ...except waste the garbage detector actually boxed (burning garbage piles are the most common
            # street fire and need Sanitation as well as the Fire Department). Colour-only clutter is still
            # dropped, since saturated orange flames can mimic plastic litter to that heuristic.
            def _is_detector_backed_waste(h: HazardEvaluation) -> bool:
                return h.agent_id == "sanitation_agent" and any(
                    b.get("label") == "Garbage / Waste" for b in h.details.get("boxes", [])
                )
            confirmed_hazards = [
                h for h in confirmed_hazards
                if h.agent_id == "fire_emergency_agent" or h.is_emergency or _is_detector_backed_waste(h)
            ]

        # When substantial garbage clutter is confirmed, suppress classifier-only pothole false positives
        # (rough/colorful garbage piles mimic road fracture textures to whole-image pothole classifiers)
        has_major_sanitation = any(h.agent_id == "sanitation_agent" and "waste_overflow" in h.tags for h in confirmed_hazards)
        if has_major_sanitation:
            confirmed_hazards = [
                h for h in confirmed_hazards
                if not (h.agent_id == "road_safety_agent" and "pothole_cavity_detected" in h.tags
                        and h.details.get("cavity_ratio", 0.0) < 0.04 and not _is_verified_pothole(h))
            ]

        # CCTV frames: stricter evidence rules (citizen uploads unaffected)
        if source == "cctv":
            confirmed_hazards = self._apply_cctv_policy(confirmed_hazards, context)
            if not confirmed_hazards:
                return {
                    "severity": 1, "intent": "no_civic_hazard_detected", "department": "Roads & Infrastructure",
                    "confidence": 0.9, "review_status": "safe", "source": "cctv",
                    "tags": ["no_hazard_detected", "cctv_policy_filtered"],
                    "description": "CCTV frame: weak or unconfirmed signals filtered by CCTV evidence policy. No hazard alert.",
                    "is_emergency": False, "multi_hazard": False, "assigned_agents": ["negative_sample_validator"],
                    "secondary_departments": [], "hazards": [], "agent_evaluations": all_evaluations,
                    "detected_objects": context["yolo_objects"], "bounding_boxes": [],
                    "segmentation_polygons": context["segmentation_polygons"], "mlca_attention": context["mlca_stats"],
                    "dispatch_recommendation": {"priority": "P4", "dispatch_status": "no_action_required",
                                                 "primary_unit": "Roads & Infrastructure", "target_response_time": "N/A"},
                }

        # Dynamic severity: size of the hazard + people/vehicles exposed + complaint text,
        # instead of a fixed base severity per hazard type.
        from app.services.severity import score_hazard
        for h in confirmed_hazards:
            try:
                s = score_hazard(h.intent, h.tags, h.details or {}, context.get("yolo_objects", []), text, fallback=h.severity)
                h.details = {**(h.details or {}), "base_severity": h.severity, "severity_factors": s["factors"]}
                h.severity = s["severity"]
            except Exception as ex:
                logger.error(f"Severity scoring failed for {h.agent_id}: {ex}")

        # Sort by Severity descending, then Confidence descending
        confirmed_hazards.sort(key=lambda x: (x.severity, x.confidence), reverse=True)
        primary = confirmed_hazards[0]
        secondaries = confirmed_hazards[1:]

        for h in confirmed_hazards:
            combined_tags.update(h.tags)

        bounding_boxes = []
        for h in confirmed_hazards:
            for b in h.details.get("boxes", []):
                bounding_boxes.append(b)

        has_drain_puddle_compound = any(h.details.get("has_drainage_puddle") for h in confirmed_hazards)
        multi_hazard = len(confirmed_hazards) > 1 or has_drain_puddle_compound
        assigned_agents = [h.agent_id for h in confirmed_hazards]
        secondary_departments = list(dict.fromkeys(h.department for h in secondaries if h.department != primary.department))
        if has_drain_puddle_compound and "Water Drainage" not in secondary_departments and primary.department != "Water Drainage":
            secondary_departments.append("Water Drainage")

        # Dynamic Description
        if multi_hazard:
            secondary_notes = "; ".join(h.description for h in secondaries)
            final_desc = f"{primary.description} [Secondary Hazard]: {secondary_notes}"
        else:
            final_desc = primary.description

        is_emergency = any(h.is_emergency for h in confirmed_hazards)
        master_severity = primary.severity
        unified_pred = context.get("unified_prediction")

        # Strict No-LLM Two-Model Agreement Safety Gate:
        # 1) Confidence < 0.40 -> downgrade to safe (no alert, no dispatch)
        # 2) Auto-alert ONLY when specialist >= threshold AND confirmed by 2nd model/signal
        # 3) Otherwise -> needs_manual_review with is_emergency=False & pending_supervisor_review
        review_status, second_confirmed = _evaluate_two_model_gate(
            primary=primary,
            confirmed_hazards=confirmed_hazards,
            unified_pred=unified_pred,
            multi_frame_confirmed=bool(context.get("multi_frame_confirmed", False)),
        )

        if review_status == "safe":
            combined_tags.add("no_hazard_detected")
            return {
                "severity": 1,
                "intent": "no_civic_hazard_detected",
                "department": "Roads & Infrastructure",
                "confidence": round(float(primary.confidence), 4),
                "review_status": "safe",
                "two_model_confirmed": False,
                "tags": list(combined_tags),
                "description": "Low-confidence visual signal (< 40%). Treated as safe; no hazard alert dispatched.",
                "is_emergency": False,
                "multi_hazard": False,
                "assigned_agents": ["negative_sample_validator"],
                "secondary_departments": [],
                "agent_evaluations": all_evaluations,
                "detected_objects": context["yolo_objects"],
                "bounding_boxes": [],
                "segmentation_polygons": context["segmentation_polygons"],
                "mlca_attention": context["mlca_stats"],
                "dispatch_recommendation": {
                    "priority": "P4",
                    "dispatch_status": "no_action_required",
                    "primary_unit": "Roads & Infrastructure",
                    "target_response_time": "N/A",
                },
            }

        if review_status == "needs_manual_review":
            is_emergency = False
            master_severity = min(master_severity, 7)
            priority_label = "P2" if master_severity >= 6 else "P3"
            dispatch_status = "pending_supervisor_review"
            target_time = "Pending Supervisor Review"
        elif master_severity == 10:
            priority_label = "P0"
            dispatch_status = "immediate_emergency_dispatch"
            target_time = "< 2 minutes"
        elif master_severity == 9:
            priority_label = "P1"
            dispatch_status = "immediate_emergency_dispatch"
            target_time = "< 5 minutes"
        elif master_severity >= 7:
            priority_label = "P2"
            dispatch_status = "standard_dispatch"
            target_time = "< 4 hours"
        else:
            priority_label = "P3"
            dispatch_status = "scheduled_maintenance"
            target_time = "< 24 hours"

        return {
            "severity": master_severity,
            "intent": primary.intent,
            "department": primary.department,
            "confidence": primary.confidence,
            "review_status": review_status,
            "two_model_confirmed": second_confirmed,
            "tags": list(combined_tags),
            "description": final_desc,
            "is_emergency": is_emergency,
            "multi_hazard": multi_hazard,
            "assigned_agents": assigned_agents,
            "secondary_departments": secondary_departments,
            # Every confirmed hazard (primary first) — mixed scenes list all of them
            "hazards": [
                {
                    "intent": h.intent,
                    "department": h.department,
                    "severity": h.severity,
                    "confidence": round(float(h.confidence), 4),
                    "is_primary": i == 0,
                    "severity_factors": (h.details or {}).get("severity_factors"),
                }
                for i, h in enumerate(confirmed_hazards)
            ],
            "agent_evaluations": all_evaluations,
            "detected_objects": context["yolo_objects"],
            "bounding_boxes": bounding_boxes,
            "segmentation_polygons": context["segmentation_polygons"],
            "mlca_attention": context["mlca_stats"],
            "hazard_detections": {
                "flame": {"detected": "active_fire_outbreak" in combined_tags, "confidence": 0.95 if "active_fire_outbreak" in combined_tags else 0.0},
                "smoke_plume": {"detected": "smoke_plume_detected" in combined_tags, "confidence": 0.88 if "smoke_plume_detected" in combined_tags else 0.0}
            },
            "dispatch_recommendation": {
                "priority": priority_label,
                "dispatch_status": dispatch_status,
                "primary_unit": primary.department,
                "secondary_units": secondary_departments,
                "target_response_time": target_time
            }
        }

_AUTO_ALERT_THRESHOLDS = {
    "hazardous_emergency": 0.65,
    "open_manhole_hazard": 0.60,
    "pipeline_burst_drainage": 0.55,
    "sanitation_waste_overflow": 0.50,
    "road_hazard_pothole": 0.50,
    "water_drainage_issue": 0.50,
    "traffic_congestion_alert": 0.50,
}

_INTENT_TO_UNIFIED_CLASS = {
    "hazardous_emergency": "fire",
    "open_manhole_hazard": "manhole",
    "sanitation_waste_overflow": "garbage",
    "road_hazard_pothole": "pothole",
    "water_drainage_issue": "waterlogging",
    "pipeline_burst_drainage": "waterlogging",
}


def _evaluate_two_model_gate(
    primary: HazardEvaluation,
    confirmed_hazards: List[HazardEvaluation],
    unified_pred: Optional[Dict[str, Any]],
    multi_frame_confirmed: bool = False,
) -> tuple[str, bool]:
    """
    No-LLM Two-Model Agreement Gate:
      - Below 0.40: 'safe'
      - >= class_threshold AND confirmed by 2nd signal on same hazard type: 'auto_alert'
      - Otherwise (>= 0.40): 'needs_manual_review' (no emergency/auto-dispatch)
    """
    conf = float(primary.confidence or 0.0)
    if conf < 0.40:
        return "safe", False

    intent = primary.intent
    threshold = _AUTO_ALERT_THRESHOLDS.get(intent, 0.50)
    details = primary.details or {}

    expected_cls = _INTENT_TO_UNIFIED_CLASS.get(intent)
    unified_top = (unified_pred or {}).get("top_class")
    unified_conf = float((unified_pred or {}).get("confidence", 0.0) or 0.0)
    unified_probs = (unified_pred or {}).get("probs") or {}
    unified_agrees = bool(
        expected_cls
        and (
            (unified_top == expected_cls and unified_conf >= 0.45)
            or float(unified_probs.get(expected_cls, 0.0)) >= 0.45
        )
    )

    if intent == "hazardous_emergency":
        second_confirmed = unified_agrees or bool(details.get("hsv_flame_confirmed"))
    elif intent == "sanitation_waste_overflow":
        second_confirmed = unified_agrees or bool(details.get("yolov5_confirmed"))
    elif intent == "traffic_congestion_alert":
        # Congestion has no unified class; confirm only across multiple video frames or 2+ agreeing hazards
        second_confirmed = multi_frame_confirmed or len(confirmed_hazards) >= 2
    else:
        second_confirmed = unified_agrees

    if conf >= threshold and second_confirmed:
        return "auto_alert", True
    return "needs_manual_review", False


# Global singleton orchestrator
orchestrator = CivicHazardOrchestrator()
