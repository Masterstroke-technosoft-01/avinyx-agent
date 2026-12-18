"""Optional quick screening before the SigLIP checks that can report a hazard on their own.

A small linear model (built by scripts/build_siglip_screen.py) reads the shared SigLIP layers' output, which the
classifiers need anyway, and predicts whether the garbage / burst / flood classifier would report its hazard.
A check is skipped only when the screener is sure the answer is "no" and nothing else has flagged that hazard.

The screening is never required: if the file is missing, a target failed its test when it was built, the shared
layers differ from the ones it was built on, SIGLIP_SCREENING is off, or anything goes wrong, can_skip() returns
False and the full classifier runs as before.
"""
import logging
import os
import threading

logger = logging.getLogger(__name__)

SCREEN_PATH = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "models", "weights", "siglip_screen.pt")
)

_lock = threading.Lock()
_state = None  # dict once loaded, False if unavailable
stats = {"checked": 0, "skipped": 0, "errors": 0}


def _enabled_in_settings() -> bool:
    try:
        from app.core.config import settings
        return bool(settings.SIGLIP_SCREENING)
    except Exception:
        return True


def _load():
    global _state
    if _state is None:
        with _lock:
            if _state is None:
                try:
                    import torch
                    if not os.path.exists(SCREEN_PATH):
                        _state = False
                    else:
                        _state = torch.load(SCREEN_PATH, map_location="cpu", weights_only=False)
                        on = [t for t, v in _state["targets"].items() if v.get("enabled")]
                        logger.info(f"SigLIP screening loaded; active for: {', '.join(on) or 'none'}")
                except Exception as ex:
                    logger.error(f"SigLIP screening not loaded, every check runs in full: {ex}")
                    _state = False
    return _state


def _feature_model():
    from app.services.agents.water_drainage_agent import get_siglip_flood_model
    return get_siglip_flood_model()


def features(img):
    """Screening input for a BGR photo, or None if the shared layers are not available."""
    m = _feature_model()
    if m is None:
        return None
    from app.services.siglip_shared import prefix_fingerprint
    f = m.shared_features(img)
    if f is None:
        return None
    return f, prefix_fingerprint(m.net.enc)


def can_skip(target: str, img) -> bool:
    """True only when the screener is confident the `target` classifier would not report its hazard."""
    if img is None or not _enabled_in_settings():
        return False
    st = _load()
    if not st:
        return False
    t = st["targets"].get(target)
    if not t or not t.get("enabled"):
        return False
    try:
        import torch
        got = features(img)
        if got is None:
            return False
        f, fingerprint = got
        if fingerprint != st["prefix_fingerprint"]:
            return False  # the SigLIP models changed since the screener was built
        x = (f.float() - st["mean"]) / st["std"]
        score = float(torch.sigmoid(x @ st["weight"][t["index"]] + st["bias"][t["index"]]))
        skip = score < t["threshold"]
        stats["checked"] += 1
        stats["skipped"] += int(skip)
        return skip
    except Exception as ex:
        stats["errors"] += 1
        logger.error(f"SigLIP screening failed for {target}, running the full check: {ex}")
        return False
