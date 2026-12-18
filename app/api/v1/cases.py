import os
import shutil
import tempfile
import math
import time
import threading
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, Request, BackgroundTasks
from starlette.concurrency import run_in_threadpool
from typing import Optional, Dict, Any, Tuple
import json
# pyrefly: ignore [missing-import]
from sqlalchemy import func
from sqlalchemy.orm import Session, selectinload
from typing import List
from uuid import UUID

from app.core.database import get_db
from app.core.logging import logger
from app.models.cases import Case, MediaAttachment
from app.models.users import User
from app.schemas.cases import CaseCreate, CaseResponse, MediaResponse
from app.api.deps import get_current_user, RequirePermissions
from app.core.rate_limit import limit_batch_scan, limit_case_filing

router = APIRouter()
UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)

_FEED_LOCK = threading.Lock()
_FEED_CACHE = {"ts": 0.0, "data": None}


def _invalidate_public_feed_cache():
    with _FEED_LOCK:
        _FEED_CACHE["ts"] = 0.0
        _FEED_CACHE["data"] = None

def haversine(lat1, lon1, lat2, lon2):
    R = 6371000 # radius of earth in meters
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)
    a = math.sin(delta_phi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2.0) ** 2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c


MAX_UPLOAD_BYTES = 9 * 1024 * 1024  # 9 MB photos; the frontend enforces the same limit
MAX_VIDEO_UPLOAD_BYTES = None  # videos: no size limit (60 frames per minute analysed, streamed from disk)
ANALYSIS_FAILED_DETAIL = "Not able to analyze the image. Please try again."


def _save_upload_with_limit(upload: UploadFile, dest: str, limit: Optional[int] = MAX_UPLOAD_BYTES) -> None:
    """Stream an upload to disk, rejecting it (and removing the partial file) once it passes `limit`."""
    size = 0
    try:
        with open(dest, "wb") as out:
            while True:
                chunk = upload.file.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if limit is not None and size > limit:
                    mb = limit // (1024 * 1024)
                    raise HTTPException(
                        status_code=413,
                        detail=f"\"{upload.filename}\" is larger than {mb} MB. Files must be {mb} MB or smaller.",
                    )
                out.write(chunk)
    except HTTPException:
        try:
            os.remove(dest)
        except OSError:
            pass
        raise


def _is_unreadable_media(vision_res: Optional[Dict[str, Any]]) -> bool:
    return bool(vision_res) and "missing_or_corrupt_file" in (vision_res.get("tags") or [])

