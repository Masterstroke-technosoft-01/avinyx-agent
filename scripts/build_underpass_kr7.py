r"""
Clean the Roboflow set "underpass Flood Detection" v3 (jihun-d3mu1, listed as CC BY 4.0, mostly Korean news photos) into
datasets/underpass_kr7/{train,val}/{flooding,normal}. Training data only, never a benchmark.
raw/ = the unzipped export: 1021 files = 425 originals (train ones x3 augmented; file names are REUSED for different photos).
index.json = one entry per original with its copies; the numbers below refer to it. Labels checked by eye 2026-12-08.
One copy per original is kept (the least rotated), black rotation corners are cropped off, repeated places are capped.
Usage: .venv\Scripts\python.exe scripts\build_underpass_kr7.py
"""
import json, shutil
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image

D = Path(__file__).resolve().parent.parent / "datasets" / "underpass_kr7"
CAP = 12  # photos per flooded place
JUNK = {2, 5, 6, 9, 11, 14, 16, 18, 21, 25, 27, 30, 34, 37, 42}  # water tanks, aquariums
# labelled flood, but wet road / mud / rain / clean-up / waterfall / nothing visible
UNCLEAR = {166, 168, 171, 221, 225, 226, 227, 242, 260, 262, 304, 305, 312, 318, 339, 356, 382, 393, 396, 402, 404, 409, 411, 415, 416,
           417, 418, 419, 421, 424}
PLACES = {
    "jeongsu": [173, 175, 176, 179, 181, 182, 187, 201, 202, 205, 243, 247, 248, 251, 254, 261, 263, 264, 266, 267, 270, 271, 273, 275,
                276, 279, 283, 285, 287, 288, 289, 291, 293, 298, 300, 306, 307, 308, 313, 314, 315, 320, 328, 330, 332, 344, 345, 350,
                353, 355, 357, 361, 368, 375, 377, 378, 380, 381, 386, 389, 391, 400, 405, 406],
    "firetruck": [103, 106, 109, 111, 113, 118, 120, 122, 124, 126, 130, 132, 134, 135, 139, 141, 144, 146, 223, 230, 246, 269, 278, 282,
                  296, 316, 326, 331, 338, 346, 358, 367, 392, 397],
    "wondong": [59, 239, 274, 277, 295, 303, 311, 349, 351, 359, 383, 385, 387, 408],
}
VAL = {10, 236, 244, 250, 336, 390, 407,  # white car
       150, 281, 341, 343, 348, 364, 379, 403,  # blue truck
       245, 255, 257, 321,  # curved bridge
       249, 256, 294, 363, 410, 422,
       86, 95, 169, 180, 184, 186, 192, 196, 200, 203, 74, 91, 129}  # dry


def corners(a):
    """Crop margin that removes the flat dark triangles left by rotation."""
    m = 0
    for q in (a, a[:, ::-1], a[::-1], a[::-1, ::-1]):
        c = np.median(q[:6, :6])
        if c > 50:
            continue
        x, y = (next((i for i, v in enumerate(e) if abs(v - c) > 7), len(e)) for e in (np.median(q[1:6], 0), np.median(q[:, 1:6], 1)))
        m = max(m, x * y / max(x + y, 1))
    return int(min(m + 4, 120)) if m > 5 else 0


def main():
    idx = json.loads((D / "index.json").read_text())
    drop = JUNK | UNCLEAR
    for v in PLACES.values():
        keep = {v[i] for i in np.linspace(0, len(v) - 1, min(CAP, len(v))).astype(int)}
        drop |= set(v) - keep
    for s in ("train", "val"):
        shutil.rmtree(D / s, ignore_errors=True)
        for c in ("flooding", "normal"):
            (D / s / c).mkdir(parents=True)
    st = Counter()
    for n, r in enumerate(idx):
        if n in drop:
            continue
        m, f = min((corners(np.asarray(Image.open(D / "raw" / f).convert("L"), float)), f) for f in r["copies"])
        im = Image.open(D / "raw" / f).convert("RGB")
        w, h = im.size
        s, c = "val" if n in VAL else "train", "flooding" if r["flood"] else "normal"
        im.crop((m, m, w - m, h - m)).save(D / s / c / f"kr7_{n:04d}.jpg", quality=92)
        st[f"{s}/{c}"] += 1
        st["cropped"] += m > 0
    print(dict(st))


if __name__ == "__main__":
    main()
