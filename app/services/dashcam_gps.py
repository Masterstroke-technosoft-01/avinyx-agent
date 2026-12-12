"""Read speed + GPS burnt into a dashcam frame's text overlay ("22km/h,N18.6784,E73.7245", bottom-left, white text with a
black outline). OpenCV only: characters are cut out (white blobs with a dark outline) and their grey crops matched to saved glyphs
(models/weights/dashcam_overlay_font.npz, built from the user's Qubo dashcam). Other dashcams -> None (no GPS shown)."""
import os
import re
from typing import Dict, List, Optional

import cv2
import numpy as np

STRIP = (0.88, 0.95, 0.13, 0.56)  # y0, y1, x0, x1 as fractions of the frame
_font = None


def _load_font():
    global _font
    if _font is None:
        p = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "models", "weights", "dashcam_overlay_font.npz"))
        try:
            f = np.load(p)
            _font = (f["T"].astype(np.float32), f["L"], f["A"].astype(np.float32))
        except Exception:
            _font = False
    return _font or None


def _glyphs(strip):
    g = cv2.cvtColor(strip, cv2.COLOR_BGR2GRAY)
    b = (g > 185).astype(np.uint8)
    dark = g < 80
    n, lab, st, _ = cv2.connectedComponentsWithStats(b, 8)
    H = strip.shape[0]
    k = np.ones((5, 5), np.uint8)
    out = []
    for i in range(1, n):
        x, y, w, h, a = st[i]
        if a < 12 or h > H * 0.8:
            continue
        y0, x0 = max(0, y - 3), max(0, x - 3)
        m = (lab[y0:y + h + 3, x0:x + w + 3] == i).astype(np.uint8)
        ring = (cv2.dilate(m, k) > 0) & (m == 0)
        d = dark[y0:y + h + 3, x0:x + w + 3][ring]
        if d.size == 0 or d.mean() < 0.6:  # overlay text always has a black outline
            continue
        out.append((x, y, w, h, (lab[y:y + h, x:x + w] == i).astype(np.uint8)))
    return sorted(out, key=lambda o: o[0])


def read_text(frame) -> str:
    font = _load_font()
    if font is None or frame is None:
        return ""
    T, L, A = font
    h, w = frame.shape[:2]
    if w > 1920:
        frame = cv2.resize(frame, (1920, int(h * 1920 / w)), interpolation=cv2.INTER_AREA)
        h, w = frame.shape[:2]
    strip = frame[int(h * STRIP[0]):int(h * STRIP[1]), int(w * STRIP[2]):int(w * STRIP[3])]
    g = _glyphs(strip)
    grey = cv2.cvtColor(strip, cv2.COLOR_BGR2GRAY)
    if len(g) < 12:
        return ""
    H = float(np.median([o[3] for o in g]))
    s = ""
    for x, y, gw, gh, m in g:
        if gh < 0.5 * H:
            s += "."
            continue
        v = cv2.resize(grey[y:y + gh, x:x + gw].astype(np.float32), (16, 28), interpolation=cv2.INTER_AREA)
        v = (v - v.min()) / max(1.0, float(v.max() - v.min()))
        d = np.abs(T - v).mean((1, 2)) + 0.3 * np.abs(A - gw / gh)
        s += str(L[int(d.argmin())])
    return s


def read_gps(frame) -> Optional[Dict[str, float]]:
    """{"speed_kmh", "lat", "lon"} or None. Format: <speed>km/h,N<dd.dddd>,E<dd.dddd>."""
    s = read_text(frame)
    i = s.find("h")
    if i < 0:
        return None
    sp = re.match(r"\D*(\d{1,3})km", s)
    d = re.sub(r"\D", "", s[i + 1:])
    if len(d) != 12:
        return None
    lat, lon = float(d[:2] + "." + d[2:6]), float(d[6:8] + "." + d[8:])
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None
    return {"speed_kmh": int(sp.group(1)) if sp else None, "lat": lat, "lon": lon}


def clean_track(track: List[Dict]) -> List[Dict]:
    """Drop misreads: a point is kept only if it is within ~300 m of the median of its 5 neighbours."""
    if len(track) < 3:
        return track
    out = []
    for j, p in enumerate(track):
        nb = track[max(0, j - 2):j + 3]
        mlat = float(np.median([q["lat"] for q in nb])); mlon = float(np.median([q["lon"] for q in nb]))
        if abs(p["lat"] - mlat) < 0.003 and abs(p["lon"] - mlon) < 0.003:
            out.append(p)
    return out


def gps_at(track: List[Dict], t: float, max_gap: float = 10.0) -> Optional[Dict]:
    """Nearest cleaned GPS point to video time t (within max_gap seconds)."""
    if not track:
        return None
    p = min(track, key=lambda q: abs(q["t"] - t))
    return p if abs(p["t"] - t) <= max_gap else None
