[CmdletBinding()]
param(
    [string]$PythonPath = ".venv-baseline\Scripts\python.exe",
    [switch]$SkipFullTests
)

$ErrorActionPreference = "Stop"
$scriptDirectory = Split-Path -Parent $MyInvocation.MyCommand.Path
$backendRoot = Split-Path -Parent $scriptDirectory
$resolvedPython = if ([System.IO.Path]::IsPathRooted($PythonPath)) {
    [System.IO.Path]::GetFullPath($PythonPath)
} else {
    [System.IO.Path]::GetFullPath((Join-Path $backendRoot $PythonPath))
}

if (-not (Test-Path -LiteralPath $resolvedPython)) {
    throw "Python executable not found: $resolvedPython"
}

Set-Location $backendRoot
$env:PYTHONDONTWRITEBYTECODE = "1"

& $resolvedPython --version
if ($LASTEXITCODE -ne 0) { throw "Python version check failed" }

& $resolvedPython -m pip check
if ($LASTEXITCODE -ne 0) { throw "pip check failed" }

& $resolvedPython scripts\check_backend_runtime.py
if ($LASTEXITCODE -ne 0) { throw "Backend runtime check failed" }

& $resolvedPython -m pytest --collect-only -q -p no:cacheprovider
if ($LASTEXITCODE -ne 0) { throw "pytest collection failed" }

if (-not $SkipFullTests) {
    & $resolvedPython -m pytest -q -p no:cacheprovider
    if ($LASTEXITCODE -ne 0) { throw "Full backend pytest failed" }
}
