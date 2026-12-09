r"""
Download Roboflow underpass flood set(s) for flood v8 with the project's ROBOFLOW_API_KEY (.env) as a YOLOv8 zip.
Usage: .venv\Scripts\python.exe scripts\fetch_underpass_v8.py   -> datasets/underpass_v8/downloads/
"""
import sys, time, zipfile
from pathlib import Path

import requests
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "datasets" / "underpass_v8" / "downloads"
SETS = [("medicisoft-p9adn", "safetysystem_underpass_flood", 3)]


def main():
    key = dotenv_values(ROOT / ".env").get("ROBOFLOW_API_KEY")
    if not key:
        sys.exit("ROBOFLOW_API_KEY is empty")
    OUT.mkdir(parents=True, exist_ok=True)
    for ws, proj, ver in SETS:
        j, link = {}, None
        for _ in range(30):  # the export may have to be generated first
            r = requests.get(f"https://api.roboflow.com/{ws}/{proj}/{ver}/yolov8", params={"api_key": key}, timeout=60)
            j = r.json() if "json" in r.headers.get("content-type", "") else {}
            link = (j.get("export") or {}).get("link")
            if link or r.status_code >= 400:
                break
            time.sleep(10)
        v, p = j.get("version") or {}, j.get("project") or {}
        print(proj, "HTTP", r.status_code, "| images", v.get("images"), "| splits", v.get("splits"), "| classes", p.get("classes"),
              "| type", p.get("type"), "| licence", p.get("license"))
        if not link:
            print("no download link:", str(j.get("error") or j.get("message") or j)[:300].replace(key, "***"))
            continue
        f = OUT / f"{proj}.v{ver}.yolov8.zip"
        with requests.get(link, stream=True, timeout=120) as d:
            d.raise_for_status()
            with f.open("wb") as o:
                for c in d.iter_content(1 << 20):
                    o.write(c)
        with zipfile.ZipFile(f) as z:
            bad = z.testzip()
            print("saved", f, f.stat().st_size, "bytes | files", len(z.namelist()), "| damaged:", bad)


if __name__ == "__main__":
    main()
