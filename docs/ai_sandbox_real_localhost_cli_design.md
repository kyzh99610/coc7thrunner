# AI Sandbox Real Localhost Dry-Run CLI Design

## Scope

This is a CLI design/checkpoint, not an implementation.

The goal is a future dev-only one-round copied-DB + real-localhost dry-run smoke CLI. It is not a production runner and not production local provider enablement.

This design does not start shim/model processes, does not add a process manager, does not write canonical state, does not enqueue review, does not approve, does not table-loop, and does not touch `data/coc_runner.db`. Output remains artifact-only.

## Why This Phase Exists

Phase 16S proved mocked localhost response contracts for the dry-run client and collector: real-ish success shape, provider errors, timeout, missing JSON, unsafe markers, mutation rejection, collector compatibility, no retry, and raw body non-persistence.

Phase 16T proved the one-round service can use a real dry-run client adapter with mocked transport, a real read-only DB probe against a `tmp_path` copied sqlite fixture, fake visible summaries, a real collector, fake synthetic memory, and the real artifact adapter.

The next risk is operator-facing CLI shape. This checkpoint prevents a later manual provider smoke from bypassing copied DB, localhost acknowledgement, no process manager, no retry, and artifact-only boundaries.

## Future CLI Boundary

The future CLI must lock the first real localhost smoke to:

- copied DB only
- explicit copied DB acknowledgement
- explicit `--db-url`
- reject `data/coc_runner.db`
- explicit localhost `--base-url`
- explicit `--allow-localhost-provider`
- `max_rounds=1`
- one Keeper + one Player
- fake visible summary first
- real localhost dry-run client adapter
- real collector adapter
- real artifact adapter
- fake synthetic memory
- DB pre/post mandatory
- artifact-only
- no process manager
- no retry
- timeout hard cap
- no review enqueue, approve, or table-loop
- no canonical mutation

This boundary distinguishes a copied DB + real localhost provider smoke from a production runner. It is still non-authoritative, still review-gated in principle, and still produces artifacts rather than gameplay state.

## Proposed CLI Shape

Design future command, not implementation:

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

Do not implement this CLI in Phase 16U. Implementation should come later only after this design is reviewed.

## Required Flags

- `--db-url`
- `--session-id`
- `--keeper-actor`
- `--player-actor`
- `--base-url`
- `--timeout-seconds`
- `--output-dir`
- `--copied-db-ack`
- `--shadow-preview-ack`
- `--drift-warning-ack`
- `--allow-localhost-provider`
- `--dry-run-only`
- `--no-auto-approve`
- `--no-table-loop`
- `--no-review-enqueue`
- `--no-process-manager`
- `--no-retry`

## Rejected Inputs

The CLI must reject:

- missing copied DB acknowledgement
- `data/coc_runner.db`
- non-localhost `base_url`
- missing `allow_localhost_provider`
- missing timeout
- timeout too high
- retry flag or retry count
- process manager, start-shim, or start-model flags
- missing `dry-run-only`
- missing `no-auto-approve`
- missing `no-table-loop`
- missing `no-review-enqueue`
- output dir traversal
- Keeper and Player using the same actor id
- `max_rounds != 1`
- more than one Player for the first CLI

## Adapter Mix

| Component | Real/Fake | Reason |
| --------- | --------- | ------ |
| DB probe | real read-only | Proves DB pre/post against an explicit copied sqlite DB while remaining SELECT-only. |
| visible summary | fake first | Isolates localhost response shape before real session-context loading is added. |
| dry-run client | real localhost adapter | Exercises the production-shaped adapter contract without production provider enablement. |
| transport | real only in later manual smoke; mocked in tests | CLI implementation should prove flags and safety with mocked transport before manual provider use. |
| collector | real | Proves sanitized localhost-shaped output can become proposal metadata. |
| synthetic memory | fake | Keeps the first CLI focused on provider response shape, not memory persistence. |
| artifact adapter | real | Writes the standard live-shadow-loop artifact bundle. |
| process manager | none | Shim/model must already be running later; the CLI must not start or supervise them. |

## Preflight Behavior

Preflight should:

