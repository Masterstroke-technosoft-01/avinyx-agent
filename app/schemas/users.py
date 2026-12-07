from pydantic import BaseModel, EmailStr
from uuid import UUID
from datetime import datetime
from typing import Optional, List

# --- Base & User Account Schemas ---
class UserBase(BaseModel):
    email: EmailStr
    phone_number: Optional[str] = None

class UserCreate(UserBase):
    password: str

class UserResponse(UserBase):
    id: UUID
    is_active: bool
    user_type: str = "citizen"
    department_name: Optional[str] = None
    created_at: datetime
    notification_preference: Optional[str] = "email"

    class Config:
        from_attributes = True

# --- 1. Citizen Schemas ---
class CitizenRegister(BaseModel):
    email: EmailStr
    password: str
    full_name: str
    phone_number: Optional[str] = None
    ward: Optional[str] = None
    address: Optional[str] = None

class CitizenResponse(BaseModel):
    id: UUID
    user_id: UUID
    full_name: str
    phone_number: Optional[str] = None
    ward: Optional[str] = None
    address: Optional[str] = None
    total_complaints_filed: int = 0
    created_at: datetime

    class Config:
        from_attributes = True

# --- 2. Department Worker Schemas ---
class WorkerRegister(BaseModel):
    email: EmailStr
    password: str
    full_name: str
    department_name: str  # e.g. "Roads & Infrastructure", "Solid Waste & Sanitation", "Water Supply"
    employee_code: str    # e.g. "TRANS-101"
    designation: str      # e.g. "Road Surface Inspector"
    phone_number: Optional[str] = None

class WorkerResponse(BaseModel):
    id: UUID
    user_id: UUID
    department_id: UUID
    employee_code: str
    full_name: str
    email: Optional[EmailStr] = None
    department_name: Optional[str] = None
    phone_number: Optional[str] = None
    designation: str
    status: str
    active_cases_count: int
    created_at: datetime

    class Config:
        from_attributes = True

# --- 3. Super Admin Schemas ---
class SuperAdminRegister(BaseModel):
    email: EmailStr
    password: str
    full_name: str
    admin_code: str       # e.g. "ADM-101"
    designation: Optional[str] = "Municipal Administrator"
    phone_number: Optional[str] = None
    admin_secret_key: Optional[str] = "CIVIC_ADMIN_2026"

class SuperAdminResponse(BaseModel):
    id: UUID
    user_id: UUID
    admin_code: str
    full_name: str
    designation: str
    security_level: str
    can_manage_departments: bool
    can_broadcast_alerts: bool
    created_at: datetime

    class Config:
        from_attributes = True

# --- 4. Login & Logout Activity / Session Schemas ---
class UserSessionResponse(BaseModel):
    id: UUID
    user_id: UUID
    email: str
    user_type: str
    login_at: datetime
    logout_at: Optional[datetime] = None
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
    status: str

    class Config:
        from_attributes = True
