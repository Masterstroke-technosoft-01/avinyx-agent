r"""
Extra underpass photos for flood v8 -> datasets/underpass_v8/{train,val}/{flooding,normal}. Training data only, never a benchmark.
wm8_* = Wikimedia Commons (datasets/underpass_v7/commons; licence + author per photo in credits.json, many CC BY-SA)
ov8_* = Openverse (Flickr etc.; datasets/underpass_v8/openverse, numbers refer to openverse_index.json; non-commercial licences excluded)
cc8_* = Roboflow SafetySystem_underpass_flood v3 (medicisoft-p9adn, listed as CC BY 4.0): ONE night CCTV camera, so only a few frames
Labels made by eye on contact sheets 2026-12-08; numbers refer to datasets/underpass_v8/index.json. Every place is in one split.
Left out: rivers, stations, murals without a floor, ceremonies, damp paths that are neither clearly flooded nor dry.
Usage: .venv\Scripts\python.exe scripts\build_underpass_v8.py
"""
import io, json, shutil, zipfile
from collections import Counter
from pathlib import Path

from PIL import Image

DS = Path(__file__).resolve().parent.parent / "datasets"
D, C7 = DS / "underpass_v8", DS / "underpass_v7"
FLOOD = [1, 5, 7, 26, 27, 30, 33, 34, 44, 45, 52, 54, 56, 64, 71, 79, 80, 89, 105, 111, 114, 133, 135, 140, 144, 151, 176, 184, 187, 193, 195,
         196, 214, 216, 225, 230, 231, 232, 234, 237, 238, 240, 248]
FLOOD_VAL = [47, 69, 118, 120, 124, 150, 171, 204, 224, 247]
DRY = [1, 2, 5, 7, 14, 26, 35, 36, 37, 38, 42, 44, 46, 49, 53, 55, 57, 59, 61, 63, 67, 69, 75, 77, 87, 89, 90, 92, 94, 97, 98, 99, 100, 106,
       108, 114, 115, 118, 124, 126, 128, 129, 133, 139, 148, 153, 154, 159, 162, 166, 170, 179, 186, 189, 192, 202, 204, 206, 215, 216, 219,
       220, 222, 223, 224, 226, 228, 232, 234, 237, 243, 245, 246, 248, 249, 260, 261, 262, 267, 271, 272, 274, 276, 278, 288, 290, 291, 292,
       295, 296, 301, 310, 311, 312, 315, 318, 319, 324, 327, 328, 336, 339, 343, 346, 351, 357, 366, 367, 368, 370, 373, 375, 377, 380, 381,
       386, 392, 396, 401, 408, 410, 415, 416, 418, 423, 424, 427, 432, 434, 436, 438, 440, 445, 451, 457]
DRY_VAL = [74, 160, 257, 289, 329, 342, 347, 360, 384, 409, 443]
# Openverse: groups are the same scene, kept in one split. Wet but NOT flooded roads count as normal (reflections alone are not a flood).
OV_FLOOD = [10, 58, 130, 17, 19, 52, 57, 63, 66, 74, 94, 129, 138, 212, 215, 225]
OV_FLOOD_VAL = [39, 87]
OV_DRY = [9, 14, 16, 21, 32, 42, 46, 77, 90, 96, 125, 159, 160, 166, 169, 170, 187, 196, 226]
OV_DRY_VAL = [102, 181]
CCTV = [4, 8, 11, 16, 21, 24, 31, 32, 33, 39, 46, 47, 49, 53, 56, 60, 61, 66, 67, 70]


def main():
    idx = json.loads((D / "index.json").read_text())
    man = {v["file"]: dict(v, title=t) for t, v in json.loads((C7 / "commons_manifest.json").read_text(encoding="utf-8")).items()}
    for s in ("train", "val"):
        shutil.rmtree(D / s, ignore_errors=True)
        for c in ("flooding", "normal"):
            (D / s / c).mkdir(parents=True)
    st, cred = Counter(), {}

    def save(im, s, c, name):
        im = im.convert("RGB")
        im.thumbnail((640, 640))
        im.save(D / s / c / name, quality=92)
        st[f"{name[:3]} {s}/{c}"] += 1

    for s, c, k, nums in (("train", "flooding", "flood", FLOOD), ("val", "flooding", "flood", FLOOD_VAL),
                          ("train", "normal", "dry", DRY), ("val", "normal", "dry", DRY_VAL)):
        for n in nums:
            f = idx[k][n]
            name = f"wm8_{k}_{n:04d}.jpg"
            save(Image.open(C7 / "commons" / f), s, c, name)
            cred[name] = {x: man[f].get(x) for x in ("title", "page", "lic", "artist")}
    ov = json.loads((D / "openverse_index.json").read_text())
    om = json.loads((D / "openverse_manifest.json").read_text(encoding="utf-8"))["photos"]
    for s, c, nums in (("train", "flooding", OV_FLOOD), ("val", "flooding", OV_FLOOD_VAL), ("train", "normal", OV_DRY), ("val", "normal", OV_DRY_VAL)):
        for n in nums:
            f = ov[n]
            assert "nc" not in om[f]["lic"], f
            name = f"ov8_{n:04d}.jpg"
            save(Image.open(D / "openverse" / f), s, c, name)
            cred[name] = {x: om[f].get(x) for x in ("title", "page", "lic", "artist")}
    with zipfile.ZipFile(D / "downloads" / "safetysystem_underpass_flood.v3.yolov8.zip") as z:
        for n in CCTV:
            save(Image.open(io.BytesIO(z.read(idx["cctv"][n]))), "train", "flooding", f"cc8_{n:04d}.jpg")
    (D / "credits.json").write_text(json.dumps(cred, indent=1, ensure_ascii=False), encoding="utf-8")
    print(dict(st))


if __name__ == "__main__":
    main()
