from app.models.base import Base, BaseModel
from app.models.users import (
    User,
    Role,
    Permission,
    UserRole,
    RolePermission,
    Citizen,
    DepartmentWorker,
    SuperAdmin,
    UserSession,
)
from app.models.departments import Department, Employee
from app.models.cases import Case, MediaAttachment
from app.models.agents import AgentTask
from app.models.audit import AuditLog, BlockchainLedger
from app.models.notifications import Notification, DepartmentNotificationEmail
from app.models.vms import VMSPlatform, VMSCamera, VMSImageLog, VMSActivityLog

# This ensures all models are imported and registered with the Base metadata.
