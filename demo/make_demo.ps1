# Builds the narrated, highlighted demo video: narration audio -> screen recording -> merged MP4.
# Prereq: backend (8000) and frontend (5173) running, data freshly seeded (.\run.ps1 -Seed).
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
New-Item -ItemType Directory -Force out | Out-Null
$py = Join-Path $PSScriptRoot "tools\Scripts\python.exe"

node -e "import('./narration.mjs').then(m=>require('fs').writeFileSync('out/narration.json',JSON.stringify(m.N)))"
& $py make_audio.py
if ($LASTEXITCODE) { throw "audio failed" }
node record_demo.mjs
if ($LASTEXITCODE) { throw "recording failed" }
& $py mux.py
Write-Host "Done: $PSScriptRoot\out\assura_demo_narrated.mp4"
