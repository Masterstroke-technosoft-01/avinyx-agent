from sqlalchemy import Column, String, Boolean, ForeignKey, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from app.models.base import BaseModel


class DepartmentNotificationEmail(BaseModel):
    """An address that receives case alert emails for a department (a department inbox, not a worker login)."""
    __tablename__ = "department_notification_emails"
    __table_args__ = (UniqueConstraint("department_name", "email", name="uq_dept_notification_email"),)

    department_name = Column(String, nullable=False, index=True)  # one of app.core.departments.DEPARTMENTS
    email = Column(String, nullable=False)
    contact_name = Column(String, nullable=True)  # e.g. "Executive Engineer, Ward 5"
    is_active = Column(Boolean, default=True, nullable=False)

class Notification(BaseModel):
    __tablename__ = "notifications"
    
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    message = Column(String, nullable=False)
    is_read = Column(Boolean, default=False)
