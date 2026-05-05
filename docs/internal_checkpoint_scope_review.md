# Internal Checkpoint Scope Review

This report prepares the Phase 7I internal checkpoint scope. It is a review aid
for a human operator; it does not stage files and does not create a commit.

Generated from local `git status` / `git diff --stat` inspection on 2026-05-05.

## Summary

Recommended checkpoint name:

`checkpoint: supervised AI runtime and internal desktop shell`

Recommended checkpoint positioning:

- Include the supervised AI runtime safety chain.
- Include the internal Electron desktop shell and server-rendered human workspace
  visual smoke support.
- Include docs and tests that explain and guard the current boundary.
- Do not describe this as a production desktop release, full React migration,
  production local-provider release, or autonomous campaign runner.

Explicit actions not performed by this report:

- No `git add` was run.
- No `git commit` was run.
- No build artifacts were deleted or cleaned.
- No runtime behavior was changed.

## Git Status Snapshot

Tracked diff summary:

- 23 tracked files modified.
- `git diff --stat` reports 18,116 insertions and 233 deletions across tracked
  files.
- No tracked deletions were reported by `git diff --name-status`.

Large untracked areas:

- New AI runtime modules and tests under `src/coc_runner/` and `tests/`.
- New desktop shell source under `desktop/`.
- New runbooks under `docs/`.
- New scripts under `scripts/`.
- Generated launcher and visual-smoke artifacts under `CoCRunnerInternalLauncher.exe`,
  `_internal/`, and `build-artifacts/`.

Line-ending warnings appeared for several tracked files (`LF will be replaced by
CRLF the next time Git touches it`). Treat this as a review detail, not a safety
blocker.

## Recommended Scope Included

### A. Supervised AI Runtime

Include these categories together because their safety contracts are tightly
coupled:

- Domain/canonical state support:
  - `src/coc_runner/domain/models.py`
  - `src/coc_runner/domain/secrets.py`
  - `src/coc_runner/domain/canonical_state.py`
  - `src/coc_runner/domain/effects.py`
  - `src/coc_runner/domain/scenario_runtime.py`
- Application services:
  - `src/coc_runner/application/session_service.py`
  - `src/coc_runner/application/session_projection_service.py`
  - `src/coc_runner/application/canonical_state_service.py`
  - `src/coc_runner/application/effect_resolution_service.py`
  - `src/coc_runner/application/scenario_runtime_service.py`
  - `src/coc_runner/application/ai_turn_loop_service.py`
  - `src/coc_runner/application/ai_table_turn_loop_service.py`
  - `src/coc_runner/application/local_llm_service.py`
- API/read surfaces:
  - `src/coc_runner/api/routes/sessions.py`
  - `src/coc_runner/api/routes/web_app.py`
  - `src/coc_runner/api/routes/playtest.py`
  - `src/coc_runner/api/web_app_layout.py`
  - `src/coc_runner/api/playtest_layout.py`
  - `src/coc_runner/api/ai_provenance_panel.py`
  - `src/coc_runner/api/keeper_operator_snapshot_panel.py`
- App construction/config:
  - `src/coc_runner/config.py`
  - `src/coc_runner/main.py`

Safety contracts covered:

- AI cannot directly mutate canonical state.
- Dry-run creates no draft.
- `enqueue_review` creates review drafts only.
- Authoritative state mutation still requires `review_draft_action(... approve)`.
- Stale AI drafts block ordinary approve.
- Explicit stale override requires a reason and applies only to stale provenance.
- Provider output still passes through adapter and validator.
- Provider transport receives only sanitized, role-scoped envelopes.
- Production HTTP provider remains disabled.

### B. Internal Desktop Shell

Include if the checkpoint covers the internal desktop shell:

- Electron wrapper:
  - `desktop/electron/main.cjs`
  - `desktop/electron/package.json`
  - `desktop/electron/package-lock.json`
- React shell/static renderer:
  - `desktop/react_renderer/react-shell-app.js`
  - `desktop/react_renderer/react-shell.css`
  - `desktop/react_renderer/react.production.min.js`
  - `desktop/react_renderer/react-dom.production.min.js`
