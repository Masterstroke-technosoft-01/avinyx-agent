import os
import json
import hashlib
import random
import shutil
import zipfile
import urllib.request
import urllib.parse
from pathlib import Path
import cv2

BASE_DIR = Path(__file__).resolve().parent.parent
DS_DIR = BASE_DIR / "datasets"
UNIFIED_DIR = DS_DIR / "unified_civic"
STAGE_DIR = DS_DIR / "normal_road_staging"
IMG_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
HEADERS = {"User-Agent": "CivicVisionResearchBot/1.0 (civic-safety-eval)"}

WIKIMEDIA_QUERIES = {
    "indian_street_traffic": "Indian street traffic autorickshaw cars",
    "pedestrians_crosswalk": "pedestrians zebra crossing street",
    "parked_vehicles_road": "parked cars motorcycles street road",
    "road_patches_shadows": "asphalt road shadows street",
    "closed_manhole_drain": "cast iron manhole cover pavement",
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def collect_existing_hashes() -> set:
    hashes = set()
    for split in ("train", "val", "test"):
        sdir = UNIFIED_DIR / split
        if not sdir.exists():
            continue
        for p in sdir.rglob("*"):
            if p.is_file() and p.suffix.lower() in IMG_EXTS:
                hashes.add(sha256_file(p))
    return hashes


def download_tracon_cones(existing_hashes: set, max_count: int = 80) -> list:
    out_dir = STAGE_DIR / "tracon_cones"
    out_dir.mkdir(parents=True, exist_ok=True)
    zip_path = STAGE_DIR / "tracon.zip"

    downloaded = False
    for branch in ("main", "master"):
        url = f"https://github.com/ikatsamenis/Cone-Detection/archive/refs/heads/{branch}.zip"
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=30) as r:
                zip_path.write_bytes(r.read())
            downloaded = True
            print(f"  Downloaded TraCon Cone-Detection ({branch}.zip)")
            break
        except Exception as e:
            print(f"  TraCon {branch}.zip attempt failed: {e}")

    collected = []
    if not downloaded:
        return collected

    extract_dir = STAGE_DIR / "tracon_extract"
    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            zf.extractall(extract_dir)
    except Exception as e:
        print(f"  TraCon zip extract failed: {e}")
        return collected

    imgs = [p for p in extract_dir.rglob("*") if p.is_file() and p.suffix.lower() in IMG_EXTS]
    random.Random(42).shuffle(imgs)
    for idx, src in enumerate(imgs):
        if len(collected) >= max_count:
            break
        img = cv2.imread(str(src))
        if img is None or img.shape[0] < 120 or img.shape[1] < 120:
            continue
        h = sha256_file(src)
        if h in existing_hashes:
            continue
        existing_hashes.add(h)
        dst = out_dir / f"tracon_{idx:04d}{src.suffix.lower()}"
        shutil.copy2(src, dst)
        collected.append(("tracon_cones", dst))
    print(f"  Extracted verified TraCon cone scenes: {len(collected)} images")
    return collected


def fetch_wikimedia_urls(query: str, limit: int = 35) -> list:
    params = urllib.parse.urlencode({
        "action": "query",
        "generator": "search",
        "gsrsearch": f"filetype:bitmap {query}",
        "gsrnamespace": "6",
        "gsrlimit": str(limit),
        "prop": "imageinfo",
        "iiprop": "url|mime",
        "iiurlwidth": "640",
        "format": "json",
    })
    url = f"https://commons.wikimedia.org/w/api.php?{params}"
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    pages = data.get("query", {}).get("pages", {})
    urls = []
    for page in pages.values():
        infos = page.get("imageinfo", [])
        if not infos:
            continue
        info = infos[0]
        if info.get("mime", "") not in ("image/jpeg", "image/png"):
            continue
        dl_url = info.get("thumburl") or info.get("url")
        if dl_url:
            urls.append(dl_url)
    return urls


def download_and_verify(url: str, dest_path: Path) -> bool:
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=15) as r:
            raw = r.read()
        if len(raw) < 4000:
            return False
        dest_path.write_bytes(raw)
        img = cv2.imread(str(dest_path))
        if img is None or img.shape[0] < 120 or img.shape[1] < 120:
            dest_path.unlink(missing_ok=True)
            return False
        return True
    except Exception:
        dest_path.unlink(missing_ok=True)
        return False


