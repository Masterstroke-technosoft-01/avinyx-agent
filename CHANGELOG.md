# Changelog

All notable changes to this project are listed below in simple plain English, from newest to oldest.

---

## Version 1.1.0
**Date:** 2026-12-08

### Changes
- **Installable Web App (PWA):** Added an app manifest, mobile settings, and app icons so users can install CivicCare on their phone or computer home screen and open it like a standalone app.
- **Local Styling & Map Assets:** Bundled Tailwind CSS and Leaflet map styles directly inside the project instead of loading them from external websites, making pages load faster and more reliably.
- **Automatic Caching:** Added a service worker so the main app screen and static files stay saved in the browser and still open if the internet connection drops.
- **Save & Auto-Send Reports:** Updated the complaint form and photo upload flow so if a report is submitted while disconnected or while the server is unreachable, the text, GPS location, and photo/video are saved safely on the device and sent automatically once the connection returns.
- **Saved Complaints List Fallback:** Updated the Complaints & Departments board to remember the most recently loaded list so users can still view recent complaints if the network drops.
- **Configurable Backend Address:** Updated the frontend proxy to use `BACKEND_URL` (defaulting to `http://127.0.0.1:8000`) and restricted direct localhost fallbacks to local development, preparing the app for live server deployment.

---

## Version 1.0.5
**Date:** 2026-12-08

### Changes
- **Improved Flood Detection:** Added updated waterlogging/flood detection models (`v5` and `v6`) and training scripts.
- **CCTV Flood Rule & Pipeline Fix:** Added per-camera baseline checking for CCTV flood detection and fixed how pipeline bursts are detected and routed.

---

## Version 1.0.4
**Date:** 2026-12-07

### Changes
- **Multi-Agent AI Vision & Severity Scoring:** Added specialist AI vision models for fire, garbage, potholes, open manholes, flooding, and traffic congestion, along with dynamic severity scoring and multi-hazard detection in a single photo.
- **CCTV / VMS Camera Integration:** Added backend support and connectors (Generic, Genetec, Hikvision, Milestone, and webhooks) to monitor cameras and turn snapshots into civic cases.
- **Dedicated User & Department Tables:** Expanded authentication and database models for citizens, department workers, super admins, and login session logs.
- **Updated Docs & Cleanup:** Updated `README.md` and `HOW_TO_USE.md` with setup, model accuracy, and testing commands, and removed large training datasets from Git tracking.

---

## Version 1.0.3
**Date:** 2026-11-26

### Changes
- **Web Frontend Added:** Built the Next.js web application with portals for citizens, department officers, super admins, AI Vision scanning, CCTV camera monitoring, and an interactive city map.
- **Updated Documentation:** Expanded `README.md` with frontend details and quick-start guides.

---

## Version 1.0.2
**Date:** 2026-09-18

### Changes
- **Dashboard Notifications:** Added a `notifications` database table and API support so users receive dashboard alerts for civic case updates.

---

## Version 1.0.1
**Date:** 2026-09-17

### Changes
- **Email & SMS Alerts:** Added automated SMTP email notifications and SMS support when cases are routed or updated, and started background AI worker threads automatically with the server.
- **Unified Complaint + File Upload:** Updated the complaint submission API so users can submit complaint details and photos/videos together in one request.
- **Duplicate Location Detection:** Added location-based checks to detect duplicate complaints reported at the same spot.
- **Testing & Setup Guides:** Added `docs/user-testing-guide.md`, updated API docs, and added helper scripts for setting up test emails and department workers.

---

## Version 1.0.0
**Date:** 2026-09-17

### Changes
- **Initial Project Setup:** Created the FastAPI backend, PostgreSQL database setup with Alembic migrations, Docker configuration, user authentication, and core civic case management endpoints.
