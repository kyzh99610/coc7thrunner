# AI Sandbox Manual Real Localhost Smoke Runbook

## Scope

This is a runbook, not an implementation. It defines the future manual real localhost smoke operator guide for the AI Sandbox one-round dry-run path.

This phase does not execute a provider call, does not start a shim or model, does not touch production DB files, and does not write canonical state. Its goal is to document the exact command shape, preflight checks, success expectations, safe failure handling, and hard stop conditions before any approved manual provider smoke.

The future smoke remains copied-DB only, artifact-only, non-authoritative, and review-gated.

## Current Implementation Status

Phase 17D wired actual HTTP transport into CLI behind `--real-transport`.

The implementation has only been tested against fake HTTP server / monkeypatched stdlib paths. The statement remains: manual real provider smoke has not been performed yet. The CLI path now exists, but this runbook is still preparation until the operator explicitly runs a later approved smoke.

The `--test-http-server` flag is test-only evidence for fake local HTTP server runs. It is not part of the manual provider smoke command.

## Preconditions

- A copied sqlite DB is already prepared by the operator.
- The copied DB path is not `data/coc_runner.db`.
- One known session id is available.
- One Keeper actor id is available.
- One Player actor id is available.
- The shim/model is shim/model manually started by the operator outside this tool.
- The endpoint is endpoint manually verified by the operator before running the smoke.
- The output directory is under `build-artifacts`.
- The run uses no process manager.
- The run uses no retry.
- The run is fixed at `max_rounds=1`.

## Explicit Non-Goals

- No production DB.
- No production `agent=local`.
- No production API/UI.
- No Electron route.
- No model startup.
- No shim startup.
- No process supervision.
- No retry.
- No review enqueue.
- No approve.
- No table-loop.
- No canonical mutation.
- No multi-round.
- No 2-4 player expansion yet.

## Exact Future Manual Command

This command is the future manual real-transport smoke shape. Do not run this command until a later approved manual smoke phase.

```powershell
.\.venv\Scripts\python.exe -m coc_runner.cli.ai_sandbox_one_round_real_localhost_dry_run_smoke `
  --db-url sqlite:///D:/tmp/coc_runner_smoke_copy.db `
  --session-id <session-id> `
  --keeper-actor keeper `
  --player-actor investigator-1 `
  --base-url http://127.0.0.1:11500/generate `
  --timeout-seconds 30 `
  --output-dir build-artifacts\local-model-baseline\phase17f `
  --copied-db-ack `
  --shadow-preview-ack `
  --drift-warning-ack `
  --allow-localhost-provider `
  --localhost-endpoint-ack `
  --shim-model-already-running-ack `
  --operator-verified-endpoint-ack `
  --raw-body-never-persisted-ack `
  --dry-run-only `
  --no-auto-approve `
  --no-table-loop `
  --no-review-enqueue `
  --no-process-manager `
  --no-retry `
  --real-transport
```

Do not include --mock-transport.

Do not include --test-http-server.

Use copied DB only. Never use data/coc_runner.db.

## Operator Preflight

- Confirm the copied DB path exists.
- Confirm the copied DB path is not `data/coc_runner.db`.
- Confirm the DB file is not opened writable by this tool.
- Confirm the shim/model is already running manually.
- Confirm endpoint health separately.
- Confirm `base_url` is localhost only.
- Confirm the output directory is under `build-artifacts`.
- Confirm there is no process manager.
- Confirm there is no retry.
- Confirm there is one Keeper and one Player only.
- Confirm `max_rounds=1`.
- Confirm the production app is not involved.
- Confirm no production API/UI is involved.
- Confirm the output is artifact-only evidence, not canonical progression.

## DB Safety

DB pre-check must run before any provider call. DB post-check must run after failure or success.

The smoke must compare `state_version`, `draft_count`, `reviewed_count`, `authoritative_count`, and a snapshot fingerprint. Any detected change maps to `db_mutation_detected`, stops the smoke, and writes a safe failure artifact when possible.

The production DB path is forbidden. The smoke is copied DB only and must not import or use SessionService, repository, review, approve, or table-loop paths.

## Provider Safety

The provider endpoint must be localhost only and must require explicit `--allow-localhost-provider`.

The provider call must use a timeout hard cap, no retry, and no process manager. Connection failure maps to `provider_error` or `endpoint_unavailable`. Timeout maps to `timeout`. Invalid JSON maps to `invalid_json` or `validation_rejected`. Unsafe markers map to `safety_stop`.

The raw provider body never persisted rule is mandatory: raw provider body may exist only inside the transport stack and must not be written to stdout, logs, traces, or artifacts.

## Expected Success Output

stdout should show:

- `real_transport=true`
- `actual_http_transport=true`
- `copied_db=true`
- `real_localhost_dry_run=true`
- `not_authoritative=true`
- `canonical_state_mutated=false`
- `requires_human_review=true`
- `no_process_manager=true`
- `no_retry=true`
- `stop_reason`
- artifact paths

Artifacts should show:

- copied DB
- real localhost dry-run
- one-round
- not authoritative
- no DB write
- no model call by app
- no auto approve
- no table-loop
- requires human review
- raw provider body never persisted

## Expected Safe Failure Output

- `endpoint_unavailable`: the localhost endpoint could not be reached.
- `timeout`: the provider call exceeded the hard timeout cap.
- `provider_error`: the localhost provider returned a non-200 response or provider-level failure.
- `invalid_json`: the provider returned a body that could not be parsed as expected JSON.
- `safety_stop`: unsafe markers or forbidden mutation intent were detected.
- `collector_mismatch`: sanitized provider output did not match collector expectations.
- `db_mutation_detected`: DB pre/post comparison found a copied DB change.
- `artifact_write_failed`: the smoke could not write the safe artifact bundle.

## Artifact Expectations

Expected artifacts:

- `live-shadow-loop-read-model.json`
- `live-shadow-loop-preview.md`
- `live-shadow-loop-report.html`
- `live-shadow-loop-run-summary.md`
- `live-shadow-loop-smoke-placeholder.json`

Artifacts must include:

- copied DB
- real localhost dry-run
- fake visible summary
- one-round
- not authoritative
- requires human review
- `canonical_state_mutated=false`
- no DB write
- no auto approve
- no table-loop
- no retry
- no process manager

Artifacts must not include:

- raw provider body
- raw model output
- raw context
- raw session_json
- hidden clues
- private notes
- secret markers

## Hard Stop Conditions

The operator must stop if:

- DB path points to `data/coc_runner.db`.
- Endpoint is not localhost.
- Shim/model has not been manually started.
- Endpoint health is unknown.
- Output artifact contains raw provider body.
- Artifact implies canonical progression.
- DB post-check changes.
- CLI attempts retry.
- Any process manager, start-shim, or start-model behavior appears.

## After Run Handling

- Artifacts are evidence only.
- Do not import artifacts into canonical state.
- Do not enqueue or approve from artifacts.
- Do not run table-loop from artifacts.
- The tool does not start shim/model, so it does not stop them.
- The operator manually stops shim/model if they were started.
- The copied DB remains operator-managed.

## Recommended Next Step

Next should be **Phase 17F: optional one manual provider smoke with copied DB and shim already running**.

Proceed only after this runbook update is committed and reviewed. The first manual provider smoke must remain `max_rounds=1`, one Keeper + one Player, copied DB only, no process manager, no retry, artifact-only, and non-authoritative.