- Launcher source and desktop scripts:
  - `src/coc_runner/internal_local_launcher.py`
  - `scripts/Build-InternalLauncherExe.ps1`
  - `scripts/Start-ElectronShell.ps1`
  - `scripts/Run-ElectronVisualSmoke.ps1`
  - `scripts/visual_smoke_app_workspaces.py`

Desktop boundary to keep in the commit message:

- This is an internal supervised shell.
- React shell remains partial/experimental.
- Primary human workspaces remain server-rendered routes.
- Electron packaging is more reproducible but is not a production installer.

### C. CLI

Include:

- `src/coc_runner/cli/__init__.py`
- `src/coc_runner/cli/local_provider_smoke.py`

Boundary:

- Manual localhost provider smoke is dry-run only.
- It does not enqueue, approve, run a table loop, resume a table loop, or expose
  production HTTP provider behavior.

### D. Docs / Runbooks

Include:

- `docs/ai_supervised_runtime.md`
- `docs/ai_runtime_commit_readiness.md`
- `docs/desktop_internal_shell.md`
- `docs/internal_checkpoint_scope_review.md`

Docs must continue to say:

- Production provider is disabled.
- Manual local smoke is dry-run only.
- React shell is partial/experimental.
- Server-rendered workspace remains the primary human UI.
- Internal desktop shell is not a production desktop UX release.

### E. Tests

Include all new/modified targeted tests that prove the safety chain:

- `tests/helpers.py`
- `tests/test_ai_turn_loop.py`
- `tests/test_ai_table_turn_loop.py`
- `tests/test_ai_table_turn_loop_api.py`
- `tests/test_supervised_ai_api.py`
- `tests/test_manual_local_provider_smoke_cli.py`
- `tests/test_app_workspace_visual_smoke.py`
- `tests/test_desktop_internal_shell_packaging.py`
- `tests/test_authoritative_execution.py`
- `tests/test_checkpoint_ui.py`
- `tests/test_internal_local_launcher.py`
- `tests/test_keeper_dashboard_ui.py`
- `tests/test_local_llm_service.py`
- `tests/test_rollback.py`
- `tests/test_secret_isolation.py`
- `tests/test_session_progression.py`
- `tests/test_web_app_shell_ui.py`

## Scope Excluded By Default

Do not stage these by default:

- `_internal/`
- `build-artifacts/`
- `build-artifacts/internal-launcher-exe/dist/**`
- `build-artifacts/internal-launcher-exe/build/**`
- `build-artifacts/internal-launcher-exe/spec/**`
- `build-artifacts/visual-smoke/*.png`
- `build-artifacts/visual-smoke/*.json`
- `build-artifacts/visual-smoke/*.db`
- `desktop/electron/node_modules/`
- `test-artifacts/`
- transient logs, caches, temp files, and unrelated AI notes.

If screenshots or exe artifacts are useful for review, prefer publishing them as
external build/release artifacts rather than committing generated trees.

## Binary / Build Artifact Decision Table

| Artifact | Current observation | Recommendation |
| --- | --- | --- |
| `CoCRunnerInternalLauncher.exe` | Untracked root binary, size 2,018,169 bytes, timestamp `2026-04-30T01:49:53.0779867-06:00`, SHA256 `40452530900489E8C7BDBEECCE0BCACEE48B1FBC96959D191BB2225D9ADC1F91`. | Do not stage by default. It is older than the latest build output and should be treated as stale unless intentionally refreshed. |
| `build-artifacts/internal-launcher-exe/dist/CoCRunnerInternalLauncher/CoCRunnerInternalLauncher.exe` | Latest observed build output, size 2,018,521 bytes, timestamp `2026-05-05T02:12:48.4971448-06:00`, SHA256 `26A295E73D3D34E02FD0C3B3A4CB12F66CB0007DB0A00E9F58A0BD9A9B2028AC`. | Keep as generated artifact unless the human explicitly wants to commit a binary bundle. |
| `build-artifacts/internal-launcher-exe/dist/CoCRunnerInternalLauncher/_internal/**` | Large PyInstaller onedir dependency payload. | Do not stage by default. If a runnable binary bundle must be versioned, decide deliberately and include the matching exe plus `_internal` tree. |
| `build-artifacts/visual-smoke/*.png` | Review evidence screenshots for React shell and app workspaces. | Do not stage by default; keep as local review artifacts unless the checkpoint intentionally includes visual evidence. |
| `build-artifacts/visual-smoke/*.json` | Smoke metadata output. | Do not stage by default. |
| `build-artifacts/visual-smoke/*.db` | Temporary visual-smoke databases. | Exclude. |

