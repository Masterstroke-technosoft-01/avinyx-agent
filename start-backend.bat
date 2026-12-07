@echo off
echo ==========================================================
echo    Starting CivicCare City Command Center - Backend API
echo    FastAPI and Multi-Agent Vision Engine on Port 8000
echo ==========================================================
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
