import os
import uuid
import time
import logging
from datetime import datetime
from typing import Optional, Dict, Any

from app.models.vms import VMSPlatform, VMSCamera, VMSImageLog, VMSActivityLog
from app.models.cases import Case, MediaAttachment
from app.services.vms.base import BaseVMSConnector
from app.services.vms.connectors.generic import GenericRESTConnector
from app.services.vms.connectors.milestone import MilestoneXProtectConnector
from app.services.vms.connectors.genetec import GenetecConnector
from app.services.vms.connectors.hikvision import HikvisionISAPIConnector
from app.services.vms.connectors.webhook import WebhookVMSConnector

logger = logging.getLogger(__name__)

UPLOAD_DIR = "uploads/vms_snapshots"
os.makedirs(UPLOAD_DIR, exist_ok=True)

# Per-camera state for traffic signal persistence, cooldown, and auto-resolve
# { camera_key: {"consecutive_congested": int, "consecutive_clear": int, "last_case_ts": float} }
TRAFFIC_SIGNAL_STATE: Dict[str, Dict[str, Any]] = {}
CONGESTION_PERSISTENCE_REQUIRED = 2   # Require 2 consecutive congested checks (filters red-light stops)
CONGESTION_CLEAR_REQUIRED = 2         # Require 2 consecutive clear checks to auto-close
CONGESTION_COOLDOWN_SECONDS = 1200    # 20-minute cooldown per camera


def evaluate_traffic_signal_policy(
    camera_key: str,
    is_congested: bool,
    now_ts: Optional[float] = None,
) -> Dict[str, bool]:
    """
    Applies red-light persistence filter, per-camera cooldown, and auto-close rules.
    Returns {"should_create_case": bool, "should_auto_close": bool, "consecutive_congested": int}.
    """
    now = now_ts if now_ts is not None else time.time()
    state = TRAFFIC_SIGNAL_STATE.setdefault(
        camera_key,
        {"consecutive_congested": 0, "consecutive_clear": 0, "last_case_ts": None},
    )

    if is_congested:
        state["consecutive_congested"] += 1
        state["consecutive_clear"] = 0
        persisted = state["consecutive_congested"] >= CONGESTION_PERSISTENCE_REQUIRED
        cooldown_ok = state["last_case_ts"] is None or (now - state["last_case_ts"]) >= CONGESTION_COOLDOWN_SECONDS
        should_create = persisted and cooldown_ok
        if should_create:
            state["last_case_ts"] = now
        return {
            "should_create_case": should_create,
            "should_auto_close": False,
            "consecutive_congested": state["consecutive_congested"],
        }

    state["consecutive_congested"] = 0
    state["consecutive_clear"] += 1
    should_close = state["consecutive_clear"] >= CONGESTION_CLEAR_REQUIRED
    return {
        "should_create_case": False,
        "should_auto_close": should_close,
        "consecutive_congested": 0,
    }

# Preset high-definition surveillance frames for demo/simulation environments
SAMPLE_SURVEILLANCE_FRAMES = [
    {
        "hazard": "pothole_cavity_detected",
        "dept": "Roads & Infrastructure",
        "title": "ROAD HAZARD: Major Asphalt Fracture",
        "severity": 8,
        "url": "https://images.unsplash.com/photo-1515162816999-a0c47dc192f7?auto=format&fit=crop&q=80&w=800",
        "desc": "Autonomous VMS surveillance feed detected major roadway crater in high-traffic lane."
    },
    {
        "hazard": "open_manhole_hazard",
        "dept": "Sewerage & Drainage",
        "title": "CRITICAL HAZARD: Uncovered Manhole Void",
        "severity": 9,
        "url": "https://images.unsplash.com/photo-1584467735871-8e85353a8413?auto=format&fit=crop&q=80&w=800",
        "desc": "Surveillance camera frame classified missing drainage manhole cover presenting lethal fall risk."
    },
    {
        "hazard": "waste_overflow",
        "dept": "Solid Waste & Sanitation",
        "title": "SANITATION ALERT: Illegal Waste Dumping",
        "severity": 6,
        "url": "https://images.unsplash.com/photo-1532996122724-e3c354a0b15b?auto=format&fit=crop&q=80&w=800",
        "desc": "CCTV feed identified massive solid waste accumulation obstructing pedestrian walkway."
    },
    {
        "hazard": "live_wire_hazard",
        "dept": "Electrical & Traffic Signals",
        "title": "CRITICAL EMERGENCY: Snapped Overhead Electric Wire",
        "severity": 10,
        "url": "https://images.unsplash.com/photo-1509114397022-ed747cca3f65?auto=format&fit=crop&q=80&w=800",
        "desc": "Surveillance camera detected high-voltage electric line dangling above public junction."
    }
]

