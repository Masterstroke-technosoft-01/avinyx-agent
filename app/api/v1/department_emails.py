"""Department notification emails: register the inboxes that receive case alert emails for each department.
Super admin only. Case alerts (cases.py / agent_tasks.py) are sent to the active addresses registered here."""
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.departments import DEPARTMENTS, normalize_department
from app.models.notifications import DepartmentNotificationEmail
from app.models.users import User

router = APIRouter()


def require_super_admin(current_user: User = Depends(get_current_user)) -> User:
    if (current_user.user_type or "") != "super_admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only a super admin can manage department emails.")
    return current_user


class DepartmentEmailCreate(BaseModel):
    department_name: str
    email: EmailStr
    contact_name: Optional[str] = None


class DepartmentEmailUpdate(BaseModel):
    is_active: Optional[bool] = None
    contact_name: Optional[str] = None


class DepartmentEmailOut(BaseModel):
    id: UUID
    department_name: str
    email: str
    contact_name: Optional[str] = None
    is_active: bool

    class Config:
        from_attributes = True


@router.get("/departments", name="Departments that can receive case emails")
def list_departments(_: User = Depends(require_super_admin)):
    return [{"name": n, "handles": h} for n, h in DEPARTMENTS.items()]


@router.get("", response_model=List[DepartmentEmailOut], name="List department notification emails")
def list_emails(db: Session = Depends(get_db), _: User = Depends(require_super_admin)):
    return db.query(DepartmentNotificationEmail).order_by(
        DepartmentNotificationEmail.department_name, DepartmentNotificationEmail.created_at).all()


@router.post("", response_model=DepartmentEmailOut, status_code=201, name="Register a department notification email")
def register_email(body: DepartmentEmailCreate, db: Session = Depends(get_db), _: User = Depends(require_super_admin)):
    dept = normalize_department(body.department_name)
    if not dept:
        raise HTTPException(status_code=400, detail=f"Unknown department '{body.department_name}'.")
    email = str(body.email).strip().lower()
    exists = db.query(DepartmentNotificationEmail).filter_by(department_name=dept, email=email).first()
    if exists:
        raise HTTPException(status_code=400, detail=f"{email} is already registered for {dept}.")
    row = DepartmentNotificationEmail(department_name=dept, email=email,
                                      contact_name=(body.contact_name or "").strip() or None, is_active=True)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@router.patch("/{email_id}", response_model=DepartmentEmailOut, name="Turn a department email on/off or rename the contact")
def update_email(email_id: UUID, body: DepartmentEmailUpdate, db: Session = Depends(get_db), _: User = Depends(require_super_admin)):
    row = db.query(DepartmentNotificationEmail).filter_by(id=email_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Department email not found.")
    if body.is_active is not None:
        row.is_active = body.is_active
    if body.contact_name is not None:
        row.contact_name = body.contact_name.strip() or None
    db.commit()
    db.refresh(row)
    return row


@router.delete("/{email_id}", status_code=204, name="Remove a department notification email")
def delete_email(email_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_super_admin)):
    row = db.query(DepartmentNotificationEmail).filter_by(id=email_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Department email not found.")
    db.delete(row)
    db.commit()


@router.post("/{email_id}/test", name="Send a test email to a department address")
def test_email(email_id: UUID, db: Session = Depends(get_db), _: User = Depends(require_super_admin)):
    from app.services.email import send_test_department_email
    row = db.query(DepartmentNotificationEmail).filter_by(id=email_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Department email not found.")
    ok, err = send_test_department_email(row.email, row.department_name)
    if not ok:
        raise HTTPException(status_code=502, detail=err)
    return {"sent": True, "email": row.email}
