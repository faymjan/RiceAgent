[CmdletBinding()]
param(
    [string]$VenvPath = ".venv-baseline",
    [switch]$UseMaintainedDependencies
)

$ErrorActionPreference = "Stop"
$scriptDirectory = Split-Path -Parent $MyInvocation.MyCommand.Path
$backendRoot = Split-Path -Parent $scriptDirectory
$resolvedVenv = if ([System.IO.Path]::IsPathRooted($VenvPath)) {
    [System.IO.Path]::GetFullPath($VenvPath)
} else {
    [System.IO.Path]::GetFullPath((Join-Path $backendRoot $VenvPath))
}

if (Test-Path -LiteralPath $resolvedVenv) {
    throw "Refusing to reuse an existing environment: $resolvedVenv"
}

Set-Location $backendRoot
& py -3.12 -m venv $resolvedVenv
if ($LASTEXITCODE -ne 0) { throw "Python 3.12 virtual environment creation failed" }

$python = Join-Path $resolvedVenv "Scripts\python.exe"
& $python -m pip install --upgrade "pip==26.2.1"
if ($LASTEXITCODE -ne 0) { throw "pip bootstrap failed" }

$requirements = if ($UseMaintainedDependencies) {
    Join-Path $backendRoot "requirements-dev.txt"
} else {
    Join-Path $backendRoot "requirements-lock.txt"
}
if (-not (Test-Path -LiteralPath $requirements)) {
    throw "Dependency definition not found: $requirements"
}

& $python -m pip install -r $requirements
if ($LASTEXITCODE -ne 0) { throw "Backend dependency installation failed" }

& $python scripts\check_backend_runtime.py
if ($LASTEXITCODE -ne 0) { throw "Backend runtime check failed" }

Write-Host "Backend development environment created at $resolvedVenv"
