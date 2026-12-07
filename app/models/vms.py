import uuid
from datetime import datetime
from sqlalchemy import Column, String, Boolean, Integer, Float, ForeignKey, DateTime, Text
from sqlalchemy.orm import relationship
from sqlalchemy.dialects.postgresql import UUID
from app.models.base import BaseModel

class VMSPlatform(BaseModel):
    """
    Third-party Video Management System (VMS) Platform Configuration.
    Supports Milestone, Genetec, HikCentral, Dahua DSS, Axis, and Generic REST APIs.
    """
    __tablename__ = "vms_platforms"

    name = Column(String(120), nullable=False)
    provider_type = Column(String(50), nullable=False)  # milestone, genetec, hikcentral, dahua, axis, generic_rest, webhook
    base_url = Column(String(255), nullable=False)
    auth_type = Column(String(30), default="api_key", nullable=False)  # api_key, bearer_token, basic_auth, oauth2
    
    # Credentials (Stored encrypted or masked)
    api_key_or_token = Column(Text, nullable=True)
    username = Column(String(100), nullable=True)
    password_or_secret = Column(Text, nullable=True)
    oauth_token_url = Column(String(255), nullable=True)
    
    # Endpoints & Polling
    snapshot_path_template = Column(String(255), default="/cameras/{camera_id}/snapshot", nullable=False)
    poll_interval_minutes = Column(Integer, default=15, nullable=False)  # 0 = Manual / Webhook only
    auto_ai_scan = Column(Boolean, default=True, nullable=False)  # Auto trigger YOLOv8 AI Vision
    
    # State & Health
    is_active = Column(Boolean, default=True, nullable=False)
    status = Column(String(30), default="connected", nullable=False)  # connected, disconnected, error
    last_synced_at = Column(DateTime, nullable=True)
    last_error_message = Column(Text, nullable=True)
    last_ping_latency_ms = Column(Integer, default=45, nullable=True)
    webhook_secret = Column(String(100), default=lambda: str(uuid.uuid4()), nullable=True)

    # Relationships
    cameras = relationship("VMSCamera", back_populates="platform", cascade="all, delete-orphan")
    activity_logs = relationship("VMSActivityLog", back_populates="platform", cascade="all, delete-orphan")
    image_logs = relationship("VMSImageLog", back_populates="platform", cascade="all, delete-orphan")


class VMSCamera(BaseModel):
    """
    Individual CCTV / Surveillance Camera mapped to Municipal Ward & Department.
    """
    __tablename__ = "vms_cameras"

    vms_id = Column(UUID(as_uuid=True), ForeignKey("vms_platforms.id", ondelete="CASCADE"), nullable=False)
    camera_external_id = Column(String(100), nullable=False, index=True)  # e.g., CAM-SWARGATE-01
    name = Column(String(150), nullable=False)  # e.g., Swargate Junction North CCTV
    stream_url = Column(String(255), nullable=True)  # RTSP/HLS stream URL
    snapshot_url_override = Column(String(255), nullable=True)  # Optional direct image endpoint
    
    # Municipal Jurisdiction Mapping
    ward = Column(String(100), nullable=False, default="Ward 07 - Shivajinagar / FC Road")
    latitude = Column(Float, nullable=False, default=18.5204)
    longitude = Column(Float, nullable=False, default=73.8567)
    department = Column(String(100), nullable=False, default="Roads & Infrastructure")  # Roads & Infrastructure, Solid Waste & Sanitation, Water Supply, etc.
    
    # Operational Telemetry
    is_active = Column(Boolean, default=True, nullable=False)
    last_snapshot_at = Column(DateTime, nullable=True)
    total_snapshots_captured = Column(Integer, default=0, nullable=False)
    last_detected_hazard = Column(String(100), nullable=True)

    # Relationships
    platform = relationship("VMSPlatform", back_populates="cameras")
    image_logs = relationship("VMSImageLog", back_populates="camera", cascade="all, delete-orphan")


class VMSImageLog(BaseModel):
    """
    Audit record of camera snapshots retrieved from VMS or pushed via webhooks.
    Links directly to AI hazard analysis and generated civic cases.
    """
    __tablename__ = "vms_image_logs"

    vms_id = Column(UUID(as_uuid=True), ForeignKey("vms_platforms.id", ondelete="CASCADE"), nullable=False)
    camera_id = Column(UUID(as_uuid=True), ForeignKey("vms_cameras.id", ondelete="CASCADE"), nullable=False)
    
    image_url = Column(String(255), nullable=False)
    trigger_type = Column(String(50), default="manual_pull", nullable=False)  # manual_pull, scheduled_poll, webhook
    
    # AI Inspection Findings
    ai_processed = Column(Boolean, default=False, nullable=False)
    ai_detected_hazard = Column(String(100), nullable=True)  # e.g. pothole_cavity_detected, waste_overflow
    ai_severity = Column(Integer, nullable=True)  # 1-10
    ai_confidence = Column(Float, nullable=True)  # 0.0 - 1.0
    ai_details = Column(Text, nullable=True)
    
    # Associated Civic Grievance Ticket (if hazard was confirmed)
    case_id = Column(UUID(as_uuid=True), ForeignKey("cases.id", ondelete="SET NULL"), nullable=True)

    # Relationships
    platform = relationship("VMSPlatform", back_populates="image_logs")
    camera = relationship("VMSCamera", back_populates="image_logs")


class VMSActivityLog(BaseModel):
    """
    Audit ledger of all VMS integration handshakes, health checks, webhooks, and errors.
    """
    __tablename__ = "vms_activity_logs"

    vms_id = Column(UUID(as_uuid=True), ForeignKey("vms_platforms.id", ondelete="CASCADE"), nullable=False)
    event_type = Column(String(50), nullable=False)  # health_check, snapshot_pull, webhook_received, camera_sync, auth_error
    status = Column(String(30), default="success", nullable=False)  # success, failure, warning
    details = Column(Text, nullable=False)
    latency_ms = Column(Integer, default=0, nullable=True)
    timestamp = Column(DateTime, default=datetime.utcnow, nullable=False)

    # Relationships
    platform = relationship("VMSPlatform", back_populates="activity_logs")
