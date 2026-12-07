"""Regression tests for the No-LLM Two-Model Agreement Gate in CivicHazardOrchestrator."""

import tempfile
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np

from app.services.agents.base import HazardEvaluation
from app.services.orchestrator import CivicHazardOrchestrator, _evaluate_two_model_gate


def _make_eval(**overrides):
    defaults = {
        "agent_id": "test_agent",
        "detected": True,
        "intent": "road_hazard_pothole",
        "department": "Roads & Infrastructure",
        "severity": 6,
        "confidence": 0.50,
        "tags": ["test_tag"],
        "description": "Test hazard evaluation",
        "is_emergency": False,
        "details": {},
    }
    defaults.update(overrides)
    return HazardEvaluation(**defaults)


def test_gate_thresholds_and_two_model_rules():
    # 1. Below 0.40 -> safe
    weak = _make_eval(agent_id="road_safety_agent", confidence=0.35)
    assert _evaluate_two_model_gate(weak, [weak], {"top_class": "pothole", "confidence": 0.90}) == ("safe", False)

    # 2. Above threshold WITHOUT unified / 2nd confirmation -> needs_manual_review
    unconfirmed_fire = _make_eval(
        agent_id="fire_emergency_agent",
        intent="hazardous_emergency",
        department="Fire Department",
        severity=10,
        confidence=0.82,
        is_emergency=True,
        details={"hsv_flame_confirmed": False},
    )
    assert _evaluate_two_model_gate(
        unconfirmed_fire,
        [unconfirmed_fire],
        {"top_class": "normal", "confidence": 0.60, "probs": {"fire": 0.10, "normal": 0.60}},
    ) == ("needs_manual_review", False)

    # 3. Fire >= 0.65 WITH HSV flame OR unified fire -> auto_alert
    hsv_fire = _make_eval(
        agent_id="fire_emergency_agent",
        intent="hazardous_emergency",
        department="Fire Department",
        severity=10,
        confidence=0.80,
        is_emergency=True,
        details={"hsv_flame_confirmed": True},
    )
    assert _evaluate_two_model_gate(hsv_fire, [hsv_fire], {"top_class": "normal", "confidence": 0.50}) == (
        "auto_alert",
        True,
    )
    assert _evaluate_two_model_gate(
        unconfirmed_fire,
        [unconfirmed_fire],
        {"top_class": "fire", "confidence": 0.72, "probs": {"fire": 0.72}},
    ) == ("auto_alert", True)

    # 4. Garbage >= 0.50 confirmed by YOLOv5 second model -> auto_alert
    gb = _make_eval(
        agent_id="sanitation_agent",
        intent="sanitation_waste_overflow",
        department="Solid Waste & Sanitation",
        severity=7,
        confidence=0.75,
        details={"yolov5_confirmed": True},
    )
    assert _evaluate_two_model_gate(gb, [gb], {"top_class": "normal", "confidence": 0.45}) == ("auto_alert", True)

    # 5. Borderline 0.40 <= conf < class_threshold even with unified -> needs_manual_review
    borderline = _make_eval(
        agent_id="sanitation_agent",
        intent="sanitation_waste_overflow",
        department="Solid Waste & Sanitation",
        severity=6,
        confidence=0.45,
        details={"yolov5_confirmed": True},
    )
    assert _evaluate_two_model_gate(
        borderline, [borderline], {"top_class": "garbage", "confidence": 0.80, "probs": {"garbage": 0.80}}
    ) == ("needs_manual_review", False)

    # 6. Single-frame congestion without multi-frame consensus -> needs_manual_review
    cong = _make_eval(
        agent_id="traffic_congestion_agent",
        intent="traffic_congestion_alert",
        department="Traffic Control",
        severity=7,
        confidence=0.85,
    )
    assert _evaluate_two_model_gate(cong, [cong], None, multi_frame_confirmed=False) == ("needs_manual_review", False)
    assert _evaluate_two_model_gate(cong, [cong], None, multi_frame_confirmed=True) == ("auto_alert", True)


def _create_dummy_img(tmp_dir: str, name: str, setup_fn) -> str:
    img = np.full((320, 320, 3), 120, dtype=np.uint8)
    setup_fn(img)
    out = str(Path(tmp_dir) / name)
    cv2.imwrite(out, img)
    return out


