# How to Use the Civic System

End-to-end guide: set up, start the servers, file complaints (web page or API), and see where they were routed.
All commands run from the project root `D:\Civic_System_agent` unless noted.

---

## Step 1: Database Setup

The database is PostgreSQL (configured by `DATABASE_URL` in `.env`). For a local database, start it with Docker:
```powershell
docker-compose up -d          # PostgreSQL (5433), RabbitMQ (5672 / UI 15672)
.venv\Scripts\alembic.exe upgrade head
```

Seed departments, employees and the default accounts (see [docs/credentials.md](docs/credentials.md)):
```powershell
.venv\Scripts\python.exe init_departments_and_employees.py
```

---

## Step 2: Start the Servers

```powershell
# Backend (FastAPI, port 8000)
.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000 --reload

# Frontend (Next.js, port 4000) — in a second terminal
cd frontend
npm run dev
```

* Web app: <http://localhost:4000>
* API docs (Swagger): <http://127.0.0.1:8000/docs>

> Restart uvicorn after replacing any model in `app/models/weights/` — models are loaded once at startup.

---

## Step 3: Use the Web App (no login needed)

The frontend opens on a single page with three tabs:

| Tab | What it does |
| :--- | :--- |
| **AI Photo Scan** | Upload 1 photo/video to file a ticket automatically, or 2–10 images for a batch hazard scan. The AI detects the hazard, scores severity and picks the department. |
| **File a Complaint** | Type a title and description, give the location by **"Use my current location (GPS)"** or by typing an address/landmark, pick the ward, and optionally attach a photo. Shows the ticket ID, detected issue, severity and department after submitting. |
| **Complaints & Departments** | Latest 50 complaints with the department each was assigned to. Click a department card to filter; search by title, ward, issue or ticket ID. Auto-refreshes every 20 s. |

GPS works on `localhost` or HTTPS only (browser rule); the browser asks for location permission the first time.

---

## Step 4: Use the API Directly (Swagger UI)

Open <http://127.0.0.1:8000/docs>.

### Scenario A: File a complaint
* **Text (+ optional photo):** `POST /api/v1/cases` — form fields `title`, `description`, `latitude`, `longitude`, `ward`, `notify_me_via`, `file` (optional).
* **Photo/video only:** `POST /api/v1/cases/media-only` — form fields `file`, `latitude`, `longitude`, `ward`, `notify_me_via`.
* **Batch scan (no ticket created):** `POST /api/v1/cases/analyze-batch` — 2–10 images, returns hazards per image.

Priority/severity is **never** entered by the user — the AI agents decide it (see Step 5).

### Scenario B: Department official / admin
1. Click **Authorize** and log in with a department or super-admin account (`POST /api/v1/auth/login`).
2. `GET /api/v1/cases/` — admins see all cases; department workers see only their department's cases.
3. `GET /api/v1/cases/{case_id}/analysis` — full AI breakdown (each agent's result, hazards, `severity_factors`).
4. `POST /api/v1/cases/{case_id}/assign` — assign to a worker and email them.
5. `PATCH /api/v1/cases/{case_id}/supervisor-override` — correct the AI's decision (used for active learning).

---

## Step 5: What the AI Does With a Complaint

1. **Vision agents** check the photo (fire, garbage, pothole, open manhole, flooding, pipe burst, traffic). A photo can report **several hazards** at once (e.g. pothole + garbage); every department involved is alerted.
2. **Text agent** reads the title/description.
3. **Severity (1–10)** is dynamic: hazard type range + size of the hazard + people/vehicles nearby + risk words in the text (*child, school, accident, blocked road…*).
4. **Routing rules:**

| Condition | Result |
| :--- | :--- |
| Severity ≥ 8 or confirmed emergency | `requires_dispatch` (urgent) |
| Severity < 8 | `in_progress` |
| Severity ≥ 4 | Email alert to the department(s) |
| AI confidence < 40% | Treated as safe, no alert |
| Second model doesn't confirm | `needs_manual_review` |
| Same hazard already reported nearby | `duplicate` (saved, not re-alerted) |

Every complaint is saved — there is no minimum severity to file. Full details: [README.md → Severity Scoring](README.md#️-severity-scoring-dynamic).

---

## Step 6: Automated Tests (Optional)

```powershell
.venv\Scripts\pytest.exe test_full_complaint.py -v -s          # end-to-end complaint workflow
.venv\Scripts\python.exe scripts\test_new_vision_suite.py       # vision false-positive suite
.venv\Scripts\python.exe scripts\eval_hazard_realworld.py       # pothole/flood real-photo benchmark (~12 min)
.venv\Scripts\python.exe scripts\eval_garbage_realworld.py app\models\weights\garbage_best.pt --e2e
```