def _derive_media_only_summary(
    vision_res: Dict[str, Any],
    default_title: str,
    default_description: str,
) -> Tuple[str, str, bool, bool]:
    """Derive human-readable hazard alert title, narrative, compound flag, and safe flag."""
    v_tags = vision_res.get("tags", [])
    v_intent = vision_res.get("intent", "no_civic_hazard_detected")
    v_conf = vision_res.get("confidence", 0.0)
    v_desc = vision_res.get("description", "")

    has_flooding = any(t in v_tags for t in ["street_flooding", "waterlogging_risk", "drainage_waterlogging"])
    has_garbage = any(t in v_tags for t in ["garbage_litter", "waste_overflow", "sanitation_waste_overflow"])
    has_electric = any(t in v_tags for t in ["live_wire_hazard", "electrical_sparking_detected"])
    has_pipe_burst = any(t in v_tags for t in ["pipeline_burst", "water_geyser_hazard"])
    has_manhole = "open_manhole_hazard" in v_tags
    has_pothole = any(t in v_tags for t in ["pothole_cavity_detected", "road_cracks_detected"])
    is_compound_waste_water = (
        (has_flooding and has_garbage)
        or "multi-hazard" in v_desc.lower()
        or ("drainage waterlogging" in v_desc.lower() and "waste" in v_desc.lower())
    )
    is_safe = v_intent == "no_civic_hazard_detected" or "no_hazard_detected" in v_tags

    title = default_title
    description = default_description

    has_fire = "active_fire_outbreak" in v_tags or "burning_waste" in v_tags

    if has_fire and has_garbage:
        title = "CRITICAL EMERGENCY: Garbage Fire / Burning Waste Pile"
        description = (
            "Autonomous Multi-Agent Orchestrator detected an active fire burning a solid waste pile. "
            f"Fire Department dispatched; Solid Waste & Sanitation notified for clearance. {v_desc}"
        )
    elif is_compound_waste_water:
        title = "MULTI-HAZARD CIVIC ALERT: Street Waterlogging & Overflowing Solid Waste"
        description = f"Autonomous Multi-Agent Orchestrator detected compound municipal hazard: {v_desc}"
    elif vision_res.get("multi_hazard"):
        sec_depts = ", ".join(vision_res.get("secondary_departments", []))
        title = f"MULTI-HAZARD CIVIC ALERT: {vision_res.get('department')} & {sec_depts}"
        description = f"Autonomous Multi-Agent Orchestrator detected multiple simultaneous hazards: {v_desc}"
    elif is_safe:
        title = "CIVIC OBSERVATION: Verified Safe / No Hazard"
        description = f"Autonomous AI Vision verified no active public hazard or emergency in uploaded media. {v_desc}"
    elif "active_fire_outbreak" in v_tags and vision_res.get("is_emergency") and v_conf >= 0.75:
        title = "CRITICAL EMERGENCY: Active Fire Outbreak"
        description = f"Autonomous AI Vision classified active fire hazard. {v_desc}"
    elif has_electric and vision_res.get("is_emergency") and v_conf >= 0.75:
        if has_flooding:
            title = "CRITICAL P0 EMERGENCY: Dangling Live Wire Near Standing Water"
            description = f"Autonomous AI Vision detected lethal electrocution risk with live electrical exposure in flooded road: {v_desc}"
        else:
            title = "CRITICAL EMERGENCY: Dangling Live Wire / Electrical Sparking"
            description = f"Autonomous AI Vision classified severe electrical hazard. {v_desc}"
    elif has_pipe_burst:
        title = "CRITICAL WATER HAZARD: Pipeline Burst & High-Pressure Geyser"
        description = f"Autonomous AI Vision classified high-pressure water pipeline burst with street waterlogging. {v_desc}"
    elif has_manhole and v_conf >= 0.75:
        if has_flooding:
            title = "CRITICAL LIFE-SAFETY HAZARD: Submerged Open Manhole Void in Flooded Road"
            description = f"Autonomous AI Vision detected zero-visibility submerged manhole fall hazard during street waterlogging: {v_desc}"
        else:
            title = "HAZARD ALERT: Open / Missing Manhole Cover"
            description = f"Autonomous AI Vision detected uncovered manhole void with severe pedestrian fall hazard. {v_desc}"
    elif has_flooding:
        title = "WATER HAZARD: Road Waterlogging & Street Flooding"
        description = f"Autonomous AI Vision detected substantial street waterlogging. {v_desc}"
    elif has_pothole:
        title = "ROAD HAZARD: Pothole & Surface Damage"
        description = f"Autonomous AI Vision classified asphalt structural fracture / pothole. {v_desc}"
    elif has_garbage:
        title = "SANITATION: Overflowing Waste & Scattered Clutter"
        description = f"Autonomous AI Vision classified solid waste accumulation. {v_desc}"
    elif "traffic_signal_hazard" in v_tags:
        title = "TRAFFIC HAZARD: Damaged Signal / Traffic Light"
        description = f"Autonomous AI Vision classified traffic signal defect. {v_desc}"
    elif "traffic_congestion" in v_tags:
        title = "TRAFFIC ALERT: Road Congestion & Heavy Vehicle Flow"
        description = f"Autonomous AI Vision detected traffic congestion. {v_desc}"

    # Fallback: never leave the upload filename as the title. If no rule above matched
    # (e.g. hazard confidence below a rule's threshold), name it from the detected intent.
    if title == default_title:
        label = _INTENT_TITLES.get(v_intent) or v_intent.replace("_", " ").title()
        if v_conf < 0.75:
            title = f"POSSIBLE HAZARD (Pending Review): {label}"
            description = f"Autonomous AI Vision flagged a possible {label.lower()} ({v_conf:.0%} confidence) for supervisor review. {v_desc}"
        else:
            title = f"HAZARD ALERT: {label}"
            description = f"Autonomous AI Vision detected {label.lower()}. {v_desc}"

    return title, description, is_compound_waste_water, is_safe


_INTENT_TITLES = {
    "hazardous_emergency": "Fire / Smoke Emergency",
    "open_manhole_hazard": "Open / Missing Manhole Cover",
    "pipeline_burst_drainage": "Pipeline Burst / Water Leak",
    "water_drainage_issue": "Road Waterlogging & Street Flooding",
    "road_hazard_pothole": "Pothole & Surface Damage",
    "sanitation_waste_overflow": "Overflowing Waste & Garbage",
    "traffic_congestion": "Road Congestion & Heavy Vehicle Flow",
    "road_safety_equipment": "Road Work / Safety Cones",
}


