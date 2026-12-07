from sqlalchemy import Column, String, Integer, ForeignKey, Text
from sqlalchemy.orm import relationship
from sqlalchemy.dialects.postgresql import UUID
from app.models.base import BaseModel

class Department(BaseModel):
    __tablename__ = "departments"

    name = Column(String, unique=True, index=True, nullable=False)
    code = Column(String, unique=True, index=True, nullable=False)
    description = Column(Text, nullable=True)
    head_officer_name = Column(String, nullable=True)
    contact_email = Column(String, nullable=True)
    contact_phone = Column(String, nullable=True)

    employees = relationship("Employee", back_populates="department", cascade="all, delete-orphan")


class Employee(BaseModel):
    __tablename__ = "employees"

    name = Column(String, nullable=False)
    email = Column(String, unique=True, index=True, nullable=False)
    phone = Column(String, nullable=False)
    designation = Column(String, nullable=False)
    status = Column(String, default="active", nullable=False)
    assigned_cases_count = Column(Integer, default=0, nullable=False)

    department_id = Column(UUID(as_uuid=True), ForeignKey("departments.id", ondelete="CASCADE"), nullable=False)
    department = relationship("Department", back_populates="employees")
