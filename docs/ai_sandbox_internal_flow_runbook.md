# AI Sandbox Internal Flow Runbook

## Scope

This is an internal developer runbook for reproducing the current AI sandbox
preview pipeline from selection planning through live battle report visual
smoke.

This runbook is not production UI, not production AI sandbox, and not an
autonomous campaign runner. It does not create canonical actors, does not auto
approve proposals, does not table-loop, and does not mutate authoritative
state. The live preview section reads an existing session from the local DB, but
the expected result is dry-run only with no DB write.

Machine-readable boundary phrase: no auto approve; no table-loop; no authoritative mutation.

Generated artifacts go under `build-artifacts/` and should not be committed. In
particular, do not stage artifacts, screenshots, local model files, launcher
outputs, or build directories.

## Prerequisites

- Run commands from the project root: `D:\dev\coc7thrunner`.
- Use Windows PowerShell.
- Use the repo virtualenv: `.\.venv\Scripts\python.exe`.
- Set Unicode output before CLI commands:

```powershell
$env:PYTHONIOENCODING = "utf-8"
```

- Optional existing DB for live preview:
  - `sqlite:///./data/coc_runner.db`
- Local llama.cpp server binary:
  - `D:\tools\llama.cpp\current\llama-server.exe`
- Local model:
  - `D:\models\Qwen3.6-35B-A3B-Q4_K_M.gguf`
- Dev-only shim:
  - `scripts/local_provider_generate_shim.py`

Do not commit generated artifacts from `build-artifacts/`.

## Safety Rules

- No production `agent=local`.
- No production API route.
- No production UI button.
- No canonical investigator creation.
- No `DraftAction` / `ReviewedAction` creation.
- No approve / no auto approve.
- No table-loop / scheduler.
- No authoritative mutation.
- All local endpoints must be localhost.
- Stop local processes after smoke.
- Verify DB before and after live preview.
- Scan artifacts for raw/secret markers.
- Treat DB state mismatch as a blocker.
- Treat forbidden marker scan failure as a blocker.

## Part 1: Selection Preview

This creates artifact-only scenario, party, investigator, and model-profile
previews. It does not create canonical actors and does not write DB state.

```powershell
$env:PYTHONIOENCODING = "utf-8"

.\.venv\Scripts\python.exe -m coc_runner.cli.ai_sandbox_selection_preview `
  --sample fog-hotel `
  --investigators 2 `
  --seed 42 `
  --output-json build-artifacts\local-model-baseline\selection\selection-preview.json `
  --output-md build-artifacts\local-model-baseline\selection\selection-preview.md
```

Expected:

- JSON artifact is written.
- Markdown artifact is written.
- Output says artifact-only / not canonical actors / no DB write / no auto approve.
- Public preview excludes KP-only premise and hidden facts.
- Public investigator previews exclude private backgrounds.

## Part 2: Selection HTML

This renders the selection JSON/Markdown into a standalone local HTML artifact.
Markdown is treated as escaped text, not executable HTML.

```powershell
.\.venv\Scripts\python.exe -m coc_runner.cli.ai_sandbox_selection_report_html `
  --selection-json build-artifacts\local-model-baseline\selection\selection-preview.json `
  --selection-markdown build-artifacts\local-model-baseline\selection\selection-preview.md `
  --output build-artifacts\local-model-baseline\selection\selection-preview.html `
  --title "雾港旅店的低语 · AI Sandbox Selection Preview"
```

Expected:

- Standalone local HTML artifact.
- Scenario, party, and investigator cards are visible.
- Keeper-only section is collapsed and clearly labeled.
- Private background is not shown in public investigator cards.
- Page remains artifact-only and not production UI.

## Part 3: Selection Visual Smoke

This captures a local screenshot and source-level smoke JSON for the selection
HTML artifact. It does not start the app, DB, model, shim, provider, API, or
table-loop.

```powershell
.\.venv\Scripts\python.exe scripts\visual_smoke_sandbox_selection_report.py `
  --html build-artifacts\local-model-baseline\selection\selection-preview.html `
  --output-dir build-artifacts\local-model-baseline\selection-visual `
  --width 1280 `
  --height 720
