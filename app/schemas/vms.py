from pydantic import BaseModel
from typing import Optional, List
from uuid import UUID
from datetime import datetime

class VMSCameraBase(BaseModel):
    camera_external_id: str
    name: str
    stream_url: Optional[str] = None
    snapshot_url_override: Optional[str] = None
    ward: str = "Ward 07 - Shivajinagar / FC Road"
    latitude: float = 18.5204
    longitude: float = 73.8567
    department: str = "Roads & Infrastructure"
    is_active: bool = True

class VMSCameraCreate(VMSCameraBase):
    pass

class VMSCameraResponse(VMSCameraBase):
    id: UUID
    vms_id: UUID
    last_snapshot_at: Optional[datetime] = None
    total_snapshots_captured: int = 0
    last_detected_hazard: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class VMSPlatformBase(BaseModel):
    name: str
    provider_type: str  # generic_rest, milestone, genetec, hikcentral, dahua, axis, webhook
    base_url: str
    auth_type: str = "api_key"  # api_key, bearer_token, basic_auth, oauth2
    api_key_or_token: Optional[str] = None
    username: Optional[str] = None
    password_or_secret: Optional[str] = None
    snapshot_path_template: str = "/cameras/{camera_id}/snapshot"
    poll_interval_minutes: int = 15
    auto_ai_scan: bool = True
    is_active: bool = True

class VMSPlatformCreate(VMSPlatformBase):
    pass

class VMSPlatformUpdate(BaseModel):
    name: Optional[str] = None
    provider_type: Optional[str] = None
    base_url: Optional[str] = None
    auth_type: Optional[str] = None
    api_key_or_token: Optional[str] = None
    username: Optional[str] = None
    password_or_secret: Optional[str] = None
    snapshot_path_template: Optional[str] = None
    poll_interval_minutes: Optional[int] = None
    auto_ai_scan: Optional[bool] = None
    is_active: Optional[bool] = None

class VMSPlatformResponse(VMSPlatformBase):
    id: UUID
    status: str
    last_synced_at: Optional[datetime] = None
    last_error_message: Optional[str] = None
    last_ping_latency_ms: Optional[int] = None
    webhook_secret: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    cameras: List[VMSCameraResponse] = []

    class Config:
        from_attributes = True


class VMSActivityLogResponse(BaseModel):
    id: UUID
    vms_id: UUID
    event_type: str
    status: str
    details: str
    latency_ms: Optional[int] = None
    timestamp: datetime

    class Config:
        from_attributes = True


class VMSImageLogResponse(BaseModel):
    id: UUID
    vms_id: UUID
    camera_id: UUID
    image_url: str
    trigger_type: str
    ai_processed: bool
    ai_detected_hazard: Optional[str] = None
    ai_severity: Optional[int] = None
    ai_confidence: Optional[float] = None
    ai_details: Optional[str] = None
    case_id: Optional[UUID] = None
    created_at: datetime

    class Config:
        from_attributes = True


class VMSTestResponse(BaseModel):
    success: bool
    latency_ms: int
    message: str
    discovered_cameras: int = 0


class VMSStatsResponse(BaseModel):
    total_platforms: int
    active_platforms: int
    total_cameras: int
    total_images_ingested: int
    failed_requests: int
    ai_cases_filed: int
