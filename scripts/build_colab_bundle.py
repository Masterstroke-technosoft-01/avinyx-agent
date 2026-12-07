"""Package datasets, training scripts, and active weights into colab_project_bundle.zip."""

import zipfile
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
OUT_ZIP = BASE_DIR / "colab_project_bundle.zip"

INCLUDE_DIRS = [
    "scripts",
    "app",
    "notebooks",
    "datasets/fire_detection",
    "datasets/garbage",
    "datasets/manhole_detection",
    "datasets/pothole",
    "datasets/waterlogging",
    "datasets/sanitation",
]


def _should_skip(rel: Path) -> bool:
    parts = set(rel.parts)
    if "__pycache__" in parts or "pre_colab_backup" in parts or "_open_crops" in parts:
        return True
    name = rel.name
    if ".backup" in name or name.endswith(".zip"):
        return True
    return False


def main():
    tmp_zip = OUT_ZIP.with_suffix(".zip.part")
    added = 0
    with zipfile.ZipFile(tmp_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=1) as zf:
        for rel_root in INCLUDE_DIRS:
            src_dir = BASE_DIR / rel_root
            if not src_dir.exists():
                continue
            for p in src_dir.rglob("*"):
                if not p.is_file():
                    continue
                rel = p.relative_to(BASE_DIR)
                if _should_skip(rel):
                    continue
                zf.write(p, arcname=rel.as_posix())
                added += 1
    tmp_zip.replace(OUT_ZIP)
    size_mb = OUT_ZIP.stat().st_size / (1024 * 1024)
    print(f"BUNDLE_OK file={OUT_ZIP.name} files={added} size_mb={size_mb:.1f}")


if __name__ == "__main__":
    main()
