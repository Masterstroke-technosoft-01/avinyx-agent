# System & Test Credentials

Default login credentials for development and testing (created by `init_departments_and_employees.py`).

> **Single-page mode:** the frontend currently shows only the public page at <http://localhost:4000> (no login needed). The login portals below work again after deleting `frontend/proxy.ts`. The accounts also work directly against the API (`POST /api/v1/auth/login`).

---

## 1. Application User Credentials

### Super Admin
* **Portal URL:** [`http://localhost:4000/login/superadmin`](http://localhost:4000/login/superadmin)
* **Email / Username:** `superadmin@civic.gov`
* **Password:** `admin123`
* **Role:** `admin` (Full city-wide command & audit access)

---

### Municipal Department Accounts
* **Portal URL:** [`http://localhost:4000/login/department`](http://localhost:4000/login/department)
* **Password (All Depts):** `admin123`

| Department | Email / Username | Password | Head Officer |
| :--- | :--- | :--- | :--- |
| **Transportation** | `dept.transport@civic.gov` | `admin123` | Arun Verma |
| **Sanitation** | `dept.sanitation@civic.gov` | `admin123` | Kavita Rao |
| **Water Supply** | `dept.water@civic.gov` | `admin123` | Siddharth Joshi |
| **Electrical & Power** | `dept.electrical@civic.gov` | `admin123` | N. S. Murthy |

---

### Citizen User
* **Portal URL:** [`http://localhost:4000/login/citizen`](http://localhost:4000/login/citizen)
* **Email / Username:** `rajesh.kumar@gmail.com`
* **Password:** `citizen123`
* **Role:** `citizen`

---

## 2. Database Connection

The connection string is `DATABASE_URL` in the project `.env` file. **Never put database passwords in documentation** — this file is committed to git.

For a local database instead: `docker-compose up -d` (PostgreSQL on port `5433`) and point `DATABASE_URL` at it.

## 3. Kaggle (model training)

Kaggle API token: `~/.kaggle/access_token` on the training machine — never commit it.
