import pika
import json
import logging
import httpx
import time
import os
import sys

# Ensure we can import app.core
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from app.core.queue import publish_task

logging.basicConfig(level=logging.INFO, format="%(asctime)s - TEXT_AGENT - %(message)s")

RABBITMQ_URL = "amqp://civic_queue:queue_pass@localhost:5672/?heartbeat=0"
API_WEBHOOK = "http://127.0.0.1:8000/api/v1/agent-tasks"

def classify_text_offline(text: str):
    """
    Air-gapped NLP heuristic classifier for municipal complaints.
    Operates 100% locally with zero external API calls.
    Maps directly to the 8 official municipal departments.
    """
    text_lower = text.lower()
    
    # 1. Critical Level 10 Emergencies: Active Fire, Smoke & HazMat
    if any(k in text_lower for k in ["fire", "flame", "smoke", "blaze", "burning", "wildfire", "building fire", "explosion", "chemical spill", "toxic", "gas leak", "poisonous", "corrosive spill", "fumes"]):
        return {
            "severity": 10,
            "intent": "hazardous_emergency",
            "is_emergency": True,
            "department": "Fire Department",
            "category": "Fire Department",
            "language": "en"
        }

    # 2. Electrical & Traffic Signals (Live wires, power, broken traffic lights/streetlights)
    if any(k in text_lower for k in ["live wire", "power line", "sparking", "spark", "electrocution", "high voltage", "transformer burst"]):
        return {
            "severity": 10,
            "intent": "hazardous_emergency",
            "is_emergency": True,
            "department": "Electrical & Traffic Signals",
            "category": "Electrical & Traffic Signals",
            "language": "en"
        }

    if any(k in text_lower for k in ["traffic light", "traffic signal", "signal not working", "broken signal", "streetlight", "street light"]):
        return {
            "severity": 8,
            "intent": "traffic_signal_hazard",
            "is_emergency": False,
            "department": "Electrical & Traffic Signals",
            "category": "Electrical & Traffic Signals",
            "language": "en"
        }

    # 3. Sewerage & Drainage (Open Manholes & Choked Sewage Drains)
    if any(k in text_lower for k in ["open manhole", "missing manhole", "manhole cover missing", "uncovered manhole", "manhole"]):
        return {
            "severity": 9,
            "intent": "open_manhole_hazard",
            "is_emergency": True,
            "department": "Sewerage & Drainage",
            "category": "Sewerage & Drainage",
            "language": "en"
        }

    if any(k in text_lower for k in ["sewage", "sewer", "choked drain", "drain choke", "sewage leak", "blocked drain"]):
        return {
            "severity": 8,
            "intent": "sewerage_drain_choke",
            "is_emergency": False,
            "department": "Sewerage & Drainage",
            "category": "Sewerage & Drainage",
            "language": "en"
        }

    # 4. Water Supply (Pressurized Pipeline Bursts & Water Leaks)
    if any(k in text_lower for k in ["pipeline burst", "burst pipe", "water pipe", "pipe leak", "water leak", "main burst"]):
        return {
            "severity": 9,
            "intent": "pipeline_burst_drainage",
            "is_emergency": True,
            "department": "Water Supply",
            "category": "Water Supply",
            "language": "en"
        }

    # 5. Water Drainage (Street Waterlogging & Urban Flooding)
    if any(k in text_lower for k in ["flooding", "waterlogging", "water-logging", "water logging", "drainage overflow", "flooded road"]):
        severity = 8 if any(w in text_lower for w in ["flood", "overflow", "severe"]) else 7
        return {
            "severity": severity,
            "intent": "water_drainage_issue",
            "is_emergency": False,
            "department": "Water Drainage",
            "category": "Water Drainage",
            "language": "en"
        }

    # 6. Traffic Control (Traffic Congestion & Gridlock)
    if any(k in text_lower for k in ["traffic jam", "traffic congestion", "congestion", "gridlock", "bottleneck", "heavy traffic"]):
        return {
            "severity": 6,
            "intent": "traffic_congestion",
            "is_emergency": False,
            "department": "Traffic Control",
            "category": "Traffic Control",
            "language": "en"
        }

    # 7. Roads & Infrastructure (Potholes, Road Damage & Street Infrastructure)
    if any(k in text_lower for k in ["pothole", "crater", "road collapse", "asphalt", "speed breaker", "road crack", "accident", "broken divider"]):
        severity = 8 if any(w in text_lower for w in ["massive", "deep", "fatal", "accident", "danger"]) else 7
        return {
            "severity": severity,
            "intent": "road_hazard_pothole",
            "is_emergency": False,
            "department": "Roads & Infrastructure",
            "category": "Roads & Infrastructure",
            "language": "en"
        }

    # 8. Solid Waste & Sanitation (Overflowing Garbage & Litter)
    if any(k in text_lower for k in ["garbage", "trash", "waste", "dumping", "litter", "bin overflow", "stench", "rotting", "illegal dumping", "debris"]):
        severity = 6 if any(w in text_lower for w in ["overflow", "dumping", "stench", "massive"]) else 5
        return {
            "severity": severity,
            "intent": "sanitation_waste_overflow",
            "is_emergency": False,
            "department": "Solid Waste & Sanitation",
            "category": "Solid Waste & Sanitation",
            "language": "en"
        }

    # Roads & Infrastructure (Fallen trees, footpaths, street amenities, general fallback)
    if any(k in text_lower for k in ["fallen tree", "tree fell", "broken branch", "storm debris", "park bench", "playground", "broken fence", "footpath", "footbridge"]):
        severity = 7 if any(w in text_lower for w in ["fallen tree", "blocking road", "collapse"]) else 5
        return {
            "severity": severity,
            "intent": "parks_infrastructure_damage",
            "is_emergency": False,
            "department": "Roads & Infrastructure",
            "category": "Roads & Infrastructure",
            "language": "en"
        }

    # Default general civic issue
    return {
        "severity": 4,
        "intent": "general_civic_complaint",
        "is_emergency": False,
        "department": "Roads & Infrastructure",
        "category": "Roads & Infrastructure",
        "language": "en"
    }

