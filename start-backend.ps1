Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "   Starting CivicCare City Command Center - Backend API   " -ForegroundColor Yellow
Write-Host "   FastAPI & Multi-Agent Vision Engine on Port 8000       " -ForegroundColor Yellow
Write-Host "==========================================================" -ForegroundColor Cyan
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