def _process_and_create_case(
    db: Session,
    title: str,
    description: str,
    latitude: Optional[float] = None,
    longitude: Optional[float] = None,
    ward: Optional[str] = None,
    priority: int = 0,
    notify_me_via: str = "none",
    file: Optional[UploadFile] = None,
    background_tasks: Optional[BackgroundTasks] = None,
    progress_id: Optional[str] = None
) -> Case:
    current_user = db.query(User).first()
    if not current_user:
        from uuid import uuid4
        current_user = User(
            id=uuid4(),
            email="citizen@city.com",
            hashed_password="dummy_password",
            user_type="citizen",
            is_active=True
        )
        db.add(current_user)
        db.commit()
        db.refresh(current_user)

    # 1. Handle File Upload & Sub-Second Multi-Spectral Vision AI
    from app.services.orchestrator import orchestrator
    from app.workers.text_agent import classify_text_offline
    from app.models.agents import AgentTask
    from app.core.queue import publish_task
    from uuid import uuid4

    case_id = uuid4()
    file_location = None
    vision_res = None
    media_attachment = None
    extra_attachments = []  # e.g. the key frame extracted from a video

    if file and hasattr(file, "file") and file.filename:
        content_type = getattr(file, "content_type", "") or ""
        file_location = f"{UPLOAD_DIR}/{case_id}_{file.filename}"
        from app.services.image_io import VIDEO_EXTS as _VX
        _is_vid_upload = os.path.splitext(file.filename)[1].lower() in _VX or content_type.startswith("video")
        _save_upload_with_limit(file, file_location, MAX_VIDEO_UPLOAD_BYTES if _is_vid_upload else MAX_UPLOAD_BYTES)
        # AVIF/HEIC etc. can't be read by OpenCV -> convert to JPEG so the AI vision pipeline sees the image
        from app.services.image_io import normalize_uploaded_image
        file_location = normalize_uploaded_image(file_location)

        from app.services.image_io import VIDEO_EXTS
        is_video = os.path.splitext(file_location)[1].lower() in VIDEO_EXTS or content_type.startswith("video")
        media_attachment = MediaAttachment(
            case_id=case_id,
            file_url=file_location,
            media_type="video" if is_video else "image",
            stage="before"
        )
        # Multi-agent hazard analysis; videos: 60 frames/min, every hazard voted separately (2+ frames)
        vision_res = orchestrator.analyze_media(file_location, f"{title} {description}", progress_id=progress_id)
        # An unreadable file must not be registered as a "verified safe" case
        if _is_unreadable_media(vision_res):
            try:
                os.remove(file_location)
            except OSError:
                pass
            raise HTTPException(status_code=422, detail=ANALYSIS_FAILED_DETAIL)
        if is_video and vision_res.get("key_frame_url"):
            extra_attachments.append(MediaAttachment(
                case_id=case_id,
                file_url=vision_res["key_frame_url"],
                media_type="image",
                stage="before"
            ))

    # 2. Text Classification
    text_res = classify_text_offline(f"{title} {description}")

    # 3. Dynamic Title & Description for Media-Only Snapshots
    is_media_only = title.startswith("Civic Hazard Snapshot:")
    is_compound_waste_water = False
    if is_media_only and vision_res:
        title, description, is_compound_waste_water, _ = _derive_media_only_summary(
            vision_res, title, description
        )

    # 4. Master Severity, Department & Intent Fusion with Negative Sample Validation
    v_sev = vision_res.get("severity", 0) if vision_res else 0
    t_sev = text_res.get("severity", 1 if is_media_only else 4)
    v_conf = vision_res.get("confidence", 0.0) if vision_res else 0.0
    v_intent = vision_res.get("intent", "no_civic_hazard_detected") if vision_res else "general_civic_complaint"

    # If vision verified negative sample (no civic hazard) and media-only, prevent false alarm elevation
    if is_media_only and (v_intent == "no_civic_hazard_detected" or "no_hazard_detected" in (vision_res.get("tags", []) if vision_res else [])):
        master_severity = v_sev  # 1 or 2
        assigned_dept = "Not Assigned"  # safe photo: nothing to dispatch
        final_intent = "no_civic_hazard_detected"
        case_status = "in_progress"
    else:
        vision_found_hazard = bool(vision_res) and v_intent != "no_civic_hazard_detected"
        if vision_found_hazard:
            # Vision severity is already dynamic (hazard size + people/vehicles exposed + complaint text),
            # so the text agent's fixed keyword severity must not override it.
            master_severity = v_sev
            assigned_dept = vision_res.get("department", "Roads & Infrastructure")
            final_intent = vision_res.get("intent", "general_civic_complaint")
        else:
            master_severity = max(v_sev, t_sev)
            assigned_dept = text_res.get("department", "Roads & Infrastructure")
            final_intent = text_res.get("intent", "general_civic_complaint")

        # Validated emergencies get an emergency FLOOR (not a fixed value): severity still reflects scale
        if (vision_res and vision_res.get("is_emergency") and v_conf >= 0.75) or text_res.get("is_emergency"):
            master_severity = max(master_severity, 9 if final_intent == "hazardous_emergency" else 8)
            case_status = "requires_dispatch"
        else:
            case_status = "requires_dispatch" if master_severity >= 8 else "in_progress"

    # 5. Create Case in DB
    new_case = Case(
        id=case_id,
        citizen_id=current_user.id,
        title=str(title),
        description=str(description),
        latitude=latitude,
        longitude=longitude,
        ward=str(ward) if ward else None,
        priority=master_severity,
        ai_severity=master_severity,
        ai_intent=final_intent,
        assigned_department=assigned_dept,
        status=case_status,
        citizen_notification_preference=str(notify_me_via or "none")
    )

    # Geo-Spatial Deduplication (same department, within 50 meters)
    is_duplicate = False
    if latitude is not None and longitude is not None:
        # Only the SAME department's open case nearby is a duplicate: a fire next to a pothole is a new case
        recent_cases = db.query(Case).filter(
            Case.status.notin_(["closed", "duplicate"]),
            Case.assigned_department == assigned_dept,
            Case.latitude.isnot(None),
            Case.longitude.isnot(None),
        ).all()
        for c in recent_cases:
            if c.id != new_case.id:
                dist = haversine(latitude, longitude, c.latitude, c.longitude)
                if dist <= 50:
                    is_duplicate = True
                    new_case.status = "duplicate"
                    break

    db.add(new_case)
    if media_attachment:
        db.add(media_attachment)
    for att in extra_attachments:
        db.add(att)
    db.commit()
    db.refresh(new_case)

    # Save In-App Notification
    from app.models.notifications import Notification
    sys_notification = Notification(
        user_id=current_user.id,
        message=f"Case filed: [{new_case.assigned_department}] {new_case.title} (Severity: {master_severity}/10)"
    )
    db.add(sys_notification)

    if not is_duplicate:
        # Create Completed Agent Tasks with Full AI Breakdown
        text_task = AgentTask(
            case_id=new_case.id,
            agent_type="text",
            status="completed",
            payload={"description": new_case.description, "title": new_case.title},
            result_data=text_res
        )
        db.add(text_task)

        geo_task = AgentTask(
            case_id=new_case.id,
            agent_type="geo",
            status="completed",
            payload={"latitude": new_case.latitude, "longitude": new_case.longitude, "ward": new_case.ward},
            result_data={"status": "clear", "geo_cluster": False, "is_duplicate": False}
        )
        db.add(geo_task)

        if media_attachment:
            # Multi-Agent Vision Orchestration Task
            vision_task = AgentTask(
                case_id=new_case.id,
                agent_type="vision_orchestrator",
                status="completed",
                payload={"file_url": file_location, "media_type": media_attachment.media_type},
                result_data=vision_res
            )
            db.add(vision_task)

            # Record each participating specialized agent evaluation
            for agent_eval in (vision_res.get("agent_evaluations", []) if vision_res else []):
                domain_task = AgentTask(
                    case_id=new_case.id,
                    agent_type=agent_eval.get("agent_id", "domain_hazard_agent"),
                    status="completed",
                    payload={"file_url": file_location, "hazard_type": agent_eval.get("hazard_type")},
                    result_data=agent_eval
                )
                db.add(domain_task)

        db.commit()
        _invalidate_public_feed_cache()

        # Send Emergency Field Alerts if Severity >= 8 or Multi-Hazard Dispatch
        alert_departments = set([assigned_dept])
        if vision_res and vision_res.get("secondary_departments"):
            alert_departments.update(vision_res["secondary_departments"])
        if is_compound_waste_water:
            alert_departments.add("Water Supply")
            alert_departments.add("Sanitation")

        # Email the department for every confirmed hazard (any severity); safe photos are never emailed
        if final_intent != "no_civic_hazard_detected" and assigned_dept != "Not Assigned":
            from app.services.email import send_department_notification, department_alert_emails
            for dept in alert_departments:
                # department inboxes registered on the Department Emails page (not individual workers)
                for to_email in department_alert_emails(db, dept):
                    try:
                        args = (
                            to_email,
                            str(new_case.id),
                            new_case.title,
                            master_severity,
                            dept,
                            new_case.ward or "Unassigned",
                            new_case.latitude or 0.0,
                            new_case.longitude or 0.0,
                            file_location,
                            False,
                        )
                        if background_tasks is not None:
                            background_tasks.add_task(send_department_notification, *args)
                        else:
                            send_department_notification(*args)
                    except Exception as ex:
                        logger.warning(f"Field notification dispatch warning: {ex}")

    # AI analysis is saved: record the case on the blockchain (duplicates and safe photos are skipped there)
    from app.services.blockchain import record_in_background
    record_in_background(case_id)

    new_case.bounding_boxes = vision_res.get("bounding_boxes", []) if vision_res else []
    new_case.video_analysis = vision_res.get("video_analysis") if vision_res else None
    new_case.ai_confidence = vision_res.get("confidence") if vision_res else None
    return new_case


