import os
import json
import time
import hashlib
import random
import shutil
import urllib.request
import urllib.parse
from pathlib import Path
import cv2

BASE_DIR = Path(__file__).resolve().parent.parent
FIRE_DS = BASE_DIR / "datasets" / "fire_detection"
NEG_STAGE = BASE_DIR / "datasets" / "fire_negatives_staging"
IMG_EXTS = {".jpg", ".jpeg", ".png", ".webp"}

WIKIMEDIA_QUERIES = {
    "traffic_cones": "orange traffic cones road",
    "construction_zone": "road construction zone barriers",
    "red_vehicle": "red car on street road",
    "sunset": "orange sunset sky clouds",
    "orange_object": "orange safety vest helmet barrier",
    "roadwork": "roadwork asphalt repair street",
}

HEADERS = {"User-Agent": "CivicVisionResearchBot/1.0 (civic-safety-eval)"}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def collect_existing_hashes() -> set:
    hashes = set()
    for split in ("train", "valid", "test"):
        img_dir = FIRE_DS / split / "images"
        if img_dir.exists():
            for p in img_dir.iterdir():
                if p.is_file() and p.suffix.lower() in IMG_EXTS:
                    hashes.add(sha256_file(p))
    return hashes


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
        mime = info.get("mime", "")
        if mime not in ("image/jpeg", "image/png"):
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


def main():
    if NEG_STAGE.exists():
        shutil.rmtree(NEG_STAGE)
    NEG_STAGE.mkdir(parents=True, exist_ok=True)

    existing_hashes = collect_existing_hashes()
    print(f"Existing fire_detection image hashes: {len(existing_hashes)}")

    collected = []  # list of (category, Path)

    # 1. Fetch diverse hard-negative categories from Wikimedia Commons
    for cat, query in WIKIMEDIA_QUERIES.items():
        cat_dir = NEG_STAGE / cat
        cat_dir.mkdir(parents=True, exist_ok=True)
        urls = fetch_wikimedia_urls(query, limit=40)
        cat_count = 0
        for idx, u in enumerate(urls):
            if cat_count >= 25:
                break
            tmp_file = cat_dir / f"neg_{cat}_{idx:03d}.jpg"
            if download_and_verify(u, tmp_file):
                h = sha256_file(tmp_file)
                if h in existing_hashes:
                    tmp_file.unlink(missing_ok=True)
                    continue
                existing_hashes.add(h)
                collected.append((cat, tmp_file))
                cat_count += 1
        print(f"  Downloaded verified {cat}: {cat_count} images")

    # 2. Add local municipal street/garbage/normal negatives (no fire)
    local_sources = [
        ("local_normal_road", BASE_DIR / "datasets" / "waterlogging" / "train" / "normal", 40),
        ("local_plain_road", BASE_DIR / "datasets" / "pothole" / "train" / "Plain", 40),
        ("local_garbage", BASE_DIR / "datasets" / "garbage" / "images" / "train", 40),
    ]
    for cat, src_dir, cap in local_sources:
        if not src_dir.exists():
            continue
        candidates = [p for p in src_dir.iterdir() if p.is_file() and p.suffix.lower() in IMG_EXTS]
        random.Random(42).shuffle(candidates)
        added = 0
        for p in candidates:
            if added >= cap:
                break
            img = cv2.imread(str(p))
            if img is None:
                continue
            h = sha256_file(p)
            if h in existing_hashes:
                continue
            existing_hashes.add(h)
            dst = NEG_STAGE / f"neg_{cat}_{added:03d}{p.suffix.lower()}"
            shutil.copy2(p, dst)
            collected.append((cat, dst))
            added += 1
        print(f"  Added local {cat}: {added} images")

    # 3. Split 70% train / 15% valid / 15% test into datasets/fire_detection with empty .txt labels
    random.Random(42).shuffle(collected)
    n = len(collected)
    n_train = int(n * 0.70)
    n_val = int(n * 0.15)
    splits = {
        "train": collected[:n_train],
        "valid": collected[n_train:n_train + n_val],
        "test": collected[n_train + n_val:],
    }

    print(f"\nAdding {n} deduplicated verified non-fire images across splits:")
    for split_name, items in splits.items():
        img_out = FIRE_DS / split_name / "images"
        lbl_out = FIRE_DS / split_name / "labels"
        for idx, (cat, src_path) in enumerate(items):
            stem = f"hardneg_{cat}_{idx:04d}"
            dst_img = img_out / f"{stem}{src_path.suffix.lower()}"
            dst_lbl = lbl_out / f"{stem}.txt"
            shutil.copy2(src_path, dst_img)
            dst_lbl.write_text("", encoding="utf-8")  # Empty YOLO label = verified non-fire background
        print(f"  {split_name}: +{len(items)} negative samples")

    shutil.rmtree(NEG_STAGE, ignore_errors=True)
    print("\nDataset negative augmentation complete!")


if __name__ == "__main__":
    main()
