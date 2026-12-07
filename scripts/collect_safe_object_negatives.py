import json
import hashlib
import random
import shutil
import urllib.request
import urllib.parse
from pathlib import Path
import cv2

BASE_DIR = Path(__file__).resolve().parent.parent
DS_DIR = BASE_DIR / "datasets"
UNIFIED_DIR = DS_DIR / "unified_civic"
FIRE_DS = DS_DIR / "fire_detection"
GARBAGE_DS = DS_DIR / "garbage"
STAGE_DIR = DS_DIR / "safe_object_staging"
IMG_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
HEADERS = {"User-Agent": "CivicVisionResearchBot/1.0 (civic-safety-eval)"}

WIKIMEDIA_QUERIES = {
    "orange_shirt_person": "person wearing orange shirt t-shirt",
    "red_shirt_person": "person wearing red jacket shirt street",
    "red_car": "red car automobile parked street",
    "orange_vehicle": "orange truck bus van street",
    "street_vendor_kart": "street vendor handcart pushcart market",
    "autorickshaw": "auto rickshaw India street traffic",
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def collect_hashes(root: Path) -> set:
    hashes = set()
    if root.exists():
        for p in root.rglob("*"):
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


def main():
    if STAGE_DIR.exists():
        shutil.rmtree(STAGE_DIR)
    STAGE_DIR.mkdir(parents=True, exist_ok=True)

    unified_hashes = collect_hashes(UNIFIED_DIR)
    fire_hashes = collect_hashes(FIRE_DS)
    garbage_hashes = collect_hashes(GARBAGE_DS)

    collected = []
    seen_stage = set()

    for cat, query in WIKIMEDIA_QUERIES.items():
        cat_dir = STAGE_DIR / cat
        cat_dir.mkdir(parents=True, exist_ok=True)
        try:
            urls = fetch_wikimedia_urls(query, limit=35)
        except Exception as e:
            print(f"  Query error for {cat}: {e}")
            urls = []
        cat_count = 0
        for idx, u in enumerate(urls):
            if cat_count >= 24:
                break
            tmp_file = cat_dir / f"safeobj_{cat}_{idx:03d}.jpg"
            if download_and_verify(u, tmp_file):
                h = sha256_file(tmp_file)
                if h in seen_stage or h in unified_hashes:
                    tmp_file.unlink(missing_ok=True)
                    continue
                seen_stage.add(h)
                collected.append((cat, tmp_file, h))
                cat_count += 1
        print(f"  Downloaded verified {cat}: {cat_count} images")

    random.Random(42).shuffle(collected)
    n = len(collected)
    n_train = int(n * 0.70)
    n_val = int(n * 0.15)
    splits = {
        "train": collected[:n_train],
        "val": collected[n_train:n_train + n_val],
        "test": collected[n_train + n_val:],
    }

    print(f"\nAdding {n} deduplicated safe-object hard negatives across unified_civic, fire_detection, and garbage:")
    for split_name, items in splits.items():
        u_out = UNIFIED_DIR / split_name / "normal"
        u_out.mkdir(parents=True, exist_ok=True)

        f_split = "valid" if split_name == "val" else split_name
        f_img_out = FIRE_DS / f_split / "images"
        f_lbl_out = FIRE_DS / f_split / "labels"

        g_img_out = GARBAGE_DS / "images" / split_name
        g_lbl_out = GARBAGE_DS / "labels" / split_name

        u_cnt = f_cnt = g_cnt = 0
        for idx, (cat, src_path, h) in enumerate(items):
            stem = f"safeobj_{cat}_{split_name}_{idx:04d}"
            # 1. unified_civic/normal
            if h not in unified_hashes:
                shutil.copy2(src_path, u_out / f"{stem}{src_path.suffix.lower()}")
                unified_hashes.add(h)
                u_cnt += 1
            # 2. fire_detection empty-label negatives
            if h not in fire_hashes:
                shutil.copy2(src_path, f_img_out / f"{stem}{src_path.suffix.lower()}")
                (f_lbl_out / f"{stem}.txt").write_text("", encoding="utf-8")
                fire_hashes.add(h)
                f_cnt += 1
            # 3. garbage empty-label negatives
            if h not in garbage_hashes:
                shutil.copy2(src_path, g_img_out / f"{stem}{src_path.suffix.lower()}")
                (g_lbl_out / f"{stem}.txt").write_text("", encoding="utf-8")
                garbage_hashes.add(h)
                g_cnt += 1
        print(f"  {split_name}: unified/normal +{u_cnt}, fire_neg +{f_cnt}, garbage_neg +{g_cnt}")

    shutil.rmtree(STAGE_DIR, ignore_errors=True)
    print("\nSafe-object hard-negative collection complete!")


if __name__ == "__main__":
    main()
