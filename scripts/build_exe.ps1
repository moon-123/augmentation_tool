#Requires -Version 5.1
<#
.SYNOPSIS
    Build ds-tool Windows EXE using PyInstaller.

.DESCRIPTION
    Installs PyInstaller (if missing), runs the spec file, and verifies output.
    Run from the project root directory.

.EXAMPLE
    .\scripts\build_exe.ps1
#>

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Push-Location $ProjectRoot

try {
    Write-Host "=== ds-tool EXE Build ===" -ForegroundColor Cyan

    # 1. Check Python
    Write-Host "`n[1/4] Checking Python..." -ForegroundColor Yellow
    $py = python --version 2>&1
    Write-Host "  $py"

    # 2. Ensure PyInstaller is installed
    Write-Host "`n[2/4] Checking PyInstaller..." -ForegroundColor Yellow
    $hasPyInstaller = pip show pyinstaller 2>$null
    if (-not $hasPyInstaller) {
        Write-Host "  Installing PyInstaller..."
        pip install pyinstaller --quiet
    }
    $piVer = python -c "import PyInstaller; print(PyInstaller.__version__)" 2>&1
    Write-Host "  PyInstaller $piVer"

    # 3. Run PyInstaller
    Write-Host "`n[3/4] Building EXE..." -ForegroundColor Yellow
    pyinstaller ds_tool.spec --noconfirm --clean
    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller build failed (exit code $LASTEXITCODE)"
    }

    # 4. Verify output
    Write-Host "`n[4/4] Verifying build..." -ForegroundColor Yellow
    $exePath = Join-Path $ProjectRoot "dist\ds_tool\ds_tool.exe"
    if (Test-Path $exePath) {
        $size = (Get-Item $exePath).Length / 1MB
        Write-Host "  OK: $exePath ($([math]::Round($size, 1)) MB)" -ForegroundColor Green
    } else {
        throw "EXE not found at $exePath"
    }

    Write-Host "`n=== Build complete ===" -ForegroundColor Green
    Write-Host "Run:  dist\ds_tool\ds_tool.exe"
}
finally {
    Pop-Location
}
