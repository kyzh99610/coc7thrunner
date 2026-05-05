param(
    [ValidateSet("react-shell", "app-keeper", "app-investigator", "app-workspaces", "all")]
    [string]$Target = "react-shell",
    [switch]$IncludePlaytest
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $PSScriptRoot
$electronDir = Join-Path $projectRoot "desktop\electron"
$electronBin = Join-Path $electronDir "node_modules\.bin\electron.cmd"
$artifactDir = Join-Path $projectRoot "build-artifacts\visual-smoke"
$python = Join-Path $projectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    $python = "python"
}

function Invoke-ReactShellSmoke {
    if (-not (Test-Path $electronBin)) {
        throw "Local Electron runtime is not installed. Run: npm ci --prefix `"$electronDir`""
    }
    $null = New-Item -ItemType Directory -Force -Path $artifactDir
    $jsonPath = Join-Path $artifactDir "electron-react-shell-1280x720.json"
    $pngPath = Join-Path $artifactDir "electron-react-shell-1280x720.png"
    $arguments = @(
        $electronDir,
        "--smoke-json", $jsonPath,
        "--smoke-screenshot-file", $pngPath
    )
    Write-Host "Running React shell visual smoke:"
    Write-Host "$electronBin $($arguments -join ' ')"
    & $electronBin @arguments
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }
    Write-Host "React shell visual smoke artifacts:"
    Write-Host $jsonPath
    Write-Host $pngPath
}

function Invoke-AppWorkspaceSmoke {
    $arguments = @("scripts\visual_smoke_app_workspaces.py")
    if ($IncludePlaytest) {
        $arguments += "--include-playtest"
    }
    Write-Host "Running app workspace visual smoke:"
    Write-Host "$python $($arguments -join ' ')"
    Push-Location $projectRoot
    try {
        & $python @arguments
        if ($LASTEXITCODE -ne 0) {
            exit $LASTEXITCODE
        }
    }
    finally {
        Pop-Location
    }
}

switch ($Target) {
    "react-shell" {
        Invoke-ReactShellSmoke
    }
    "app-keeper" {
        Invoke-AppWorkspaceSmoke
    }
    "app-investigator" {
        Invoke-AppWorkspaceSmoke
    }
    "app-workspaces" {
        Invoke-AppWorkspaceSmoke
    }
    "all" {
        Invoke-ReactShellSmoke
        Invoke-AppWorkspaceSmoke
    }
}
