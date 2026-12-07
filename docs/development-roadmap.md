# Development Roadmap

## Completed
* **MILESTONE 1**: Requirements + Architecture ✅
* **MILESTONE 2**: Project Setup (FastAPI, Config, Docker, Health-check) ✅
* **MILESTONE 3**: Database (PostgreSQL, Alembic, Base Models) ✅
* **MILESTONE 4**: Authentication (JWT, Registration, Login, Session audit) ✅
* **MILESTONE 5**: RBAC (Roles, Permissions, Dependencies) ✅
* **MILESTONE 6**: Core Business Features (Case Ingestion, Media Upload) ✅
* **MILESTONE 7**: API Completion (Agent Tasks, VMS cameras, WhatsApp webhook) ✅
* **MILESTONE 8**: Testing (Pytest, Unit, Integration) ✅
* **MILESTONE 9**: Security Hardening (Rate limits, validation, audit logs) ✅
* **MILESTONE 10**: Docker + Deployment (Compose, env files) ✅
* **MILESTONE 11**: Documentation (README, Setup guides) ✅
* **MILESTONE 12**: Next.js Frontend (AI Photo Scan, File a Complaint with GPS, Complaints & Departments board) ✅
* **MILESTONE 13**: Multi-Agent AI Vision (5 hazard agents + unified classifier, multi-hazard reports) ✅
* **MILESTONE 14**: Model Retraining on real photos via Kaggle GPU (garbage v3, manhole v2, pothole v2, unified v2b) ✅
* **MILESTONE 15**: Dynamic Severity (size + exposure + complaint text instead of fixed per-type values) ✅

## Next
* Street-level flood/waterlogging test photos → measure and, if needed, retrain the waterlogging model.
* Traffic congestion benchmark.
* Show all complaints (not only the latest 50) in the Complaints & Departments tab.
* Align seeded department names (`init_departments_and_employees.py`) with the AI routing department names.
* Mobile app.