## High-Risk Files

- `src/coc_runner/application/ai_turn_loop_service.py`: large central runtime
  module containing provider, adapter, validator, stale, and local transport
  contracts. High risk because behavior is broad; covered by AI turn loop,
  supervised API, provider/local, stale, and secret-isolation tests.
- `src/coc_runner/application/ai_table_turn_loop_service.py`: orchestrates
  start/stop/resume table loop behavior. High risk because it must not become a
  scheduler or bypass review; covered by table-loop service/API tests.
- `src/coc_runner/application/session_service.py`: review approval and
  authoritative execution boundary. High risk because stale approve blocker and
  human override live here; covered by authoritative execution and stale tests.
- `src/coc_runner/api/routes/sessions.py`: public/internal HTTP AI routes.
  High risk because production provider/table-loop gates must remain disabled by
  default; covered by supervised API and table-loop API tests.
- `src/coc_runner/api/routes/web_app.py`: large human-facing read surface.
  High risk for accidental secret leakage or misleading UI copy; covered by web
  app shell, keeper dashboard, visual smoke, and secret-isolation tests.
- `src/coc_runner/internal_local_launcher.py` and `desktop/electron/main.cjs`:
  desktop launch path. High risk for product-boundary messaging and reproducible
  launch behavior; covered by internal launcher, desktop packaging, and visual
  smoke tests.

## Test Matrix

| Test file | Main contract | Type |
| --- | --- | --- |
| `tests/test_ai_turn_loop.py` | Single-step AI loop, provider adapters, envelope, validation, stale guards, local provider seams. | Targeted |
| `tests/test_supervised_ai_api.py` | HTTP supervised-step behavior, fake-only production agent restrictions, stale/provider error serialization. | Targeted/API |
| `tests/test_ai_table_turn_loop.py` | Table-loop start, stop policy, resume, service-level provider/local compatibility. | Targeted |
| `tests/test_ai_table_turn_loop_api.py` | Internal table-loop API hard gate, fake-only HTTP behavior, start/resume response shape. | Targeted/API |
| `tests/test_manual_local_provider_smoke_cli.py` | Manual local provider CLI guardrails, dry-run-only behavior, no network in automated tests. | Targeted/CLI |
| `tests/test_app_workspace_visual_smoke.py` | Electron screenshot route override and 1280x720 visual smoke artifacts for React/app workspaces. | Targeted/desktop |
| `tests/test_desktop_internal_shell_packaging.py` | Pinned Electron/package scripts/runbook packaging assumptions. | Targeted/desktop |
| `tests/test_internal_local_launcher.py` | Launcher command selection, pinned Electron preference, exe/smoke assumptions. | Targeted/desktop |
| `tests/test_secret_isolation.py` | Keeper/player secret boundary across views, traces, envelopes, CLI/API output. | Regression/safety |
| `tests/test_authoritative_execution.py` | Human review approve path, reviewed action semantics, stale approve blocker/override. | Regression/safety |
| `tests/test_rollback.py` | Rollback/checkpoint compatibility with canonical state and reviewed actions. | Regression |
| `tests/test_checkpoint_ui.py` | Checkpoint UI/read surface compatibility. | Regression/UI |
| `tests/test_session_progression.py` | Session state version/progression consistency. | Regression |
| `tests/test_keeper_dashboard_ui.py` | Keeper UI/read surface and provenance/snapshot display. | Regression/UI |
| `tests/test_web_app_shell_ui.py` | App shell routes, copy, layout guards, desktop-visible web surfaces. | Regression/UI |
| `tests/test_local_llm_service.py` | Existing local LLM service compatibility with new boundary assumptions. | Regression/local |

