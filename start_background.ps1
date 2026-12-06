<#
.SYNOPSIS
    KakaoTalk Chat Summary background launcher (v2.9.25)

.DESCRIPTION
    Launches the GUI app in the background via pythonw (detached from terminal/IDE).
    Right-click -> "Run with PowerShell" in File Explorer, or run:
        .\start_background.ps1

.EXAMPLE
    .\start_background.ps1
#>

$ErrorActionPreference = "Stop"

$projectRoot = $PSScriptRoot
Set-Location $projectRoot

Write-Output "[START] Launching KakaoTalk Chat Summary (v2.9.25) in background..."

# Check required Python packages
python -c "import PySide6, sqlalchemy, hanja" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Output "[INSTALL] Installing Python dependencies from requirements.txt..."
    python -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) {
        Write-Error "Failed to install Python dependencies."
        exit 1
    }
}

if (-not (Test-Path ".env.local")) {
    Write-Output "[INFO] .env.local not found - will be created automatically on startup."
    Write-Output "       Configure your API key via Tools -> Settings in the app."
}

$appArg = "src\app.py"

function Stop-ExistingAppProcesses {
    $existing = Get-CimInstance Win32_Process -Filter "name='python.exe' OR name='pythonw.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -like "*src\app.py*" -or $_.CommandLine -like "*src/app.py*" }

    if ($existing) {
        Write-Output "[STOP] Stopping existing app process..."
        $existing | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
        Start-Sleep -Seconds 1
    }
}

Stop-ExistingAppProcesses

$logDir = Join-Path $projectRoot "logs"
if (-not (Test-Path $logDir)) { New-Item -ItemType Directory -Path $logDir | Out-Null }
$errLog = Join-Path $logDir "startup_stderr.txt"

Start-Process pythonw -ArgumentList $appArg -WorkingDirectory $projectRoot -RedirectStandardError $errLog

Write-Output "[OK] Background launch complete. Check the app window or system tray."
Write-Output "     Error log: logs\startup_stderr.txt"