def process_text_task(ch, method, properties, body):
    payload = json.loads(body)
    task_id = payload.get("task_id")
    text_content = payload.get("payload", {}).get("description", "")
    
    logging.info(f"Received Text Task {task_id}. Analyzing text: '{text_content}'...")
    
    severity = 3
    intent = "general_complaint"
    is_emergency = False
    language = "en"
    
    from dotenv import load_dotenv
    load_dotenv()
    api_key = os.getenv("OPENAI_API_KEY")
    
    if api_key:
        try:
            import openai
            client = openai.OpenAI(api_key=api_key)
            prompt = f"""
            Analyze the following civic complaint text. 
            Determine the severity on a scale of 1-10. 
            Determine the intent (e.g., 'hazardous_emergency', 'pothole', 'noise_complaint').
            Determine if it is an emergency (boolean).
            Identify the language.
            Return the result as JSON with keys: severity, intent, is_emergency, language.
            
            Text: '{text_content}'
            """
            response = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[{"role": "user", "content": prompt}],
                response_format={ "type": "json_object" }
            )
            ai_output = json.loads(response.choices[0].message.content)
            
            severity = ai_output.get("severity", severity)
            intent = ai_output.get("intent", intent)
            is_emergency = ai_output.get("is_emergency", is_emergency)
            language = ai_output.get("language", language)
            
            if is_emergency:
                logging.warning("CRITICAL EMERGENCY DETECTED IN TEXT BY AI!")
                
        except Exception as e:
            logging.error(f"OpenAI API failed, falling back to local NLP classifier: {e}")
            offline_res = classify_text_offline(text_content)
            severity = offline_res["severity"]
            intent = offline_res["intent"]
            is_emergency = offline_res["is_emergency"]
            language = offline_res["language"]
    else:
        # 100% Offline / Air-Gapped Classifier
        logging.info("Running local air-gapped NLP classifier...")
        offline_res = classify_text_offline(text_content)
        severity = offline_res["severity"]
        intent = offline_res["intent"]
        is_emergency = offline_res["is_emergency"]
        language = offline_res["language"]
        if is_emergency:
            logging.warning("CRITICAL EMERGENCY DETECTED IN TEXT!")
            
    ai_result = {
        "status": "completed",
        "result_data": {
            "severity": severity,
            "intent": intent,
            "language": language,
            "is_emergency": is_emergency,
            "model_version": "Local Air-Gapped NLP Rule Engine" if not api_key else "gpt-4o-mini"
        }
    }
    
    # 1. Update Orchestrator with the text result
    logging.info(f"Text analysis complete (Severity: {severity}, Intent: {intent}). Submitting to Orchestrator...")
    try:
        httpx.post(f"{API_WEBHOOK}/{task_id}/result", json=ai_result)
    except Exception as e:
        logging.error(f"Error calling webhook: {e}")
        
    # 2. EMERGENCY ROUTING (Orchestrator Role of the Text Agent)
    if is_emergency:
        logging.info("Routing task immediately to the Critical/Emergency Agent Pool!")
        emergency_payload = {
            "case_id": payload.get("case_id"),
            "original_task": task_id,
            "threat_level": "extreme"
        }
        publish_task("emergency_queue", emergency_payload)
        
    ch.basic_ack(delivery_tag=method.delivery_tag)

def start_worker():
    logging.info("Starting Text-Analytics Agent...")
    while True:
        try:
            parameters = pika.URLParameters(RABBITMQ_URL)
            parameters.heartbeat = 0
            connection = pika.BlockingConnection(parameters)
            channel = connection.channel()
            
            channel.queue_declare(queue="text_queue", durable=True)
            channel.basic_qos(prefetch_count=1)
            channel.basic_consume(queue="text_queue", on_message_callback=process_text_task)
            
            logging.info("Waiting for text tasks in 'text_queue'. To exit press CTRL+C")
            channel.start_consuming()
        except Exception as e:
            logging.error(f"Text Agent disconnected: {e}. Reconnecting in 5 seconds...")
            time.sleep(5)

if __name__ == "__main__":
    start_worker()
