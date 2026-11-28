# Share the app over the internet for testing (temporary Cloudflare quick tunnel - no account needed).
#   .\share_test.ps1
# Opens the app in a second window, then prints a public https://....trycloudflare.com link here.
# The link works only while BOTH windows stay open and the laptop is on; it changes every time.
# Stop: Ctrl+C here, then close the app window.
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$cf = "$env:LOCALAPPDATA\Programs\cloudflared\cloudflared.exe"
if (-not (Test-Path $cf)) { throw "cloudflared not found at $cf" }

$listening = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
if (-not $listening) {
    Write-Host 'Starting the app in a new window...'
    Start-Process powershell -ArgumentList '-NoExit', '-NoProfile', '-Command',
        "Set-Location '$PSScriptRoot'; & '.venv\Scripts\python.exe' -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --proxy-headers --forwarded-allow-ips 127.0.0.1"
    for ($i = 0; $i -lt 30 -and -not (Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue); $i++) { Start-Sleep 1 }
} else { Write-Host 'App already running on port 8000.' }

Write-Host 'Opening the public link (look for https://...trycloudflare.com below)...' -ForegroundColor Cyan
& $cf tunnel --no-autoupdate --url http://127.0.0.1:8000 2>&1 | ForEach-Object {
    $line = "$_"
    if ($line -match 'https://[a-z0-9-]+\.trycloudflare\.com') {
        Write-Host ''
        Write-Host "  Share this link:  $($Matches[0])" -ForegroundColor Green
        Write-Host ''
    }
}
