# CivicSense AI Frontend (Next.js)

Frontend for the Autonomous Multi-Agent Civic Grievance & Case Management System.

## Current Mode: Single Page (3 tabs)
Opening <http://localhost:4000> shows one public page (no login):

| Tab | Component | Purpose |
| :--- | :--- | :--- |
| **AI Photo Scan** | `components/MediaOnlyUpload.tsx` | Upload 1 photo/video to file a ticket automatically, or 2–10 images for a batch hazard scan. |
| **File a Complaint** | `components/ComplaintForm.tsx` | Title + description, location by **live GPS** or typed address/landmark + ward, optional photo. Shows ticket ID, issue, severity and department. |
| **Complaints & Departments** | `components/ComplaintsBoard.tsx` | Latest 50 complaints and the department each was routed to; filter by department/status, search, auto-refresh every 20 s. |

All other routes (`/login`, `/citizen`, `/department/...`, `/superadmin`, `/vms`, `/ai-vision`) redirect to `/` via **`proxy.ts`** (Next.js 16 "Proxy", formerly Middleware).

**To restore the full multi-page app:** delete `proxy.ts` and uncomment the original page at the bottom of `app/page.tsx`.

## Backend Proxy
`next.config.ts` rewrites:
* `/api/backend/*` → `http://127.0.0.1:8000/api/v1/*`
* `/uploads/*` → `http://127.0.0.1:8000/uploads/*` (complaint photos)

## Getting Started

### 1. Start the backend (project root)
```powershell
.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000 --reload
```

### 2. Start the frontend
```powershell
cd frontend
npm run dev        # http://localhost:4000
```

Other commands: `npm run build`, `npm run start`, `npm run lint`.

> GPS ("Use my current location") only works on `localhost` or HTTPS — a browser security rule.