- validate copied DB path before any provider call
- validate localhost `base_url` before any provider call
- require `--copied-db-ack`
- require `--allow-localhost-provider`
- require `--no-process-manager`
- require `--no-retry`
- keep timeout within a hard cap
- reject `data/coc_runner.db`
- reject output path traversal
- avoid provider health checks by default unless a later design explicitly adds one
- never start shim/model
- never open the DB writable
- fail closed when required flags are missing
- run DB pre-check before any provider call

## Runtime Flow

```text
1. Parse CLI args.
2. Validate copied DB and localhost policy.
3. DB pre-check.
4. Fake Keeper visible summary.
5. Keeper real localhost dry-run call.
6. Sanitizer + collector.
7. Append synthetic memory.
8. Fake Player visible summary.
9. Player real localhost dry-run call.
10. Sanitizer + collector.
11. Append synthetic memory.
12. DB post-check.
13. Compare DB pre/post.
14. Artifact write.
15. Print summary.
```

Failure behavior:

- Provider error before or during the Keeper step skips Player, still runs DB post-check, and writes a safe failure artifact.
- Keeper timeout skips Player, still runs DB post-check, and writes a safe failure artifact.
- Player failure still runs DB post-check and writes a safe failure artifact.
- DB mutation maps to `db_mutation_detected`.
- Unsafe marker maps to `safety_stop`.
- Artifact failure maps to `artifact_write_failed`.
- No later actor call occurs after the first unsafe or failed Keeper event.

## Stdout Summary

stdout must print only safe summary metadata:

- command is dev-only
- `copied_db=true`
- `real_localhost_dry_run=true`
- `fake_visible_summary=true`
- `not_authoritative=true`
- `canonical_state_mutated=false`
- `requires_human_review=true`
- `stop_reason`
- `db_unchanged`
- artifact paths
- no DB write
- no auto approve
- no table-loop
- no process manager
- no retry

stdout must not print:

- raw provider body
- raw model output
- raw context
- raw `session_json`
- hidden clues
- private notes

## Artifact Expectations

The CLI should write the standard live-shadow-loop bundle:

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
- no DB write
- no model call by the artifact adapter
- no auto approve
- no table-loop
- requires human review
- `canonical_state_mutated=false`
- raw provider body never persisted

Artifacts must not imply production AI sandbox, autonomous campaign progression, approval, review enqueue, table-loop, or canonical mutation.

## Testing Plan Before Implementation

Future implementation tests must cover:

- required flags
- missing copied DB acknowledgement
- rejection of `data/coc_runner.db`
- non-localhost `base_url` rejection
- timeout too high rejection
- process manager, start-shim, and start-model flags rejected
- retry rejected
- one Keeper + one Player only
- mocked transport success
- mocked `provider_error`
- mocked `timeout`
- mocked invalid JSON
- mocked `safety_stop`
- DB pre/post still runs after provider failure
- artifact safe failure
- stdout excludes raw provider body
- artifacts exclude raw provider body
- no process manager imports
- no provider/shim direct imports outside the dry-run adapter

These tests should use copied DB or `tmp_path` fixtures and mocked transport only. They must not call real localhost, start shim/model, or touch `data/coc_runner.db`.

## Manual Smoke Prerequisites Later

For a later phase only:

- copied DB already prepared by the operator
- shim/model already manually running
- operator has verified the local endpoint separately
- explicit localhost `base_url`
- no process manager
- no retry
- output under `build-artifacts`
- `max_rounds=1`
- one Keeper + one Player
- DB pre/post mandatory

## Recommended Implementation Sequence

1. Phase 16V: real localhost CLI scaffold with mocked transport only.
2. Phase 16W: manual real localhost smoke runbook.
3. Phase 16X: optional manual smoke with shim already running.
4. Phase 16Y: visual smoke for real localhost artifact.
5. Phase 16Z: readiness checkpoint before real visible summary integration.

## Recommended Next Step

Next should be **Phase 16V: real localhost CLI scaffold with mocked transport only**.

Still no manual provider call. Still no shim/model startup. Still no production DB. The purpose is to enforce CLI flags, stdout/artifact safety, and mocked transport integration before manual smoke.
