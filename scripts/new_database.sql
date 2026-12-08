-- Civic case management: full schema for a NEW, EMPTY PostgreSQL / Supabase database.
-- Generated from app/models. Creates tables, indexes, roles and departments. No users or passwords.
BEGIN;

CREATE TABLE departments (
    name VARCHAR NOT NULL,
    code VARCHAR NOT NULL,
    description TEXT,
    head_officer_name VARCHAR,
    contact_email VARCHAR,
    contact_phone VARCHAR,
    id UUID NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id)
);
CREATE UNIQUE INDEX ix_departments_code ON departments (code);
CREATE INDEX ix_departments_id ON departments (id);
CREATE UNIQUE INDEX ix_departments_name ON departments (name);

CREATE TABLE permissions (
    name VARCHAR NOT NULL,
    description VARCHAR,
    id UUID NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id)
);
CREATE INDEX ix_permissions_id ON permissions (id);
CREATE UNIQUE INDEX ix_permissions_name ON permissions (name);

CREATE TABLE roles (
    name VARCHAR NOT NULL,
    description VARCHAR,
    id UUID NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id)
);
CREATE INDEX ix_roles_id ON roles (id);
CREATE UNIQUE INDEX ix_roles_name ON roles (name);

CREATE TABLE users (
    email VARCHAR NOT NULL,
    hashed_password VARCHAR NOT NULL,
    is_active BOOLEAN,
    user_type VARCHAR NOT NULL,
    department_name VARCHAR,
    phone_number VARCHAR,
    notification_preference VARCHAR,
    id UUID NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id)
);
CREATE UNIQUE INDEX ix_users_email ON users (email);
CREATE INDEX ix_users_id ON users (id);

CREATE TABLE vms_platforms (
    name VARCHAR(120) NOT NULL,
    provider_type VARCHAR(50) NOT NULL,
    base_url VARCHAR(255) NOT NULL,
    auth_type VARCHAR(30) NOT NULL,
    api_key_or_token TEXT,
    username VARCHAR(100),
    password_or_secret TEXT,
    oauth_token_url VARCHAR(255),
    snapshot_path_template VARCHAR(255) NOT NULL,
    poll_interval_minutes INTEGER NOT NULL,
    auto_ai_scan BOOLEAN NOT NULL,
    is_active BOOLEAN NOT NULL,
    status VARCHAR(30) NOT NULL,
    last_synced_at TIMESTAMP WITHOUT TIME ZONE,
    last_error_message TEXT,
    last_ping_latency_ms INTEGER,
    webhook_secret VARCHAR(100),
    id UUID NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id)
);
CREATE INDEX ix_vms_platforms_id ON vms_platforms (id);

CREATE TABLE audit_logs (
    user_id UUID,
    action VARCHAR NOT NULL,
    resource_type VARCHAR NOT NULL,
    resource_id VARCHAR,
    ip_address VARCHAR,
    timestamp TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    id UUID NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(user_id) REFERENCES users (id)
);
CREATE INDEX ix_audit_logs_id ON audit_logs (id);

CREATE TABLE cases (
    citizen_id UUID NOT NULL,
    title VARCHAR NOT NULL,
    description VARCHAR NOT NULL,
    status VARCHAR NOT NULL,
    priority INTEGER,
    citizen_notification_preference VARCHAR,
    latitude FLOAT,
    longitude FLOAT,
    ward VARCHAR,
    ai_severity INTEGER,
    ai_intent VARCHAR,
    assigned_department VARCHAR,
    closed_at TIMESTAMP WITHOUT TIME ZONE,
    id UUID NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(citizen_id) REFERENCES users (id)
);
CREATE INDEX ix_cases_id ON cases (id);

CREATE TABLE citizens (
    user_id UUID NOT NULL,
    full_name VARCHAR NOT NULL,
    phone_number VARCHAR,
    ward VARCHAR,
    address VARCHAR,
    total_complaints_filed INTEGER NOT NULL,
    id UUID NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id),
    UNIQUE (user_id),
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE INDEX ix_citizens_id ON citizens (id);

