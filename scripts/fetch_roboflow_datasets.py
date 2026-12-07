"""Download and merge Roboflow Universe datasets (YOLOv8 format) using ROBOFLOW_API_KEY in .env.

Targets:
  - Garbage (detectors -> datasets/garbage/{images,labels}/{train,val,test}, class 0: garbage)
  - Indian Pothole (classifier -> datasets/pothole/{train,val,test}/{Pothole,Plain})
  - Waterlogging (classifier -> datasets/waterlogging/{train,val,test}/{flooding,normal})

Features:
  - Auto-resolves latest exported version from Roboflow REST API
  - SHA-256 and Roboflow `.rf.` augmentation deduplication (1 variant per base photo)
  - Preserves 70/20/10 train/val/test separation and keeps empty negative `.txt` labels
"""

import hashlib
import os
import random
import re
import zipfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import httpx
import yaml
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
DS_DIR = BASE_DIR / "datasets"
DL_DIR = DS_DIR / "_roboflow_downloads"
DL_DIR.mkdir(parents=True, exist_ok=True)

IMG_EXTS = {".jpg", ".jpeg", ".png", ".webp"}

ROBOFLOW_PACKS = [
    # (category, workspace, project, preferred_version_or_None)
    ("garbage", "project-o3ot9", "road-garbage-detection-9lh5p", None),
    ("garbage", "smart-india-hackathon-2023-zgajm", "garbage_best", None),
    ("pothole", "project-iqlva", "indian-potholes", None),
    ("waterlogging", "roadscanai", "waterlogging-ltccv-9sznf", None),
]


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _existing_hashes(root: Path) -> set[str]:
    if not root.exists():
        return set()
    return {
        _sha256_bytes(p.read_bytes())
        for p in root.rglob("*")
        if p.is_file() and p.suffix.lower() in IMG_EXTS
    }


def download_roboflow_pack(
    client: httpx.Client,
    api_key: str,
    workspace: str,
    project: str,
    preferred_version: Optional[int] = None,
) -> Optional[Path]:
    slug = f"{workspace}__{project}"
    zip_out = DL_DIR / f"{slug}.zip"
    if zip_out.exists() and zip_out.stat().st_size > 10_000:
        print(f"[CACHE] Using existing download: {zip_out.name}")
        return zip_out

    meta_url = f"https://api.roboflow.com/{workspace}/{project}"
    r_meta = client.get(meta_url, params={"api_key": api_key})
    if r_meta.status_code != 200:
        print(f"[WARN] Metadata fetch failed for {workspace}/{project}: HTTP {r_meta.status_code}")
        return None
    meta = r_meta.json()
    versions = meta.get("versions") or []
    if not versions:
        print(f"[WARN] No exported versions found for {workspace}/{project}")
        return None

    ver_nums = []
    for v in versions:
        raw_id = str(v.get("id", ""))
        m = re.search(r"/(\d+)$", raw_id)
        if m:
            ver_nums.append(int(m.group(1)))
        elif str(v.get("version", "")).isdigit():
            ver_nums.append(int(v["version"]))

    if not ver_nums:
        print(f"[WARN] Could not parse version numbers for {workspace}/{project}")
        return None

    candidates = [preferred_version] if preferred_version in ver_nums else sorted(ver_nums, reverse=True)
    export_link = None
    chosen_ver = None
    for ver in candidates:
        exp_url = f"https://api.roboflow.com/{workspace}/{project}/{ver}/yolov8"
        r_exp = client.get(exp_url, params={"api_key": api_key})
        if r_exp.status_code == 200:
            export_link = (r_exp.json().get("export") or {}).get("link")
            if export_link:
                chosen_ver = ver
                break

    if not export_link:
        print(f"[WARN] No yolov8 export link returned for {workspace}/{project} (versions tried: {candidates})")
        return None

    print(f"[DOWNLOAD] {workspace}/{project} v{chosen_ver} ...")
    with client.stream("GET", export_link, follow_redirects=True) as stream:
        if stream.status_code != 200:
            print(f"[WARN] Download failed ({stream.status_code}) for {workspace}/{project}")
            return None
        tmp_path = zip_out.with_suffix(".zip.part")
        with open(tmp_path, "wb") as f:
            for chunk in stream.iter_bytes(chunk_size=65536):
                f.write(chunk)
        tmp_path.replace(zip_out)

    print(f"[OK] Saved {zip_out.name} ({zip_out.stat().st_size / (1024 * 1024):.1f} MB)")
    return zip_out


