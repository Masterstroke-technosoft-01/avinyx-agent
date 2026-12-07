"""Robust image I/O: OpenCV cannot decode some modern formats (AVIF, HEIC/HEIF, some GIF/TIFF variants).
Fall back to Pillow so uploads in those formats still reach the AI vision pipeline."""
import logging
import os
from typing import Optional

import cv2
import numpy as np

logger = logging.getLogger(__name__)

VIDEO_EXTS = {".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v", ".3gp"}

try:  # optional HEIC/HEIF support (iPhone photos) if pillow-heif is installed
    from pillow_heif import register_heif_opener  # type: ignore

    register_heif_opener()
except Exception:
    pass


def _pil_to_bgr(path: str) -> Optional[np.ndarray]:
    try:
        from PIL import Image, ImageOps

        with Image.open(path) as im:
            im = ImageOps.exif_transpose(im)
            im.seek(0)
            return cv2.cvtColor(np.array(im.convert("RGB")), cv2.COLOR_RGB2BGR)
    except Exception as e:
        logger.warning(f"Pillow could not decode {path}: {e}")
        return None


def load_image_bgr(path: str) -> Optional[np.ndarray]:
    """cv2.imread with a Pillow fallback. Returns a BGR array or None."""
    if not path or not os.path.exists(path):
        return None
    img = cv2.imread(path)
    if img is None:
        img = _pil_to_bgr(path)
    return img


def normalize_uploaded_image(path: str) -> str:
    """If OpenCV can't read an uploaded image (e.g. .avif), re-save it as JPEG and return the new path.
    Videos and already-readable images are returned unchanged."""
    if not path or os.path.splitext(path)[1].lower() in VIDEO_EXTS:
        return path
    if cv2.imread(path) is not None:
        return path
    img = _pil_to_bgr(path)
    if img is None:
        return path
    new_path = os.path.splitext(path)[0] + ".jpg"
    if cv2.imwrite(new_path, img, [cv2.IMWRITE_JPEG_QUALITY, 92]):
        if os.path.abspath(new_path) != os.path.abspath(path):
            try:
                os.remove(path)
            except OSError:
                pass
        logger.info(f"Converted unsupported image upload to JPEG: {path} -> {new_path}")
        return new_path
    return path
