import os
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from app.api.v1.api import api_router
from app.core.config import settings
from app.core.logging import logger

app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    openapi_url=f"{settings.API_V1_STR}/openapi.json"
)

# Enable CORS for frontend applications (Next.js)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:4000",
        "http://127.0.0.1:4000",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "*"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global exception handler to prevent leaking sensitive tracebacks
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"success": False, "error": {"code": "INTERNAL_SERVER_ERROR", "message": "An unexpected error occurred."}},
    )

app.include_router(api_router, prefix=settings.API_V1_STR)

os.makedirs("uploads", exist_ok=True)
app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")

import threading
from app.workers.text_agent import start_worker as start_text_agent
from app.workers.critical_agent import start_worker as start_critical_agent
from app.workers.geo_agent import start_worker as start_geo_agent
from app.workers.vision_agent import start_worker as start_vision_agent

@app.on_event("startup")
def ensure_department_email_table():
    """Department Emails page table (alembic d3e7a1c90b12); created here too so a fresh install works without a migration."""
    try:
        from app.core.database import engine
        from app.models.notifications import DepartmentNotificationEmail
        DepartmentNotificationEmail.__table__.create(bind=engine, checkfirst=True)
    except Exception as ex:
        logger.error(f"Could not create department_notification_emails table: {ex}")


@app.on_event("startup")
def startup_event():
    print("Preloading AI Vision models...")
    try:
        from app.services.agents.water_drainage_agent import get_waterlogging_model, get_waterlogging_v2_model, get_waterlogging_v6_model, get_main_flood_model, get_manhole_model
        from app.services.agents.sanitation_agent import get_garbage_model, get_yolov5_garbage_model
        from app.services.agents.road_safety_agent import get_pothole_model
        from app.services.agents.fire_agent import get_fire_model
        from app.services.orchestrator import yolo_model, get_unified_civic_model
        import numpy as np

        get_waterlogging_model()
        get_waterlogging_v2_model()
        get_waterlogging_v6_model()
        get_main_flood_model({})
        get_manhole_model()
        get_garbage_model()
        get_yolov5_garbage_model()
        get_pothole_model()
        get_fire_model()
        get_unified_civic_model()
        if yolo_model:
            yolo_model(np.zeros((224, 224, 3), dtype=np.uint8), verbose=False)
        print("AI Vision models preloaded.")
    except Exception as e:
        logger.warning(f"Model preload warning: {e}")

    print("Starting AI Agent Workers in the background...")
    
    agents = [
        ("Text Agent", start_text_agent),
        ("Critical Agent", start_critical_agent),
        ("Geo Agent", start_geo_agent),
        ("Vision Agent", start_vision_agent)
    ]
    
    for name, agent_func in agents:
        thread = threading.Thread(target=agent_func, daemon=True, name=name)
        thread.start()
        print(f"[{name}] thread started.")

@app.get("/")
def read_root():
    return {"message": "Welcome to the Civic System API"}
