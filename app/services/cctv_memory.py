"""
Per-camera persistence for CCTV alerts.

A hazard seen in a single CCTV snapshot is only "monitoring". It becomes an alert when the same camera
sees the same hazard in at least MIN_HITS of its last WINDOW snapshots within MAX_AGE_S seconds.
Real hazards (garbage pile, pothole, flooding, fire) persist across snapshots; most false alarms
(lighting flicker, passing vehicles, IR glare) do not.

In-memory and per process — enough for one backend instance. Use Redis for multiple workers.
"""
import threading
import time
from collections import defaultdict, deque
from typing import Deque, Dict, Iterable, Set, Tuple

WINDOW = 3          # last N snapshots considered per camera
MIN_HITS = 2        # same hazard must appear in at least this many of them
MAX_AGE_S = 30 * 60 # snapshots older than this are ignored

_lock = threading.Lock()
_history: Dict[str, Deque[Tuple[float, Set[str]]]] = defaultdict(lambda: deque(maxlen=WINDOW))


def record_and_check(camera_key: str, intents: Iterable[str], now: float = None) -> Dict[str, object]:
    """Store this snapshot's hazards for the camera and return which ones are confirmed.

    Returns {"confirmed": set, "monitoring": set, "hits": {intent: count}, "window": n}
    """
    now = time.time() if now is None else now
    current = {i for i in intents if i and i != "no_civic_hazard_detected"}
    with _lock:
        hist = _history[camera_key]
        hist.append((now, current))
        recent = [s for t, s in hist if now - t <= MAX_AGE_S]
    hits = {i: sum(1 for s in recent if i in s) for i in current}
    confirmed = {i for i, n in hits.items() if n >= MIN_HITS}
    return {"confirmed": confirmed, "monitoring": current - confirmed, "hits": hits, "window": len(recent)}


def reset(camera_key: str = None) -> None:
    with _lock:
        if camera_key is None:
            _history.clear()
        else:
            _history.pop(camera_key, None)
