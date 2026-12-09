# Create Python virtual environment inside backend/venv and install dependencies
$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ScriptDir

if (-not (Test-Path "venv")) {
    Write-Host "Creating Python virtual environment in backend\venv..."
    python -m venv venv
}

Write-Host "Installing dependencies from requirements.txt..."
$env:PYO3_USE_ABI3_FORWARD_COMPATIBILITY = "1"
& .\venv\Scripts\python.exe -m pip install --upgrade pip
& .\venv\Scripts\pip.exe install -r requirements.txt

Write-Host "Done! Activate with: .\venv\Scripts\Activate.ps1"
