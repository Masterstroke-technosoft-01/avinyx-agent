from sqlalchemy import Column, String, Boolean, ForeignKey, Integer, DateTime
from sqlalchemy.orm import relationship
from sqlalchemy.dialects.postgresql import UUID
from datetime import datetime
from app.models.base import BaseModel

class User(BaseModel):
    __tablename__ = "users"

    email = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    is_active = Column(Boolean, default=True)
    user_type = Column(String, default="citizen", nullable=False)  # "citizen", "department_worker", "super_admin"
    department_name = Column(String, nullable=True)
    phone_number = Column(String, nullable=True)
    notification_preference = Column(String, default="email")

    roles = relationship("Role", secondary="user_roles", back_populates="users")

    # Specific Profiles
    citizen_profile = relationship("Citizen", back_populates="user", uselist=False, cascade="all, delete-orphan")
    worker_profile = relationship("DepartmentWorker", back_populates="user", uselist=False, cascade="all, delete-orphan")
    super_admin_profile = relationship("SuperAdmin", back_populates="user", uselist=False, cascade="all, delete-orphan")
    sessions = relationship("UserSession", back_populates="user", cascade="all, delete-orphan")


class Citizen(BaseModel):
    __tablename__ = "citizens"

    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    full_name = Column(String, nullable=False)
    phone_number = Column(String, nullable=True)
    ward = Column(String, nullable=True)
    address = Column(String, nullable=True)
    total_complaints_filed = Column(Integer, default=0, nullable=False)

    user = relationship("User", back_populates="citizen_profile")


class DepartmentWorker(BaseModel):
    __tablename__ = "department_workers"

    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    department_id = Column(UUID(as_uuid=True), ForeignKey("departments.id", ondelete="CASCADE"), nullable=False)
    employee_code = Column(String, unique=True, index=True, nullable=False)
    full_name = Column(String, nullable=False)
    phone_number = Column(String, nullable=True)
    designation = Column(String, nullable=False)
    status = Column(String, default="active", nullable=False)  # "active", "on-duty", "off-duty"
    active_cases_count = Column(Integer, default=0, nullable=False)

    user = relationship("User", back_populates="worker_profile")
    department = relationship("Department", backref="workers")

    @property
    def email(self):
        return self.user.email if self.user else None

    @property
    def department_name(self):
        return self.department.name if self.department else None


class SuperAdmin(BaseModel):
    __tablename__ = "super_admins"

    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    admin_code = Column(String, unique=True, index=True, nullable=False)
    full_name = Column(String, nullable=False)
    designation = Column(String, default="Municipal Commissioner", nullable=False)
    security_level = Column(String, default="full_access", nullable=False)
    can_manage_departments = Column(Boolean, default=True, nullable=False)
    can_broadcast_alerts = Column(Boolean, default=True, nullable=False)

    user = relationship("User", back_populates="super_admin_profile")


class UserSession(BaseModel):
    __tablename__ = "user_sessions"

    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    email = Column(String, nullable=False)
    user_type = Column(String, nullable=False)  # "citizen", "department_worker", "super_admin"
    login_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    logout_at = Column(DateTime, nullable=True)
    ip_address = Column(String, nullable=True)
    user_agent = Column(String, nullable=True)
    status = Column(String, default="active", nullable=False)  # "active", "logged_out", "expired"

    user = relationship("User", back_populates="sessions")


class Role(BaseModel):
    __tablename__ = "roles"

    name = Column(String, unique=True, index=True, nullable=False)
    description = Column(String)

    users = relationship("User", secondary="user_roles", back_populates="roles")
    permissions = relationship("Permission", secondary="role_permissions", back_populates="roles")


class Permission(BaseModel):
    __tablename__ = "permissions"

    name = Column(String, unique=True, index=True, nullable=False)
    description = Column(String)

    roles = relationship("Role", secondary="role_permissions", back_populates="permissions")


class UserRole(BaseModel):
    __tablename__ = "user_roles"

    user_id = Column(ForeignKey("users.id"), primary_key=True)
    role_id = Column(ForeignKey("roles.id"), primary_key=True)


class RolePermission(BaseModel):
    __tablename__ = "role_permissions"

    role_id = Column(ForeignKey("roles.id"), primary_key=True)
    permission_id = Column(ForeignKey("permissions.id"), primary_key=True)
