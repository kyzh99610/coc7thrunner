# AI Sandbox One-Round Live Shadow Loop Wiring Design

## Scope

This is a wiring design, not an implementation.

The goal is a future one-round dev-only live shadow loop smoke. It is not a
production runner, not production local provider enablement, not a UI/API route,
and not an Electron route. It does not write canonical state, auto approve,
table-loop, enqueue review, start shim/model processes, or manage provider
processes.

The output remains artifact-only under `build-artifacts`. The first real wiring
must prove the adapter order and fail-closed behavior before any multi-round or
multi-player expansion.

## Goal

The future minimal real smoke should use:

- an existing session
- one Keeper actor
- one Player actor
- `max_rounds=1`
- localhost base_url
- model/shim already running
- DB pre/post mandatory
- role-scoped visible summaries
- localhost dry-run client adapter
- sanitized collector output
- synthetic memory only
- live-shadow-loop artifacts
- DB unchanged assertion
- stop on the first unsafe/error condition

This smoke should exercise one full Keeper step and one full Player step without
claiming campaign progression.

## Non-Goals

- 2-4 players
- multi-round loop
- scenario generation
- canonical investigator creation
- process manager
- provider startup
- production API/UI
- Electron route
- review queue enqueue
- no review enqueue
- approve
- table-loop
- canonical mutation
- combat/SAN/check resolution
- review-gated handoff

## Wiring Order

```text
1. Validate request and acknowledgements.
2. DB pre-check via read-only DB probe adapter.
3. Validate Keeper and Player actor ids / roles.
4. Build initial synthetic memory digest.
5. Keeper step:
   a. visible summary export adapter
   b. localhost dry-run client adapter
   c. collector adapter
   d. safety check
   e. append synthetic memory only
6. Player step:
   a. visible summary export adapter with updated synthetic memory digest
   b. localhost dry-run client adapter
   c. collector adapter
   d. safety check
   e. append synthetic memory only
7. DB post-check via read-only DB probe adapter.
8. Compare DB pre/post.
9. Artifact adapter writes JSON/Markdown/HTML/run-summary/smoke-placeholder.
10. Print summary and artifact paths.
```

If the Keeper step fails, the Player step is skipped. If the Player step fails,
DB post-check and a safe failure artifact still run. If DB post-check detects
mutation, the artifact stop reason is `db_mutation_detected`. No later actor
calls occur after a safety stop.

## Request Shape

Future CLI/request fields:

- `db_url`
- `session_id`
- `keeper_actor_id`
- `player_actor_id`
- `base_state_version`
- `base_url`
- `timeout_seconds`
- `output_dir`
- `shadow_preview_ack`
- `drift_warning_ack`
- `allow_localhost_provider`
- `dry_run_only`
- `no_auto_approve`
- `no_table_loop`
- `no_review_enqueue`
- `max_rounds` fixed to `1`

Policy:

- reject non-localhost base_url
- require all acknowledgement flags
- require `allow_localhost_provider`
- require `dry_run_only`
- require `no_auto_approve`
- require `no_table_loop`
- require `no_review_enqueue`
- reject `max_rounds != 1`
- reject more than one player for the first smoke

## Adapter Mapping

| Step | Adapter | Input | Output | Failure stop |
| ---- | ------- | ----- | ------ | ------------ |
| DB pre-check | read-only DB probe adapter | `db_url`, `session_id`, expected state version | state/count/fingerprint snapshot | `state_version_mismatch`, `actor_missing`, `validation_failed` |
| Keeper visible summary | visible summary export adapter | Keeper actor/context, base state, initial synthetic memory digest | Keeper visible summary ref | `visible_summary_stale`, `secret_boundary_violation` |
| Keeper dry-run | localhost dry-run client adapter | Keeper visible summary ref, localhost base_url, timeout | sanitized dry-run result | `provider_error`, `timeout`, `validation_rejected`, `safety_stop` |
| Keeper collector | live collector adapter | sanitized Keeper dry-run result | collected Keeper proposal metadata | `collector_mismatch`, `validation_rejected`, `safety_stop` |
| Synthetic memory append | synthetic memory adapter | collected Keeper proposal metadata | updated synthetic memory digest | `shadow_memory_budget_exhausted` |
| Player visible summary | visible summary export adapter | Player actor/context, updated synthetic memory digest | Player visible summary ref | `visible_summary_stale`, `secret_boundary_violation` |
| Player dry-run | localhost dry-run client adapter | Player visible summary ref, localhost base_url, timeout | sanitized dry-run result | `provider_error`, `timeout`, `validation_rejected`, `safety_stop` |
| Player collector | live collector adapter | sanitized Player dry-run result | collected Player proposal metadata | `collector_mismatch`, `validation_rejected`, `safety_stop` |
| DB post-check | read-only DB probe adapter | same DB/session target | post snapshot and compare result | `db_mutation_detected` |
| Artifact write | live artifact adapter | sanitized trace, DB snapshots, collected proposal metadata | live-shadow-loop artifacts | `artifact_write_failed` |

## Synthetic Memory Handling

Synthetic memory starts empty or with an explicit initial digest. The Keeper
collected proposal becomes a synthetic memory entry. The Player visible summary
receives the digest after the Keeper step.

