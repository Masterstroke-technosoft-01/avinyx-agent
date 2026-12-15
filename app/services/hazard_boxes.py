"""Where to draw the box for a hazard that is already confirmed.

Display only: nothing here decides whether there is a hazard or how severe it is. The detectors can therefore use low
cutoffs, and a hazard nobody can locate gets no box instead of a guessed one.
"""
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from app.core.logging import logger

Box = Tuple[float, List[float]]  # (confidence, [x1, y1, x2, y2] normalised)

PHOTO_SIZES = (640, 960)
POTHOLE_SIZES = (640, 1280)      # distant potholes only show up at the larger size
MIN_CONF = (0.20, 0.10)          # second cutoff is tried only when the first finds nothing
BURST_WINDOWS = (0.60, 0.42)     # share of the photo searched by the burst classifier, coarse to fine
BURST_WINDOW_MIN_PROB = 0.50


def _predict(model, img, sizes, min_conf: float) -> List[Box]:
    out: List[Box] = []
    for size in sizes:
        r = model.predict(img, conf=min_conf, imgsz=size, verbose=False)[0]
        out += [(float(c), [float(v) for v in b]) for c, b in zip(r.boxes.conf.tolist(), r.boxes.xyxyn.tolist())]
    return sorted(out, key=lambda o: -o[0])


def merge_boxes(boxes: List[Box], overlap: float = 0.5) -> List[Box]:
    """Join boxes that share at least `overlap` of the smaller one, so one fire or one pile gets one box."""
    out: List[Box] = []
    for conf, bb in boxes:
        i = 0
        while i < len(out):
            c2, b2 = out[i]
            inter = (max(0.0, min(bb[2], b2[2]) - max(bb[0], b2[0]))
                     * max(0.0, min(bb[3], b2[3]) - max(bb[1], b2[1])))
            smaller = min((bb[2] - bb[0]) * (bb[3] - bb[1]), (b2[2] - b2[0]) * (b2[3] - b2[1]))
            if smaller > 0 and inter / smaller >= overlap:
                bb = [min(bb[0], b2[0]), min(bb[1], b2[1]), max(bb[2], b2[2]), max(bb[3], b2[3])]
                conf = max(conf, c2)
                out.pop(i)
                i = 0  # the larger box may now touch another one
            else:
                i += 1
        out.append((conf, bb))
    return sorted(out, key=lambda o: -o[0])


def _locate(model, img, sizes) -> List[Box]:
    if model is None:
        return []
    found = _predict(model, img, sizes, MIN_CONF[-1])
    # Boxes covering nearly the whole photo say nothing about where the hazard is
    useful = [o for o in found if (o[1][2] - o[1][0]) * (o[1][3] - o[1][1]) < 0.90 and not
              (o[1][1] < 0.08 and (o[1][2] - o[1][0]) * (o[1][3] - o[1][1]) >= 0.65)]
    for cutoff in MIN_CONF:
        kept = [o for o in useful if o[0] >= cutoff]
        if kept:
            return merge_boxes(kept)[:6]
    return []


def _as_dicts(boxes: List[Box], label: str, color: str, department: str) -> List[Dict[str, Any]]:
    return [{"label": label, "confidence": round(c, 2), "bbox": [round(v, 4) for v in b], "color": color,
             "department": department} for c, b in boxes]


def _burst_window(img) -> List[Box]:
    """Crop of the photo that looks most like a burst pipe to the SigLIP burst classifier."""
    from app.services.agents.water_drainage_agent import get_siglip_burst_model
    model = get_siglip_burst_model()
    if model is None:
        return []
    h, w = img.shape[:2]

    def prob(box) -> float:
        x1, y1, x2, y2 = (int(box[0] * w), int(box[1] * h), int(box[2] * w), int(box[3] * h))
        r = model(img[y1:y2, x1:x2])[0]
        return float(r.probs.data[next(i for i, n in r.names.items() if n == "burst")])

    region, best = [0.0, 0.0, 1.0, 1.0], None
    for share in BURST_WINDOWS:
        xs = np.linspace(region[0], max(region[0], region[2] - share), 3)
        ys = np.linspace(region[1], max(region[1], region[3] - share), 3)
        options = [(prob(b), b) for b in ([float(x), float(y), min(1.0, float(x) + share), min(1.0, float(y) + share)]
                                          for x in xs for y in ys)]
        top = max(options, key=lambda o: o[0])
        if top[0] < BURST_WINDOW_MIN_PROB:
            break
        best, region = top, top[1]
    return [best] if best else []


def locate_hazard(intent: str, current: List[Dict[str, Any]], img, video_frame: bool = False) -> Optional[List[Dict[str, Any]]]:
    """Better boxes for a confirmed hazard, or None to keep `current`."""
    if img is None:
        return None
    try:
        sizes = PHOTO_SIZES[:1] if video_frame else PHOTO_SIZES
        if intent == "hazardous_emergency":
            from app.services.agents.fire_agent import get_fire_model
            found = _locate(get_fire_model(), img, sizes)
            return _as_dicts(found, "Active Fire / Flame", "#ef4444", "Fire Department") if found else None

        if intent == "sanitation_waste_overflow":
            from app.services.agents.sanitation_agent import get_garbage_model
            model = get_garbage_model()
            if model is None:
                return None
            return _as_dicts(_locate(model, img, sizes), "Garbage / Waste", "#f59e0b", "Solid Waste & Sanitation")

        if intent == "road_hazard_pothole":
            if video_frame or any(b.get("label") == "Pothole" for b in current):
                return None  # already real detector boxes
            from app.services.agents.road_safety_agent import get_pothole_detector
            model = get_pothole_detector()
            if model is None:
                return None
            return _as_dicts(_locate(model, img, POTHOLE_SIZES), "Pothole", "#a855f7", "Roads & Infrastructure")

        if intent == "pipeline_burst_drainage":
            from app.services.orchestrator import flood_outline_boxes
            style = {"label": "Burst Pipe / Water", "color": "#0ea5e9", "department": "Water Supply"}
            water = [{**b, **style} for b in flood_outline_boxes(img)]
            if water or video_frame:
                return water or None
            return _as_dicts(_burst_window(img), style["label"], style["color"], style["department"])
    except Exception as ex:
        logger.warning(f"Could not refine {intent} boxes: {ex}")
    return None