```

Expected:

- PNG screenshot is written.
- JSON smoke result is written.
- Required text checks pass.
- Public forbidden marker scan passes.
- Global raw/secret/provider marker scan passes.
- Misleading production/autonomous wording scan passes.

## Part 4: Start llama-server

Start the local model server in a separate PowerShell window. This is a
developer-only prerequisite for live preview. The server must bind to localhost
and must use `--reasoning off` for the Qwen3.6 baseline.

```powershell
& "D:\tools\llama.cpp\current\llama-server.exe" `
  -m "D:\models\Qwen3.6-35B-A3B-Q4_K_M.gguf" `
  --host 127.0.0.1 `
  --port 8080 `
  -ngl 999 `
  -c 4096 `
  --flash-attn on `
  --reasoning off
```

Notes:

- `--reasoning off` is required for Qwen3.6 dry-run compatibility.
- Do not use a public/cloud endpoint.
- Stop this process after the smoke.

Probe:

```powershell
Invoke-WebRequest http://127.0.0.1:8080/v1/models -UseBasicParsing -TimeoutSec 10
```

Expected:

- `/v1/models` returns HTTP 200.
- The model is loaded before starting the shim.

## Part 5: Start dev-only shim

Start the dev-only shim in another PowerShell window. It must bind to localhost
and proxy only to the localhost llama-server endpoint.

```powershell
$env:PYTHONIOENCODING = "utf-8"

.\.venv\Scripts\python.exe scripts\local_provider_generate_shim.py `
  --host 127.0.0.1 `
  --port 11500 `
  --mode upstream `
  --upstream-format openai-chat `
  --upstream-url http://127.0.0.1:8080/v1/chat/completions `
  --model local-qwen36-35b-q4 `
  --allow-upstream-network `
  --upstream-timeout-seconds 90
```

Notes:

- localhost only.
- dev-only shim.
- Do not expose externally.
- Stop this process after smoke.

## Part 6: Live Preview

Use the richer session from the previous smoke unless unavailable:

```text
DB: sqlite:///./data/coc_runner.db
Session: session-bd09b19a8aeb4d07a915a707444a2713
Scenario: 雾港旅店的低语
Scene: 旅店账房
Players: investigator-1, investigator-2
```

Before running, record:

- `state_version`
- `draft_count`
- `reviewed_count`
- `authoritative_count`

Command:

```powershell
$env:PYTHONIOENCODING = "utf-8"

.\.venv\Scripts\python.exe -m coc_runner.cli.ai_sandbox_live_preview `
  --db-url sqlite:///./data/coc_runner.db `
  --session-id session-bd09b19a8aeb4d07a915a707444a2713 `
  --scenario-title "雾港旅店的低语" `
  --scene-label "旅店账房" `
  --state-version 2 `
  --base-url http://127.0.0.1:11500 `
  --keeper `
  --player investigator-1 `
  --player investigator-2 `
  --output build-artifacts\local-model-baseline\live\live-sandbox-preview.md `
  --json-output build-artifacts\local-model-baseline\live\live-sandbox-read-model.json `
  --artifact-dir build-artifacts\local-model-baseline\live `
  --timeout-seconds 15
```

Expected:

- Exit code `0`.
- `turns=3`.
- `stop_reason=manual_review_required`.
- `can_continue=false`.
- Battle report lines say dry-run / waiting human review / not authoritative.
- Generated summary and dry-run JSON artifacts are written under
  `build-artifacts\local-model-baseline\live`.
- DB post-check equals pre-check.

## Part 7: Battle Report HTML

Render the live preview read model and markdown preview into a standalone local
HTML artifact.

```powershell
.\.venv\Scripts\python.exe -m coc_runner.cli.ai_sandbox_report_html `
  --read-model build-artifacts\local-model-baseline\live\live-sandbox-read-model.json `
  --preview-markdown build-artifacts\local-model-baseline\live\live-sandbox-preview.md `
  --output build-artifacts\local-model-baseline\live-html\live-sandbox-report.html `
  --title "雾港旅店的低语 · AI Sandbox Preview"
