# User Testing Guide (Developer & QA)

Test the system from the point of view of its users: **Citizens**, **Department Officials** and the **Super Admin**.

---

## Prerequisites
* Backend: `.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8001 --reload`
* Frontend: `cd frontend` → `npm run dev` → <http://localhost:4000>
* Database seeded: `.venv\Scripts\python.exe init_departments_and_employees.py` (accounts in [credentials.md](credentials.md))
* API docs: <http://127.0.0.1:8001/docs> (or Postman / cURL)

**Email notifications** need real SMTP settings in `.env`:
```env
SMTP_SERVER="smtp.gmail.com"
SMTP_PORT=587
SENDER_EMAIL="your_real_email@gmail.com"
SENDER_PASSWORD="your_app_password"
```
> Every confirmed hazard sends a real email to the addresses registered on the **Department Emails** page, at any severity — use test inboxes.

---

## Journey 1: Citizen — Web Page (no login)

### 1. Photo-only complaint (tab: AI Photo Scan)
* Upload a photo of a pothole, garbage pile, open manhole, fire or flooded street.
* **Expected:** a ticket with the detected hazard, severity (1–10), department and response target. Boxes are drawn on the image.
* **Multi-hazard check:** upload a photo with a pothole **and** garbage → title starts with `MULTI-HAZARD CIVIC ALERT`, both departments listed.
* **Safe check:** upload an empty road → `no_civic_hazard_detected`, no alert.

### 2. Text complaint (tab: File a Complaint)
* Fill title and description, click **Use my current location (GPS)** (allow permission) **or** type an address/landmark, choose a ward, optionally attach a photo, submit.
* **Expected:** ticket number, detected issue, severity, department and location.
* **Validation:** submitting without any location shows an error.
* **Severity check:** the same photo with *"a child fell, near a school"* in the description scores higher than with no text.

### 3. Track it (tab: Complaints & Departments)
* **Expected:** the new complaint appears at the top within 20 s (or click Refresh) with its assigned department. Clicking a department card filters the list.

---

## Journey 2: Citizen — API

* `POST /api/v1/cases` (multipart form): `title`, `description`, `latitude`, `longitude`, `ward`, optional `file`.
* `POST /api/v1/cases/media-only` (multipart form): `file`, optional `latitude`, `longitude`, `ward`.
* **Expected:** `200 OK` with the case: `ai_intent`, `ai_severity`, `assigned_department`, `status`.
* **Status rules:** severity ≥ 8 or emergency → `requires_dispatch`; otherwise `in_progress`; open case of the same department within 50 m → `duplicate` (no email).
* Registered citizens: `POST /api/v1/auth/register/citizen`, then `GET /api/v1/cases/me` to list their complaints.

---

## Journey 3: Department Official

1. Log in: `POST /api/v1/auth/login` (form `username`, `password`) with a department account.
2. `GET /api/v1/cases/` — **only** that department's cases are returned.
3. `GET /api/v1/cases/{case_id}/analysis` — check the AI reasoning, `hazards` and `severity_factors`.
4. `POST /api/v1/cases/{case_id}/assign` — assign to a field worker; the worker receives an email.

---

## Journey 4: Super Admin

1. Log in with the super-admin account.
2. `GET /api/v1/cases/` — **all** cases across all departments.
3. `POST /api/v1/admin/users` — add a department user:
   ```json
   { "email": "new.worker@city.com", "password": "securepassword123", "department_name": "Solid Waste & Sanitation" }
   ```
   Case alert emails do not go to this user: register the department inbox on the **Department Emails** page. `department_name` must match the AI routing name exactly (see README → Municipal Departments).
4. `PATCH /api/v1/cases/{case_id}/supervisor-override` — correct an AI decision.
5. `GET /api/v1/auth/sessions` — login/logout audit trail. Check `audit_logs` and `blockchain_ledgers` in the database for case actions.

---

## Automated Checks
```powershell
.venv\Scripts\pytest.exe test_full_complaint.py -v -s
.venv\Scripts\python.exe scripts\test_new_vision_suite.py
.venv\Scripts\python.exe scripts\eval_hazard_realworld.py
.venv\Scripts\python.exe scripts\eval_garbage_realworld.py app\models\weights\garbage_best.pt --e2e
```
