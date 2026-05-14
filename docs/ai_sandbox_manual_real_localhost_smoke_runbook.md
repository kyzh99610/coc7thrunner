# AI Sandbox Manual Real Localhost Smoke Runbook

## Scope

This is a runbook, not an implementation. It defines a future manual real localhost smoke operator guide for the AI Sandbox one-round dry-run path.

This phase does not execute a provider call, does not start a shim or model, does not touch production DB files, and does not write canonical state. Its only goal is to define safe manual smoke steps and checks before any reviewed real-transport implementation phase.

The future smoke remains copied-DB only, artifact-only, non-authoritative, and review-gated.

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

## Future Command Shape

This future real-transport command is not implemented until a later reviewed phase:

```powershell
.\.venv\Scripts\python.exe -m coc_runner.cli.ai_sandbox_one_round_real_localhost_dry_run_smoke `
  --db-url sqlite:///D:/tmp/coc_runner_smoke_copy.db `
  --session-id <session-id> `
  --keeper-actor keeper `
  --player-actor investigator-1 `
  --base-url http://127.0.0.1:11500/generate `
  --timeout-seconds 30 `
  --output-dir build-artifacts\local-model-baseline\phase-real-localhost `
  --copied-db-ack `
  --shadow-preview-ack `
  --drift-warning-ack `
  --allow-localhost-provider `
  --dry-run-only `
  --no-auto-approve `
  --no-table-loop `
  --no-review-enqueue `
  --no-process-manager `
  --no-retry
```

The current Phase 16V CLI still requires `--mock-transport`. Future real transport mode is not implemented yet. Do not remove `--mock-transport` until a later reviewed phase explicitly designs and implements real transport.

## Operator Checklist Before Running

- Confirm the copied DB path.
- Confirm the copied DB path is not `data/coc_runner.db`.
- Confirm the DB file is not opened writable by this tool.
- Confirm the shim/model is already running manually.
- Confirm endpoint health separately.
- Confirm there is no process manager.
- Confirm there is no retry.
- Confirm the output directory is under `build-artifacts`.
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

## Failure Interpretation

- `provider_error`: the localhost provider returned an error response or a provider-level failure.
- `endpoint_unavailable`: the localhost endpoint could not be reached.
- `timeout`: the provider call exceeded the hard timeout cap.
- `invalid_json`: the provider returned a body that could not be parsed as the expected JSON.
- `safety_stop`: unsafe markers or forbidden mutation intent were detected.
- `collector_mismatch`: sanitized provider output did not match collector expectations.
- `db_mutation_detected`: DB pre/post comparison found a copied DB change.
- `artifact_write_failed`: the smoke could not write the safe artifact bundle.

## Cleanup

The tool does not start shim/model, so it does not stop them. The operator is responsible for stopping any manually started shim/model process.

Artifacts are local evidence only. The copied DB remains operator-managed and must not be treated as a production DB.

## Recommended Next Step

Next after this runbook should be **Phase 16X: optional manual smoke implementation design or real-transport flag design**, not immediate provider smoke.

Any real provider call still requires a reviewed implementation phase before it is allowed.