CREATE TABLE department_workers (
    user_id UUID NOT NULL,
    department_id UUID NOT NULL,
    employee_code VARCHAR NOT NULL,
    full_name VARCHAR NOT NULL,
    phone_number VARCHAR,
    designation VARCHAR NOT NULL,
    status VARCHAR NOT NULL,
    active_cases_count INTEGER NOT NULL,
    id UUID NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id),
    UNIQUE (user_id),
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE,
    FOREIGN KEY(department_id) REFERENCES departments (id) ON DELETE CASCADE
);
CREATE UNIQUE INDEX ix_department_workers_employee_code ON department_workers (employee_code);
CREATE INDEX ix_department_workers_id ON department_workers (id);

CREATE TABLE employees (
    name VARCHAR NOT NULL,
    email VARCHAR NOT NULL,
    phone VARCHAR NOT NULL,
    designation VARCHAR NOT NULL,
    status VARCHAR NOT NULL,
    assigned_cases_count INTEGER NOT NULL,
    department_id UUID NOT NULL,
    id UUID NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(department_id) REFERENCES departments (id) ON DELETE CASCADE
);
CREATE UNIQUE INDEX ix_employees_email ON employees (email);
CREATE INDEX ix_employees_id ON employees (id);

CREATE TABLE notifications (
    user_id UUID NOT NULL,
    message VARCHAR NOT NULL,
    is_read BOOLEAN,
    id UUID NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(user_id) REFERENCES users (id)
);
CREATE INDEX ix_notifications_id ON notifications (id);

CREATE TABLE role_permissions (
    role_id UUID NOT NULL,
    permission_id UUID NOT NULL,
    id UUID NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (role_id, permission_id, id),
    FOREIGN KEY(role_id) REFERENCES roles (id),
    FOREIGN KEY(permission_id) REFERENCES permissions (id)
);
CREATE INDEX ix_role_permissions_id ON role_permissions (id);

CREATE TABLE super_admins (
    user_id UUID NOT NULL,
    admin_code VARCHAR NOT NULL,
    full_name VARCHAR NOT NULL,
    designation VARCHAR NOT NULL,
    security_level VARCHAR NOT NULL,
    can_manage_departments BOOLEAN NOT NULL,
    can_broadcast_alerts BOOLEAN NOT NULL,
    id UUID NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id),
    UNIQUE (user_id),
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE UNIQUE INDEX ix_super_admins_admin_code ON super_admins (admin_code);
CREATE INDEX ix_super_admins_id ON super_admins (id);

CREATE TABLE user_roles (
    user_id UUID NOT NULL,
    role_id UUID NOT NULL,
    id UUID NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (user_id, role_id, id),
    FOREIGN KEY(user_id) REFERENCES users (id),
    FOREIGN KEY(role_id) REFERENCES roles (id)
);
CREATE INDEX ix_user_roles_id ON user_roles (id);