# ==============================================================================
# API 1: File Complaint with Text AND Optional Media (Photo / Video)
# ==============================================================================
@router.post("", response_model=CaseResponse, name="File Complaint (Text & Media)", dependencies=[Depends(limit_case_filing)])
@router.post("/", response_model=CaseResponse, include_in_schema=False, dependencies=[Depends(limit_case_filing)])
async def create_case(
    background_tasks: BackgroundTasks,
    title: str = Form(..., description="Complaint Title / Summary"),
    description: str = Form(..., description="Detailed description of the incident"),
    latitude: Optional[float] = Form(None, description="GPS Latitude e.g. 12.9716"),
    longitude: Optional[float] = Form(None, description="GPS Longitude e.g. 77.5946"),
    ward: Optional[str] = Form(None, description="Civic Ward e.g. Ward 12 - Indiranagar"),
    notify_me_via: str = Form("none", description="Notification preference (email, sms, none)"),
    file: Optional[UploadFile] = File(None, description="Photo or video evidence file (.jpg, .png, .mp4)"),
    progress_id: Optional[str] = Form(None, description="Optional id to poll GET /cases/video-progress/{id} while a video is analysed"),
    db: Session = Depends(get_db)
):
    """File a complete civic complaint ticket with text details and optional photo/video evidence.
    Triggers Text Agent, Geo Agent, and Vision Agent (if photo/video attached).
    Priority is determined automatically by the AI Triage Agents.
    """
    # worker thread: a long video must not block the server (and the progress endpoint) while it is analysed
    return await run_in_threadpool(
        _process_and_create_case,
        db=db,
        title=title,
        description=description,
        latitude=latitude,
        longitude=longitude,
        ward=ward,
        priority=0,
        notify_me_via=notify_me_via,
        file=file,
        background_tasks=background_tasks,
        progress_id=progress_id
    )