```

Expected:

- Standalone HTML artifact.
- Battle report cards are rendered.
- Safety panel is visible.
- Technical metadata is collapsed.
- No raw/secret/provider markers appear.

## Part 8: Battle Report Visual Smoke

Capture a local screenshot and source-level smoke JSON for the battle report
HTML artifact.

```powershell
.\.venv\Scripts\python.exe scripts\visual_smoke_sandbox_report.py `
  --html build-artifacts\local-model-baseline\live-html\live-sandbox-report.html `
  --output-dir build-artifacts\local-model-baseline\live-visual `
  --width 1280 `
  --height 720
```

Expected:

- 1280x720 screenshot is written.
- Smoke JSON is written.
- Source checks pass.
- Forbidden marker scan passes.
- No misleading autonomous wording appears.

## Cleanup

- Stop the shim process that was started for this smoke.
- Stop the llama-server process that was started for this smoke.
- Confirm ports `8080` and `11500` are closed if they were started for the
  smoke.
- Do not kill unrelated user processes.

## Final Verification

- DB post-check equals pre-check.
- Generated artifacts are under `build-artifacts/`.
- `git status --short` should show only expected untracked artifacts.
- Do not stage artifacts.
- Do not commit generated artifacts.

## Troubleshooting

- Windows temp permission issue: use `--basetemp build-artifacts\pytest-tmp`.
- Unicode output issue: set `PYTHONIOENCODING=utf-8`.
- llama-server timeout: confirm model path, `--reasoning off`, and port `8080`.
- llama-server `/v1/models` failure: inspect the server process and startup
  logs before starting the shim.
- shim timeout: confirm the upstream `/v1/chat/completions` endpoint is
  reachable.
- `upstream_network_opt_in_required`: add `--allow-upstream-network`.
- `upstream_url_not_localhost`: use only `http://localhost`,
  `http://127.0.0.1`, or `http://[::1]`.
- non-localhost URL rejected: switch to an explicit localhost URL.
- DB state mismatch is a blocker.
- Forbidden marker scan failure is a blocker.
- Provider output validation failure should be fixed in the local prompt/model
  behavior, not by relaxing validators.

## Related Tests

Run this safety subset after changing the internal sandbox pipeline docs or
developer-only helpers:

```powershell
.\.venv\Scripts\python.exe -m pytest `
  tests/test_ai_sandbox_selection_report_visual_smoke.py `
  tests/test_ai_sandbox_report_visual_smoke.py `
  tests/test_ai_sandbox_live_preview_cli.py `
  tests/test_ai_sandbox_live_preview_service.py `
  tests/test_ai_sandbox_selection_preview_cli.py `
  tests/test_ai_sandbox_selection_report_html_cli.py `
  tests/test_ai_sandbox_report_html_cli.py `
  tests/test_ai_sandbox_scenario_selection.py `
  tests/test_ai_sandbox_runner_contract.py `
  tests/test_ai_sandbox_dry_run_collector.py `
  tests/test_ai_sandbox_run_read_model.py `
  tests/test_local_visible_summary_export_cli.py `
  tests/test_local_provider_generate_shim.py `
  tests/test_manual_local_provider_smoke_cli.py `
  tests/test_ai_visible_summary.py `
  tests/test_ai_visible_summary_builder.py `
  tests/test_ai_turn_loop.py `
  tests/test_supervised_ai_api.py `
  tests/test_secret_isolation.py `
  -q --basetemp build-artifacts\pytest-tmp
```

For runbook-only edits, the docs guard test is enough unless the command names
or helper behavior changed.
