from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from sqlalchemy.orm import Session
from typing import List
from uuid import UUID
from datetime import datetime

from app.core.database import get_db
from app.models.agents import AgentTask
from app.models.cases import Case
from app.schemas.agent_tasks import AgentTaskResponse, AgentTaskResult

router = APIRouter()

@router.get("/pending", response_model=List[AgentTaskResponse])
def get_pending_tasks(agent_type: str = None, db: Session = Depends(get_db)):
    """
    Endpoint for Sub-Agents to poll for new tasks.
    Example: GET /api/v1/agent-tasks/pending?agent_type=vision
    """
    query = db.query(AgentTask).filter(AgentTask.status == "pending")
    if agent_type:
        query = query.filter(AgentTask.agent_type == agent_type)
        
    return query.all()

@router.post("/{task_id}/result", response_model=AgentTaskResponse)
def submit_agent_result(task_id: UUID, result_in: AgentTaskResult, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    """
    Webhook for Sub-Agents to post their findings.
    This also acts as the Orchestrator by updating the parent Case status.
    """
    task = db.query(AgentTask).filter(AgentTask.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
        
    # 1. Update the Agent Task with the result
    task.status = result_in.status # e.g. "completed", "failed"
    task.result_data = result_in.result_data
    db.commit()
    db.refresh(task)
    
    # 2. ORCHESTRATOR LOGIC: Check if all tasks for this case are completed
    all_tasks = db.query(AgentTask).filter(AgentTask.case_id == task.case_id).all()
    if all(t.status == "completed" for t in all_tasks):
        import openai
        import os
        import json
        
        aggregated_findings = {}
        for t in all_tasks:
            aggregated_findings[t.agent_type] = t.result_data
            
        # 2. ORCHESTRATOR LOGIC: Check if all tasks for this case are completed
        master_severity = 3
        final_intent = "general_complaint"
        assigned_department = "Roads & Infrastructure"
        orchestrator_processed = False

        from dotenv import load_dotenv
        load_dotenv()
        api_key = os.getenv("OPENAI_API_KEY")

        if api_key:
            try:
                import openai
                client = openai.OpenAI(api_key=api_key)
                prompt = f"""
                You are the Master Orchestrator for a Civic System.
                Analyze the following findings from the specialized sub-agents:
                {json.dumps(aggregated_findings, indent=2)}
                
                Based on these combined findings, determine:
                1. master_severity (1-10)
                2. recommended_action (string)
                3. final_intent (string)
                4. assigned_department (string) - MUST be one of: ['Fire Department', 'Sewerage & Drainage', 'Water Supply', 'Water Drainage', 'Roads & Infrastructure', 'Electrical & Traffic Signals', 'Solid Waste & Sanitation', 'Traffic Control']
                
                Return ONLY a JSON object with keys: master_severity, recommended_action, final_intent, assigned_department.
                """
                
                response = client.chat.completions.create(
                    model="gpt-4o-mini",
                    messages=[{"role": "user", "content": prompt}],
                    response_format={ "type": "json_object" }
                )
                ai_output = json.loads(response.choices[0].message.content)
                
                master_severity = ai_output.get("master_severity", master_severity)
                final_intent = ai_output.get("final_intent", final_intent)
                assigned_department = ai_output.get("assigned_department", assigned_department)
                orchestrator_processed = True
            except Exception as e:
                print(f"Orchestrator OpenAI failed, falling back to local DL/rule engine: {e}")

        # Local Air-Gapped Decision Engine Fallback
        if not orchestrator_processed:
            text_data = aggregated_findings.get("text") or {}
            vision_data = aggregated_findings.get("vision") or {}
            geo_data = aggregated_findings.get("geo") or {}
            
            text_sev = text_data.get("severity", 3)
            vis_sev = vision_data.get("severity", 0)
            text_intent = text_data.get("intent", "").lower()
            vision_tags = [str(t).lower() for t in vision_data.get("tags", [])]
            all_tags_text = " ".join(vision_tags) + " " + text_intent

            # Calculate master severity
            master_severity = max(text_sev, vis_sev)
            if text_data.get("is_emergency") or "fire" in all_tags_text or "chemical" in all_tags_text:
                master_severity = 10
            
            # Determine Department & Final Intent matching the 8 municipal departments
            if any(k in all_tags_text for k in ["fire", "flame", "smoke", "chemical", "spill", "toxic", "gas leak"]):
                assigned_department = "Fire Department"
                final_intent = "hazardous_emergency"
                master_severity = 10
            elif any(k in all_tags_text for k in ["live wire", "power line", "spark", "traffic_signal", "signal"]):
                assigned_department = "Electrical & Traffic Signals"
                final_intent = "traffic_signal_hazard" if "signal" in all_tags_text else "hazardous_emergency"
                master_severity = max(master_severity, 10 if "wire" in all_tags_text or "spark" in all_tags_text else 8)
            elif any(k in all_tags_text for k in ["open_manhole", "manhole", "sewer", "sewage", "choked"]):
                assigned_department = "Sewerage & Drainage"
                final_intent = "open_manhole_hazard" if "manhole" in all_tags_text else "sewerage_drain_choke"
                master_severity = max(master_severity, 9 if "manhole" in all_tags_text else 8)
            elif any(k in all_tags_text for k in ["pipeline", "burst", "geyser", "leak"]):
                assigned_department = "Water Supply"
                final_intent = "pipeline_burst_drainage"
                master_severity = max(master_severity, 9)
            elif any(k in all_tags_text for k in ["waterlogging", "flood", "drain", "water"]):
                assigned_department = "Water Drainage"
                final_intent = "water_drainage_issue"
                master_severity = max(master_severity, 8)
            elif any(k in all_tags_text for k in ["congestion", "gridlock", "heavy_traffic"]):
                assigned_department = "Traffic Control"
                final_intent = "traffic_congestion"
                master_severity = max(master_severity, 6)
            elif any(k in all_tags_text for k in ["pothole", "road", "asphalt", "crater"]):
                assigned_department = "Roads & Infrastructure"
                final_intent = "road_hazard_pothole"
                master_severity = max(master_severity, 7)
            elif any(k in all_tags_text for k in ["garbage", "waste", "trash", "litter", "debris", "bottle"]):
                assigned_department = "Solid Waste & Sanitation"
                final_intent = "sanitation_waste_overflow"
                master_severity = max(master_severity, 5)
            elif any(k in all_tags_text for k in ["tree", "bench", "park", "branch"]):
                assigned_department = "Roads & Infrastructure"
                final_intent = "parks_infrastructure_damage"
                master_severity = max(master_severity, 5)
            else:
                assigned_department = "Roads & Infrastructure"
                final_intent = text_intent or "general_complaint"

        parent_case = db.query(Case).filter(Case.id == task.case_id).first()
        if parent_case:
            is_update = True if parent_case.assigned_department else False
            parent_case.ai_severity = master_severity
            parent_case.ai_intent = final_intent
            parent_case.assigned_department = assigned_department
            parent_case.priority = master_severity
            
            if master_severity > 5:
                parent_case.status = "requires_dispatch"
            else:
                parent_case.status = "in_progress"
                
            db.commit()
            
            # Send Notifications to Department Officials (Email/SMS)
            if assigned_department:
                from app.models.users import User
                from app.services.email import send_department_notification
                from app.services.sms import send_sms_notification
                from app.models.cases import MediaAttachment
                
                attachment = db.query(MediaAttachment).filter(MediaAttachment.case_id == parent_case.id).first()
                attachment_path = attachment.file_url if attachment else None
                
                # Email: department inboxes registered on the Department Emails page (not individual workers)
                from app.services.email import department_alert_emails
                for to_email in department_alert_emails(db, assigned_department):
                    background_tasks.add_task(
                        send_department_notification,
                        to_email,
                        str(parent_case.id),
                        parent_case.title,
                        master_severity,
                        assigned_department,
                        parent_case.ward,
                        parent_case.latitude,
                        parent_case.longitude,
                        attachment_path,
                        is_update
                    )
                # SMS: officials who chose SMS keep getting it as before
                officials = db.query(User).filter(User.department_name == assigned_department).all()
                for official in officials:
                    pref = official.notification_preference or "email"
                    if pref in ["sms", "both"] and official.phone_number:
                        background_tasks.add_task(
                            send_sms_notification,
                            official.phone_number,
                            str(parent_case.id),
                            parent_case.title,
                            master_severity,
                            assigned_department,
                            is_update
                        )
                        
                # Notify Citizen
                citizen = db.query(User).filter(User.id == parent_case.citizen_id).first()
                if citizen:
                    citizen_pref = parent_case.citizen_notification_preference or "email"
                    from app.services.email import send_citizen_email_notification
                    from app.services.sms import send_citizen_sms_notification
                    
                    if citizen_pref in ["email", "both"]:
                        background_tasks.add_task(
                            send_citizen_email_notification,
                            citizen.email,
                            str(parent_case.id),
                            parent_case.title,
                            assigned_department
                        )
                    if citizen_pref in ["sms", "both"] and citizen.phone_number:
                        background_tasks.add_task(
                            send_citizen_sms_notification,
                            citizen.phone_number,
                            str(parent_case.id),
                            parent_case.title,
                            assigned_department
                        )

            from app.api.v1.websockets import manager
            msg = {
                "case_id": str(parent_case.id), 
                "status": parent_case.status, 
                "master_severity": master_severity, 
                "intent": final_intent,
                "assigned_department": assigned_department
            }
            background_tasks.add_task(manager.broadcast, msg)
    return task
