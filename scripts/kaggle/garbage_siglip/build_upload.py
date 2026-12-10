"""Kaggle upload for the SigLIP garbage verifier: training list (runs/garbage_siglip/train_items.json, already
leak-checked against the test sets) rewritten to Kaggle paths + the images that are not on Kaggle yet."""
import json, shutil
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]; D = ROOT / "datasets"
UP = D / "_kaggle_upload/civic-garbage-siglip"
MAP = [(D / "garbage_v4", "civic-garbage-v4"), (D / "unified_v4", "civic-unified-v4b/unified_v4"),
       (D / "waterlogging_v8", "civic-flood-v8/waterlogging_v8")]
shutil.rmtree(UP, ignore_errors=True); (UP / "extra").mkdir(parents=True)
items, copied = [], 0
for it in json.loads((ROOT / "runs/garbage_siglip/train_items.json").read_text()):
    p = Path(it["path"])
    for base, kg in MAP:
        if p.is_relative_to(base):
            rel = kg + "/" + p.relative_to(base).as_posix(); break
    else:
        rel = f"civic-garbage-siglip/extra/{it['src'].replace('_crop', '')}/{p.name}"
        dst = UP / "extra" / it["src"].replace("_crop", "") / p.name
        if not dst.exists():
            dst.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(p, dst); copied += 1
    items.append({**it, "path": rel})
(UP / "train_items.json").write_text(json.dumps(items))
(UP / "dataset-metadata.json").write_text(json.dumps({"title": "civic-garbage-siglip", "id": "vipul0001/civic-garbage-siglip",
    "licenses": [{"name": "other"}], "subtitle": "SigLIP garbage verifier: training list + urban-issues negatives"}))
print("items", len(items), "extra images copied", copied)