CREATE TABLE user_sessions (
    user_id UUID NOT NULL,
    email VARCHAR NOT NULL,
    user_type VARCHAR NOT NULL,
    login_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    logout_at TIMESTAMP WITHOUT TIME ZONE,
    ip_address VARCHAR,
    user_agent VARCHAR,
    status VARCHAR NOT NULL,
    id UUID NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE INDEX ix_user_sessions_id ON user_sessions (id);
CREATE INDEX ix_user_sessions_user_id ON user_sessions (user_id);

CREATE TABLE vms_activity_logs (
    vms_id UUID NOT NULL,
    event_type VARCHAR(50) NOT NULL,
    status VARCHAR(30) NOT NULL,
    details TEXT NOT NULL,
    latency_ms INTEGER,
    timestamp TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    id UUID NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(vms_id) REFERENCES vms_platforms (id) ON DELETE CASCADE
);
CREATE INDEX ix_vms_activity_logs_id ON vms_activity_logs (id);

CREATE TABLE vms_cameras (
    vms_id UUID NOT NULL,
    camera_external_id VARCHAR(100) NOT NULL,
    name VARCHAR(150) NOT NULL,
    stream_url VARCHAR(255),
    snapshot_url_override VARCHAR(255),
    ward VARCHAR(100) NOT NULL,
    latitude FLOAT NOT NULL,
    longitude FLOAT NOT NULL,
    department VARCHAR(100) NOT NULL,
    is_active BOOLEAN NOT NULL,
    last_snapshot_at TIMESTAMP WITHOUT TIME ZONE,
    total_snapshots_captured INTEGER NOT NULL,
    last_detected_hazard VARCHAR(100),
    id UUID NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(vms_id) REFERENCES vms_platforms (id) ON DELETE CASCADE
);
CREATE INDEX ix_vms_cameras_camera_external_id ON vms_cameras (camera_external_id);
CREATE INDEX ix_vms_cameras_id ON vms_cameras (id);

CREATE TABLE agent_tasks (
    case_id UUID NOT NULL,
    agent_type VARCHAR NOT NULL,
    status VARCHAR NOT NULL,
    payload JSONB,
    result_data JSONB,
    id UUID NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(case_id) REFERENCES cases (id)
);
CREATE INDEX ix_agent_tasks_id ON agent_tasks (id);

CREATE TABLE blockchain_ledgers (
    case_id UUID NOT NULL,
    transaction_hash VARCHAR NOT NULL,
    timestamp TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    id UUID NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(case_id) REFERENCES cases (id)
);
CREATE INDEX ix_blockchain_ledgers_id ON blockchain_ledgers (id);
CREATE INDEX ix_blockchain_ledgers_transaction_hash ON blockchain_ledgers (transaction_hash);

CREATE TABLE media_attachments (
    case_id UUID NOT NULL,
    file_url VARCHAR NOT NULL,
    media_type VARCHAR NOT NULL,
    stage VARCHAR NOT NULL,
    id UUID NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(case_id) REFERENCES cases (id)
);
CREATE INDEX ix_media_attachments_id ON media_attachments (id);

CREATE TABLE vms_image_logs (
    vms_id UUID NOT NULL,
    camera_id UUID NOT NULL,
    image_url VARCHAR(255) NOT NULL,
    trigger_type VARCHAR(50) NOT NULL,
    ai_processed BOOLEAN NOT NULL,
    ai_detected_hazard VARCHAR(100),
    ai_severity INTEGER,
    ai_confidence FLOAT,
    ai_details TEXT,
    case_id UUID,
    id UUID NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(vms_id) REFERENCES vms_platforms (id) ON DELETE CASCADE,
    FOREIGN KEY(camera_id) REFERENCES vms_cameras (id) ON DELETE CASCADE,
    FOREIGN KEY(case_id) REFERENCES cases (id) ON DELETE SET NULL
);
CREATE INDEX ix_vms_image_logs_id ON vms_image_logs (id);

-- Supabase: block public API access to the tables. The backend connects as the table owner, so it is not affected.
ALTER TABLE departments ENABLE ROW LEVEL SECURITY;
ALTER TABLE permissions ENABLE ROW LEVEL SECURITY;
ALTER TABLE roles ENABLE ROW LEVEL SECURITY;
ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE vms_platforms ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE cases ENABLE ROW LEVEL SECURITY;
ALTER TABLE citizens ENABLE ROW LEVEL SECURITY;
ALTER TABLE department_workers ENABLE ROW LEVEL SECURITY;
ALTER TABLE employees ENABLE ROW LEVEL SECURITY;
ALTER TABLE notifications ENABLE ROW LEVEL SECURITY;
ALTER TABLE role_permissions ENABLE ROW LEVEL SECURITY;
ALTER TABLE super_admins ENABLE ROW LEVEL SECURITY;
ALTER TABLE user_roles ENABLE ROW LEVEL SECURITY;
ALTER TABLE user_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE vms_activity_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE vms_cameras ENABLE ROW LEVEL SECURITY;
ALTER TABLE agent_tasks ENABLE ROW LEVEL SECURITY;
ALTER TABLE blockchain_ledgers ENABLE ROW LEVEL SECURITY;
ALTER TABLE media_attachments ENABLE ROW LEVEL SECURITY;
ALTER TABLE vms_image_logs ENABLE ROW LEVEL SECURITY;

-- Roles the app expects
INSERT INTO roles (id, name, description, created_at, updated_at) VALUES
    (gen_random_uuid(), 'admin', 'System Administrator', now(), now()),
    (gen_random_uuid(), 'department', 'Department User', now(), now()),
    (gen_random_uuid(), 'citizen', 'Citizen', now(), now());

INSERT INTO permissions (id, name, description, created_at, updated_at) VALUES
    (gen_random_uuid(), 'cases:read_all', 'Read all cases across all departments', now(), now()),
    (gen_random_uuid(), 'cases:read_department', 'Read cases assigned to own department', now(), now()),
    (gen_random_uuid(), 'users:create', 'Create new users', now(), now());

INSERT INTO role_permissions (id, role_id, permission_id, created_at, updated_at)
SELECT gen_random_uuid(), r.id, p.id, now(), now()
FROM roles r JOIN permissions p ON (r.name, p.name) IN
    (('admin', 'cases:read_all'), ('admin', 'users:create'), ('department', 'cases:read_department'));

-- Departments
INSERT INTO departments (id, name, code, description, head_officer_name, contact_email, contact_phone, created_at, updated_at) VALUES
    (gen_random_uuid(), 'Transportation', 'TRANS', 'Road maintenance, pothole patching, traffic signals, sidewalks, and pedestrian safety.', 'Arun Verma', 'dept.transport@civic.gov', '+91 80 2297 5001', now(), now()),
    (gen_random_uuid(), 'Sanitation', 'SAN', 'Solid waste management, garbage clearance, dumpster sanitization, and recycling logistics.', 'Kavita Rao', 'dept.sanitation@civic.gov', '+91 80 2297 5002', now(), now()),
    (gen_random_uuid(), 'Water Supply', 'WATER', 'Drinking water pipelines, drainage leaks, sewer lines, water pressure, and billing grievances.', 'Siddharth Joshi', 'dept.water@civic.gov', '+91 80 2297 5003', now(), now()),
    (gen_random_uuid(), 'Public Works', 'PWD', 'Civic construction, flyover joints, storm drains, foot overbridges, and municipal building repairs.', 'R. C. Hegde', 'dept.pwd@civic.gov', '+91 80 2297 5004', now(), now()),
    (gen_random_uuid(), 'Electrical & Power', 'ELEC', 'Streetlight outages, dangling high-voltage lines, transformer maintenance, and municipal grid power.', 'N. S. Murthy', 'dept.electrical@civic.gov', '+91 80 2297 5005', now(), now()),
    (gen_random_uuid(), 'Public Health', 'HEALTH', 'Pest & mosquito abatement, public hygiene audits, commercial food outlet sanitation, and vaccination.', 'Dr. Ananya Sen', 'dept.health@civic.gov', '+91 80 2297 5006', now(), now()),
    (gen_random_uuid(), 'Fire Department', 'FIRE', 'Emergency fire suppression, combustion rescue operations, smoke abatement, and hazardous fire prevention.', 'Vikram Rathore', 'dept.fire@civic.gov', '+91 80 2297 5007', now(), now());

-- Tells Alembic that this database is already at the latest migration
CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL PRIMARY KEY);
ALTER TABLE alembic_version ENABLE ROW LEVEL SECURITY;
INSERT INTO alembic_version VALUES ('aafb940ac51c');

COMMIT;
