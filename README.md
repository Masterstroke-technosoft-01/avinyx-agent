# AI-Based Civic Case Management System

A production-ready, autonomous, multi-agent civic case management and grievance redressal platform. Features an intelligent **FastAPI** backend, autonomous **YOLOv8** computer vision and text triage agents with **Safe-Object Segmentation Masking**, a modern **Next.js (App Router)** responsive frontend (with GIS Map & Satellite View and VMS integration), and a **PostgreSQL** database with immutable audit trails.

---

## 🚀 Quick Start Commands

### Start Everything (Daily Use)
Open a separate PowerShell window for each step and leave all three running.

```powershell
# Window 1: backend (port 8001)
cd D:\Civic_System_agent
.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8001
```
```powershell
# Window 2: frontend (port 4000)
cd D:\Civic_System_agent\frontend
npm run build    # needed only after frontend changes
npm run start
```
```powershell
# Window 3: public link (optional)
cloudflared tunnel --url http://localhost:4000
```

| Open | Link |
|---|---|
| App | http://localhost:4000 |
| Swagger | http://127.0.0.1:8001/docs |
| Super admin login | http://localhost:4000/login/superadmin |
| Public app | the `https://....trycloudflare.com` link printed in window 3 |
| Public Swagger | the same public link followed by `/docs` |

> The public link changes every time the tunnel is restarted. Press `Ctrl + C` in a window to stop that part.

To show the current public link again while the tunnel is running (the port can differ; window 3 prints it as the metrics server):
```powershell
(Invoke-RestMethod http://127.0.0.1:20241/quicktunnel).hostname
```

---

### 1. Start the Backend Server (FastAPI — Port 8001)
From the project root (`D:\Civic_System_agent`), run any of the following:

```powershell
# Recommended (uses project virtual environment)
.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8001 --reload
```

Or use the helper scripts in the project root (with `.venv` activated):
```powershell
.\start-backend.ps1
# or in Command Prompt:
start-backend.bat
```

