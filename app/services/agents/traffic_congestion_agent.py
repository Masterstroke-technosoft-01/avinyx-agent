from typing import Dict, Any, Optional
from app.services.agents.base import BaseHazardAgent, HazardEvaluation

VEHICLE_CLASSES = {"car", "bus", "truck", "motorcycle", "bicycle"}

# SigLIP traffic-congestion verifier (scripts/kaggle/traffic_siglip). Missing model -> vehicle-count rule only (backup).
# Held-out tests: jams caught 130/200 -> 161/200, false alarms on normal video frames 33/117 -> 9/117, CCTV 13 -> 7, citizen 22 -> 13.
TRAFFIC_SIGLIP_AGREE = 0.50   # the vehicle-count rule fired: the model must agree
TRAFFIC_SIGLIP_ALONE = 0.90   # the rule missed it: a very sure model + >= 3 vehicles reports a jam on its own
TRAFFIC_MIN_VEHICLES_ALONE = 3
_traffic_siglip = None


def get_traffic_siglip():
    global _traffic_siglip
    if _traffic_siglip is None:
        import os
        path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "models", "weights", "traffic_siglip_best.pt"))
        try:
            from app.services.agents.water_drainage_agent import SiglipFloodClassifier
            _traffic_siglip = SiglipFloodClassifier(path) if os.path.exists(path) else False
        except Exception as ex:
            print(f"SigLIP traffic model failed to load, using the vehicle-count rule only: {ex}")
            _traffic_siglip = False
    return _traffic_siglip or None


def traffic_jam_prob(img) -> Optional[float]:
    m = get_traffic_siglip()
    if m is None or img is None:
        return None
    r = m(img)[0]
    return float(r.probs.data[[k for k, v in r.names.items() if v == "congested"][0]])


class TrafficCongestionAgent(BaseHazardAgent):
    """
    Specialized agent for Traffic Congestion, Gridlock, and Heavy Vehicle Bottlenecks.
    Uses foundation YOLOv8 vehicle detections + road-plane occupancy without extra model overhead.
    Domain: Traffic Control (Severity 5-7)
    """

    def __init__(self):
        super().__init__(agent_id="traffic_congestion_agent", department="Traffic Control")

    def evaluate(self, context: Dict[str, Any]) -> Optional[HazardEvaluation]:
        yolo_objects = context.get("yolo_objects", [])
        vehicles = [obj for obj in yolo_objects if obj.get("class") in VEHICLE_CLASSES]
        vehicle_count = len(vehicles)

        if vehicle_count < TRAFFIC_MIN_VEHICLES_ALONE:
            return None
        try:
            jam_p = traffic_jam_prob(context.get("img"))
        except Exception:
            jam_p = None

        # Calculate normalized vehicle bounding-box occupancy on frame
        total_area = 0.0
        boxes = []
        for v in vehicles:
            bbox = v.get("bbox")
            if isinstance(bbox, list) and len(bbox) == 4:
                x1, y1, x2, y2 = bbox
                area = max(0.0, (x2 - x1)) * max(0.0, (y2 - y1))
                total_area += area
                boxes.append({
                    "label": f"Vehicle ({v.get('class')})",
                    "confidence": v.get("confidence", 0.5),
                    "bbox": bbox,
                    "color": "#06b6d4",
                    "department": self.department,
                })

        vehicle_coverage = min(1.0, total_area)

        # Strongest detections first, then a single "Congestion Zone" box that encloses the
        # vehicle cluster so the UI can point at where the jam actually is.
        boxes.sort(key=lambda b: b.get("confidence", 0), reverse=True)
        boxes = boxes[:25]
        if boxes:
            zone = [
                min(b["bbox"][0] for b in boxes), min(b["bbox"][1] for b in boxes),
                max(b["bbox"][2] for b in boxes), max(b["bbox"][3] for b in boxes),
            ]
            boxes.insert(0, {
                "label": "Congestion Zone",
                "confidence": 0.0,  # set per severity tier below
                "bbox": [round(max(0.0, v), 4) if i < 2 else round(min(1.0, v), 4) for i, v in enumerate(zone)],
                "color": "#f59e0b",
                "department": self.department,
                "kind": "zone",
            })

        rule_heavy = vehicle_count >= 9 or (vehicle_count >= 7 and vehicle_coverage >= 0.30)
        rule_moderate = vehicle_count >= 6 and vehicle_coverage >= 0.22
        model_tag = [] if jam_p is None else ["siglip_traffic_verified"]
        if jam_p is not None and (rule_heavy or rule_moderate) and jam_p < TRAFFIC_SIGLIP_AGREE:
            return None  # many vehicles, but the scene is not a jam (parking lot, free-flowing road)
        if jam_p is not None and not (rule_heavy or rule_moderate) and jam_p >= TRAFFIC_SIGLIP_ALONE:
            rule_moderate = True  # few vehicles detected (distant / occluded), but the model is very sure
            model_tag.append("siglip_traffic_only")

        if rule_heavy:
            if boxes and boxes[0].get("kind") == "zone":
                boxes[0]["confidence"] = 0.90
            return HazardEvaluation(
                agent_id=self.agent_id,
                detected=True,
                intent="traffic_congestion",
                department=self.department,
                severity=7,
                confidence=0.90,
                tags=["traffic_congestion", "heavy_traffic", "vehicle_gridlock"] + model_tag,
                description=(
                    f"Severe traffic congestion / gridlock detected "
                    f"({vehicle_count} vehicles, {vehicle_coverage:.1%} frame occupancy)."
                ),
                is_emergency=False,
                details={
                    "vehicle_count": vehicle_count,
                    "vehicle_coverage": round(vehicle_coverage, 3),
                    "jam_probability": None if jam_p is None else round(jam_p, 3),
                    "boxes": boxes,
                },
            )

        if rule_moderate:
            if boxes and boxes[0].get("kind") == "zone":
                boxes[0]["confidence"] = 0.84
            return HazardEvaluation(
                agent_id=self.agent_id,
                detected=True,
                intent="traffic_congestion",
                department=self.department,
                severity=5,
                confidence=0.84,
                tags=["traffic_congestion", "moderate_traffic"] + model_tag,
                description=(
                    f"Moderate traffic congestion detected "
                    f"({vehicle_count} vehicles, {vehicle_coverage:.1%} frame occupancy)."
                ),
                is_emergency=False,
                details={
                    "vehicle_count": vehicle_count,
                    "vehicle_coverage": round(vehicle_coverage, 3),
                    "jam_probability": None if jam_p is None else round(jam_p, 3),
                    "boxes": boxes,
                },
            )

        return None
