from fastapi import APIRouter, Depends, HTTPException, status, Request
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
from sqlalchemy import func
from datetime import datetime
from typing import List, Optional
from uuid import UUID

from app.core.database import get_db
from app.core.security import get_password_hash, verify_password, create_access_token, create_refresh_token
from app.models.users import User, Role, Citizen, DepartmentWorker, SuperAdmin, UserSession
from app.models.departments import Department
from app.schemas.users import (
    UserCreate,
    UserResponse,
    CitizenRegister,
    CitizenResponse,
    WorkerRegister,
    WorkerResponse,
    SuperAdminRegister,
    SuperAdminResponse,
    UserSessionResponse,
)
from app.schemas.tokens import Token
from app.api.deps import get_current_user

router = APIRouter()

# ==============================================================================
# API 1: Citizen Registration (Saved directly to `citizens` table)
# ==============================================================================
@router.post("/register/citizen", response_model=CitizenResponse, name="1. Register Citizen")
def register_citizen(citizen_in: CitizenRegister, db: Session = Depends(get_db)):
    """
    Register a new Citizen.
    Stores account credentials in `users` and creates a dedicated profile in the `citizens` table.
    """
    normalized_email = citizen_in.email.lower().strip()
    existing_user = db.query(User).filter(func.lower(User.email) == normalized_email).first()
    if existing_user:
        raise HTTPException(
            status_code=400,
            detail="A citizen with this email already exists."
        )

    # 1. Core Auth User
    user = User(
        email=normalized_email,
        phone_number=citizen_in.phone_number,
        hashed_password=get_password_hash(citizen_in.password),
        user_type="citizen",
        is_active=True
    )
    role_citizen = db.query(Role).filter_by(name="citizen").first()
    if role_citizen:
        user.roles.append(role_citizen)
    db.add(user)
    db.flush()

    # 2. Dedicated Citizen Profile Table
    citizen_profile = Citizen(
        user_id=user.id,
        full_name=citizen_in.full_name,
        phone_number=citizen_in.phone_number,
        ward=citizen_in.ward,
        address=citizen_in.address,
        total_complaints_filed=0
    )
    db.add(citizen_profile)
    db.commit()
    db.refresh(citizen_profile)
    return citizen_profile


# ==============================================================================
# API 2: Department Worker Registration (Saved to `department_workers` table)
# ==============================================================================
@router.post("/register/worker", response_model=WorkerResponse, name="2. Register Department Worker")
def register_worker(worker_in: WorkerRegister, db: Session = Depends(get_db)):
    """
    Register a Department Worker / Staff member.
    Validates the municipal department and creates a dedicated profile in the `department_workers` table.
    """
    normalized_email = worker_in.email.lower().strip()
    existing_user = db.query(User).filter(func.lower(User.email) == normalized_email).first()
    if existing_user:
        raise HTTPException(
            status_code=400,
            detail="An employee with this email already exists."
        )

    dept = db.query(Department).filter(
        func.lower(Department.name) == worker_in.department_name.lower().strip()
    ).first()
    if not dept:
        raise HTTPException(
            status_code=404,
            detail=f"Department '{worker_in.department_name}' not found. Please choose an existing department."
        )

    # Check unique employee code
    existing_code = db.query(DepartmentWorker).filter_by(employee_code=worker_in.employee_code).first()
    if existing_code:
        raise HTTPException(
            status_code=400,
            detail=f"Employee code '{worker_in.employee_code}' is already registered."
        )

    # 1. Core Auth User
    user = User(
        email=normalized_email,
        phone_number=worker_in.phone_number,
        hashed_password=get_password_hash(worker_in.password),
        user_type="department_worker",
        department_name=dept.name,
        is_active=True
    )
    role_dept = db.query(Role).filter_by(name="department").first()
    if role_dept:
        user.roles.append(role_dept)
    db.add(user)
    db.flush()

    # 2. Dedicated Department Worker Table
    worker_profile = DepartmentWorker(
        user_id=user.id,
        department_id=dept.id,
        employee_code=worker_in.employee_code,
        full_name=worker_in.full_name,
        phone_number=worker_in.phone_number,
        designation=worker_in.designation,
        status="active",
        active_cases_count=0
    )
    db.add(worker_profile)
    db.commit()
    db.refresh(worker_profile)
    return worker_profile


# ==============================================================================
# API 3: Super Admin Registration (Saved to `super_admins` table)
# ==============================================================================
@router.post("/register/superadmin", response_model=SuperAdminResponse, name="3. Register Super Admin")
def register_superadmin(admin_in: SuperAdminRegister, db: Session = Depends(get_db)):
    """
    Register a Super Administrator.
    Requires an administrator secret verification key and creates a profile in the `super_admins` table.
    """
    # Security verification
    VALID_ADMIN_KEY = "CIVIC_ADMIN_2026"
    if admin_in.admin_secret_key != VALID_ADMIN_KEY:
        raise HTTPException(
            status_code=403,
            detail="Invalid admin_secret_key. Super Admin registration requires valid administrative authority."
        )

    normalized_email = admin_in.email.lower().strip()
    existing_user = db.query(User).filter(func.lower(User.email) == normalized_email).first()
    if existing_user:
        raise HTTPException(
            status_code=400,
            detail="An administrator with this email already exists."
        )

    existing_code = db.query(SuperAdmin).filter_by(admin_code=admin_in.admin_code).first()
    if existing_code:
        raise HTTPException(
            status_code=400,
            detail=f"Admin code '{admin_in.admin_code}' is already assigned."
        )

    # 1. Core Auth User
    user = User(
        email=normalized_email,
        phone_number=admin_in.phone_number,
        hashed_password=get_password_hash(admin_in.password),
        user_type="super_admin",
        is_active=True
    )
    role_admin = db.query(Role).filter_by(name="admin").first()
    if role_admin:
        user.roles.append(role_admin)
    db.add(user)
    db.flush()

    # 2. Dedicated Super Admin Table
    admin_profile = SuperAdmin(
        user_id=user.id,
        admin_code=admin_in.admin_code,
        full_name=admin_in.full_name,
        designation=admin_in.designation or "Municipal Administrator",
        security_level="full_access",
        can_manage_departments=True,
        can_broadcast_alerts=True
    )
    db.add(admin_profile)
    db.commit()
    db.refresh(admin_profile)
    return admin_profile


