import pika
import json
import logging
import httpx
import time
import os
import sys
import numpy as np

# Configure Ultralytics and OpenCV for headless air-gapped environment
os.environ["YOLO_CONFIG_DIR"] = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".ultralytics"))
import cv2

# Safe check for cv2 headless
if not hasattr(cv2, "imshow"):
    cv2.imshow = lambda *args, **kwargs: None

logging.basicConfig(level=logging.INFO, format="%(asctime)s - VISION_AGENT - %(message)s")

RABBITMQ_URL = "amqp://civic_queue:queue_pass@localhost:5672/?heartbeat=0"
API_WEBHOOK = "http://127.0.0.1:8001/api/v1/agent-tasks"

# Load local YOLOv8 weights (100% offline & air-gapped)
MODEL_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "models", "weights", "yolov8n.pt"))
yolo_model = None

try:
    from ultralytics import YOLO
    if os.path.exists(MODEL_PATH):
        yolo_model = YOLO(MODEL_PATH)
        logging.info(f"Local YOLOv8 model loaded from {MODEL_PATH}")
    else:
        # Fallback to standard weights if not in weights dir
        yolo_model = YOLO("yolov8n.pt")
        logging.info("YOLOv8 initialized with cached weights.")
except Exception as e:
    logging.warning(f"Could not initialize YOLO model: {e}")

# COCO to Civic category mappings
CIVIC_CATEGORY_MAP = {
    "traffic light": ("traffic_signal_hazard", 8),
    "stop sign": ("traffic_sign_obstruction", 7),
    "fire": ("fire_hazard", 10),
    "car": ("vehicle_incident", 6),
    "truck": ("heavy_vehicle_obstruction", 7),
    "bus": ("transit_hazard", 7),
    "motorcycle": ("two_wheeler_incident", 5),
    "bicycle": ("pedestrian_cyclist_hazard", 4),
    "bottle": ("garbage_litter", 4),
    "backpack": ("abandoned_debris", 5),
    "handbag": ("abandoned_debris", 5),
    "chair": ("road_obstruction", 6),
    "bench": ("damaged_civic_infrastructure", 5),
}

def analyze_structural_damage_opencv(image_path: str):
    """
    Evaluates road cracks, potholes, and surface irregularities using OpenCV 
    edge detection, contour sizing, and intensity variance.
    """
    try:
        from app.services.image_io import load_image_bgr
        img = load_image_bgr(image_path)  # Pillow fallback for AVIF/HEIC etc.
        if img is None:
            return 3, ["general_visual_evidence"], "Image could not be decoded by OpenCV."
            
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        
        # 1. Texture & crack density via Laplacian variance
        laplacian_var = cv2.Laplacian(gray, cv2.CV_64F).var()
        
        # 2. Canny edges for structural fractures
        edges = cv2.Canny(gray, 50, 150)
        edge_ratio = np.count_nonzero(edges) / float(gray.size)
        
        # 3. Dark cavity / water accumulation detection
        _, thresh = cv2.threshold(gray, 60, 255, cv2.THRESH_BINARY_INV)
        contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        
        max_contour_area = 0
        if contours:
            max_contour_area = max(cv2.contourArea(c) for c in contours)
        cavity_ratio = max_contour_area / float(gray.size)

        tags = []
        severity = 3
        
        # Scoring based on structural surface damage
        if edge_ratio > 0.12 or laplacian_var > 450:
            tags.append("road_cracks_detected")
            severity = max(severity, 6)
            
        if cavity_ratio > 0.08:
            tags.append("pothole_cavity_detected")
            tags.append("waterlogging_risk")
            severity = max(severity, 8)
        elif cavity_ratio > 0.03:
            tags.append("surface_depression")
            severity = max(severity, 5)
            
        if not tags:
            tags.append("standard_visual_evidence")
            
        return severity, tags, f"Edge density: {edge_ratio:.2%}, Cavity ratio: {cavity_ratio:.2%}"
    except Exception as e:
        logging.error(f"OpenCV structural analysis error: {e}")
        return 4, ["visual_evidence"], "OpenCV analysis fallback."


def process_vision_task(ch, method, properties, body):
    payload = json.loads(body)
    task_id = payload.get("task_id")
    file_url = payload.get("payload", {}).get("file_url")
    media_type = payload.get("payload", {}).get("media_type", "image")
    
    logging.info(f"Received Vision Task {task_id}. Analyzing: {file_url} (Type: {media_type})...")
    
    target_image_path = file_url
    
    # Images and videos go through the same entry point (videos: 5 frames, 3 must agree)
    from app.services.orchestrator import orchestrator
    analysis_res = orchestrator.analyze_media(target_image_path)

    severity = analysis_res.get("severity", 4)
    confidence = float(analysis_res.get("confidence", 0.0) or 0.0)
    tags = analysis_res.get("tags", ["civic_site_media"])
    description = analysis_res.get("description", "Multi-spectral visual analysis complete.")
    detected_objects = analysis_res.get("detected_objects", [])
    model_used = "YOLOv8 + Multi-Spectral CV Engine (Air-Gapped)"

    ai_result = {
        "status": "completed",
        "result_data": {
            "severity": int(severity),
            "confidence": round(confidence, 4),
            "review_status": analysis_res.get("review_status", "auto_alert"),
            "tags": list(tags),
            "intent": analysis_res.get("intent"),
            "department": analysis_res.get("department"),
            "description": description,
            "detected_objects": detected_objects,
            "is_emergency": analysis_res.get("is_emergency", False),
            "model_version": model_used
        }
    }
    
    logging.info(f"Vision analysis complete: Severity {severity}/10, Tags: {list(tags)}. Submitting to Orchestrator...")
    try:
        res = httpx.post(f"{API_WEBHOOK}/{task_id}/result", json=ai_result)
        if res.status_code == 200:
            logging.info("Result successfully accepted by Orchestrator.")
        else:
            logging.error(f"Failed to submit result: {res.text}")
    except Exception as e:
        logging.error(f"Error calling webhook: {e}")
        
    ch.basic_ack(delivery_tag=method.delivery_tag)

def start_worker():
    logging.info("Starting Vision Agent (Local YOLOv8 + OpenCV)...")
    while True:
        try:
            parameters = pika.URLParameters(RABBITMQ_URL)
            parameters.heartbeat = 0
            connection = pika.BlockingConnection(parameters)
            channel = connection.channel()
            
            channel.queue_declare(queue="vision_queue", durable=True)
            channel.basic_qos(prefetch_count=1)
            channel.basic_consume(queue="vision_queue", on_message_callback=process_vision_task)
            
            logging.info("Waiting for tasks in 'vision_queue'. To exit press CTRL+C")
            channel.start_consuming()
        except Exception as e:
            logging.error(f"Vision Agent disconnected: {e}. Reconnecting in 5 seconds...")
            time.sleep(5)

if __name__ == "__main__":
    start_worker()
