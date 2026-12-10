from typing import Dict, Any, Optional
from app.services.agents.base import BaseHazardAgent, HazardEvaluation

VEHICLE_CLASSES = {"car", "bus", "truck", "motorcycle", "bicycle"}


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

        if vehicle_count < 4:
            return None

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

        if vehicle_count >= 9 or (vehicle_count >= 7 and vehicle_coverage >= 0.30):
            if boxes and boxes[0].get("kind") == "zone":
                boxes[0]["confidence"] = 0.90
            return HazardEvaluation(
                agent_id=self.agent_id,
                detected=True,
                intent="traffic_congestion",
                department=self.department,
                severity=7,
                confidence=0.90,
                tags=["traffic_congestion", "heavy_traffic", "vehicle_gridlock"],
                description=(
                    f"Severe traffic congestion / gridlock detected "
                    f"({vehicle_count} vehicles, {vehicle_coverage:.1%} frame occupancy)."
                ),
                is_emergency=False,
                details={
                    "vehicle_count": vehicle_count,
                    "vehicle_coverage": round(vehicle_coverage, 3),
                    "boxes": boxes,
                },
            )

        if vehicle_count >= 6 and vehicle_coverage >= 0.22:
            if boxes and boxes[0].get("kind") == "zone":
                boxes[0]["confidence"] = 0.84
            return HazardEvaluation(
                agent_id=self.agent_id,
                detected=True,
                intent="traffic_congestion",
                department=self.department,
                severity=5,
                confidence=0.84,
                tags=["traffic_congestion", "moderate_traffic"],
                description=(
                    f"Moderate traffic congestion detected "
                    f"({vehicle_count} vehicles, {vehicle_coverage:.1%} frame occupancy)."
                ),
                is_emergency=False,
                details={
                    "vehicle_count": vehicle_count,
                    "vehicle_coverage": round(vehicle_coverage, 3),
                    "boxes": boxes,
                },
            )

        return None
