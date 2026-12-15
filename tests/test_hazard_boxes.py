"""Boxes of confirmed hazards must sit on the hazard, not on a colour guess."""
import os

import cv2
import pytest

from app.services import hazard_boxes as hb

DEMO = os.path.join(os.path.dirname(__file__), "..", "frontend", "public", "demo")


def analyse(name):
    from app.services.orchestrator import orchestrator
    return orchestrator.analyze_media(os.path.join(DEMO, name), "")


def test_merge_joins_nested_boxes_and_keeps_separate_ones():
    boxes = [(0.7, [0.1, 0.1, 0.5, 0.5]), (0.4, [0.2, 0.2, 0.3, 0.3]), (0.3, [0.8, 0.8, 0.9, 0.9])]
    assert hb.merge_boxes(boxes) == [(0.7, [0.1, 0.1, 0.5, 0.5]), (0.3, [0.8, 0.8, 0.9, 0.9])]


# name, label, a point that is on the hazard (x, y)
@pytest.mark.parametrize("name,label,point", [
    ("fire_1.jpg", "Active Fire / Flame", (0.45, 0.58)),
    ("garbage_2.jpg", "Garbage / Waste", (0.40, 0.80)),
    ("burst_1.jpg", "Burst Pipe / Water", (0.65, 0.50)),
    ("pothole_3.jpg", "Pothole", (0.48, 0.50)),
])
def test_demo_box_covers_the_hazard(name, label, point):
    boxes = [b for b in analyse(name)["bounding_boxes"] if b["label"] == label]
    assert any(b["bbox"][0] <= point[0] <= b["bbox"][2] and b["bbox"][1] <= point[1] <= b["bbox"][3] for b in boxes)


def test_burst_water_is_drawn_once():
    labels = [b["label"] for b in analyse("burst_2.jpg")["bounding_boxes"]]
    assert labels.count("Burst Pipe / Water") == 1 and "Flooded Area" not in labels


def test_nothing_located_gives_no_box(monkeypatch):
    monkeypatch.setattr(hb, "_locate", lambda *a: [])
    img = cv2.imread(os.path.join(DEMO, "pothole_3.jpg"))
    assert hb.locate_hazard("road_hazard_pothole", [{"label": "Pothole / Road Damage"}], img) == []
