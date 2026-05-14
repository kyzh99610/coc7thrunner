# AI Sandbox Copied-DB Fake Dry-Run Smoke Runbook

## Scope

This is a dev-only copied-DB smoke runbook.

The smoke uses the real read-only DB probe while visible summary, dry-run, collector, and synthetic memory remain fake. It does not call a real provider, does not start shim/model processes, and does not touch `data/coc_runner.db`.

This runbook does not automate copying a production DB. The human operator must provide an already copied DB path. Output is artifact-only, with no canonical mutation, no review enqueue, no approve, and no table-loop.

## Required Preconditions

- Python venv is ready.
- A copied sqlite DB exists outside `data/coc_runner.db`.
- The copied DB has `sessions(session_id, current_version, session_json)`.
- The target session id is known.
- The output dir is under `build-artifacts`.
- No model/shim is needed.
- No localhost base URL is needed.

## Forbidden Inputs

The smoke must reject or avoid:

- `sqlite:///./data/coc_runner.db`
- `sqlite:///D:/dev/coc7thrunner/data/coc_runner.db`
- any path ending in `data/coc_runner.db`
- missing `--db-url`
- provider/base-url flags
- production/autonomous/review/table-loop flags
- output dir traversal

In short: do not touch data/coc_runner.db.

## Safe Copied DB Pattern

The operator may manually copy a DB to a clearly labeled smoke directory, then pass that copied path explicitly.

Safe copied DB examples:

- `build-artifacts/local-model-baseline/phase16o/copied-db/coc_runner_copy.db`
- `D:/tmp/coc_runner_smoke_copy.db`

Do not script the copy in this phase. Do not read production DB in tests. Tests use a `tmp_path` sqlite fixture only.

## Example Command

Use the Phase 16N CLI against an already copied DB path:

```powershell
.\.venv\Scripts\python.exe -m coc_runner.cli.ai_sandbox_one_round_real_db_fake_dry_run_smoke `
  --db-url sqlite:///D:/tmp/coc_runner_smoke_copy.db `
  --session-id <session-id> `
  --keeper-actor keeper `
  --player-actor investigator-1 `
  --output-dir build-artifacts\local-model-baseline\phase16o `
  --use-real-db-probe `
  --fake-visible-summary `
  --fake-dry-run `
  --shadow-preview-ack `
  --drift-warning-ack `
  --dry-run-only `
  --no-auto-approve `
  --no-table-loop `
  --no-review-enqueue
```

There is no `--base-url`, no model server, no shim, and no provider in this smoke.

## Expected Artifacts

The CLI writes the standard live-shadow-loop artifact bundle:

- `live-shadow-loop-read-model.json`
- `live-shadow-loop-preview.md`
- `live-shadow-loop-report.html`
- `live-shadow-loop-run-summary.md`
- `live-shadow-loop-smoke-placeholder.json`

Expected wording and fields:

- real DB probe
- fake dry-run
- not authoritative
- no DB write
- no model call
- no auto approve
- no table-loop
- requires human review
- `canonical_state_mutated=false`

## Failure Interpretation

- `session_missing`: the copied DB did not contain the requested session id.
- `db_probe_query_failed`: the copied DB was unavailable, missing the sessions table, or otherwise could not satisfy the read-only probe.
- `db_probe_json_invalid`: the copied row's `session_json` could not be parsed safely.
- `db_mutation_detected`: the DB pre/post fingerprints or counts changed during the smoke.
- fake Keeper/Player failure: a fake adapter path failed and should still produce safe artifacts when DB pre-check succeeded.
- artifact write failure: the artifact adapter could not write the local artifact bundle.

## Safety Checklist

- Confirm the copied DB path is not a production DB path.
- Confirm the command has no `--base-url`.
- Confirm `--fake-dry-run` is present.
- Confirm no provider/shim/model process is needed.
- Confirm the output dir is under `build-artifacts`.
- Confirm artifacts do not contain raw `session_json`.
- Confirm DB unchanged on successful smoke.
- Confirm no review enqueue / approve / table-loop occurred.
- Confirm `canonical_state_mutated=false` in the JSON artifact.

## Recommended Next Step

After this runbook, the next step should be Phase 16P: copied DB smoke artifact visual smoke OR readiness checkpoint before real localhost dry-run design.

Still no real provider until the copied DB smoke is verified.
