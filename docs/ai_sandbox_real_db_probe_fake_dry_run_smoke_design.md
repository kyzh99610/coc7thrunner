# AI Sandbox Real DB Probe + Fake Dry-Run Smoke Design

## Scope

This is a design doc, not an implementation.

The goal is a future dev-only one-round smoke using a real read-only DB probe and a fake dry-run path. It is still not a real provider smoke, not a production runner, and not production local provider enablement.

This phase does not call a localhost provider, does not start shim/model processes, does not write canonical state, does not enqueue review, does not approve, does not table-loop, and does not touch production DB in tests. Output remains artifact-only.

## Why This Phase Exists

Phase 16I, Phase 16J, and Phase 16K proved the fake one-round wiring, fake-adapter CLI, and visual artifact surface. They did not prove that the real DB probe can safely surround a one-round flow.

Before introducing any real provider call, the safest next replacement is the DB probe. That lets the project validate DB pre/post snapshots, missing session behavior, state mismatch handling, and `db_mutation_detected` artifact behavior while the actor-facing dry-run path stays fake.

## Target Smoke Shape

The future smoke should use:

- `max_rounds=1`
- one Keeper + one Player
- real read-only DB probe adapter
- fake visible summary adapter
- fake dry-run client adapter
- fake collector adapter
- fake synthetic memory adapter
- real artifact adapter
- DB pre/post mandatory
- DB unchanged required
- artifact-only output
- no real provider
- no process manager

## Adapter Mix

| Component | Real or fake | Reason |
| --------- | ------------ | ------ |
| DB probe adapter | real read-only | This is the lowest-risk real adapter and validates pre/post session snapshots. |
| visible summary adapter | fake first | The phase should isolate DB behavior before real context loading. |
| dry-run client adapter | fake first | No localhost provider or network path should run yet. |
| collector adapter | fake first | Real collector shape can wait until real dry-run output exists. |
| synthetic memory adapter | fake first | It only needs deterministic digest flow for this smoke. |
| artifact adapter | real | The artifact adapter is already pure and writes local report files. |
| safety scanner | real/static scan if already pure | Static marker scans are safe and useful for artifact and trace boundaries. |

## DB Probe Requirements

The DB probe must use read-only sqlite mode and require an explicit `db_url`. It must never default to a production DB path, and tests must use a `tmp_path sqlite fixture` only.

The probe must perform no writes and must avoid `SessionService`, repository, review, approve, and table-loop imports. It runs a pre-check before any actor step and a post-check after failure or success.

The pre/post compare must cover:

- `state_version`
- `draft_count`
- `reviewed_count`
- `authoritative_count`
- `fingerprint`

On any unexpected DB change, the stop reason is `db_mutation_detected`. A missing session maps to `session_missing` or `actor_missing` depending on the caller boundary. A missing sessions table maps to the safe `db_probe_query_failed` failure.

## Future CLI Shape

Future command shape, not implemented in Phase 16L:

```powershell
.\.venv\Scripts\python.exe -m coc_runner.cli.ai_sandbox_one_round_real_db_fake_dry_run_smoke `
  --db-url sqlite:///D:/dev/coc7thrunner/data/coc_runner.db `
  --session-id <session-id> `
  --keeper-actor keeper `
  --player-actor investigator-1 `
  --output-dir build-artifacts\local-model-baseline\phase-real-db-fake-dry-run `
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

Do not implement this CLI in Phase 16L. The first implementation should use a `tmp_path` DB fixture in tests, not production DB. Manual use against `data/coc_runner.db` should require explicit operator confirmation in a later phase.

## Request/Policy

The future request must require:

- explicit `db_url`
- explicit `session_id`
- explicit Keeper and Player actor ids
- `max_rounds=1`
- `use_real_db_probe`
- `fake_dry_run`
- `shadow_preview_ack`
- `drift_warning_ack`
- `dry_run_only`
- `no_auto_approve`
- `no_table_loop`
- `no_review_enqueue`
- output_dir under `build-artifacts` or `tmp_path`
- no base_url while dry-run is fake

The request must reject:

- missing `db_url`
- production DB default
- writable DB mode
- missing `session_id`
- `max_rounds` other than 1
- real provider flags
- missing `fake_dry_run` acknowledgement
- output_dir traversal
- review, table-loop, approve, or autonomous markers

## Wiring Order

```text
1. Validate request.
2. Open/read DB probe in read-only mode.
3. DB pre-check session snapshot.
4. Validate one Keeper + one Player ids as far as fake/session metadata allows.
5. Run fake Keeper visible summary.
6. Run fake Keeper dry-run.
7. Run collector.
8. Append synthetic memory.
9. Run fake Player visible summary.
10. Run fake Player dry-run.
11. Run collector.
12. Append synthetic memory.
13. DB post-check.
14. Compare DB pre/post.
15. Artifact adapter writes success/failure.
```

If any actor step fails, the service still runs DB post-check when pre-check succeeded, still writes a safe failure artifact when possible, and does not call any later actor step.

## Test Plan For Future Implementation

Future implementation tests should cover:

- `tmp_path` sqlite fixture success path
- DB pre/post unchanged
- missing session stops before actor calls
- missing table safe failure
- malformed `session_json` safe failure
- DB post mutation detected
- fake Keeper failure still post-checks
- fake Player failure still post-checks
- artifact safe failure
- output_dir traversal rejection
- no production DB path default
- no provider/shim/model imports
- no `SessionService`/review/approve/table-loop imports
- no raw `session_json` in artifact/logs
- no canonical mutation

## Risk Assessment

| Risk | Why it matters | Mitigation |
| ---- | -------------- | ---------- |
| accidentally opening writable DB | A smoke must never mutate canonical state. | Require read-only sqlite mode and prove write attempts fail in tests. |
| accidentally defaulting to production DB | A missing flag should not silently inspect real operator data. | Require explicit `db_url` and reject production DB defaults in tests. |
| fixture schema drift from real DB | Tests can pass while the real sessions table shape changes. | Keep the fixture aligned with `sessions.current_version` and `sessions.session_json`, and add a later copied-DB smoke. |
| session_json shape mismatch | Count and fingerprint extraction may fail on real state. | Fail closed with safe metadata and no raw `session_json` leakage. |
| DB mutation during smoke | Any canonical change invalidates the shadow-only boundary. | Compare pre/post state, counts, and fingerprint, then stop with `db_mutation_detected`. |
| artifact implies real progression | Operators may mistake fake actor flow for canonical progress. | Keep not-authoritative, artifact-only, no review enqueue, and no table-loop wording prominent. |
| fake dry-run hides provider-shape problems | This phase does not validate real localhost responses. | Label dry-run fake clearly and defer provider shape to a later design. |
| operator confusion between fake and real components | Mixed real/fake smokes are easy to misread. | Name flags explicitly: real DB probe, fake visible summary, fake dry-run. |

## Recommended Implementation Sequence

1. Phase 16M: real DB probe + fake dry-run service wiring tests with `tmp_path` sqlite fixture.
2. Phase 16N: dev-only CLI using `tmp_path` / explicit DB path, still fake dry-run.
3. Phase 16O: optional manual smoke against copied DB only, not production DB.
4. Phase 16P: readiness checkpoint before real localhost dry-run client.
5. Only then Phase 16Q: real localhost dry-run design.

## Recommended Next Step

Next should be **Phase 16M: real DB probe + fake dry-run service wiring tests**.

Still no real localhost provider. Tests use a `tmp_path sqlite fixture` only. Do not touch `data/coc_runner.db`.
