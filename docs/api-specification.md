# API Specification

All APIs are prefixed with `/api/v1`. Interactive docs: <http://127.0.0.1:8000/docs>.
The frontend reaches them through the Next.js proxy at `/api/backend/*`.

## 1. System
* `GET /api/v1/health` — application and database status. *No auth.*

## 2. Authentication & Profiles
* `POST /api/v1/auth/register/citizen` — create a citizen (`users` + `citizens`).
* `POST /api/v1/auth/register/worker` — create a department worker (`users` + `department_workers`).
* `POST /api/v1/auth/register/superadmin` — create a city administrator (`users` + `super_admins`).
* `POST /api/v1/auth/login` — returns a JWT and records a row in `user_sessions`.
* `POST /api/v1/auth/logout` — closes the session (`logout_at`, `status = logged_out`).
* `GET /api/v1/auth/me` — current user.
* `GET /api/v1/auth/sessions` — login/logout audit trail.
* `GET /api/v1/auth/citizens`, `GET /api/v1/auth/workers` — list profiles.
* `POST /api/v1/admin/users` — admin creates a department user (receives dispatch emails for that department).

## 3. Role-Based Access Control
* `GET /api/v1/roles/`, `POST /api/v1/roles/`
* `GET /api/v1/permissions/`, `POST /api/v1/permissions/`
* `POST /api/v1/roles/{role_id}/permissions/{permission_id}` — give a permission to a role.
* `POST /api/v1/roles/assign/{user_id}/{role_id}` — give a role to a user.

## 4. Complaints (Cases)
Severity, priority and department are always decided by the AI agents — never sent by the client.

| Method & Path | Auth | Purpose |
| :--- | :--- | :--- |
| `POST /api/v1/cases` | No | File a complaint. Form: `title`, `description`, `latitude`, `longitude`, `ward`, `notify_me_via`, optional `file` (photo/video). |
| `POST /api/v1/cases/media-only` | No | File a complaint from a photo/video only. Form: `file`, `latitude`, `longitude`, `ward`, `notify_me_via`. |
| `POST /api/v1/cases/analyze-batch` | No | Scan 2–10 images for hazards **without** filing tickets. Returns per-image `intent`, `severity`, `department`, `secondary_departments`, `hazards`, `bounding_boxes`. |
| `GET /api/v1/cases/feed/public` | No | Latest 50 complaints (cached 3 s). |
| `GET /api/v1/cases/me` | Yes | The logged-in citizen's complaints. |
| `GET /api/v1/cases/` | Yes | Admin: all cases. Department worker: own department's cases. |
| `GET /api/v1/cases/{case_id}` | Yes | Case details. |
| `GET /api/v1/cases/{case_id}/analysis` | Yes | Full AI analysis (agent results, hazards, `severity_factors`). |
| `POST /api/v1/cases/{case_id}/assign` | Yes | Assign to a worker and send an email. |
| `PATCH /api/v1/cases/{case_id}/supervisor-override` | Supervisor | Correct the AI decision (active learning). |

**Case status values:** `requires_dispatch`, `in_progress`, `needs_manual_review`, `duplicate`, then resolution statuses set by staff.

## 5. AI Vision Result Fields (inside the case analysis / batch result)
* `intent`, `department`, `severity` (1–10, dynamic), `confidence`, `is_emergency`
* `multi_hazard`, `secondary_departments`, `hazards` — list of every detected hazard (primary first), each with `intent`, `department`, `severity`, `confidence`, `severity_factors`
* `review_status` — `auto_alert`, `needs_manual_review` or `safe`
* `bounding_boxes`, `detected_objects`, `segmentation_polygons`

## 6. Agent Tasks (internal workers)
* `GET /api/v1/agent-tasks/pending` — tasks waiting for a worker.
* `POST /api/v1/agent-tasks/{task_id}/result` — a worker reports its result.

## 7. VMS (CCTV Camera Platforms)
* `GET /api/v1/vms`, `POST /api/v1/vms`, `DELETE /api/v1/vms/{vms_id}`
* `POST /api/v1/vms/{vms_id}/test`, `POST /api/v1/vms/{vms_id}/sync`
* `POST /api/v1/vms/{vms_id}/cameras`, `DELETE /api/v1/vms/{vms_id}/cameras/{camera_id}`
* `POST /api/v1/vms/cameras/{camera_id}/snapshot` — grab a frame and run AI vision on it.
* `POST /api/v1/vms/webhooks/{vms_id}` — receive camera events.
* `GET /api/v1/vms/logs`, `GET /api/v1/vms/stats`

## 8. Messaging
* `POST /api/v1/webhooks/whatsapp` — incoming WhatsApp complaints.
