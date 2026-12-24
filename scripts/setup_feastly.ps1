<#
.SYNOPSIS
    Interactive Windows PowerShell setup script for FEASTLY Food Delivery Platform.
    Safe by design: never overwrites existing .env credentials or deletes existing databases.
#>

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

Write-Host "`n=== FEASTLY Setup Wizard (Cravings Delivered.) ===" -ForegroundColor DarkYellow

# 1. Check Python installation
Write-Host "[1/9] Checking Python installation..." -ForegroundColor Cyan
$pyVersion = python --version 2>&1
if ($LASTEXITCODE -ne 0) {
    Write-Error "Python is not installed or not in PATH. Please install Python 3.13+."
    exit 1
}
Write-Host "  Found: $pyVersion" -ForegroundColor Green

# 2. Create Virtual Environment
Write-Host "[2/9] Setting up virtual environment..." -ForegroundColor Cyan
if (-not (Test-Path "$ProjectRoot\venv\Scripts\python.exe")) {
    python -m venv venv
    Write-Host "  Created venv." -ForegroundColor Green
} else {
    Write-Host "  Existing venv preserved." -ForegroundColor Yellow
}

$VenvPy = "$ProjectRoot\venv\Scripts\python.exe"
$VenvPip = "$ProjectRoot\venv\Scripts\pip.exe"
$VenvFlask = "$ProjectRoot\venv\Scripts\flask.exe"

# 3. Install compatible requirements
Write-Host "[3/9] Installing Python dependencies..." -ForegroundColor Cyan
& $VenvPip install --upgrade pip | Out-Null
& $VenvPip install -r requirements.txt

# 4. Check MySQL Service
Write-Host "[4/9] Checking MySQL Windows service..." -ForegroundColor Cyan
$mysqlSvc = Get-Service *mysql* -ErrorAction SilentlyContinue | Select-Object -First 1
if ($null -eq $mysqlSvc) {
    Write-Warning "No MySQL Windows service detected. Ensure MySQL 8.0 is installed and running on localhost:3306."
} elseif ($mysqlSvc.Status -ne "Running") {
    Write-Host "  Starting MySQL service ($($mysqlSvc.Name))..." -ForegroundColor Yellow
    Start-Service $mysqlSvc.Name
} else {
    Write-Host "  MySQL service '$($mysqlSvc.Name)' is Running." -ForegroundColor Green
}

# 5. Interactive .env configuration (never overwrite existing .env)
Write-Host "[5/9] Checking .env configuration..." -ForegroundColor Cyan
$EnvPath = "$ProjectRoot\.env"
if (Test-Path $EnvPath) {
    Write-Host "  Existing .env found and preserved (no credentials overwritten)." -ForegroundColor Yellow
} else {
    $DbHost = Read-Host "  DB_HOST [localhost]"
    if ([string]::IsNullOrWhiteSpace($DbHost)) { $DbHost = "localhost" }

    $DbPort = Read-Host "  DB_PORT [3306]"
    if ([string]::IsNullOrWhiteSpace($DbPort)) { $DbPort = "3306" }

    $DbName = Read-Host "  DB_NAME [food_delivery_db]"
    if ([string]::IsNullOrWhiteSpace($DbName)) { $DbName = "food_delivery_db" }

    $DbUser = Read-Host "  DB_USER [food_user]"
    if ([string]::IsNullOrWhiteSpace($DbUser)) { $DbUser = "food_user" }

    $DbPassSecure = Read-Host "  DB_PASSWORD (for MySQL user '$DbUser')" -AsSecureString
    $DbPass = [Runtime.InteropServices.Marshal]::PtrToStringAuto(
        [Runtime.InteropServices.Marshal]::SecureStringToBSTR($DbPassSecure)
    )

    # 6. Generate cryptographically secure Flask SECRET_KEY
    Write-Host "[6/9] Generating secure Flask SECRET_KEY..." -ForegroundColor Cyan
    $SecretKey = & $VenvPy -c "import secrets; print(secrets.token_urlsafe(48))"

    $EnvContent = @"
FLASK_APP=run.py
FLASK_DEBUG=False
SECRET_KEY=$SecretKey
DB_HOST=$DbHost
DB_PORT=$DbPort
DB_NAME=$DbName
DB_USER=$DbUser
DB_PASSWORD=$DbPass
RAZORPAY_KEY_ID=
RAZORPAY_KEY_SECRET=
RAZORPAY_WEBHOOK_SECRET=
MAIL_SERVER=
MAIL_PORT=587
MAIL_USERNAME=
MAIL_PASSWORD=
MAIL_USE_TLS=True
APP_TIMEZONE=Asia/Kolkata
"@
    Set-Content -Path $EnvPath -Value $EnvContent -Encoding UTF8
    Write-Host "  .env created securely." -ForegroundColor Green
}

# 7. Test Database Connectivity
Write-Host "[7/9] Testing MySQL database connectivity..." -ForegroundColor Cyan
& $VenvPy -c "from app import create_app; from app.extensions import db; from sqlalchemy import text; app = create_app(); ctx = app.app_context(); ctx.push(); db.session.execute(text('SELECT 1')); print('  MySQL connection OK!')"
if ($LASTEXITCODE -ne 0) {
    Write-Error "Could not connect to MySQL. Ensure database/setup.sql has been executed and .env credentials are valid."
    exit 1
}

# 8. Run Migrations & Import Sample Data
Write-Host "[8/9] Running database migrations and seeding sample data..." -ForegroundColor Cyan
if (Test-Path "$ProjectRoot\migrations\versions") {
    & $VenvFlask db upgrade
} else {
    & $VenvPy -c "from app import create_app; from app.extensions import db; app = create_app(); app.app_context().push(); db.create_all()"
}
& $VenvPy database\seed.py

# 9. Start Application
Write-Host "[9/9] Setup complete! Starting FEASTLY server at http://127.0.0.1:5000 ..." -ForegroundColor Green
& $VenvPy run.py