# ==============================================================================
# API 2: File Complaint with ONLY Media (Photo or Video - Auto AI Vision Triage)
# ==============================================================================
@router.post(
    "/media-only",
    response_model=CaseResponse,
    name="File Complaint (Only Media - Auto AI Vision)",
    dependencies=[Depends(limit_case_filing)],
)
async def create_case_media_only(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(..., description="Upload photo or video of civic hazard (.jpg, .png, .mp4)"),
    latitude: Optional[float] = Form(None, description="Optional GPS Latitude"),
    longitude: Optional[float] = Form(None, description="Optional GPS Longitude"),
    ward: Optional[str] = Form(None, description="Optional Ward name"),
    notify_me_via: str = Form("none", description="Notification preference (email, sms, none)"),
    progress_id: Optional[str] = Form(None, description="Optional id to poll GET /cases/video-progress/{id} while a video is analysed"),
    db: Session = Depends(get_db)
):
    """File a complaint with ONLY a photo or video snapshot.
    The local YOLO AI Vision model scans the media, auto-classifies the hazard, detects safety severity, and routes it to the responsible department.
    Priority is determined automatically by the AI Vision Agent.
    """
    filename = file.filename or "media_upload"
    auto_title = f"Civic Hazard Snapshot: {filename}"
    auto_description = "Autonomous grievance filed via photo/video upload. AI Vision hazard classification in progress."
    
    return await run_in_threadpool(
        _process_and_create_case,
        db=db,
        title=auto_title,
        description=auto_description,
        latitude=latitude,
        longitude=longitude,
        ward=ward,
        priority=0,
        notify_me_via=notify_me_via,
        file=file,
        background_tasks=background_tasks,
        progress_id=progress_id
    )


@router.get("/video-progress/{progress_id}", name="Live progress of a video upload")
def video_progress(progress_id: str):
    """Frames analysed so far + hazard sightings found so far (shown while the upload request is still running)."""
    from app.services.orchestrator import get_video_progress
    d = get_video_progress(progress_id)
    if d is None:
        return {"status": "waiting", "done": 0, "planned": 0, "sightings": []}
    return d


def _severity_to_priority(severity: int, is_emergency: bool) -> str:
    if is_emergency or severity >= 9:
        return "Emergency"
    if severity >= 7:
        return "High"
    if severity >= 4:
        return "Medium"
    return "Low"