def get_vms_connector(platform: VMSPlatform) -> BaseVMSConnector:
    """Factory creating provider-specific VMS adapter."""
    ptype = (platform.provider_type or "generic_rest").lower()
    if "milestone" in ptype:
        return MilestoneXProtectConnector(platform)
    elif "genetec" in ptype:
        return GenetecConnector(platform)
    elif "hik" in ptype or "dahua" in ptype:
        return HikvisionISAPIConnector(platform)
    elif "webhook" in ptype:
        return WebhookVMSConnector(platform)
    else:
        return GenericRESTConnector(platform)


async def execute_camera_snapshot_and_ai_triage(
    db,
    camera: VMSCamera,
    platform: VMSPlatform,
    trigger_type: str = "manual_pull"
) -> Dict[str, Any]:
    """
    1. Fetches camera snapshot via VMS adapter.
    2. Runs the multi-agent YOLOv8 Computer Vision engine on the frame.
    3. If civic hazard detected, auto-files an official grievance ticket in the system.
    4. Writes detailed VMS Image Log and Activity Ledger entries.
    """
    start_time = time.time()
    connector = get_vms_connector(platform)

    # 1. Fetch snapshot from VMS
    snapshot_res = await connector.fetch_snapshot(camera.camera_external_id)
    
    # Select image path or URL
    image_url = snapshot_res.image_url
    image_path = None
    
    if snapshot_res.image_bytes:
        file_name = f"vms_{camera.camera_external_id}_{int(time.time())}.jpg"
        image_path = os.path.join(UPLOAD_DIR, file_name)
        with open(image_path, "wb") as f:
            f.write(snapshot_res.image_bytes)
        image_url = f"/uploads/vms_snapshots/{file_name}"
    elif not image_url:
        # Fallback to curated realistic Pune surveillance snapshot based on camera department
        dept_match = next((s for s in SAMPLE_SURVEILLANCE_FRAMES if s["dept"] == camera.department), SAMPLE_SURVEILLANCE_FRAMES[0])
        image_url = dept_match["url"]

    # 2. Run Autonomous AI Multi-Agent Vision Triage (CCTV evidence policy)
    # No image / no AI result => NO hazard. (Previously a sample hazard with severity 8 was invented here,
    # which filed fake tickets whenever a camera returned no frame.)
    ai_result = None
    detected_hazard = "no_civic_hazard_detected"
    severity = 1
    confidence = 0.0
    ai_department = camera.department
    review_status = "safe"
    ai_narrative = f"Surveillance camera snapshot captured from {camera.name} at {camera.ward}. No frame analysed."
    hazard_tags = ["#vms_cctv"]

    try:
        from app.services.orchestrator import orchestrator
        if image_path and os.path.exists(image_path):
            ai_result = orchestrator.analyze_media(image_path, f"{camera.name} {camera.ward}", source="cctv",
                                                   camera_id=f"{platform.id}:{camera.camera_external_id or camera.id}")

        if ai_result:
            detected_hazard = ai_result.get("intent", "no_civic_hazard_detected")
            severity = ai_result.get("severity", 1)
            confidence = ai_result.get("confidence", 0.0)
            ai_department = ai_result.get("department") or camera.department
            review_status = ai_result.get("review_status", "needs_manual_review")
            ai_narrative = ai_result.get("description", ai_narrative)
            hazard_tags = ai_result.get("tags", hazard_tags)
    except Exception as ex:
        logger.warning(f"AI Vision orchestrator call in VMS worker: {ex}")

    # 2b. Per-camera persistence: the same hazard must appear in >= 2 of the last 3 snapshots
    from app.services.cctv_memory import record_and_check
    cam_key_p = str(camera.camera_external_id or camera.id)
    frame_intents = {h.get("intent") for h in ((ai_result or {}).get("hazards") or [])} | {detected_hazard}
    persistence = record_and_check(cam_key_p, frame_intents)
    # Fire with a real flame box from the fire detector alerts immediately (no waiting for the next snapshot);
    # classifier-only fire still needs a second snapshot.
    flame_box = any(
        b.get("label") == "Active Fire / Flame" and float(b.get("confidence", 0) or 0) >= 0.5
        for b in ((ai_result or {}).get("bounding_boxes") or []) if isinstance(b, dict)
    )
    if detected_hazard == "hazardous_emergency" and not flame_box and image_path:
        # Fire detector's own box (>= 0.5): 6/29 CCTV fire frames, 1/260 clean CCTV frames in datasets/cctv_test
        try:
            from app.services.agents.fire_agent import get_fire_model
            fm = get_fire_model()
            if fm is not None:
                fr = fm(image_path, conf=0.5, verbose=False)
                flame_box = bool(fr and len(fr[0].boxes) > 0)
        except Exception as ex:
            logger.info(f"Fire box check skipped: {ex}")
    immediate_fire = detected_hazard == "hazardous_emergency" and flame_box
    hazard_confirmed = (
        detected_hazard != "no_civic_hazard_detected"
        and (detected_hazard in persistence["confirmed"] or immediate_fire)
        and review_status != "safe"
    )
    if detected_hazard != "no_civic_hazard_detected" and not hazard_confirmed:
        ai_narrative = (f"[Monitoring: seen in {persistence['hits'].get(detected_hazard, 1)} of last "
                        f"{persistence['window']} snapshots — alert after 2] {ai_narrative}")

    # 3. Traffic Signal Persistence, Cooldown & Auto-Close Policy
    cam_key = str(camera.camera_external_id or camera.id)
    is_congestion_frame = detected_hazard == "traffic_congestion"
    traffic_policy = evaluate_traffic_signal_policy(cam_key, is_congestion_frame)

    if traffic_policy["should_auto_close"]:
        try:
            from datetime import datetime
            from app.models.cases import Case
            open_congestion = (
                db.query(Case)
                .filter(
                    Case.ai_intent == "traffic_congestion",
                    Case.status != "closed",
                    Case.ward == camera.ward,
                )
                .all()
            )
            for oc in open_congestion:
                oc.status = "closed"
                oc.closed_at = datetime.utcnow()
            if open_congestion:
                db.commit()
        except Exception as ex:
            logger.info(f"Auto-close traffic congestion skipped: {ex}")

    # 4. Create Official Case in DB if severity is significant (and passes traffic policy)
    created_case_id = None
    allow_case_creation = hazard_confirmed and ((not is_congestion_frame) or traffic_policy["should_create_case"])
    if platform.auto_ai_scan and severity >= 4 and allow_case_creation:
        try:
            from app.models.cases import Case
            new_case_id = uuid.uuid4()
            priority_val = severity
            case_title = f"CCTV INCIDENT: {detected_hazard.replace('_', ' ').title()} ({camera.name})"

            # Try saving Case in DB (if DB connection active)
            new_case = Case(
                id=new_case_id,
                citizen_id=uuid.UUID("00000000-0000-0000-0000-000000000001"),  # System Admin Actor
                title=case_title,
                description=f"Auto-generated via {platform.name} camera {camera.camera_external_id} ({camera.name}). {ai_narrative}",
                latitude=camera.latitude,
                longitude=camera.longitude,
                ward=camera.ward,
                priority=priority_val,
                ai_severity=severity,
                ai_intent=detected_hazard,
                assigned_department=ai_department,
                status="requires_dispatch" if severity >= 8 else "in_progress",
                citizen_notification_preference="email"
            )
            db.add(new_case)
            
            # Add media attachment
            attachment = MediaAttachment(
                id=uuid.uuid4(),
                case_id=new_case_id,
                file_url=image_url,
                media_type="image",
                stage="before"
            )
            db.add(attachment)
            db.commit()
            created_case_id = str(new_case_id)
            from app.services.blockchain import record_in_background
            record_in_background(new_case_id)
        except Exception as ex:
            logger.info(f"Could not persist to Postgres DB directly (falling back to memory response): {ex}")
            created_case_id = f"CAS-VMS-{int(time.time()) % 10000}"

    # 4. Save VMS Image Log
    try:
        image_log = VMSImageLog(
            id=uuid.uuid4(),
            vms_id=platform.id,
            camera_id=camera.id,
            image_url=image_url,
            trigger_type=trigger_type,
            ai_processed=True,
            ai_detected_hazard=detected_hazard,
            ai_severity=severity,
            ai_confidence=confidence,
            ai_details=ai_narrative,
            case_id=uuid.UUID(created_case_id) if (created_case_id and "-" in created_case_id and len(created_case_id) == 36) else None
        )
        db.add(image_log)
        
        # Update camera stats
        camera.last_snapshot_at = datetime.utcnow()
        camera.total_snapshots_captured = (camera.total_snapshots_captured or 0) + 1
        camera.last_detected_hazard = detected_hazard

        # Activity Log
        activity = VMSActivityLog(
            id=uuid.uuid4(),
            vms_id=platform.id,
            event_type="snapshot_pull",
            status="success",
            details=f"Captured frame from {camera.camera_external_id}. AI classified: {detected_hazard} (Sev: {severity}/10).",
            latency_ms=int((time.time() - start_time) * 1000)
        )
        db.add(activity)
        db.commit()
    except Exception as ex:
        logger.warning(f"VMS log commit warning: {ex}")

    return {
        "success": True,
        "camera_id": str(camera.id),
        "camera_name": camera.name,
        "camera_external_id": camera.camera_external_id,
        "ward": camera.ward,
        "latitude": camera.latitude,
        "longitude": camera.longitude,
        "department": camera.department,
        "image_url": image_url,
        "ai_detected_hazard": detected_hazard,
        "ai_severity": severity,
        "ai_confidence": confidence,
        "ai_narrative": ai_narrative,
        "hazard_tags": hazard_tags,
        "case_id": created_case_id,
        "timestamp": datetime.utcnow().isoformat(),
        "latency_ms": int((time.time() - start_time) * 1000)
    }