def _dedup_rf_images(img_paths: List[str], seed: int = 42) -> List[str]:
    """Keep at most 1 augmented `.rf.` variant per base image filename."""
    rng = random.Random(seed)
    by_base: Dict[str, List[str]] = {}
    for p in sorted(img_paths):
        base_key = Path(p).name.split(".rf.")[0]
        by_base.setdefault(base_key, []).append(p)
    selected = []
    for _, items in sorted(by_base.items()):
        choices = list(items)
        rng.shuffle(choices)
        selected.append(choices[0])
    return selected


def _split_map(zip_names: set[str]) -> List[Tuple[str, str]]:
    found = []
    for zp, tp in [("train", "train"), ("valid", "val"), ("val", "val"), ("test", "test")]:
        if any(n.startswith(f"{zp}/images/") for n in zip_names):
            found.append((zp, tp))
    return found


def merge_garbage_zip(zip_path: Path, prefix: str) -> Dict[str, int]:
    target = DS_DIR / "garbage"
    for sp in ("train", "val", "test"):
        (target / "images" / sp).mkdir(parents=True, exist_ok=True)
        (target / "labels" / sp).mkdir(parents=True, exist_ok=True)

    seen_hashes = _existing_hashes(target / "images")
    stats = {"train": 0, "val": 0, "test": 0, "skipped_dup": 0}

    with zipfile.ZipFile(zip_path) as zf:
        names = set(zf.namelist())
        for zip_sp, target_sp in _split_map(names):
            imgs = [
                n for n in names
                if n.startswith(f"{zip_sp}/images/") and Path(n).suffix.lower() in IMG_EXTS
            ]
            for idx, img_member in enumerate(_dedup_rf_images(imgs)):
                raw_img = zf.read(img_member)
                h = _sha256_bytes(raw_img)
                if h in seen_hashes:
                    stats["skipped_dup"] += 1
                    continue
                seen_hashes.add(h)

                stem = Path(img_member).stem
                ext = Path(img_member).suffix.lower()
                lbl_member = f"{zip_sp}/labels/{stem}.txt"
                remapped_lines = []
                if lbl_member in names:
                    raw_lbl = zf.read(lbl_member).decode("utf-8", errors="ignore")
                    parsed_boxes = []
                    for line in raw_lbl.splitlines():
                        parts = line.strip().split()
                        if len(parts) == 5:
                            xc, yc, bw, bh = (float(v) for v in parts[1:5])
                            parsed_boxes.append((xc, yc, bw, bh))
                        elif len(parts) > 5 and (len(parts) - 1) % 2 == 0:
                            # Roboflow segmentation polygon -> exact YOLO bounding box
                            coords = [float(v) for v in parts[1:]]
                            xs = coords[0::2]
                            ys = coords[1::2]
                            x1, x2 = max(0.0, min(xs)), min(1.0, max(xs))
                            y1, y2 = max(0.0, min(ys)), min(1.0, max(ys))
                            bw = max(0.0, x2 - x1)
                            bh = max(0.0, y2 - y1)
                            if bw > 0.0 and bh > 0.0:
                                parsed_boxes.append(((x1 + x2) * 0.5, (y1 + y2) * 0.5, bw, bh))

                    large_boxes = [b for b in parsed_boxes if (b[2] * b[3]) >= 0.008]
                    kept_boxes = large_boxes if large_boxes else parsed_boxes
                    for xc, yc, bw, bh in kept_boxes:
                        remapped_lines.append(f"0 {xc:.6f} {yc:.6f} {bw:.6f} {bh:.6f}")

                out_stem = f"rf_{prefix}_{target_sp}_{idx:05d}"
                (target / "images" / target_sp / f"{out_stem}{ext}").write_bytes(raw_img)
                (target / "labels" / target_sp / f"{out_stem}.txt").write_text(
                    "\n".join(remapped_lines), encoding="utf-8"
                )
                stats[target_sp] += 1

    return stats