def test_orchestrator_red_truck_and_cone_never_auto_alerts():
    """A red truck + orange traffic cone scene must NEVER trigger an emergency auto-alert."""
    def draw_truck_cone(img):
        # Red truck rectangle + orange triangle cone on dark asphalt
        img[160:, :] = (55, 55, 55)
        img[90:200, 40:190] = (30, 35, 210)
        pts = np.array([[240, 260], [275, 260], [257, 195]], dtype=np.int32)
        cv2.fillPoly(img, [pts], (20, 115, 245))

    orch = CivicHazardOrchestrator.__new__(CivicHazardOrchestrator)
    from app.services.agents.fire_agent import FireHazardAgent
    from app.services.agents.traffic_congestion_agent import TrafficCongestionAgent

    orch.agents = [FireHazardAgent(), TrafficCongestionAgent()]

    with tempfile.TemporaryDirectory() as tmp:
        img_path = _create_dummy_img(tmp, "red_truck_cone.jpg", draw_truck_cone)
        fake_ctx = {
            "img": cv2.imread(img_path),
            "gray": cv2.cvtColor(cv2.imread(img_path), cv2.COLOR_BGR2GRAY),
            "hsv": cv2.cvtColor(cv2.imread(img_path), cv2.COLOR_BGR2HSV),
            "b": cv2.imread(img_path)[:, :, 0],
            "g": cv2.imread(img_path)[:, :, 1],
            "r": cv2.imread(img_path)[:, :, 2],
            "h": 320,
            "w": 320,
            "total_pixels": float(320 * 320),
            "laplacian_var": 50.0,
            "mean_brightness": 110.0,
            "mlca_stats": {},
            "traffic_cones_detected": 1,
            "yolo_objects": [
                {"class": "truck", "confidence": 0.91, "bbox": [0.12, 0.28, 0.59, 0.62]},
                {"class": "traffic cone", "confidence": 0.86, "bbox": [0.75, 0.60, 0.86, 0.81]},
            ],
            "segmentation_polygons": [],
            "safe_object_mask": np.zeros((320, 320), dtype=np.uint8),
            "safe_object_ratio": 0.16,
            "unified_prediction": {"top_class": "normal", "confidence": 0.82, "probs": {"fire": 0.04, "normal": 0.82}},
        }
        # Mask the red truck region as safe vehicle mask
        fake_ctx["safe_object_mask"][90:200, 40:190] = 255

        with patch.object(orch, "prepare_context", return_value=fake_ctx):
            res = orch.dispatch_and_orchestrate(img_path)

    assert res["is_emergency"] is False
    assert res["review_status"] in ("safe", "needs_manual_review")
    assert res["dispatch_recommendation"]["dispatch_status"] != "immediate_emergency_dispatch"


def test_orchestrator_confirmed_fire_triggers_auto_alert():
    """A real fire confirmed by fire signal + unified fire prediction must auto-alert P0."""
    def draw_fire(img):
        img[:180, :] = (70, 70, 70)  # Upper smoke column
        cv2.circle(img, (160, 220), 60, (15, 110, 250), -1)  # Bright orange flame
        cv2.circle(img, (160, 225), 24, (240, 248, 255), -1)  # White-hot core

    orch = CivicHazardOrchestrator.__new__(CivicHazardOrchestrator)
    from app.services.agents.fire_agent import FireHazardAgent

    orch.agents = [FireHazardAgent()]

    with tempfile.TemporaryDirectory() as tmp:
        img_path = _create_dummy_img(tmp, "real_fire.jpg", draw_fire)
        raw = cv2.imread(img_path)
        fake_ctx = {
            "img": raw,
            "gray": cv2.cvtColor(raw, cv2.COLOR_BGR2GRAY),
            "hsv": cv2.cvtColor(raw, cv2.COLOR_BGR2HSV),
            "b": raw[:, :, 0],
            "g": raw[:, :, 1],
            "r": raw[:, :, 2],
            "h": 320,
            "w": 320,
            "total_pixels": float(320 * 320),
            "laplacian_var": 80.0,
            "mean_brightness": 100.0,
            "mlca_stats": {},
            "traffic_cones_detected": 0,
            "yolo_objects": [{"class": "fire", "confidence": 0.88, "bbox": [0.3, 0.45, 0.7, 0.88]}],
            "segmentation_polygons": [],
            "safe_object_mask": np.zeros((320, 320), dtype=np.uint8),
            "safe_object_ratio": 0.0,
            "unified_prediction": {"top_class": "fire", "confidence": 0.89, "probs": {"fire": 0.89, "normal": 0.03}},
        }
        with patch.object(orch, "prepare_context", return_value=fake_ctx):
            res = orch.dispatch_and_orchestrate(img_path)

    assert res["intent"] == "hazardous_emergency"
    assert res["department"] == "Fire Department"
    assert res["review_status"] == "auto_alert"
    assert res["two_model_confirmed"] is True
    assert res["is_emergency"] is True
    assert res["dispatch_recommendation"]["dispatch_status"] == "immediate_emergency_dispatch"
