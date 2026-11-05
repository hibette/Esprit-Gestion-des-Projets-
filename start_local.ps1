# ==============================================================================
# start_local.ps1 — Démarrage local natif sous Windows (SANS Docker)
# ==============================================================================
$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ProjectRoot

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host " ESPRIT - Gestion des Stages (Démarrage Local Windows)" -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan

# 1. Vérifier si PostgreSQL écoute sur le port 5432
$pgListening = Get-NetTCPConnection -LocalPort 5432 -State Listen -ErrorAction SilentlyContinue
if (-not $pgListening) {
    Write-Host "[1/2] Démarrage du serveur PostgreSQL local (port 5432)..." -ForegroundColor Yellow
    $pgCtl = "C:\Program Files\PostgreSQL\15\bin\pg_ctl.exe"
    $pgData = "C:\Program Files\PostgreSQL\15\data"
    if (Test-Path $pgCtl) {
        & $pgCtl start -D $pgData -w -t 15
    } else {
        Write-Error "PostgreSQL introuvable dans $pgCtl. Veuillez démarrer PostgreSQL manuellement."
    }
} else {
    Write-Host "[1/2] PostgreSQL est déjà actif sur le port 5432." -ForegroundColor Green
}

# 2. Choisir l'interpréteur Python (.venv Windows ou Python système)
$venvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
if (Test-Path $venvPython) {
    $pythonExe = $venvPython
} else {
    $pythonExe = "python"
}

Write-Host "[2/2] Lancement de l'application Flask sur http://localhost:5000 ..." -ForegroundColor Green
& $pythonExe app.py