# ==============================================================================
# Legacy Registration (Hidden from Swagger schema, kept for script compatibility)
# ==============================================================================
@router.post("/register", response_model=UserResponse, include_in_schema=False)
def register_user(user_in: UserCreate, db: Session = Depends(get_db)):
    """Legacy backward-compatible registration."""
    normalized_email = user_in.email.lower().strip()
    user = db.query(User).filter(func.lower(User.email) == normalized_email).first()
    if user:
        raise HTTPException(status_code=400, detail="A user with this email already exists.")

    new_user = User(
        email=normalized_email,
        phone_number=user_in.phone_number,
        hashed_password=get_password_hash(user_in.password),
        user_type="citizen",
        is_active=True
    )
    role_citizen = db.query(Role).filter_by(name="citizen").first()
    if role_citizen:
        new_user.roles.append(role_citizen)
    db.add(new_user)
    db.flush()

    citizen_profile = Citizen(
        user_id=new_user.id,
        full_name=normalized_email.split("@")[0].capitalize(),
        phone_number=user_in.phone_number,
        total_complaints_filed=0
    )
    db.add(citizen_profile)
    db.commit()
    db.refresh(new_user)
    return new_user


# ==============================================================================
# 4. Login (Logs Session into `user_sessions` Table)
# ==============================================================================
@router.post("/login", response_model=Token, name="Login (Records Session)")
def login(
    request: Request,
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db)
):
    """
    OAuth2 compatible token login. Validates credentials, issues JWT tokens,
    and logs the login session into the `user_sessions` table.
    """
    normalized_username = form_data.username.lower().strip()
    user = db.query(User).filter(func.lower(User.email) == normalized_username).first()
    if not user or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(status_code=400, detail="Incorrect email or password")
    if not user.is_active:
        raise HTTPException(status_code=400, detail="Inactive user")

    # Record Session in `user_sessions`
    ip_addr = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")
    session_log = UserSession(
        user_id=user.id,
        email=user.email,
        user_type=user.user_type or "citizen",
        login_at=datetime.utcnow(),
        ip_address=ip_addr,
        user_agent=user_agent,
        status="active"
    )
    db.add(session_log)
    db.commit()

    return {
        "access_token": create_access_token(user.id),
        "refresh_token": create_refresh_token(user.id),
        "token_type": "bearer"
    }


# ==============================================================================
# 5. Logout (Updates `logout_at` in `user_sessions` Table)
# ==============================================================================
@router.post("/logout", name="Logout (Closes Session)")
def logout(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Logs out the current user, updates their latest active session in `user_sessions`
    with `logout_at` timestamp, and sets status to 'logged_out'.
    """
    active_session = db.query(UserSession).filter(
        UserSession.user_id == current_user.id,
        UserSession.status == "active"
    ).order_by(UserSession.login_at.desc()).first()

    if active_session:
        active_session.logout_at = datetime.utcnow()
        active_session.status = "logged_out"
        db.commit()

    return {
        "message": "Logged out successfully",
        "email": current_user.email,
        "logged_out_at": datetime.utcnow()
    }


# ==============================================================================
# 6. Session History (From `user_sessions` Table)
# ==============================================================================
@router.get("/sessions", response_model=List[UserSessionResponse], name="List Login Sessions")
def list_sessions(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Retrieve login/logout audit history from `user_sessions`.
    Super admins see all user sessions; regular users see their own.
    """
    is_admin = any(r.name == "admin" for r in current_user.roles) or current_user.user_type == "super_admin"
    if is_admin:
        sessions = db.query(UserSession).order_by(UserSession.login_at.desc()).limit(100).all()
    else:
        sessions = db.query(UserSession).filter(
            UserSession.user_id == current_user.id
        ).order_by(UserSession.login_at.desc()).all()
    return sessions


# ==============================================================================
# 7. List Dedicated Profiles
# ==============================================================================
@router.get("/citizens", response_model=List[CitizenResponse], name="List Citizens")
def list_citizens(db: Session = Depends(get_db)):
    """List all registered citizen profiles."""
    return db.query(Citizen).all()


@router.get("/workers", response_model=List[WorkerResponse], name="List Department Workers")
def list_workers(department_name: Optional[str] = None, db: Session = Depends(get_db)):
    """List all department workers, optionally filtered by municipal department."""
    from sqlalchemy.orm import joinedload

    query = db.query(DepartmentWorker).options(
        joinedload(DepartmentWorker.user),
        joinedload(DepartmentWorker.department),
    )
    if department_name:
        dept = db.query(Department).filter(
            func.lower(Department.name) == department_name.lower().strip()
        ).first()
        if not dept:
            return []
        query = query.filter(DepartmentWorker.department_id == dept.id)
    return query.order_by(DepartmentWorker.created_at.desc()).all()


@router.get("/me", response_model=UserResponse)
def read_users_me(current_user: User = Depends(get_current_user)):
    """Get current user profile."""
    return current_user
