"""
Build fire v4 training data from the hand-labelled Creative Commons video frames
(datasets/video_frames/fire/labeled/{fire,normal}, see scripts/extract_video_frames.py).

Split BY VIDEO (frames of one video are near-copies): ~20% of the fire videos and ~20% of the look-alike
videos go to datasets/video_fire_test (held-out benchmark, labels.json {file: "fire" | "normal"}), the rest
is added to training:

  datasets/fire_v4    = fire_v3 (detector, class 0 fire) + train-video frames
                        normal frames only, as empty label files (hard negatives: Diwali lights, sunsets,
                        headlights...). Fire frames need hand-drawn boxes: boxes pre-drawn by fire_best.pt
                        covered only part of large fires, so they are not used.
  datasets/unified_v4 = unified v3 classifier data (datasets/_kaggle_upload/civic-unified-v3/data)
                        + ALL train-video fire frames -> fire, normal frames -> normal (no boxes needed)

Frames that match the benchmarks (cctv_test, hazard_realworld_test, garbage_realworld_test, fire_v3/test)
by SHA-256 or dHash are dropped.

Usage: .venv\\Scripts\\python.exe scripts\\build_fire_v4.py
"""
import hashlib
import json
import shutil
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
DS = ROOT / "datasets"
VF = DS / "video_frames" / "fire"
TEST = DS / "video_fire_test"
EXT = {".jpg", ".jpeg", ".png", ".webp"}
TEST_SHARE = 0.20


def dh(p):
    a = np.asarray(Image.open(p).convert("L").resize((17, 16)), dtype=np.int16)
    return (a[:, 1:] > a[:, :-1]).flatten()


def imgs(d):
    return sorted(p for p in Path(d).rglob("*") if p.suffix.lower() in EXT)


def is_test(vid):
    return int(hashlib.md5(vid.encode()).hexdigest()[:8], 16) / 0xFFFFFFFF < TEST_SHARE


def main():
    labeled = [(p, c) for c in ("fire", "normal") for p in imgs(VF / "labeled" / c)]
    man = json.loads((VF / "manifest.json").read_text(encoding="utf-8"))
    vid_kind = {}  # a video is "fire" if any frame is fire, else "lookalike"
    for p, c in labeled:
        v = p.name.split("__")[0]
        vid_kind[v] = "fire" if c == "fire" or vid_kind.get(v) == "fire" else "lookalike"
    # make sure both kinds have test videos even if the hash is unlucky
    test_vids = {v for v in vid_kind if is_test(v)}
    for kind in ("fire", "lookalike"):
        ks = sorted(v for v in vid_kind if vid_kind[v] == kind)
        if not test_vids & set(ks):
            test_vids.add(ks[0])

    held = imgs(DS / "cctv_test") + imgs(DS / "hazard_realworld_test") + imgs(DS / "garbage_realworld_test") + \
        imgs(DS / "fire_v3" / "images" / "test")
    hsha = {hashlib.sha256(p.read_bytes()).hexdigest() for p in held}
    HH = np.stack([dh(p) for p in held])

    for d in (TEST, DS / "fire_v4", DS / "unified_v4"):
        if d.exists():
            shutil.rmtree(d)
    shutil.copytree(DS / "fire_v3", DS / "fire_v4", ignore=shutil.ignore_patterns("*.cache"))
    shutil.copytree(DS / "_kaggle_upload" / "civic-unified-v3" / "data", DS / "unified_v4")
    TEST.mkdir(parents=True)

    st, test_labels = Counter(), {}
    for p, c in labeled:
        v = p.name.split("__")[0]
        if hashlib.sha256(p.read_bytes()).hexdigest() in hsha or (HH != dh(p)).sum(1).min() <= 10:
            st["leak_dropped"] += 1
            continue
        if v in test_vids:
            shutil.copy2(p, TEST / p.name)
            test_labels[p.name] = c
            st[f"test_{c}"] += 1
            continue
        # detector val split: one in ten train videos (still grouped by video)
        sp = "val" if int(hashlib.md5(("v" + v).encode()).hexdigest()[:8], 16) % 10 == 0 else "train"
        # unified classifier (train / val, no test split in its data)
        shutil.copy2(p, DS / "unified_v4" / sp / c / f"vid_{p.name}")
        st[f"unified_{sp}_{c}"] += 1
        # detector
        if c == "fire":
            # detector-drawn boxes were checked and are incomplete on large fires (one flame boxed, the rest
            # left as "background"), which would teach the detector to ignore fire -> fire frames only go to
            # the classifier until someone draws full boxes by hand
            st["det_fire_skipped_no_manual_boxes"] += 1
            continue
        rows = []
        shutil.copy2(p, DS / "fire_v4" / "images" / sp / f"vid_{p.name}")
        (DS / "fire_v4" / "labels" / sp / f"vid_{p.stem}.txt").write_text("\n".join(rows))
        st[f"det_{sp}_{c}"] += 1
    # v4b: CCTV smoke (ritupande/fire-detection-from-cctv train/smoke, unused before; benchmark smoke comes
    # from its test/smoke = a different video) -> unified "fire". v4a lost CCTV smoke (84% -> 40%) after
    # haze / steam frames were labelled normal; those frames are now discarded in labels.json.
    smoke = DS / "_kaggle_downloads" / "cctv" / "fire-detection-from-cctv" / "data" / "img_data" / "train" / "smoke"
    for p in imgs(smoke):
        if hashlib.sha256(p.read_bytes()).hexdigest() in hsha or (HH != dh(p)).sum(1).min() <= 10:
            st["smoke_leak_dropped"] += 1
            continue
        sp = "val" if int(hashlib.md5(p.name.encode()).hexdigest()[:8], 16) % 10 == 0 else "train"
        shutil.copy2(p, DS / "unified_v4" / sp / "fire" / f"cctvsmoke_{p.stem}{p.suffix.lower()}")
        st[f"unified_{sp}_cctv_smoke"] += 1
    (TEST / "labels.json").write_text(json.dumps(test_labels, indent=1))
    print("test videos:", sorted(test_vids))
    print(dict(sorted(st.items())))


if __name__ == "__main__":
    main()
