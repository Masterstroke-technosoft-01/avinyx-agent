"""Pothole boxes on photos must come from the detector and sit on the pothole."""
import os

import pytest

from app.services.agents import road_safety_agent as rsa

DEMO = os.path.join(os.path.dirname(__file__), "..", "frontend", "public", "demo", "pothole_1.jpg")


def test_overlapping_boxes_become_one_and_separate_ones_stay():
    boxes = [(0.78, [0.07, 0.42, 0.78, 1.0]), (0.32, [0.25, 0.53, 1.0, 1.0]), (0.30, [0.1, 0.1, 0.2, 0.2])]
    assert rsa.merge_overlapping_boxes(boxes) == [(0.78, [0.07, 0.42, 1.0, 1.0]), (0.30, [0.1, 0.1, 0.2, 0.2])]


@pytest.mark.skipif(rsa.get_pothole_detector() is None, reason="pothole detector weights not installed")
def test_demo_photo_uses_the_detector_box():
    from app.services.orchestrator import orchestrator

    boxes = [b for b in orchestrator.analyze_media(DEMO, "")["bounding_boxes"] if "Pothole" in b["label"]]
    assert [b["label"] for b in boxes] == ["Pothole"]  # "Pothole / Road Damage" is the fallback without a detector box
    x1, y1, x2, y2 = boxes[0]["bbox"]
    assert y1 > 0.35 and y2 > 0.9 and x1 < 0.2 and x2 > 0.9