@router.post("/analyze-batch", name="Batch Analyze Up To 10 Images For Alerts", dependencies=[Depends(limit_batch_scan)])
async def analyze_images_batch(
    files: List[UploadFile] = File(..., description="Upload 1 to 10 images for AI Vision alert scanning"),
):
    """Run Civic Vision AI + Multi-Agent Orchestrator across up to 10 images without persisting DB rows."""
    if not files:
        raise HTTPException(status_code=400, detail="Please upload at least 1 image.")
    if len(files) > 10:
        raise HTTPException(status_code=400, detail="Maximum 10 images allowed per batch alert scan.")

    from app.services.orchestrator import orchestrator

    results: List[Dict[str, Any]] = []
    alerts_detected = 0
    emergency_count = 0
    review_count = 0
    safe_count = 0
    departments_flagged: List[str] = []

    with tempfile.TemporaryDirectory(prefix="civic_batch_") as tmp_dir:
        for idx, upload in enumerate(files):
            safe_name = os.path.basename(upload.filename or f"image_{idx + 1}.jpg")
            tmp_path = os.path.join(tmp_dir, f"{idx}_{safe_name}")
            _save_upload_with_limit(upload, tmp_path)
            from app.services.image_io import normalize_uploaded_image
            tmp_path = normalize_uploaded_image(tmp_path)

            vision_res = orchestrator.dispatch_and_orchestrate(tmp_path, "")
            if _is_unreadable_media(vision_res):
                raise HTTPException(
                    status_code=422,
                    detail=f"Not able to analyze \"{safe_name}\". Please try again.",
                )
            alert_title, alert_desc, _, is_safe = _derive_media_only_summary(
                vision_res,
                f"Civic Hazard Alert: {safe_name}",
                vision_res.get("description", ""),
            )
            severity = int(vision_res.get("severity", 1) or 1)
            confidence = float(vision_res.get("confidence", 0.0) or 0.0)
            review_status = "safe" if is_safe else str(vision_res.get("review_status", "auto_alert"))
            is_emergency = bool(vision_res.get("is_emergency", False)) and not is_safe and confidence >= 0.75
            department = "Not Assigned" if is_safe else str(vision_res.get("department", "Roads & Infrastructure"))
            has_hazard = not is_safe

            if has_hazard:
                alerts_detected += 1
                if review_status == "needs_manual_review":
                    review_count += 1
                if department not in departments_flagged:
                    departments_flagged.append(department)
            else:
                safe_count += 1
            if is_emergency:
                emergency_count += 1

            results.append({
                "index": idx,
                "filename": safe_name,
                "has_hazard": has_hazard,
                "is_emergency": is_emergency,
                "review_status": review_status,
                "alert_title": alert_title,
                "description": alert_desc,
                "department": department,
                "secondary_departments": vision_res.get("secondary_departments", []),
                "multi_hazard": bool(vision_res.get("multi_hazard", False)),
                "hazards": vision_res.get("hazards", []),
                "intent": vision_res.get("intent", "no_civic_hazard_detected"),
                "severity": severity,
                "priority": "Low" if is_safe else _severity_to_priority(severity, is_emergency),
                "confidence": round(confidence, 4),
                "tags": vision_res.get("tags", []),
                "bounding_boxes": vision_res.get("bounding_boxes", []),
            })

    return {
        "total_images": len(results),
        "alerts_detected": alerts_detected,
        "emergency_count": emergency_count,
        "review_count": review_count,
        "safe_count": safe_count,
        "departments_flagged": departments_flagged,
        "results": results,
    }


@router.get("/feed/public", response_model=List[CaseResponse], name="Public Cases Feed")
def get_public_cases_feed(db: Session = Depends(get_db)):
    """Public feed of civic complaints for map visualization and citizen dashboard."""
    now = time.monotonic()
    with _FEED_LOCK:
        if _FEED_CACHE["data"] is not None and (now - _FEED_CACHE["ts"]) < 3.0:
            return _FEED_CACHE["data"]

    cases = (
        db.query(Case)
        .options(selectinload(Case.attachments))
        .order_by(Case.created_at.desc())
        .limit(50)
        .all()
    )
    from app.models.audit import BlockchainLedger
    ledger = (
        db.query(BlockchainLedger.case_id, BlockchainLedger.transaction_hash)
        .filter(BlockchainLedger.case_id.in_([c.id for c in cases]))
        .order_by(BlockchainLedger.created_at)
        .all()
    )
    tx_by_case = {case_id: tx_hash for case_id, tx_hash in ledger}
    for c in cases:
        c.blockchain_tx = tx_by_case.get(c.id)
    serialized = [CaseResponse.model_validate(c).model_dump() for c in cases]
    with _FEED_LOCK:
        _FEED_CACHE["ts"] = time.monotonic()
        _FEED_CACHE["data"] = serialized
    return serialized