## Recommended Commit Message

Title:

```text
checkpoint: supervised AI runtime and internal desktop shell
```

Body draft:

```text
Add the internal supervised AI runtime checkpoint:

- add keeper projection/operator snapshot support and review-safe read surfaces
- add supervised single-step AI loop with dry-run/enqueue-review modes
- add model output adapter, proposal validator, provider envelope, and sanitized provider failure taxonomy
- add AI provenance, state-version stale guard, stale approve blocker, and explicit stale human override
- add hard-gated provider-shaped, local-provider, local HTTP, and manual localhost dry-run seams
- add supervised table-loop start/stop/resume orchestration without scheduler or autonomous progression
- add manual local provider smoke CLI, dry-run only
- add internal Electron shell, pinned Electron launch path, visual smoke scripts, and desktop runbook
- add regression coverage for review gate, secret isolation, stale guards, table-loop API, CLI, desktop shell, and visual smoke

Boundaries:

- not a production provider release
- not an autonomous campaign runner
- not a full React migration
- not a production desktop UX release
- production HTTP provider agents remain disabled
- local provider smoke remains manual dry-run only
```

If splitting is required, use this order:

1. Projection and review safety.
2. AI runtime and provider safety.
3. Table-loop orchestration.
4. Internal desktop shell and visual smoke.
5. Docs and tests.

However, because the current working tree is broad and the test coverage is
cross-cutting, one large checkpoint is probably safer than trying to separate
deeply interdependent files after the fact.

## Suggested Staging Commands

These commands are suggestions only. They were not run by this report.

Runtime/domain/application/API:

```powershell
git add src/coc_runner/domain/models.py src/coc_runner/domain/secrets.py src/coc_runner/domain/canonical_state.py src/coc_runner/domain/effects.py src/coc_runner/domain/scenario_runtime.py
git add src/coc_runner/application/session_service.py src/coc_runner/application/session_projection_service.py src/coc_runner/application/canonical_state_service.py src/coc_runner/application/effect_resolution_service.py src/coc_runner/application/scenario_runtime_service.py src/coc_runner/application/ai_turn_loop_service.py src/coc_runner/application/ai_table_turn_loop_service.py src/coc_runner/application/local_llm_service.py
git add src/coc_runner/api/routes/sessions.py src/coc_runner/api/routes/web_app.py src/coc_runner/api/routes/playtest.py src/coc_runner/api/web_app_layout.py src/coc_runner/api/playtest_layout.py src/coc_runner/api/ai_provenance_panel.py src/coc_runner/api/keeper_operator_snapshot_panel.py
git add src/coc_runner/config.py src/coc_runner/main.py src/coc_runner/internal_local_launcher.py src/coc_runner/cli
```

Desktop shell and scripts:

```powershell
git add desktop/electron/main.cjs desktop/electron/package.json desktop/electron/package-lock.json
git add desktop/react_renderer/react-shell-app.js desktop/react_renderer/react-shell.css desktop/react_renderer/react.production.min.js desktop/react_renderer/react-dom.production.min.js
git add scripts/Start-ElectronShell.ps1 scripts/Run-ElectronVisualSmoke.ps1 scripts/Build-InternalLauncherExe.ps1 scripts/visual_smoke_app_workspaces.py
```

Docs:

```powershell
git add docs/ai_supervised_runtime.md docs/ai_runtime_commit_readiness.md docs/desktop_internal_shell.md docs/internal_checkpoint_scope_review.md
```

Tests:

```powershell
git add tests/helpers.py tests/test_authoritative_execution.py tests/test_checkpoint_ui.py tests/test_internal_local_launcher.py tests/test_keeper_dashboard_ui.py tests/test_local_llm_service.py tests/test_rollback.py tests/test_secret_isolation.py tests/test_session_progression.py tests/test_web_app_shell_ui.py
git add tests/test_ai_turn_loop.py tests/test_ai_table_turn_loop.py tests/test_ai_table_turn_loop_api.py tests/test_supervised_ai_api.py tests/test_manual_local_provider_smoke_cli.py tests/test_app_workspace_visual_smoke.py tests/test_desktop_internal_shell_packaging.py
```

