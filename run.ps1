# Starts backend (port 8000) and frontend (port 5173) in two windows. Usage: .\run.ps1 [-Seed]
param([switch]$Seed)
$root = $PSScriptRoot
if ($Seed) { Push-Location "$root\backend"; & .\.venv\Scripts\python "$root\scripts\seed_demo.py"; Pop-Location }
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$root\backend'; .\.venv\Scripts\python -m uvicorn app.main:app --port 8000"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$root\frontend'; npm run dev"
Write-Host "Backend  http://127.0.0.1:8000/docs"
Write-Host "Frontend http://localhost:5173"
