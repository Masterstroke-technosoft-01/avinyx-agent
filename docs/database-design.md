# Database Design

## 1. Core Principles
* **Database**: PostgreSQL — hosted (Supabase, via `DATABASE_URL` in `.env`) or local Docker (`docker-compose up -d`, port 5433)
* **ORM**: SQLAlchemy
* **Migrations**: Alembic (`.venv\Scripts\alembic.exe upgrade head`)
* **Design**: Relational, 3NF where applicable.

## 2. Tables

### Users & Access
* **users**: central identity — email, bcrypt password hash, `user_type`, `department_name`, active flag.
* **citizens**: citizen profile (name, ward, address, complaint count).
* **department_workers**: worker profile linked to a department (employee code, designation, active tickets).
* **super_admins**: city administrator profile (`admin_code`, clearance).
* **user_sessions**: login/logout audit (`login_at`, `logout_at`, `ip_address`, `user_agent`, `status`).
* **roles**, **permissions**, **user_roles**, **role_permissions**: RBAC.

### Departments
* **departments**: municipal departments (name, code, contact email).
* **employees**: department staff who receive assignments.

### Complaints
* **cases**: `id`, `citizen_id`, `title`, `description`, `status`, `priority`, `latitude`, `longitude`, `ward`, `ai_severity` (dynamic 1–10), `ai_intent`, `assigned_department`, `citizen_notification_preference`, `created_at`, `updated_at`, `closed_at`.
* **media_attachments**: `case_id`, `file_url` (under `uploads/`), `media_type` (image/video), `stage` (before/after).
* **notifications**: alerts sent to departments and citizens.

### AI Agents
* **agent_tasks**: one row per agent run on a case — `agent_type` (text, vision, geo, each hazard agent), `status`, `payload`, `result_data` (JSON: hazards, `severity_factors`, boxes, duplicate check).

### CCTV / VMS
* **vms_platforms**, **vms_cameras**: connected camera platforms and cameras.
* **vms_image_logs**, **vms_activity_logs**: snapshots analysed and platform activity.

### Audit
* **audit_logs**: user, action, resource, IP, timestamp.
* **blockchain_ledgers**: case transaction hashes for tamper-evident history.