Binary artifacts only if the human intentionally wants them:

```powershell
# Do not run by default. Root exe currently appears older than the latest build-artifacts exe.
# git add CoCRunnerInternalLauncher.exe
```

Usually exclude:

```powershell
# Do not stage by default:
# _internal/
# build-artifacts/
# desktop/electron/node_modules/
# test-artifacts/
```

## Suggested Final Verification Commands

Targeted:

```powershell
.\.venv\Scripts\python.exe -m pytest tests\test_manual_local_provider_smoke_cli.py tests\test_ai_table_turn_loop.py tests\test_ai_table_turn_loop_api.py tests\test_ai_turn_loop.py tests\test_supervised_ai_api.py tests\test_secret_isolation.py tests\test_internal_local_launcher.py tests\test_app_workspace_visual_smoke.py tests\test_desktop_internal_shell_packaging.py -q
```

Broader:

```powershell
.\.venv\Scripts\python.exe -m pytest tests\test_manual_local_provider_smoke_cli.py tests\test_ai_table_turn_loop.py tests\test_ai_table_turn_loop_api.py tests\test_ai_turn_loop.py tests\test_supervised_ai_api.py tests\test_authoritative_execution.py tests\test_secret_isolation.py tests\test_rollback.py tests\test_checkpoint_ui.py tests\test_session_progression.py tests\test_keeper_dashboard_ui.py tests\test_web_app_shell_ui.py tests\test_internal_local_launcher.py tests\test_app_workspace_visual_smoke.py tests\test_desktop_internal_shell_packaging.py -q
```

Visual/manual:

```powershell
.\scripts\Run-ElectronVisualSmoke.ps1 -Target react-shell
.\scripts\Run-ElectronVisualSmoke.ps1 -Target app-workspaces -IncludePlaytest
.\scripts\Build-InternalLauncherExe.ps1
.\build-artifacts\internal-launcher-exe\dist\CoCRunnerInternalLauncher\CoCRunnerInternalLauncher.exe --smoke-json --smoke-output-file build-artifacts\visual-smoke\internal-launcher-exe-smoke.json
```

Latest reported regression before this scope review: 457 passing tests in the
broader Phase 7H subset. Re-run the commands above immediately before committing.

## Human Pre-Commit Checklist

- Confirm whether to commit source-only checkpoint or include any binary
  artifact.
- If committing a binary, decide whether to publish the matching PyInstaller
  onedir bundle externally instead of committing it.
- Verify the root `CoCRunnerInternalLauncher.exe` is not accidentally staged
  while stale.
- Verify `_internal/`, `build-artifacts/`, `test-artifacts/`, and
  `desktop/electron/node_modules/` are not staged unless explicitly intended.
- Re-run targeted and broader test commands.
- Re-run visual smoke if desktop shell files are included.
- Confirm commit body says: not production provider, not autonomous runner, not
  full React migration.

## Known Limitations To Mention

- React shell remains partial/experimental.
- Server-rendered Keeper/investigator routes remain the primary human workspace.
- Electron packaging reproducibility is improved with pinned local Electron, but
  there is no production installer/updater.
- Production HTTP provider remains disabled.
- Manual local provider smoke is dry-run only.
- No scheduler, retry loop, autonomous campaign runner, or production local LLM
  release is included.
- `ai_turn_loop_service.py` remains large and should be extracted in a future
  no-behavior refactor after the checkpoint.

## True Blockers vs Non-Blockers

True blockers to resolve before commit:

- Any failing targeted/broader tests.
- Secret-isolation regression.
- Production provider unexpectedly enabled.
- AI proposal bypassing validator or human review.
- Stale approve blocker or override contract broken.
- Import cycles or application startup failure.
- Accidentally staging stale root exe or full generated dependency trees without
  an explicit decision.

Non-blockers if tests pass:

- Expected dirty worktree before checkpoint.
- Unrelated notes or `.md` files not staged into this checkpoint.
- Large `ai_turn_loop_service.py` size, provided no-behavior extraction is
  deferred.
- Local visual-smoke screenshots and JSON kept as uncommitted artifacts.