def build_heldout_hazard_test_split(existing_hashes: set):
    """Ensure datasets/unified_civic/test/ has unseen samples across all 5 hazard classes too."""
    test_sources = {
        "fire": [DS_DIR / "fire_detection" / "test" / "images"],
        "garbage": [DS_DIR / "raw_datacluster_trash", DS_DIR / "vishvas_garbage"],
        "waterlogging": [DS_DIR / "waterlogging" / "test" / "flooding"],
        "pothole": [DS_DIR / "pothole" / "val" / "Pothole"],
        "manhole": [DS_DIR / "manhole_detection" / "images" / "test"],
    }
    print("\nBuilding SHA-256 deduplicated held-out test/ splits for hazard classes:")
    for cls_name, folders in test_sources.items():
        out_dir = UNIFIED_DIR / "test" / cls_name
        out_dir.mkdir(parents=True, exist_ok=True)
        candidates = []
        for fdir in folders:
            if not fdir.exists():
                continue
            for p in fdir.rglob("*"):
                if not (p.is_file() and p.suffix.lower() in IMG_EXTS):
                    continue
                if cls_name == "fire":
                    if p.name.startswith("hardneg_"):
                        continue
                    lbl = DS_DIR / "fire_detection" / "test" / "labels" / f"{p.stem}.txt"
                    if not lbl.exists() or lbl.stat().st_size == 0:
                        continue
                candidates.append(p)
        random.Random(42).shuffle(candidates)
        added = 0
        for p in candidates:
            if added >= 35:
                break
            h = sha256_file(p)
            if h in existing_hashes:
                continue
            existing_hashes.add(h)
            shutil.copy2(p, out_dir / f"test_{cls_name}_{added:04d}{p.suffix.lower()}")
            added += 1
        print(f"  test/{cls_name}: {added} unseen images")


def main():
    if STAGE_DIR.exists():
        shutil.rmtree(STAGE_DIR)
    STAGE_DIR.mkdir(parents=True, exist_ok=True)

    existing_hashes = collect_existing_hashes()
    print(f"Existing unified_civic image hashes: {len(existing_hashes)}")

    collected = []

    # 1. TraCon GitHub traffic cones & roadwork
    collected.extend(download_tracon_cones(existing_hashes, max_count=80))

    # 2. Local hard negatives collected earlier in fire_detection (cones, construction, red vehicles, roadwork)
    local_neg_count = 0
    for split in ("train", "valid", "test"):
        img_dir = DS_DIR / "fire_detection" / split / "images"
        if not img_dir.exists():
            continue
        for p in img_dir.iterdir():
            if p.is_file() and p.name.startswith(("hardneg_traffic_cones_", "hardneg_construction_zone_", "hardneg_red_vehicle_", "hardneg_roadwork_")):
                h = sha256_file(p)
                if h in existing_hashes:
                    continue
                existing_hashes.add(h)
                dst = STAGE_DIR / f"local_{p.name}"
                shutil.copy2(p, dst)
                collected.append(("fire_hardneg", dst))
                local_neg_count += 1
    print(f"  Added local traffic-cone/construction/vehicle negatives: {local_neg_count} images")

    # 3. Wikimedia Commons everyday street scenes (vehicles, pedestrians, shadows, closed manholes)
    for cat, query in WIKIMEDIA_QUERIES.items():
        cat_dir = STAGE_DIR / cat
        cat_dir.mkdir(parents=True, exist_ok=True)
        try:
            urls = fetch_wikimedia_urls(query, limit=35)
        except Exception as e:
            print(f"  Wikimedia query error for {cat}: {e}")
            urls = []
        cat_count = 0
        for idx, u in enumerate(urls):
            if cat_count >= 25:
                break
            tmp_file = cat_dir / f"wm_{cat}_{idx:03d}.jpg"
            if download_and_verify(u, tmp_file):
                h = sha256_file(tmp_file)
                if h in existing_hashes:
                    tmp_file.unlink(missing_ok=True)
                    continue
                existing_hashes.add(h)
                collected.append((cat, tmp_file))
                cat_count += 1
        print(f"  Downloaded verified {cat}: {cat_count} images")

    # 4. Split 70% train / 15% val / 15% test into normal/
    random.Random(42).shuffle(collected)
    n = len(collected)
    n_train = int(n * 0.70)
    n_val = int(n * 0.15)
    splits = {
        "train": collected[:n_train],
        "val": collected[n_train:n_train + n_val],
        "test": collected[n_train + n_val:],
    }

    print(f"\nAdding {n} deduplicated verified everyday-road images to normal/:")
    for split_name, items in splits.items():
        out_dir = UNIFIED_DIR / split_name / "normal"
        out_dir.mkdir(parents=True, exist_ok=True)
        for idx, (cat, src_path) in enumerate(items):
            shutil.copy2(src_path, out_dir / f"roadneg_{cat}_{idx:04d}{src_path.suffix.lower()}")
        print(f"  {split_name}/normal: +{len(items)} images")

    build_heldout_hazard_test_split(existing_hashes)
    shutil.rmtree(STAGE_DIR, ignore_errors=True)
    print("\nEveryday road negative collection complete!")


if __name__ == "__main__":
    main()