def merge_classifier_zip(
    zip_path: Path,
    prefix: str,
    target_dir: Path,
    pos_folder: str,
    neg_folder: str,
    pos_keywords: Tuple[str, ...],
) -> Dict[str, int]:
    for sp in ("train", "val", "test"):
        (target_dir / sp / pos_folder).mkdir(parents=True, exist_ok=True)
        (target_dir / sp / neg_folder).mkdir(parents=True, exist_ok=True)

    seen_hashes = _existing_hashes(target_dir)
    stats = {"train": 0, "val": 0, "test": 0, "skipped_dup": 0}

    with zipfile.ZipFile(zip_path) as zf:
        names = set(zf.namelist())
        yaml_names: Dict[int, str] = {}
        if "data.yaml" in names:
            ydata = yaml.safe_load(zf.read("data.yaml").decode("utf-8", errors="ignore")) or {}
            raw_names = ydata.get("names")
            if isinstance(raw_names, list):
                yaml_names = {i: str(v).lower() for i, v in enumerate(raw_names)}
            elif isinstance(raw_names, dict):
                yaml_names = {int(k): str(v).lower() for k, v in raw_names.items()}

        pos_ids = {
            cid for cid, cname in yaml_names.items()
            if any(kw in cname for kw in pos_keywords)
        }
        if not pos_ids and yaml_names:
            # If project is single-purpose (e.g. only pothole/waterlogging), treat class 0 as positive unless named normal/plain
            pos_ids = {
                cid for cid, cname in yaml_names.items()
                if "normal" not in cname and "plain" not in cname and "dry" not in cname and "safe" not in cname
            }

        for zip_sp, target_sp in _split_map(names):
            imgs = [
                n for n in names
                if n.startswith(f"{zip_sp}/images/") and Path(n).suffix.lower() in IMG_EXTS
            ]
            for idx, img_member in enumerate(_dedup_rf_images(imgs)):
                raw_img = zf.read(img_member)
                h = _sha256_bytes(raw_img)
                if h in seen_hashes:
                    stats["skipped_dup"] += 1
                    continue
                seen_hashes.add(h)

                stem = Path(img_member).stem
                ext = Path(img_member).suffix.lower()
                lbl_member = f"{zip_sp}/labels/{stem}.txt"
                has_positive = False
                if lbl_member in names:
                    raw_lbl = zf.read(lbl_member).decode("utf-8", errors="ignore")
                    for line in raw_lbl.splitlines():
                        parts = line.strip().split()
                        if len(parts) >= 5 and parts[0].isdigit():
                            if not pos_ids or int(parts[0]) in pos_ids:
                                has_positive = True
                                break

                cls_folder = pos_folder if has_positive else neg_folder
                out_name = f"rf_{prefix}_{target_sp}_{idx:05d}{ext}"
                (target_dir / target_sp / cls_folder / out_name).write_bytes(raw_img)
                stats[target_sp] += 1

    return stats


def count_split(root: Path) -> Dict[str, int]:
    out = {}
    for sp in ("train", "val", "test"):
        p_img = root / "images" / sp
        p_cls = root / sp
        target = p_img if p_img.exists() else p_cls
        out[sp] = sum(1 for f in target.rglob("*") if f.is_file() and f.suffix.lower() in IMG_EXTS) if target.exists() else 0
    return out


def main():
    load_dotenv(BASE_DIR / ".env")
    api_key = (os.getenv("ROBOFLOW_API_KEY") or "").strip()
    if not api_key:
        raise SystemExit("ROBOFLOW_API_KEY missing or empty in .env")

    print("=== BEFORE COUNTS ===")
    for name, folder in [("garbage", DS_DIR / "garbage"), ("pothole", DS_DIR / "pothole"), ("waterlogging", DS_DIR / "waterlogging")]:
        print(f"  {name}: {count_split(folder)}")

    with httpx.Client(timeout=120.0) as client:
        for cat, ws, proj, pref in ROBOFLOW_PACKS:
            zip_path = download_roboflow_pack(client, api_key, ws, proj, pref)
            if not zip_path:
                continue
            prefix = re.sub(r"[^a-z0-9]+", "_", proj.lower()).strip("_")[:18]
            if cat == "garbage":
                st = merge_garbage_zip(zip_path, prefix)
            elif cat == "pothole":
                st = merge_classifier_zip(
                    zip_path, prefix, DS_DIR / "pothole", "Pothole", "Plain", ("pothole", "crack", "damage")
                )
            else:
                st = merge_classifier_zip(
                    zip_path, prefix, DS_DIR / "waterlogging", "flooding", "normal", ("water", "flood", "puddle", "log")
                )
            print(f"[MERGED {cat}] {ws}/{proj} -> {st}")

    print("\n=== AFTER COUNTS ===")
    for name, folder in [("garbage", DS_DIR / "garbage"), ("pothole", DS_DIR / "pothole"), ("waterlogging", DS_DIR / "waterlogging")]:
        print(f"  {name}: {count_split(folder)}")


if __name__ == "__main__":
    main()
