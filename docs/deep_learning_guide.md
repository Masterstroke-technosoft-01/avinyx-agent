# Civic AI — Deep Learning Model Guide

How the vision models are used, tested, retrained and deployed.

---

## 1. Models in Production (`app/models/weights/`)

| File | Model | Job | Current result (real held-out photos, full pipeline) |
| :--- | :--- | :--- | :--- |
| `garbage_best.pt` | YOLOv8s detector (v3) | Garbage piles / litter — one box per pile | 97% found, 5% false alarms |
| `manhole_best.pt` | YOLOv8s detector (v2) | `intact_manhole` vs `open_manhole` | 7/7 open manholes, 0 false alarms |
| `fire_best.pt` | YOLO detector | Flames | 16/16 fires, 0 false alarms |
| `pothole_best.pt` | YOLOv8s-cls (v2, 320 px) | `Pothole` vs `Plain` | 80% found, 1% false alarms |
| `waterlogging_best.pt` | YOLOv8-cls | `flooding` vs `normal` | not yet measured on street-level photos |
| `unified_civic_best.pt` | YOLOv8-cls (v2b) | 6 classes: fire, garbage, manhole, normal, pothole, waterlogging — cross-checks all agents | — |
| `yolov8n.pt`, `yolov8n-seg.*` | COCO | People/vehicles, safe-object masks, traffic counts | — |
| `best1000.pt` | YOLOv5 | Backup garbage detector (needs `pandas`) | — |

Older weights are kept as `*_best.backup_*.pt` (e.g. `pothole_best.backup_v1.pt`) for rollback.
Models are cached when the server starts — **restart uvicorn after replacing a weight file**.

---

## 2. Datasets & Rules That Fixed Accuracy

* **Garbage:** one box per pile/litter region (mixed item-vs-pile labels were the main cause of low accuracy).
* **Manhole:** synthetic "black ellipse" images removed; real photos only (cubeai, Roboflow, dashcam covers).
* **Fire:** split by video so frames of one video never appear in both train and test; barbecue photos removed.
* **Pothole:** +1,600 real close-up potholes (urban-issues) and dashcam potholes; non-pothole civic scenes as negatives.
* **All datasets:** SHA-256 + perceptual-hash de-duplication, split by source photo, hard negatives in every split.

Builders (run from project root):
```powershell
.venv\Scripts\python.exe scripts\build_garbage_v2.py --out garbage_v3
.venv\Scripts\python.exe scripts\build_manhole_v2.py
.venv\Scripts\python.exe scripts\build_fire_v2.py
.venv\Scripts\python.exe scripts\build_pothole_v2.py
```

**Held-out real-world test sets — never train on these:**
* `datasets/garbage_realworld_test/` — 89 hand-labelled citizen uploads (`labels.json`).
* `datasets/hazard_realworld_test/` — 362 real photos: 126 potholes, 62 floods, 174 negatives.

---

## 3. Training on Kaggle (free T4 GPU — recommended)

1. Put your Kaggle API token in `~/.kaggle/access_token`.
2. Resize and copy the dataset into `datasets/_kaggle_upload/<name>/` with a `dataset-metadata.json`, then upload:
   ```powershell
   .venv\Scripts\kaggle.exe datasets create -p "D:\Civic_System_agent\datasets\_kaggle_upload\civic-pothole-v2" -r zip
   ```
3. Push the training script (each `scripts/kaggle/<model>_v2/` folder has `train_*.py` + `kernel-metadata.json`):
   ```powershell
   .venv\Scripts\kaggle.exe kernels push -p "D:\Civic_System_agent\scripts\kaggle\pothole_v2" --accelerator NvidiaTeslaT4
   ```
   Always use `NvidiaTeslaT4` — the P100 is retired and jobs requesting it stay `QUEUED`. Use absolute Windows paths with `-p`.
4. Check and download only the results:
   ```powershell
   .venv\Scripts\kaggle.exe kernels status vipul0001/civic-pothole-v2-train
   .venv\Scripts\kaggle.exe kernels output vipul0001/civic-pothole-v2-train -p runs\kaggle_pothole_v2 --file-pattern "pothole_v2_*"
   ```
   The CLI cannot cancel a run — cancel stuck runs from the kernel page on kaggle.com.

Local CPU training still works but is slow:
```powershell
.venv\Scripts\python.exe scripts\retrain_all_specialists.py all
.venv\Scripts\python.exe scripts\train_unified_civic.py
```

---

## 4. Benchmark Before Deploying

A new model is deployed **only if it beats the current one on the real-world sets** with no rise in false alarms:
```powershell
.venv\Scripts\python.exe scripts\eval_garbage_realworld.py app\models\weights\garbage_best.pt runs\kaggle_garbage_v3\garbage_v3_best.pt --e2e
.venv\Scripts\python.exe scripts\eval_garbage_models.py --dataset garbage_v3 --split test
.venv\Scripts\python.exe scripts\eval_hazard_realworld.py
```
Deploy: copy the current `app/models/weights/<name>_best.pt` to `<name>_best.backup_vN.pt`, copy the new weights over it, restart uvicorn.

---

## 5. Testing One Image

```powershell
.venv\Scripts\python.exe -c "from app.services.orchestrator import orchestrator; import json; print(json.dumps(orchestrator.dispatch_and_orchestrate('uploads/your_image.jpg', ''), indent=1, default=str)[:3000])"
```
Key output fields: `intent`, `department`, `severity` (dynamic 1–10), `hazards` (all hazards found, with `severity_factors`), `secondary_departments`, `review_status`, `bounding_boxes`.

---

## 6. Troubleshooting

* **`WinError 4551 … Application Control policy has blocked torch_python.dll`** — Windows Smart App Control is blocking PyTorch. Turn it off (Windows Security → App & browser control → Smart App Control) or run in Docker.
* **YOLOv5 backup model silently not loading** — install `pandas` in `.venv`.
* **AVIF/HEIC images not detected** — handled by `app/services/image_io.py` (Pillow fallback + `pillow-heif`).
