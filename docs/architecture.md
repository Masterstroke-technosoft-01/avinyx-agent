# Architecture Document

## 1. High-Level Architecture

```text
Citizen (web page / WhatsApp / CCTV camera via VMS)
        |
        v
 Next.js frontend (port 4000)  --  /api/backend/*  -->  FastAPI backend (port 8000, /api/v1)
                                                              |
                                  +---------------------------+---------------------------+
                                  |                           |                           |
                                  v                           v                           v
                          Text Agent                 Vision Orchestrator             Geo / Duplicate check
                        (intent, risk words)     (parallel hazard agents + models)   (same hazard nearby?)
                                  |                           |                           |
                                  +-------------+-------------+-------------+-------------+
                                                |                           |
                                                v                           v
                                   Severity + routing decision     Email alerts to department(s)
                                                |
                                                v
                                   PostgreSQL (cases, agent_tasks, audit_logs, ...)
```

## 2. Core Components
* **Frontend (`frontend/`)** — Next.js App Router. Currently in single-page mode: AI Photo Scan, File a Complaint (GPS or typed address), Complaints & Departments. `frontend/proxy.ts` redirects other routes to `/`.
* **API (`app/api/v1/`)** — FastAPI routers for auth, RBAC, cases, VMS, agent tasks, WhatsApp webhook.
* **Vision Orchestrator (`app/services/orchestrator.py`)** — prepares the image once (YOLO objects, safe-object masks, unified classifier), runs hazard agents in parallel, cross-checks them with the unified 6-class classifier, supports **multiple hazards per photo**, and applies a two-model confirmation gate.
* **Hazard Agents (`app/services/agents/`)**:

| Agent | Detects | Department |
| :--- | :--- | :--- |
| `fire_emergency_agent` | Fire, smoke | Fire Department |
| `sanitation_agent` | Garbage piles, litter | Solid Waste & Sanitation |
| `road_safety_agent` | Potholes, traffic cones | Roads & Infrastructure |
| `water_drainage_agent` | Open manholes, flooding, pipe bursts | Sewerage & Drainage / Water Drainage / Water Supply |
| `traffic_congestion_agent` | Heavy traffic | Traffic Control |

* **Severity (`app/services/severity.py`)** — dynamic 1–10 score: hazard range + size + people/vehicles exposed + complaint text risk words.
* **Image I/O (`app/services/image_io.py`)** — reads any upload format (incl. AVIF/HEIC) and converts it to JPG.
* **Text Agent (`app/workers/text_agent.py`)** — intent and keyword severity for text complaints.
* **Persistence** — PostgreSQL via SQLAlchemy + Alembic (`DATABASE_URL` in `.env`; hosted Supabase or local Docker). Uploaded media in `uploads/`.
* **Message queue** — RabbitMQ in `docker-compose.yml` for background agent workers.

## 3. AI Models (`app/models/weights/`)

| File | Type | Purpose |
| :--- | :--- | :--- |
| `yolov8n.pt`, `yolov8n-seg` | COCO detector / segmenter | People, vehicles, safe-object masks |
| `unified_civic_best.pt` | 6-class classifier | fire / garbage / manhole / normal / pothole / waterlogging cross-check |
| `garbage_best.pt` | Detector | Garbage piles (one box per pile) |
| `manhole_best.pt` | Detector | Intact vs open manhole |
| `fire_best.pt` | Detector | Flames |
| `pothole_best.pt` | Classifier (320 px) | Pothole vs plain road |
| `waterlogging_best.pt` | Classifier | Flooding vs normal |
| `best1000.pt` | YOLOv5 detector | Backup garbage detector |

Older versions are kept as `*_best.backup_*.pt`. New models are trained on Kaggle (free T4 GPU) and deployed only if they beat the current model on held-out real photos — see [deep_learning_guide.md](deep_learning_guide.md).

## 4. Technology Stack
* **Backend**: Python + FastAPI, Ultralytics YOLOv8 (PyTorch, CPU inference), OpenCV, Pillow
* **Frontend**: Next.js + React, Tailwind CSS, Leaflet
* **Database**: PostgreSQL (SQLAlchemy & Alembic)
* **Queue**: RabbitMQ
* **Containerization**: Docker & Docker Compose
* **Training**: Kaggle GPU notebooks (`scripts/kaggle/`)
* **Testing**: Pytest + real-world benchmark scripts
