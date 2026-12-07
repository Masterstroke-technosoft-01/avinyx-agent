"""Repair polygon-corrupted rf_road_garbage_* labels and prune micro-boxes in datasets/garbage."""

import shutil
from pathlib import Path

from scripts.fetch_roboflow_datasets import DS_DIR, DL_DIR, merge_garbage_zip

GARBAGE_DIR = DS_DIR / "garbage"
ROAD_GARBAGE_ZIP = DL_DIR / "project-o3ot9__road-garbage-detection-9lh5p.zip"
HIGHWAY_SAMPLE = Path(
    r"C:\Users\Masterstroke\.gemini\antigravity\brain\f2da1c48-ace2-4e12-a0a0-916ff0421c3f\.user_uploaded\media_1795770842206_620703df.jpg"
)


def main():
    removed_rf = 0
    for sub in ("images", "labels"):
        for sp in ("train", "val", "test"):
            for p in (GARBAGE_DIR / sub / sp).glob("rf_road_garbage_*"):
                p.unlink()
                removed_rf += 1
    print(f"Removed {removed_rf} broken rf_road_garbage_* files before clean re-import.")

    if ROAD_GARBAGE_ZIP.exists():
        st = merge_garbage_zip(ROAD_GARBAGE_ZIP, "road_garbage_detec")
        print("Re-merged road-garbage with polygon->bbox conversion:", st)

    # Prune micro-boxes (< 0.8% area) across datasets/garbage ONLY when >= 1 larger box remains
    pruned_boxes = 0
    invalid_clamped = 0
    for sp in ("train", "val", "test"):
        for lbl_p in (GARBAGE_DIR / "labels" / sp).glob("*.txt"):
            lines = [l.strip().split() for l in lbl_p.read_text(encoding="utf-8", errors="ignore").splitlines() if l.strip()]
            if not lines:
                continue
            boxes = []
            for parts in lines:
                if len(parts) < 5:
                    continue
                xc, yc, bw, bh = (float(parts[1]), float(parts[2]), float(parts[3]), float(parts[4]))
                xc = min(1.0, max(0.0, xc))
                yc = min(1.0, max(0.0, yc))
                bw = min(1.0, max(0.001, bw))
                bh = min(1.0, max(0.001, bh))
                if xc - bw / 2 < 0 or xc + bw / 2 > 1 or yc - bh / 2 < 0 or yc + bh / 2 > 1:
                    invalid_clamped += 1
                    x1 = max(0.0, xc - bw / 2)
                    x2 = min(1.0, xc + bw / 2)
                    y1 = max(0.0, yc - bh / 2)
                    y2 = min(1.0, yc + bh / 2)
                    xc, yc, bw, bh = (x1 + x2) / 2, (y1 + y2) / 2, max(0.001, x2 - x1), max(0.001, y2 - y1)
                boxes.append((xc, yc, bw, bh))

            large = [b for b in boxes if (b[2] * b[3]) >= 0.008]
            kept = large if large else boxes
            pruned_boxes += len(boxes) - len(kept)
            lbl_p.write_text(
                "\n".join(f"0 {b[0]:.6f} {b[1]:.6f} {b[2]:.6f} {b[3]:.6f}" for b in kept),
                encoding="utf-8",
            )

    if HIGHWAY_SAMPLE.exists():
        img_out = GARBAGE_DIR / "images" / "train" / "highway_roadside_0001.jpg"
        lbl_out = GARBAGE_DIR / "labels" / "train" / "highway_roadside_0001.txt"
        shutil.copy2(HIGHWAY_SAMPLE, img_out)
        lbl_out.write_text("0 0.650000 0.620000 0.560000 0.480000\n", encoding="utf-8")
        san_dir = DS_DIR / "sanitation" / "images" / "train"
        if san_dir.exists():
            shutil.copy2(HIGHWAY_SAMPLE, san_dir / "highway_roadside_0001.jpg")
        print("Added labeled highway roadside dump sample to train.")

    print(f"Pruned {pruned_boxes} micro-boxes; clamped {invalid_clamped} boundary boxes.")


if __name__ == "__main__":
    main()
