param(
    [string]$HostName = "127.0.0.1",
    [int]$Port = 8000,
    [string]$ServicePython = "",
    [string]$ScenarioTemplate = ""
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $PSScriptRoot
$electronDir = Join-Path $projectRoot "desktop\electron"
$electronBin = Join-Path $electronDir "node_modules\.bin\electron.cmd"
if (-not (Test-Path $electronBin)) {
    throw "Local Electron runtime is not installed. Run: npm ci --prefix `"$electronDir`""
}

if (-not $ServicePython) {
    $venvPython = Join-Path $projectRoot ".venv\Scripts\python.exe"
    if (Test-Path $venvPython) {
        $ServicePython = $venvPython
    }
}

$arguments = @(
    $electronDir,
    "--host", $HostName,
    "--port", [string]$Port
)

if ($ServicePython) {
    $arguments += @("--service-python", $ServicePython)
}
if ($ScenarioTemplate) {
    $arguments += @("--scenario-template", $ScenarioTemplate)
}

Write-Host "Starting Electron supervised review shell:"
Write-Host "$electronBin $($arguments -join ' ')"
& $electronBin @arguments
exit $LASTEXITCODE
