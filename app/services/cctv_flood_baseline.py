"""
Per-camera "what is normal here" memory for the CCTV flood rule.

Some dry views (brick paving, shiny tiles, dirt roads) always look flooded to the classifiers, in every snapshot.
The first reference snapshots of each camera (MIN_REF of them, at least MIN_GAP_S apart, on MIN_DAYS different days)
are stored; afterwards flooding is only accepted when the score is MIN_RISE above what that camera normally scores.

- Until a camera has its reference, the new flood rule stays silent for it (the older CCTV rules still apply).
- The reference is frozen once complete, so a long flood cannot slowly become "normal".
- Collect it in dry weather. If the camera was flooded meanwhile, or is moved, call reset(camera_key).

Stored as JSON (survives restarts). One backend process; use a database table for several workers.
"""
import json
import logging
import os
import threading
import time
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

MIN_REF = 10
MIN_GAP_S = 30 * 60
MIN_DAYS = 2
MIN_RISE = 0.50

_DEFAULT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "data", "cctv_flood_baseline.json"))
_lock = threading.Lock()
_store: Optional[Dict[str, Any]] = None


def _path() -> str:
    return os.environ.get("CCTV_FLOOD_BASELINE_FILE") or _DEFAULT


def _load() -> Dict[str, Any]:
    global _store
    if _store is None:
        try:
            with open(_path(), encoding="utf-8") as f:
                _store = json.load(f)
        except FileNotFoundError:
            _store = {}
        except (OSError, ValueError) as ex:
            logger.error(f"CCTV flood baseline unreadable, cameras start learning again: {ex}")
            _store = {}
    return _store


def _save() -> None:
    p = _path()
    try:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p + ".tmp", "w", encoding="utf-8") as f:
            json.dump(_store, f)
        os.replace(p + ".tmp", p)
    except OSError as ex:
        logger.error(f"CCTV flood baseline not saved: {ex}")


def _ready(ref) -> bool:
    return len(ref) >= MIN_REF and len({time.strftime("%Y-%m-%d", time.localtime(t)) for t, _ in ref}) >= MIN_DAYS


def _usual(ref) -> float:
    """90th percentile of the reference scores"""
    s = sorted(x for _, x in ref)
    return s[min(len(s) - 1, int(0.9 * len(s)))]


def is_learning(camera_key: str) -> bool:
    with _lock:
        return not _ready(_load().get(camera_key, []))


def check(camera_key: str, score: float, now: float = None) -> Dict[str, Any]:
    """Learn from this snapshot while the reference is incomplete, otherwise compare with it.
    Returns {"state": "learning" | "ready", "usual": float | None, "unusual": bool}"""
    now = time.time() if now is None else now
    with _lock:
        ref = _load().setdefault(camera_key, [])
        if _ready(ref):
            usual = _usual(ref)
            return {"state": "ready", "usual": usual, "unusual": score - usual >= MIN_RISE}
        if not ref or now - ref[-1][0] >= MIN_GAP_S:
            ref.append([now, round(float(score), 4)])
            _save()
        return {"state": "learning", "usual": None, "unusual": False}


def reset(camera_key: str = None) -> None:
    with _lock:
        _load()
        if camera_key is None:
            _store.clear()
        else:
            _store.pop(camera_key, None)
        _save()
