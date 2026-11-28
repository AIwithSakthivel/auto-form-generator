# Run the claim-form app on this PC.
#   .\run_local.ps1         -> only this laptop:            http://localhost:8000
#   .\run_local.ps1 -Lan    -> phones/PCs on the same Wi-Fi: http://<this laptop's IP>:8000
# Settings come from .env. Stop with Ctrl+C.
param([switch]$Lan)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (-not (Test-Path '.venv\Scripts\python.exe')) {
    Write-Host 'Creating .venv and installing requirements...'
    & "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe" -m venv .venv
    & '.venv\Scripts\python.exe' -m pip install -r requirements.txt
}
if (-not (Test-Path '.env')) { Write-Warning '.env not found - the app needs it (API key, sign-in).' }

$bindHost = '127.0.0.1'
if ($Lan) {
    $bindHost = '0.0.0.0'
    $ips = Get-NetIPConfiguration | Where-Object { $_.IPv4DefaultGateway -and $_.NetAdapter.Status -eq 'Up' } |
           ForEach-Object { $_.IPv4Address.IPAddress }
    Write-Host ''
    Write-Host 'Share this address (same Wi-Fi only):' -ForegroundColor Cyan
    foreach ($ip in $ips) { Write-Host "    http://${ip}:8000" -ForegroundColor Green }
    Write-Host 'If it does not open on the other device, allow Python through Windows Firewall (see app\README.md).'
    Write-Host ''
}
& '.venv\Scripts\python.exe' -m uvicorn app.main:app --host $bindHost --port 8000 --reload --reload-dir app --reload-dir kvp_pipeline
