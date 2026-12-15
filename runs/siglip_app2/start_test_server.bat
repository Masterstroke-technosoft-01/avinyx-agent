@echo off
REM Test backend = app copy with SigLIP flood + garbage (runs\siglip_app2\copy). Live app\ is not used.
REM Runs from the project root so .env is found; port 8002 so the live backend (8001) can keep running.
cd /d D:\Civic_System_agent
set YOLO_CONFIG_DIR=D:\Civic_System_agent\.ultralytics
.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir runs\siglip_app2\copy --host 127.0.0.1 --port 8002
