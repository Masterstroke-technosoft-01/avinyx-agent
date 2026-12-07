"""
Download extra street-flood sets from Roboflow Universe (all CC BY 4.0) for waterlogging v4.
Extracts to datasets/_roboflow_downloads/ex_<workspace>__<project>/ with short md5 file names
(Roboflow names overflow the Windows path limit); original names are kept in basenames.json.

Usage: .venv\\Scripts\\python.exe scripts\\fetch_flood_extra.py
"""
import hashlib
import json
import os
import re
import sys
import zipfile
from pathlib import Path

import httpx
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
RF = ROOT / "datasets" / "_roboflow_downloads"
PACKS = [  # (workspace, project, export format)
    ("rohit-kukreja", "water_logging", "folder"),                      # classification Water / Clean
    ("digital-meter-recognisation", "water-logging-detection", "yolov8"),  # road water segmentation
    ("yolo-and-car-accident-detection-xaltb", "waterlogging", "yolov8"),
    ("sahar-turki-dhamad", "flooded-objects", "yolov8"),                # flooded car / human in flood
    ("floodtrafficsolution", "flood_traffic_2162", "yolov8"),           # traffic in floodwater
    ("ntu-fhgeo", "flooding", "yolov8"),                                # scooters / people in street floods
    ("cityops", "water-logging-go16i", "yolov8"),
]


def latest_link(c, key, ws, pj, fmt):
    r = c.get(f"https://api.roboflow.com/{ws}/{pj}", params={"api_key": key})
    r.raise_for_status()
    vers = sorted({int(m.group(1)) for v in r.json().get("versions") or [] if (m := re.search(r"/(\d+)$", str(v.get("id", ""))))},
                  reverse=True)
    for v in vers:
        e = c.get(f"https://api.roboflow.com/{ws}/{pj}/{v}/{fmt}", params={"api_key": key})
        if e.status_code == 200 and (link := (e.json().get("export") or {}).get("link")):
            return v, link
    return None, None


def extract(zp, out):
    names = {}
    with zipfile.ZipFile(zp) as z:
        for i in z.infolist():
            if i.is_dir():
                continue
            p = Path(i.filename)
            if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".txt"} and len(p.parts) > 1:
                # keep the original photo id (before ".rf.") as prefix so augmented variants can be grouped
                base = p.stem.split(".rf.")[0]
                short = hashlib.md5(base.encode()).hexdigest()[:10] + "_" + hashlib.md5(p.stem.encode()).hexdigest()[:6]
                dst = out.joinpath(*p.parts[:-1], short + p.suffix.lower())
                names[str(dst.relative_to(out))] = i.filename
            else:
                dst = out / p.name
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(z.read(i))
    (out / "basenames.json").write_text(json.dumps(names))


def main():
    load_dotenv(ROOT / ".env")
    key = os.environ["ROBOFLOW_API_KEY"]
    with httpx.Client(timeout=120, follow_redirects=True) as c:
        for ws, pj, fmt in PACKS:
            zp = RF / f"{ws}__{pj}.zip"
            out = RF / f"ex_{ws}__{pj}"
            if not zp.exists():
                v, link = latest_link(c, key, ws, pj, fmt)
                if not link:
                    print("[SKIP] no export:", ws, pj); continue
                with c.stream("GET", link) as s, open(zp, "wb") as f:
                    for ch in s.iter_bytes(1 << 16):
                        f.write(ch)
                print(f"[OK] {ws}/{pj} v{v} {zp.stat().st_size / 1e6:.0f} MB")
            if not out.exists():
                extract(zp, out)
            n = sum(1 for p in out.rglob("*") if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"})
            print(f"     {out.name}: {n} images", file=sys.stdout)


if __name__ == "__main__":
    main()
