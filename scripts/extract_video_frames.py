"""
Extract training frames from videos (YouTube links or local CCTV / phone recordings) for the flood model.

Each video becomes datasets/video_frames/frames/<video_id>/<video_id>__<seconds>.jpg. The video id stays in
every file name so a whole video can be put in either train or test (frames of one video are near-copies:
splitting them would leak). Near-duplicate frames (static CCTV), very dark and very blurry frames are skipped.

Licensing: a YouTube link is only downloaded if YouTube lists it as Creative Commons. Pass --own only for
footage you own or have written permission to use (your CCTV, recordings sent to you).

Pre-sorting (--task flood | fire): every frame is scored with the deployed models and copied to
datasets/video_frames/<task>/to_label/{likely_<task>, likely_normal, unsure}/. Check them by hand and move
each frame into datasets/video_frames/<task>/labeled/{<class>, normal}/ — the model guess is NOT a label.
  flood: waterlogging v1 + v2 verifier + unified "waterlogging"   -> labeled/{flooding, normal}
  fire:  fire detector (fire_best.pt, flame AND smoke = "fire") + unified "fire" -> labeled/{fire, normal}
"normal" frames from fire-free videos (shops, orange walls, sunsets, headlights, welding glare) are the hard
negatives that cut false fire alarms; they need no boxes. "fire" frames still need boxes for the detector.
datasets/video_frames/manifest.json records source URL, title, licence and the frame list for every video.

Usage (from the repo root):
  .venv\\Scripts\\python.exe scripts\\extract_video_frames.py --task fire --urls videos.txt   # one link per line
  .venv\\Scripts\\python.exe scripts\\extract_video_frames.py --dir D:\\cctv_recordings --own
  options: --every 3 (seconds between frames)  --max 120 (frames per video)  --no-sort
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
BASE = ROOT / "datasets" / "video_frames"
DL = BASE / "_downloads"  # shared by all tasks
OUT = BASE  # set per --task in main()
VIDEO_EXT = {".mp4", ".avi", ".mkv", ".mov", ".webm", ".m4v", ".dav", ".ts"}
DUP_DIST = 6      # dHash bits; lower = only drop near-identical frames
MIN_BRIGHT = 18   # mean gray level; darker frames are unusable
MIN_SHARP = 15.0  # Laplacian variance; lower = motion blur / out of focus


def dhash(gray):
    a = cv2.resize(gray, (17, 16), interpolation=cv2.INTER_AREA).astype(np.int16)
    return (a[:, 1:] > a[:, :-1]).flatten()


def safe_id(s):
    return re.sub(r"[^A-Za-z0-9_-]", "_", s)[:40]


def download(url, own):
    """Download one YouTube (or other yt-dlp supported) video as one video-only MP4 (no ffmpeg needed)."""
    import yt_dlp
    DL.mkdir(parents=True, exist_ok=True)
    # video only (frames need no audio, and merging audio would need ffmpeg); H.264 so OpenCV can decode it
    fmt = ("bestvideo[ext=mp4][vcodec^=avc1][height<=720]/best[ext=mp4][height<=720]"
           "/bestvideo[vcodec^=avc1]/best[ext=mp4]/best")
    with yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True, "format": fmt}) as y:
        info = y.extract_info(url, download=False)
    lic = info.get("license") or ""
    if not own and "creative commons" not in lic.lower():
        print(f"[SKIP] not Creative Commons ({lic or 'standard YouTube licence'}): {info.get('title')}")
        return None
    vid = safe_id(f"yt_{info['id']}")
    opts = {"quiet": True, "no_warnings": True, "noprogress": True, "outtmpl": str(DL / f"{vid}.%(ext)s"),
            "format": fmt}
    with yt_dlp.YoutubeDL(opts) as y:
        y.download([url])
    f = next(DL.glob(f"{vid}.*"), None)
    return None if f is None else {"id": vid, "path": f, "url": url, "title": info.get("title"),
                                   "uploader": info.get("uploader"), "licence": lic or "own / permission"}


def extract(v, every, max_frames):
    cap = cv2.VideoCapture(str(v["path"]))
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    step = max(1, int(round(fps * every)))
    d = OUT / "frames" / v["id"]
    d.mkdir(parents=True, exist_ok=True)
    kept, hashes, skipped = [], [], {"dark": 0, "blur": 0, "dup": 0}
    for fi in range(0, n if n > 0 else 10**9, step):
        if len(kept) >= max_frames:
            break
        cap.set(cv2.CAP_PROP_POS_FRAMES, fi)
        ok, img = cap.read()
        if not ok:
            break
        if max(img.shape[:2]) > 1280:
            s = 1280 / max(img.shape[:2])
            img = cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
        g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        if g.mean() < MIN_BRIGHT:
            skipped["dark"] += 1; continue
        if cv2.Laplacian(g, cv2.CV_64F).var() < MIN_SHARP:
            skipped["blur"] += 1; continue
        h = dhash(g)
        if any((h != o).sum() <= DUP_DIST for o in hashes[-30:]):
            skipped["dup"] += 1; continue
        hashes.append(h)
        name = f"{v['id']}__{int(fi / fps):06d}.jpg"
        cv2.imwrite(str(d / name), img, [cv2.IMWRITE_JPEG_QUALITY, 92])
        kept.append(name)
    cap.release()
    print(f"[OK] {v['id']}: {len(kept)} frames kept | skipped {skipped}")
    return kept


def presort(frames, task):
    """Copy frames into to_label/ by what the deployed models think — only to speed up manual labelling."""
    os.environ.setdefault("YOLO_CONFIG_DIR", str(ROOT / ".ultralytics"))
    from ultralytics import YOLO
    W = ROOT / "app" / "models" / "weights"
    if task == "flood":
        pos, det = ("flooding", "waterlogging"), None
        ms = {k: YOLO(str(W / f)) for k, f in (("v1", "waterlogging_best.pt"), ("v2", "waterlogging_v2_best.pt"),
                                                ("u", "unified_civic_best.pt")) if (W / f).exists()}
    else:
        pos = ("fire",)
        ms = {"u": YOLO(str(W / "unified_civic_best.pt"))}
        det = YOLO(str(W / "fire_best.pt")) if (W / "fire_best.pt").exists() else None
    cols = list(ms) + (["det"] if det else [])
    rows = []
    for p in frames:
        s = {}
        for k, m in ms.items():
            r = m.predict(str(p), imgsz=224, verbose=False)[0]
            s[k] = round(float(r.probs.data[[i for i, c in r.names.items() if c in pos][0]]), 3)
        votes = [v >= 0.5 for v in s.values()]
        if det:  # best fire-detector box confidence (same 0.40 the fire agent uses)
            r = det.predict(str(p), conf=0.25, verbose=False)[0]
            s["det"] = round(max([float(b.conf) for b in r.boxes] or [0.0]), 3)
            votes.append(s["det"] >= 0.40)
        bucket = f"likely_{task}" if all(votes) else "likely_normal" if not any(votes) else "unsure"
        dst = OUT / "to_label" / bucket
        dst.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, dst / p.name)
        rows.append({"frame": p.name, "bucket": bucket, **s})
    with open(OUT / "to_label" / "scores.csv", "a", encoding="utf-8") as f:
        if f.tell() == 0:
            f.write("frame,bucket," + ",".join(cols) + "\n")
        for r in rows:
            f.write(f"{r['frame']},{r['bucket']}," + ",".join(str(r[k]) for k in cols) + "\n")
    print("pre-sorted:", {b: sum(r["bucket"] == b for r in rows) for b in (f"likely_{task}", "unsure", "likely_normal")})


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--task", choices=("flood", "fire"), default="flood", help="which model the frames are for")
    ap.add_argument("--urls", help="text file, one video link per line (# comments allowed)")
    ap.add_argument("--dir", help="folder of local video files")
    ap.add_argument("--own", action="store_true", help="footage you own / have permission for (skips the CC check)")
    ap.add_argument("--every", type=float, default=3.0, help="seconds between sampled frames (default 3)")
    ap.add_argument("--max", type=int, default=120, help="max frames kept per video (default 120)")
    ap.add_argument("--no-sort", action="store_true", help="skip model pre-sorting")
    a = ap.parse_args()
    if not a.urls and not a.dir:
        ap.error("give --urls and/or --dir")
    global OUT
    OUT = BASE / a.task

    man_p = OUT / "manifest.json"
    man = json.loads(man_p.read_text(encoding="utf-8")) if man_p.exists() else {}
    videos = []
    if a.urls:
        for line in Path(a.urls).read_text(encoding="utf-8").splitlines():
            url = line.split("#")[0].strip()
            if not url:
                continue
            try:
                v = download(url, a.own)
            except Exception as e:  # private / removed / region-locked videos
                print(f"[FAIL] {url}: {str(e).splitlines()[0][:150]}")
                continue
            if v:
                videos.append(v)
    if a.dir:
        for f in sorted(Path(a.dir).rglob("*")):
            if f.suffix.lower() in VIDEO_EXT:
                vid = safe_id(f"local_{f.stem}_{hashlib.md5(str(f.resolve()).encode()).hexdigest()[:6]}")
                videos.append({"id": vid, "path": f, "url": None, "title": f.name, "uploader": None,
                               "licence": "own / permission" if a.own else "local (licence not checked)"})

    new = []
    for v in videos:
        if v["id"] in man:
            print(f"[CACHE] {v['id']} already extracted"); continue
        kept = extract(v, a.every, a.max)
        man[v["id"]] = {k: (str(x) if isinstance(x, Path) else x) for k, x in v.items()} | {"frames": kept}
        new += [OUT / "frames" / v["id"] / n for n in kept]
    OUT.mkdir(parents=True, exist_ok=True)
    man_p.write_text(json.dumps(man, indent=1), encoding="utf-8")
    if new and not a.no_sort:
        presort(new, a.task)
    print(f"done: {len(new)} new frames from {len(videos)} videos -> {OUT}")
    for c in (("flooding", "normal") if a.task == "flood" else ("fire", "normal")):
        (OUT / "labeled" / c).mkdir(parents=True, exist_ok=True)


if __name__ == "__main__":
    sys.exit(main())