* **Swagger API Documentation:** [http://127.0.0.1:8001/docs](http://127.0.0.1:8001/docs)
* **ReDoc API Documentation:** [http://127.0.0.1:8001/redoc](http://127.0.0.1:8001/redoc)

---

### 2. Start the Frontend Application (Next.js — Port 4000)
> **Note:** Always run `npm` commands from inside the `frontend` folder (there is no `package.json` in the repository root).

Open a new terminal and run:
```powershell
cd frontend
npm run dev
```

* **Frontend Application:** [http://localhost:4000](http://localhost:4000)

> **Single-page mode (current):** the app opens straight on one page with three tabs — **AI Photo Scan**, **File a Complaint** (text + address or live GPS + optional photo) and **Complaints & Departments** (latest complaints and the department each was routed to). All other routes redirect to `/` via `frontend/proxy.ts`.
> To restore the full multi-page app (login, citizen, department, superadmin, VMS), delete `frontend/proxy.ts` and uncomment the original page at the bottom of `frontend/app/page.tsx`.

Other frontend commands (run from `frontend/`):
```powershell
npm run build   # Production build
npm run start   # Start production server on port 4000
npm run lint    # Run ESLint checks
```

### Push Changes to GitHub
From the project root, on the `siglip-model` branch. Check the `git status` list before you commit, and never commit `.env`.
```powershell
cd D:\Civic_System_agent
git status
git add -A
git commit -m "Describe your change"
git push origin siglip-model
```

---

### 3. Docker & Database Setup

#### A. Start Infrastructure Services (Optional Docker)
Starts PostgreSQL (`5433:5432`), RabbitMQ (`5672`, management UI on `15672`), and the FastAPI service (`8001`):
```powershell
docker-compose up -d
```

#### B. Run Alembic Migrations
```powershell
.venv\Scripts\alembic.exe upgrade head
```

#### C. Seed Database (7 Departments, Employees & Dedicated Profiles)
Creates all tables, 7 municipal departments, employees, and initializes profiles in `citizens`, `department_workers`, and `super_admins`:
```powershell
.venv\Scripts\python.exe init_departments_and_employees.py
```

#### D. Remove All Users (Clean Reset)
Wipes all registered users, profiles, and sessions from the database:
```powershell
.venv\Scripts\python.exe -c "from app.core.database import engine; from sqlalchemy import text; c = engine.connect(); c.execute(text('TRUNCATE TABLE user_sessions, citizens, department_workers, super_admins, user_roles, users CASCADE;')); c.commit(); print('All users and profiles removed!')"
```

---

### 4. AI Vision, Training & Test Commands

Run all Python scripts from the project root (`D:\Civic_System_agent`) using `.venv\Scripts\python.exe`:

#### A. Evaluate & Test the Vision System
```powershell
# False-positive & multi-class vision suite (traffic cones, vehicles, buildings, fire, potholes, waterlogging)
.venv\Scripts\python.exe scripts\test_new_vision_suite.py

# Benchmark accuracy, latency & confusion matrix
.venv\Scripts\python.exe scripts\evaluate_vision_system.py

# End-to-end API complaint workflow test
.venv\Scripts\pytest.exe test_full_complaint.py -v -s
```

#### B. Real-World Benchmarks (held-out photos — never train on these)
```powershell
# Garbage: 89 hand-labelled citizen uploads (datasets/garbage_realworld_test)
.venv\Scripts\python.exe scripts\eval_garbage_realworld.py app\models\weights\garbage_best.pt --e2e

# Garbage detector box metrics on a dataset split (AP50, P/R/F1, image-level hit / false-alarm)
.venv\Scripts\python.exe scripts\eval_garbage_models.py --dataset garbage_v3 --split test

# Pothole & flood: 362 real photos through the full pipeline (~12 min)
.venv\Scripts\python.exe scripts\build_hazard_realworld_test.py datasets\_kaggle_downloads\ui_test   # (re)build the test set
.venv\Scripts\python.exe scripts\eval_hazard_realworld.py
```

#### C. Rebuild Clean Training Datasets
Each builder de-duplicates (SHA-256 + perceptual hash), splits by source photo/video so no image leaks between train and test, and excludes the real-world test sets:
```powershell
.venv\Scripts\python.exe scripts\build_garbage_v2.py --out garbage_v3   # one box per garbage pile
.venv\Scripts\python.exe scripts\build_manhole_v2.py                    # real photos only (synthetic removed)
.venv\Scripts\python.exe scripts\build_fire_v2.py                       # split by video, no barbecue
.venv\Scripts\python.exe scripts\build_pothole_v2.py                    # + urban-issues & dashcam potholes
```

#### D. Train on Kaggle GPU (free T4)
Kaggle CLI token goes in `~/.kaggle/access_token`. Training scripts live in `scripts/kaggle/<model>_v2/`. **Always use the T4 GPU** (P100 is retired; jobs requesting it stay queued):
```powershell
# 1. Upload the dataset folder (first time: create, later: version)
.venv\Scripts\kaggle.exe datasets create -p "D:\Civic_System_agent\datasets\_kaggle_upload\civic-pothole-v2" -r zip
.venv\Scripts\kaggle.exe datasets version -p "D:\Civic_System_agent\datasets\_kaggle_upload\civic-pothole-v2" -m "update" -r zip

# 2. Start training
.venv\Scripts\kaggle.exe kernels push -p "D:\Civic_System_agent\scripts\kaggle\pothole_v2" --accelerator NvidiaTeslaT4

# 3. Check status, then download only the results
.venv\Scripts\kaggle.exe kernels status vipul0001/civic-pothole-v2-train
.venv\Scripts\kaggle.exe kernels output vipul0001/civic-pothole-v2-train -p runs\kaggle_pothole_v2 --file-pattern "pothole_v2_*"
```
Deploy a new model only if it beats the current one on the real-world benchmark: back up `app/models/weights/<name>_best.pt`, copy the new weights over it, and **restart uvicorn** (models are cached at startup).

#### E. Retrain YOLO Vision Models Locally (CPU — slow)
```powershell
# Retrain all specialist models (detectors + classifiers)
.venv\Scripts\python.exe scripts\retrain_all_specialists.py all

# Retrain only detectors (garbage, manhole) or only classifiers (waterlogging, pothole)
.venv\Scripts\python.exe scripts\retrain_all_specialists.py detectors
.venv\Scripts\python.exe scripts\retrain_all_specialists.py classifiers

# Train the unified 6-class civic classifier (fire, garbage, waterlogging, pothole, manhole, normal)
.venv\Scripts\python.exe scripts\train_unified_civic.py
```

---

## 🤖 AI Multi-Agent Vision Architecture

1. **Safe-Object Segmentation Masking (`yolov8n-seg.pt`)**: Segments safe urban objects (`person`, `car`, `bus`, `truck`, `motorcycle`, `bicycle`) before color/heuristic inspection so red vehicles or orange clothing do not trigger false emergency alerts.
2. **Parallel Domain Hazard Agents (`app/services/orchestrator.py`)**:
   * **FireHazardAgent** (`fire_emergency_agent` → `Fire Department`)
   * **WaterDrainageAgent** (`water_drainage_agent` → `Sewerage & Drainage` / `Water Drainage` / `Water Supply`)
   * **SanitationAgent** (`sanitation_agent` → `Solid Waste & Sanitation`)
   * **RoadSafetyAgent** (`road_safety_agent` → `Roads & Infrastructure`)
   * **TrafficCongestionAgent** (`traffic_congestion_agent` → `Traffic Control`)
3. **Model Weights (`app/models/weights/`)**: Includes `yolov8n-seg.pt`, `yolov8n.pt`, `fire_best.pt`, `garbage_best.pt`, `manhole_best.pt`, `pothole_best.pt`, `waterlogging_best.pt`, and `unified_civic_best.pt`. Previous versions are kept as `*_best.backup_*.pt`.
4. **Unified 6-class classifier** (`unified_civic_best.pt`) cross-checks every specialist (e.g. blocks weak garbage/pothole boxes when the scene is clearly another hazard).
5. **Multi-hazard reporting**: a photo can report several hazards at once (e.g. pothole + garbage). The result has a `hazards` list (primary first), `secondary_departments`, and every department involved gets an alert.

### Current Accuracy (full pipeline, real held-out photos)

| Hazard | Found | False alarms | Model version |
| :--- | :--- | :--- | :--- |
| Garbage | 97% | 5% | garbage v3 + unified v2b |
| Open manhole | 7 / 7 | 0% | manhole v2 (real photos) |
| Fire | 16 / 16 | 0% | original fire model (v2 tied, not deployed) |
| Pothole | 80% | 1% | pothole v2 (imgsz 320) |
| Flood / waterlogging | not yet measured fairly | — | needs street-level test photos |

---

## ⚖️ Severity Scoring (Dynamic)

Severity (1–10) is **not fixed per hazard type**. Each hazard has a range, and the score inside the range depends on what is actually in the photo (`app/services/severity.py`):

`severity = range minimum + size points + exposure points + context points (+ text points)`

| Hazard | Range | Size (what makes it higher) | Exposure / context |
| :--- | :--- | :--- | :--- |
| Fire | 7–10 | Flame area in the image | People/vehicles nearby, smoke |
| Open manhole | 7–10 | Large opening | People/vehicles around it |
| Pipeline burst | 6–9 | Wide water plume | People/vehicles nearby |
| Flooding | 4–9 | % of road under water | People wading / vehicles in water |
| Pothole | 3–8 | Pothole area | Busy road (vehicles, pedestrians) |
| Garbage | 3–8 | Area covered by waste | Waste next to standing water (blocks drains) |
| Traffic congestion | 3–8 | Number of vehicles | — |
| Traffic cones / road work | 2–3 | — | — |

**Complaint text adds up to +2** (can exceed the range max, never above 10): vulnerable people (*child, school, hospital, elderly…*), injury (*accident, injured, fell…*), blocked road (*blocked, main road, junction…*).
Example: the same pothole photo scores **5** with no text and **7** with *"deep pothole near school, a child fell yesterday"*.

Each hazard stores a `severity_factors` breakdown in the AI analysis, so every score is explainable. Confirmed emergencies get a **minimum** of 9 (fire) or 8 (others), not a fixed value.

## 📝 What Happens After a Complaint Is Filed

There is **no minimum severity to file** — every complaint becomes a ticket. Severity only decides what happens next:

| Condition | Result |
| :--- | :--- |
| Severity **≥ 8** or a confirmed emergency | Status **`requires_dispatch`** (urgent) |
| Severity **< 8** | Status **`in_progress`** (normal queue) |
| Severity **≥ 4** | **Email alert** to the assigned department (and secondary departments in multi-hazard scenes) |
| Severity **< 4** | Ticket saved, **no email** |
| AI confidence **< 40%** | Treated as safe — ticket saved, no alert |
| Second model does not confirm the detection | **`needs_manual_review`** (severity capped at 7, no auto-dispatch) |
| Same hazard already reported at the same location | Status **`duplicate`** — saved, but not re-alerted |

---

## 🛠 Troubleshooting

* **`WinError 4551 … An Application Control policy has blocked torch_python.dll`** — Windows *Smart App Control* is blocking PyTorch, so no AI model loads. Turn it off: *Windows Security → App & browser control → Smart App Control → Off* (or run the backend in Docker).
* **New model weights not used** — models are cached when the server starts; restart uvicorn after replacing any file in `app/models/weights/`.
* **AVIF / HEIC uploads** — handled automatically (`app/services/image_io.py` converts them to JPG on upload).
* **Kaggle job stuck in `QUEUED`** — push with `--accelerator NvidiaTeslaT4`; cancel stuck runs from the kernel page on kaggle.com (the CLI has no cancel command).

---

## 🗄️ Database Architecture & Dedicated Tables

The database is structured with dedicated tables for each user category and audit logging:

1. **`auth_accounts` (`users`)**: Central identity, credentials, bcrypt hashed passwords, and JWT token issuance.
2. **`citizens`**: Dedicated profile for citizens with full name, ward, address, and complaint counts.
3. **`department_workers`**: Dedicated profile for workers linked to their respective municipal department, employee codes, designations, and active ticket counts.
4. **`super_admins`**: Dedicated profile for city administrators with `admin_code`, security clearance, and executive permissions.
5. **`user_sessions`**: Dedicated login & logout audit trail storing `login_at`, `logout_at`, `ip_address`, `user_agent`, and session `status` (`active` vs `logged_out`).

---

## 🔐 Default Login Credentials & Access Portals

| Role / Portal | Login URL | Email / Username | Password | Dedicated Table |
| :--- | :--- | :--- | :--- | :--- |
| **Super Admin** | [`/login/superadmin`](http://localhost:4000/login/superadmin) | `superadmin@civic.gov` | `admin123` | `super_admins` (`ADM-001`) |
| **Transportation Dept** | [`/login/department`](http://localhost:4000/login/department) | `dept.transport@civic.gov` | `admin123` | `department_workers` (`TRA-OFFICER`) |
| **Sanitation Dept** | [`/login/department`](http://localhost:4000/login/department) | `dept.sanitation@civic.gov` | `admin123` | `department_workers` (`SAN-OFFICER`) |
| **Water Supply Dept** | [`/login/department`](http://localhost:4000/login/department) | `dept.water@civic.gov` | `admin123` | `department_workers` (`WAT-OFFICER`) |
| **Electrical Dept** | [`/login/department`](http://localhost:4000/login/department) | `dept.electrical@civic.gov` | `admin123` | `department_workers` (`ELE-OFFICER`) |
| **Citizen Portal** | [`/login/citizen`](http://localhost:4000/login/citizen) | `rajesh.kumar@gmail.com` | `citizen123` | `citizens` (Ward 12) |

### Key Frontend Views
> In single-page mode only `/` is reachable (the routes below redirect to it) — see the frontend note above to restore them.

* **Main Command Center:** [http://localhost:4000](http://localhost:4000)
* **Citizen Dashboard & New Complaint:** [`/citizen`](http://localhost:4000/citizen) | [`/citizen/new`](http://localhost:4000/citizen/new)
* **AI Vision Scanner:** [`/ai-vision`](http://localhost:4000/ai-vision)
* **VMS Camera Integrations:** [`/vms`](http://localhost:4000/vms)
* **Super Admin Console:** [`/superadmin`](http://localhost:4000/superadmin)

---

## 🔑 Registration & Authentication APIs (`/docs#/auth`)

* **Citizen Registration:** `POST /api/v1/auth/register/citizen`  
  * Creates record in `users` and a dedicated profile in `citizens`.
* **Department Worker Registration:** `POST /api/v1/auth/register/worker`  
  * Links worker to their department and creates a record in `department_workers`.
* **Super Admin Registration:** `POST /api/v1/auth/register/superadmin`  
  * Creates a city administrator record in `users` and `super_admins`.
* **Login (Session Tracking):** `POST /api/v1/auth/login`  
  * Validates credentials, issues JWT token, and logs entry in `user_sessions` (`status: active`).
* **Logout (Session Termination):** `POST /api/v1/auth/logout`  
  * Updates `user_sessions` with `logout_at` timestamp and marks status as `logged_out`.
* **Session Audit Logs:** `GET /api/v1/auth/sessions`  
  * Lists login/logout history from `user_sessions`.
* **List Profiles:** `GET /api/v1/auth/citizens` and `GET /api/v1/auth/workers`.

---

## 📋 Complaint Ingestion & VMS APIs (`/docs#/cases`, `/docs#/vms`)

Grievance submission is streamlined into **two dedicated endpoints**. In both endpoints, **`priority` is not input by citizens** — priority is autonomously determined by the AI Vision and Text Triage models:

### 1. `POST /api/v1/cases` — Text & Media Complaint
* **Form Parameters:** `title`, `description`, `file` *(optional photo/video)*, `latitude`, `longitude`, `ward`, `notify_me_via`.

### 2. `POST /api/v1/cases/media-only` — Autonomous AI Vision Complaint
* **Form Parameters:** `file` *(required photo/video)*, `latitude`, `longitude`, `ward`, `notify_me_via`.

### 3. Additional Case & VMS Endpoints
* **Batch Alert Scan (2–10 images):** `POST /api/v1/cases/analyze-batch` — returns per-image hazards (incl. the multi-hazard `hazards` list) without filing tickets
* **Public Feed & AI Analysis:** `GET /api/v1/cases/feed/public` (latest 50 complaints, used by the *Complaints & Departments* tab), `GET /api/v1/cases/{case_id}/analysis`
* **Active Learning Override:** `PATCH /api/v1/cases/{case_id}/supervisor-override`
* **VMS Camera Management & Snapshots:** `GET/POST /api/v1/vms`, `POST /api/v1/vms/{vms_id}/cameras`, `POST /api/v1/vms/cameras/{camera_id}/snapshot`, `POST /api/v1/vms/webhooks/{vms_id}`

---

## 🏛 Municipal Departments & Routing

### AI routing departments (what the AI assigns complaints to)

| Hazard | Assigned department |
| :--- | :--- |
| Fire / smoke | **Fire Department** |
| Garbage / litter | **Solid Waste & Sanitation** |
| Pothole, traffic cones | **Roads & Infrastructure** |
| Open manhole | **Sewerage & Drainage** |
| Street flooding | **Water Drainage** |
| Pipeline burst | **Water Supply** |
| Traffic congestion | **Traffic Control** |

> ⚠️ The seeded departments below (from `init_departments_and_employees.py`) use older names (e.g. *Sanitation*, *Transportation*). Department email alerts match `users.department_name` against the AI routing name exactly, so create department users with the routing names above (e.g. `POST /api/v1/admin/users` with `"department_name": "Solid Waste & Sanitation"`).

### Seeded departments

| Department | Code | Dedicated Route | Officer-in-Charge |
| :--- | :--- | :--- | :--- |
| **Transportation** | `TRANS` | [`/department/transportation`](http://localhost:4000/department/transportation) | Arun Verma |
| **Sanitation** | `SAN` | [`/department/sanitation`](http://localhost:4000/department/sanitation) | Kavita Rao |
| **Water Supply** | `WATER` | [`/department/water-supply`](http://localhost:4000/department/water-supply) | Siddharth Joshi |
| **Public Works** | `PWD` | [`/department/public-works`](http://localhost:4000/department/public-works) | R. C. Hegde |
| **Electrical & Power** | `ELEC` | [`/department/electrical`](http://localhost:4000/department/electrical) | N. S. Murthy |
| **Public Health** | `HEALTH` | [`/department/public-health`](http://localhost:4000/department/public-health) | Dr. Ananya Sen |
| **Fire Department** | `FIRE` | [`/department/fire`](http://localhost:4000/department/fire) | Vikram Rathore |