@router.get("/me", response_model=List[CaseResponse])
def get_my_cases(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """List all tickets submitted by the logged-in user."""
    cases = (
        db.query(Case)
        .options(selectinload(Case.attachments))
        .filter(Case.citizen_id == current_user.id)
        .order_by(Case.created_at.desc())
        .all()
    )
    return cases

@router.get("/", response_model=List[CaseResponse])
@router.get("", response_model=List[CaseResponse], include_in_schema=False)  # Next.js drops the trailing slash
def get_all_cases(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Admin and Department endpoint to list tickets."""
    is_admin = (
        getattr(current_user, "user_type", "") == "super_admin"
        or any(role.name == "admin" for role in current_user.roles)
        or any(perm.name == "cases:read_all" for role in current_user.roles for perm in role.permissions)
    )
    is_dept = (
        getattr(current_user, "user_type", "") == "department_worker"
        or any(role.name == "department" for role in current_user.roles)
        or any(perm.name == "cases:read_department" for role in current_user.roles for perm in role.permissions)
    )
    
    if is_admin:
        return db.query(Case).options(selectinload(Case.attachments)).order_by(Case.created_at.desc()).all()
    elif is_dept and current_user.department_name:
        return (
            db.query(Case)
            .options(selectinload(Case.attachments))
            .filter(Case.assigned_department == current_user.department_name)
            .order_by(Case.created_at.desc())
            .all()
        )
    else:
        raise HTTPException(status_code=403, detail="Not authorized to view all cases")

@router.get("/{case_id}", response_model=CaseResponse)
def get_case(case_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Get details of a specific ticket."""
    case = db.query(Case).options(selectinload(Case.attachments)).filter(Case.id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")
        
    # Security: Only Admins, Department users for their dept, or ticket owner can view it
    if case.citizen_id != current_user.id:
        is_admin = (
            getattr(current_user, "user_type", "") == "super_admin"
            or any(role.name == "admin" for role in current_user.roles)
            or any(perm.name == "cases:read_all" for role in current_user.roles for perm in role.permissions)
        )
        is_dept = (
            getattr(current_user, "user_type", "") == "department_worker"
            or any(role.name == "department" for role in current_user.roles)
            or any(perm.name == "cases:read_department" for role in current_user.roles for perm in role.permissions)
        )
        if is_admin:
            pass
        elif is_dept and case.assigned_department == current_user.department_name:
            pass
        else:
            raise HTTPException(status_code=403, detail="Not authorized to view this case")
            
    return case

def _blockchain_status(db: Session, case_id: UUID, record_if_missing: bool) -> Dict[str, Any]:
    from app.services import blockchain

    case = db.query(Case).filter(Case.id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")
    try:
        return blockchain.verify_case(db, case, record_if_missing=record_if_missing)
    except blockchain.CaseNotRecordable as ex:
        raise HTTPException(status_code=422, detail=str(ex))
    except blockchain.BlockchainNotConfigured:
        raise HTTPException(status_code=503, detail="Blockchain is not configured on the server.")
    except Exception as ex:
        logger.error(f"Blockchain request failed for case {case_id}: {ex}", exc_info=True)
        raise HTTPException(status_code=502, detail="The blockchain request failed. Please try again.")


@router.get("/{case_id}/blockchain", name="Compare Case With Its Blockchain Record")
def get_case_blockchain(case_id: UUID, db: Session = Depends(get_db)):
    """Read only: is the case on the blockchain, and does the database still match it?"""
    return _blockchain_status(db, case_id, record_if_missing=False)


@router.post("/{case_id}/blockchain", name="Verify Case On Blockchain")
def verify_case_blockchain(case_id: UUID, db: Session = Depends(get_db)):
    """Record the case on the blockchain if it is not there yet (permanent), then compare it with the database."""
    try:
        return _blockchain_status(db, case_id, record_if_missing=True)
    finally:
        _invalidate_public_feed_cache()


@router.get("/{case_id}/analysis")
def get_case_analysis(case_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Retrieve the deep AI analysis (Vision, Text, Geo) for a specific ticket."""
    case = db.query(Case).filter(Case.id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")
        
    # Security check
    if case.citizen_id != current_user.id:
        is_admin = (
            getattr(current_user, "user_type", "") == "super_admin"
            or any(role.name == "admin" for role in current_user.roles)
            or any(perm.name == "cases:read_all" for role in current_user.roles for perm in role.permissions)
        )
        is_dept = (
            getattr(current_user, "user_type", "") == "department_worker"
            or any(role.name == "department" for role in current_user.roles)
            or any(perm.name == "cases:read_department" for role in current_user.roles for perm in role.permissions)
        )
        if is_admin:
            pass
        elif is_dept and case.assigned_department == current_user.department_name:
            pass
        else:
            raise HTTPException(status_code=403, detail="Not authorized to view analysis for this case")
            
    from app.models.agents import AgentTask
    from app.schemas.agent_tasks import AgentTaskResponse
    
    tasks = db.query(AgentTask).filter(AgentTask.case_id == case_id).all()
    
    # We return a clean dictionary summarizing the AI's findings
    analysis_report = {
        "case_id": case.id,
        "current_status": case.status,
        "ai_tasks": []
    }
    
    for task in tasks:
        analysis_report["ai_tasks"].append({
            "task_id": task.id,
            "agent_type": task.agent_type,
            "status": task.status,
            "findings": task.result_data
        })
        
    return analysis_report


# ==============================================================================
# API 4: Active Learning & Supervisor Override (Human-in-the-Loop)
# ==============================================================================
from pydantic import BaseModel

class SupervisorOverrideRequest(BaseModel):
    assigned_department: Optional[str] = None
    ai_severity: Optional[int] = None
    status: Optional[str] = None
    supervisor_notes: Optional[str] = None


class AssignCaseRequest(BaseModel):
    department: str
    worker_id: Optional[str] = None
    worker_email: Optional[str] = None


@router.post("/{case_id}/assign", name="Assign Case to Worker & Send Email")
def assign_case_to_worker(
    case_id: UUID,
    payload: AssignCaseRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """
    Assign a civic case to a department/worker and email the assigned worker
    (or all workers/officials in that department if no specific worker matches).
    """
    from app.models.users import DepartmentWorker
    from app.services.email import send_department_notification

    case = db.query(Case).filter(Case.id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")

    case.assigned_department = payload.department
    case.status = "in_progress"

    assigned_worker = None
    if payload.worker_id:
        try:
            worker_uuid = UUID(payload.worker_id)
            assigned_worker = db.query(DepartmentWorker).filter(DepartmentWorker.id == worker_uuid).first()
        except ValueError:
            assigned_worker = db.query(DepartmentWorker).filter(
                DepartmentWorker.employee_code == payload.worker_id
            ).first()

    if not assigned_worker and payload.worker_email:
        worker_user = db.query(User).filter(
            func.lower(User.email) == payload.worker_email.lower().strip()
        ).first()
        if worker_user:
            assigned_worker = db.query(DepartmentWorker).filter(
                DepartmentWorker.user_id == worker_user.id
            ).first()

    target_emails: List[str] = []
    if assigned_worker:
        assigned_worker.active_cases_count = (assigned_worker.active_cases_count or 0) + 1
        if assigned_worker.user and assigned_worker.user.email:
            target_emails.append(assigned_worker.user.email)
    elif payload.worker_email:
        target_emails.append(payload.worker_email.strip())

    if not target_emails:
        dept_users = db.query(User).filter(
            func.lower(User.department_name) == payload.department.lower().strip()
        ).all()
        target_emails = [u.email for u in dept_users if u.email]

    db.commit()
    _invalidate_public_feed_cache()
    db.refresh(case)

    attachment = db.query(MediaAttachment).filter(MediaAttachment.case_id == case.id).first()
    attachment_path = attachment.file_url if attachment else None
    sev = case.priority or case.ai_severity or 5

    notified = []
    seen = set()
    for recipient in target_emails:
        low = recipient.lower()
        if low in seen:
            continue
        seen.add(low)
        notified.append(recipient)
        background_tasks.add_task(
            send_department_notification,
            recipient,
            str(case.id),
            case.title,
            sev,
            payload.department,
            case.ward or "Unassigned",
            case.latitude or 0.0,
            case.longitude or 0.0,
            attachment_path,
            False,
        )

    return {
        "status": "success",
        "case_id": str(case.id),
        "assigned_department": case.assigned_department,
        "assigned_worker": assigned_worker.full_name if assigned_worker else None,
        "notified_emails": notified,
    }

@router.patch("/{case_id}/supervisor-override", name="Active Learning Supervisor Override")
def supervisor_override(
    case_id: UUID,
    payload: SupervisorOverrideRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Active Learning Feedback Hook (Phase 4):
    Allows municipal supervisors to correct AI classification or severity.
    Automatically captures hard negative training examples for continuous model fine-tuning.
    """
    case = db.query(Case).filter(Case.id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")

    is_admin = (
        getattr(current_user, "user_type", "") in ["super_admin", "department_worker"]
        or any(role.name in ["admin", "department"] for role in getattr(current_user, "roles", []))
    )
    if not is_admin:
        raise HTTPException(status_code=403, detail="Supervisor privileges required for override")

    orig_dept = case.assigned_department
    orig_sev = case.ai_severity
    has_correction = False

    if payload.assigned_department and payload.assigned_department != case.assigned_department:
        case.assigned_department = payload.assigned_department
        has_correction = True

    if payload.ai_severity is not None and payload.ai_severity != case.ai_severity:
        case.ai_severity = payload.ai_severity
        case.priority = payload.ai_severity
        has_correction = True

    if payload.status:
        case.status = payload.status

    db.commit()
    _invalidate_public_feed_cache()
    db.refresh(case)

    # Log to Active Learning Training Pool if supervisor made an accuracy correction
    al_logged = False
    if has_correction:
        corrections_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "datasets", "corrections"))
        os.makedirs(corrections_dir, exist_ok=True)
        log_file = os.path.join(corrections_dir, "active_learning_feed.jsonl")
        
        media = db.query(MediaAttachment).filter(MediaAttachment.case_id == case.id).first()
        media_path = media.file_url if media else None

        al_entry = {
            "case_id": str(case.id),
            "image_url": media_path,
            "original_ai": {
                "department": orig_dept,
                "severity": orig_sev,
                "intent": case.ai_intent
            },
            "supervisor_correction": {
                "department": case.assigned_department,
                "severity": case.ai_severity,
                "notes": payload.supervisor_notes or "Supervisor manual realignment",
                "supervisor_email": getattr(current_user, "email", "supervisor@city.gov")
            }
        }
        with open(log_file, "a") as f:
            f.write(json.dumps(al_entry) + "\n")
        al_logged = True
        logger.info(f"Active learning correction logged for Case {case.id}")

    return {
        "status": "success",
        "case_id": str(case.id),
        "updated_department": case.assigned_department,
        "updated_severity": case.ai_severity,
        "updated_status": case.status,
        "active_learning_logged": al_logged
    }