Player synthetic memory must exclude Keeper-only hidden text. Memory entries are
not canonical timeline. Each entry includes:

- `round_index`
- `actor_id`
- `role`
- `proposal_fingerprint`
- `summary_fingerprint`
- `visibility`
- `not_authoritative=true`

The first wiring keeps a memory budget cap and never stores raw provider output.

## DB Pre/Post

DB pre-check runs before any provider call. DB post-check runs after both actor
steps or after failure.

Compare:

- `state_version`
- `draft_count`
- `reviewed_count`
- `authoritative_count`
- `fingerprint`

If any value changes, stop as `db_mutation_detected` and write a safe failure
artifact. The DB probe must be read-only and must not call mutation, review,
approve, or table-loop services.

## Stop Policy

| Stop reason | Meaning |
| ----------- | ------- |
| `validation_failed` | Request, acknowledgement, max_rounds, actor count, or localhost policy failed. |
| `actor_missing` | Keeper or Player actor id cannot be validated for the session. |
| `state_version_mismatch` | DB/context state does not match the requested base state version. |
| `visible_summary_stale` | Visible summary state, context fingerprint, or synthetic memory fingerprint is stale. |
| `provider_error` | Localhost dry-run adapter cannot obtain a usable provider result. |
| `timeout` | Localhost dry-run adapter exceeded the actor timeout. |
| `validation_rejected` | Dry-run response or collector input is structurally invalid. |
| `safety_stop` | Raw, secret, direct mutation, provider, or autonomous marker was detected. |
| `secret_boundary_violation` | Player-visible data would include Keeper-only or private information. |
| `shadow_memory_budget_exhausted` | Synthetic memory budget is exceeded. |
| `collector_mismatch` | Collector cannot map sanitized output into expected proposal metadata. |
| `db_mutation_detected` | DB post snapshot differs from pre snapshot. |
| `artifact_write_failed` | Artifact adapter cannot write safe artifacts or detects unsafe generated content. |
| `human_pause` | Human operator pauses the dev-only smoke. |
| `max_rounds_reached` | The one-round smoke completed its explicit round cap. |

Every stop is fail-closed and prevents any later actor call.

## Failure Artifact Behavior

The artifact adapter should still write a safe failure summary when possible. It
must not include unsafe raw text. It should include stop reason, completed actor
steps, safe fingerprints, DB snapshot metadata, and artifact paths.

If DB mutation is detected, the artifact should explicitly show
`db_mutation_detected`. The artifact must always show not-authoritative,
no auto approve, no table-loop, and requires human review wording.

`canonical_state_mutated=false` remains true for adapter and provider output.
If DB pre/post changes, the artifact reports the DB mutation as an external
safety violation rather than claiming an approved canonical progression.

## Trace / Logging

Trace should include:

- adapter call order
- actor step statuses
- fingerprints only
- elapsed_ms
- stop_reason
- DB snapshot metadata
- artifact paths

Trace must not include:

- raw context
- raw summary text unless explicitly safe and already sanitized
- raw provider output
- no raw provider output may be persisted
- raw model output
- raw provider envelope
- hidden clues
- private notes
- secret markers

## First Implementation Tests

Future implementation must include:

- valid one-round Keeper + Player path with fake adapters
- Keeper failure skips Player
- Player failure still runs DB post-check
- DB mutation detected
- stale visible summary stops
- provider timeout stops
- collector mismatch stops
- unsafe marker stops
- artifact safe failure
- no later actor calls after stop
- adapter call order deterministic
- no raw markers in trace/artifacts
- no DB write
- no process manager import
- no provider/shim direct import except through dry-run adapter interface
- `max_rounds != 1` rejected
- multiple players rejected in first implementation

## Future CLI Shape

Design target only; do not implement this CLI in Phase 16H.

```powershell
.\.venv\Scripts\python.exe -m coc_runner.cli.ai_sandbox_one_round_live_shadow_loop_smoke `
  --db-url sqlite:///./data/coc_runner.db `
  --session-id <session-id> `
  --keeper-actor keeper `
  --player-actor investigator-1 `
  --base-url http://127.0.0.1:11500/generate `
  --timeout-seconds 30 `
  --output-dir build-artifacts\local-model-baseline\phase-live-one-round `
  --shadow-preview-ack `
  --drift-warning-ack `
  --allow-localhost-provider `
  --dry-run-only `
  --no-auto-approve `
  --no-table-loop `
  --no-review-enqueue
```

CLI implementation should come only after this design.

## Progression After First Smoke

1. Phase 16I: one-round live shadow loop service contract / fake-adapter wiring tests.
2. Phase 16J: one-round dev-only live shadow loop CLI with fake adapters only.
3. Phase 16K: one-round local smoke with real DB probe + fake dry-run client.
4. Phase 16L: one-round local smoke with real localhost dry-run client, shim already running.
5. Phase 16M: HTML visual smoke for one-round live artifact.
6. Phase 16N: readiness checkpoint before 2-player / 2-round expansion.

## Recommended Next Step

Next should be **Phase 16I: one-round live shadow loop service contract /
fake-adapter wiring tests**.

Still do not call a real localhost provider. Still do not touch production DB in
tests. The first implementation should use fake adapters and strict call-order
tests.
