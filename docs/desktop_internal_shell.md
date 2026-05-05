# Desktop Internal Shell Runbook

This desktop shell is an internal supervised review surface for local development.
It is not a complete React product migration, not a production local-provider
release, and not an autonomous campaign runner.

## What It Opens

- Electron opens `desktop/electron/main.cjs`.
- The React shell remains an internal supervised review shell.
- The primary human workspaces are still server-rendered routes:
  - `/app/sessions/{session_id}/keeper`
  - `/app/sessions/{session_id}/investigator/{investigator_id}`
  - `/playtest/sessions/{session_id}/keeper`
- AI output remains draft-only until explicit human review approval.
- Production HTTP provider agents remain disabled; `agent=local` is not exposed.

## Install The Pinned Electron Runtime

From the repository root:

```powershell
npm ci --prefix desktop/electron
```

`desktop/electron/package.json` pins Electron exactly. The launcher still has an
`npx --yes electron@41.1.1` fallback for compatibility, but a clean checkout
should prefer the local install above.

## Start The Electron Shell

```powershell
.\scripts\Start-ElectronShell.ps1
```

Optional:

```powershell
.\scripts\Start-ElectronShell.ps1 -Port 8000 -ScenarioTemplate whispering_guesthouse
```

The wrapper uses `desktop/electron/node_modules/.bin/electron.cmd` and fails
clearly if the local Electron runtime is missing.

## Run Visual Smoke

React shell 1280x720 smoke:

```powershell
.\scripts\Run-ElectronVisualSmoke.ps1 -Target react-shell
```

Server-rendered Keeper and investigator workspace smoke:

```powershell
.\scripts\Run-ElectronVisualSmoke.ps1 -Target app-workspaces -IncludePlaytest
```

Equivalent direct Python helper:

```powershell
.\.venv\Scripts\python.exe scripts\visual_smoke_app_workspaces.py --include-playtest
```

Artifacts are written under `build-artifacts/visual-smoke/`.

## Rebuild The Internal Launcher Exe

Console build:

```powershell
.\scripts\Build-InternalLauncherExe.ps1
```

Windowed build:

```powershell
.\scripts\Build-InternalLauncherExe.ps1 -Windowed
```

Expected output:

```text
build-artifacts/internal-launcher-exe/dist/CoCRunnerInternalLauncher/CoCRunnerInternalLauncher.exe
```

Verify smoke:

```powershell
.\build-artifacts\internal-launcher-exe\dist\CoCRunnerInternalLauncher\CoCRunnerInternalLauncher.exe --smoke-json --smoke-output-file build-artifacts\visual-smoke\internal-launcher-exe-smoke.json
```

## Known Limitations

- React shell is partial / experimental.
- Server-rendered human workspaces remain the primary usable Keeper/player UI.
- Desktop packaging is internal-only; there is no installer, signing, updater, or
  electron-builder release flow.
- Local provider smoke is manual dry-run only and does not enable production
  `agent=local`.
- There is no scheduler, retry loop, autonomous campaign runner, or direct AI
  authoritative mutation path.
