"""
Dynamic hazard severity (1-10) — replaces the fixed per-hazard base severity.

severity = range_min + size points + exposure points + context points, clamped to the hazard's range.
Complaint-text risk words may push it up to +2 beyond the range max (never above 10).

  size      – how big the hazard is in the image (box area / water coverage / vehicle count)
  exposure  – people and vehicles near the hazard (YOLO detections)
  context   – hazard-specific extras (smoke with fire, garbage next to standing water, ...)
  text      – vulnerable people / injury / blocked-road words in the citizen's complaint

Every hazard gets a `severity_factors` breakdown in its details so the score is explainable.
"""
import re
from typing import Any, Dict, List, Optional

# (min, max) severity per intent
SEVERITY_RANGE = {
    "hazardous_emergency": (7, 10),       # fire
    "open_manhole_hazard": (7, 10),
    "pipeline_burst_drainage": (6, 9),
    "water_drainage_issue": (4, 9),       # flooding / waterlogging
    "road_hazard_pothole": (3, 8),
    "sanitation_waste_overflow": (3, 8),
    "traffic_congestion": (3, 8),
    "traffic_congestion_alert": (3, 8),
    "road_safety_equipment": (2, 3),
}

PERSON = {"person"}
VEHICLES = {"car", "bus", "truck", "motorcycle", "bicycle", "train"}
# Placeholder box the pothole agent uses when it has no real contour — not a size measurement
_PLACEHOLDER_BOX = [0.12, 0.25, 0.88, 0.90]

_VULNERABLE = re.compile(r"\b(child|children|kid|kids|school|students?|hospital|elderly|old age|senior|pregnant|disabled|wheelchair)\b", re.I)
_INJURY = re.compile(r"\b(accident|injur\w*|fell|fallen into|hurt|bleeding|died|death|fatal|trapped|electrocut\w*|unconscious)\b", re.I)
_BLOCKING = re.compile(r"\b(blocked|blocking|no way|cannot pass|can't pass|main road|highway|junction|signal)\b", re.I)


def _steps(value: float, thresholds: List[float]) -> int:
    """Number of thresholds `value` reaches (e.g. 3 thresholds -> 0..3 points)."""
    return sum(1 for t in thresholds if value >= t)


def _box_area(boxes: List[Dict[str, Any]]) -> Optional[float]:
    """Total normalised area of real hazard boxes (capped at 1). None if there are no usable boxes."""
    total, used = 0.0, False
    for b in boxes or []:
        bb = b.get("bbox")
        if not bb or len(bb) != 4:
            continue
        if [round(float(v), 2) for v in bb] == _PLACEHOLDER_BOX:
            continue
        x1, y1, x2, y2 = (float(v) for v in bb)
        if x2 > x1 and y2 > y1:
            total += (x2 - x1) * (y2 - y1)
            used = True
    return min(total, 1.0) if used else None


def _coverage(details: Dict[str, Any]) -> Optional[float]:
    c = details.get("coverage")
    if isinstance(c, (int, float)):
        return float(c)
    if isinstance(c, str) and c.endswith("%"):
        try:
            return float(c[:-1]) / 100.0
        except ValueError:
            return None
    return None


def text_risk(text: str) -> Dict[str, int]:
    text = text or ""
    return {
        "vulnerable_people": 1 if _VULNERABLE.search(text) else 0,
        "injury_reported": 1 if _INJURY.search(text) else 0,
        "road_blocked": 1 if _BLOCKING.search(text) else 0,
    }


def score_hazard(intent: str, tags: List[str], details: Dict[str, Any],
                 yolo_objects: List[Dict[str, Any]], text: str = "",
                 fallback: int = 5) -> Dict[str, Any]:
    """Return {"severity": int, "factors": {...}} for one detected hazard."""
    lo, hi = SEVERITY_RANGE.get(intent, (max(1, fallback - 2), min(10, fallback + 2)))
    persons = sum(1 for o in yolo_objects or [] if o.get("class") in PERSON)
    vehicles = sum(1 for o in yolo_objects or [] if o.get("class") in VEHICLES)
    area = _box_area(details.get("boxes", []))
    tagset = set(tags or [])
    f: Dict[str, Any] = {"range": [lo, hi], "persons": persons, "vehicles": vehicles}
    size = exposure = ctx = 0

    if intent == "hazardous_emergency":
        a = area if area is not None else 0.05
        size = _steps(a, [0.03, 0.12])                       # small / medium / large flames
        exposure = 1 if (persons or vehicles) else 0
        ctx = 1 if ("smoke_plume_detected" in tagset or "smoke" in " ".join(tagset)) else 0
        f["flame_area"] = round(a, 3)
    elif intent == "open_manhole_hazard":
        exposure = _steps(persons + vehicles, [1, 3])         # pedestrians / traffic around the hole
        size = 1 if (area or 0) >= 0.08 else 0                 # large opening close to the camera
        f["opening_area"] = round(area, 3) if area is not None else None
    elif intent == "pipeline_burst_drainage":
        size = 1 if float(details.get("plume_width", 0) or 0) >= 120 else 0
        exposure = _steps(persons + vehicles, [1, 4])
    elif intent == "water_drainage_issue":
        cov = _coverage(details)
        if cov is None:
            cov = area if area is not None else 0.25
        size = _steps(cov, [0.10, 0.25, 0.45, 0.65])           # how much of the road is under water
        exposure = 1 if (persons or vehicles >= 2) else 0       # people / traffic wading through
        f["water_coverage"] = round(cov, 3)
    elif intent == "road_hazard_pothole":
        cav = float(details.get("cavity_ratio", 0) or 0)
        a = max(area or 0.0, cav)
        if area is None and cav == 0:
            a = 0.05                                              # size unknown -> medium
        size = _steps(a, [0.03, 0.08, 0.18])                    # small / medium / large / very large
        exposure = _steps(vehicles + persons, [2, 6])          # busy road = more people at risk
        f["pothole_area"] = round(a, 3)
    elif intent == "sanitation_waste_overflow":
        a = area if area is not None else float(details.get("colored_plastics_ratio", 0) or 0)
        size = _steps(a, [0.05, 0.15, 0.35, 0.60])              # litter -> overflowing dump
        ctx = 1 if details.get("has_drainage_puddle") or "waterlogging_risk" in tagset else 0  # blocks drainage
        exposure = 0
        f["waste_area"] = round(a, 3)
    elif intent in ("traffic_congestion", "traffic_congestion_alert"):
        vc = int(details.get("vehicle_count", vehicles) or 0)
        size = _steps(vc, [8, 15, 25, 40])
        f["vehicle_count"] = vc
    elif intent == "road_safety_equipment":
        size = 0
    else:
        return {"severity": int(fallback), "factors": {"range": None, "reason": "no dynamic rule"}}

    tr = text_risk(text)
    text_pts = min(2, sum(tr.values()))
    raw = lo + size + exposure + ctx
    sev = min(hi, raw) + text_pts  # text may lift past the range max (capped at 10 below)

    f.update({"size_points": size, "exposure_points": exposure, "context_points": ctx,
              "text_points": text_pts, **{k: v for k, v in tr.items() if v}})
    return {"severity": int(max(1, min(10, sev))), "factors": f}
