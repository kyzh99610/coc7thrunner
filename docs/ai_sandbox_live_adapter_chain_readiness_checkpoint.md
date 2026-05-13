# AI Sandbox Live Adapter Chain Readiness Checkpoint

## Scope

This is a readiness checkpoint, not an implementation.

The current work is a live adapter chain scaffold, not a whole live loop. The
codebase now has isolated adapter boundaries for DB probing, visible summary
export, localhost dry-run calls, collection, and artifact writing. It still does
not perform a real provider call, real production DB access, shim/model startup,
production API/UI integration, table-loop, review enqueue, approval, or
canonical mutation.

The goal of this checkpoint is to decide whether the project can move into
**Phase 16H: one-round live shadow loop wiring design**. That next phase should
be docs-only first.

The long-term product direction remains a local-first AI Sandbox for review
gated CoC play: an AI Keeper plus 2-4 AI players can run sandbox/shadow turns,
produce watchable reports and replayable artifacts, and eventually propose
candidate progression while human review remains the only path to canonical
state.

## Current Live Adapter Chain

```text
read-only DB probe adapter
-> visible summary export adapter
-> localhost dry-run client adapter
-> live collector adapter
-> live artifact adapter
```

| Adapter | Source file | Test file | Boundary |
| ------- | ----------- | --------- | -------- |
| read-only DB probe adapter | `src/coc_runner/application/ai_sandbox_live_db_probe_adapter.py` | `tests/test_ai_sandbox_live_db_probe_adapter.py` | sqlite read-only scaffold, SELECT-only query plan, no mutation services |
| visible summary export adapter | `src/coc_runner/application/ai_sandbox_live_visible_summary_adapter.py` | `tests/test_ai_sandbox_live_visible_summary_adapter.py` | context-like fixtures through `AiVisibleSummaryBuilder`, role-scoped fingerprints, no DB/session service |
| localhost dry-run client adapter | `src/coc_runner/application/ai_sandbox_live_dry_run_client_adapter.py` | `tests/test_ai_sandbox_live_dry_run_client_adapter.py` | localhost-only validation with injected transport only, no real provider/shim call |
| live collector adapter | `src/coc_runner/application/ai_sandbox_live_collector_adapter.py` | `tests/test_ai_sandbox_live_collector_adapter.py` | sanitized dry-run results only, no DraftAction/ReviewedAction, no enqueue/approve |
| live artifact adapter | `src/coc_runner/application/ai_sandbox_live_artifact_adapter.py` | `tests/test_ai_sandbox_live_artifact_adapter.py` | tmp_path artifact writes, safety scan before write, safe failure summary |

## Evidence By Adapter

### Adapter 1: DB Probe

- Validates sqlite-only DB URLs.
- Rejects empty, non-sqlite, HTTP/cloud, and traversal inputs.
- Uses a SELECT-only query plan over `sessions.current_version` and
  `sessions.session_json`.
- Maps session JSON to state version, draft/reviewed/authoritative counts, and
  a normalized fingerprint.
- Keeps fingerprints stable across JSON key ordering and changes fingerprints
  when action content or counts change.
- Builds read-only sqlite URIs with `mode=ro`.
- Handles malformed JSON, missing sessions, missing tables, and missing sqlite
  files as structured safe failures.
- Uses tmp_path sqlite fixtures only; no production DB touched.
- Avoids SessionService, repositories, review, approve, table-loop, provider,
  shim, API, and UI imports.

### Adapter 2: Visible Summary

- Uses context-like fixtures plus `AiVisibleSummaryBuilder`.
- Binds state version, context fingerprint, summary fingerprint, and synthetic
  memory fingerprint.
- Rejects stale state or expected context fingerprint mismatches.
- Rejects missing synthetic memory digest.
- Preserves player/Keeper boundary checks.
- Keeps raw context, raw summary, and raw synthetic memory text out of log
  metadata.
- Rejects raw context/model/provider markers, secret/private markers, direct
  mutation markers, table-loop, and autonomous markers.
- Avoids DB/session service, provider/shim/model, API, table-loop, and UI
  imports.

### Adapter 3: Dry-Run Client

- Enforces localhost-only base URLs.
- Requires `allow_localhost_provider`.
- Requires `dry_run_only`.
- Requires `no_auto_approve`.
- Requires `no_table_loop`.
- Uses injected fake transport only and has no default real HTTP client.
- Maps timeout, connection error, non-200 HTTP, missing/invalid JSON, validation
  rejection, and unsafe response markers into structured results.
- Builds request payloads with visible summary fingerprints and synthetic
  memory fingerprint.
- Keeps raw transport text, raw provider output, raw model output, and raw
  context out of metadata.
- Calls transport at most once; no retry storm.

### Adapter 4: Collector

- Accepts sanitized dry-run result data only.
- Rejects provider_error, timeout, validation_rejected, and safety_stop dry-run
  statuses.
- Collects proposal summary, action label, rationale summary, validation status,
  warnings, and proposal fingerprint.
- Preserves state, context, summary, and synthetic memory fingerprints.
- Rejects canonical mutation claims and state version drift.
- Rejects raw context/model/provider markers, secret/private markers, direct
  mutation markers, approve markers, table-loop markers, and autonomous wording.
- Output remains `canonical_state_mutated=false`, non-authoritative, and human
  review required.

### Adapter 5: Artifact

- Writes `live-shadow-loop-read-model.json`.
- Writes `live-shadow-loop-preview.md`.
- Writes `live-shadow-loop-report.html`.
- Writes `live-shadow-loop-run-summary.md`.
- Writes `live-shadow-loop-smoke-placeholder.json`.
- Maps DB probe metadata, visible summary refs, dry-run metadata, collected
  proposal metadata, synthetic memory digest metadata, stop reason, and request
  flags.
- Preserves no DB write, no model call, no auto approve, no review enqueue, no
  table-loop, not-authoritative, requires-human-review, and
  canonical-state-mutated=false wording.
- Escapes HTML dynamic text.
- Scans generated content before full writes.
- Writes only a safe failure summary when unsafe content is detected.
- Uses tmp_path tests only and avoids DB/session service, provider/shim/model,
  API/table-loop/UI imports.

## What Works Now

- isolated adapter validation
- fingerprint-based references across adapter boundaries
- read-only DB probe scaffold
- visible summary export scaffold
- dry-run client scaffold with fake transport
- collector scaffold for sanitized results
- artifact scaffold for live-shadow-loop artifact shape
- marker scanning across the chain
- metadata safety checks
- dependency boundary tests
- large safety subset passing

## What It Still Does Not Prove

- no integrated one-round live shadow loop
- no real DB read from project DB
- no real context loading from an actual session
- no real visible summary from an actual session through this adapter chain
- no real localhost shim call
- no real dry-run provider response inside the chain
- no real collector call on actual live dry-run output
- no real DB pre/post comparison around an actor step
- no real artifact output from an integrated live step
- no process availability check
- no timeout behavior from real network
- no actor existence validation against a real session
- no review-gated handoff
- no canonical progression

## Risk Assessment Before Wiring

| Risk | Why it matters | Mitigation before/inside wiring |
| ---- | -------------- | ------------------------------- |
| DB probe accidentally points to production DB in writable mode | The first integrated smoke must not mutate or rely on writable production state. | Require read-only sqlite URI planning, explicit db_url, and DB pre/post mandatory checks before and after the actor step. |
| stale visible summary accepted | A provider call based on stale context could produce misleading actions. | Bind base state, context fingerprint, summary fingerprint, and synthetic memory fingerprint; fail closed on mismatch. |
| localhost endpoint unavailable | A missing shim/provider could create confusing partial artifacts. | Probe or fail before the first actor call; do not start processes. |
| raw provider output leaks | Raw model/provider data can include secrets, invalid structure, or unsafe text. | Persist sanitized result metadata only; scan before collector and before artifact writes. |
| dry-run result shape mismatch | The real localhost response may differ from fake transport fixtures. | Treat mismatch as validation_rejected and write a safe failure artifact. |
| collector rejects real output | The collector scaffold may be too strict for actual sanitized responses. | Test real-shaped fixtures before wiring and fail closed on first mismatch. |
| synthetic memory digest mismatch | The actor may receive memory from the wrong scope or version. | Include memory fingerprint in visible summary, dry-run request, collector output, and artifacts. |
| DB changes between pre/post | Any canonical mutation breaks the shadow boundary. | Stop as db_mutation_detected and do not continue later actor calls. |
| actor missing or role mismatch | A real session may not match requested Keeper/player ids. | Validate one Keeper + one Player from session context before the provider call. |
| user mistakes artifact for canonical progress | Live-shaped reports can look like actual campaign progression. | Keep not-authoritative, no DB write, no auto approve, no table-loop, and requires human review wording in every artifact. |
| process manager creep | Starting llama/shim would turn wiring into runtime orchestration. | Keep shim/model already running; no process manager. |
| retry storm | Automatic retries can become background automation. | No retries in the first wiring design or implementation. |
| premature max_rounds > 1 | Multi-round behavior multiplies state drift, timeout, and user-confusion risk. | First wiring remains `max_rounds=1` with one Keeper + one Player. |

## Recommended Next Step

Next should be **Phase 16H: one-round live shadow loop wiring design**.

It should be docs-only first. It should specify how to wire the five adapters
for exactly one Keeper + one Player actor step or one round. Do not implement
wiring immediately.

The first real implementation after that design should use:

- `max_rounds=1`
- one Keeper + one Player
- localhost base_url only
- model/shim already running
- no process manager
- DB pre/post mandatory
- stop on the first unsafe event
- artifact-only
- no retry

## Future Implementation Guardrails

- require `--allow-localhost-provider`
- require `--shadow-preview-ack`
- require `--drift-warning-ack`
- require `--dry-run-only`
- require `--no-auto-approve`
- require `--no-table-loop`
- require `--no-review-enqueue`
- fail closed on missing endpoint
- fail closed on DB mutation
- fail closed on stale summary
- fail closed on collector mismatch
- write artifacts under `build-artifacts`
- never write canonical state
- never create DraftAction / ReviewedAction
- never enqueue / approve / table-loop

## Commit / Release Guidance

Safe labels:

- live adapter chain scaffold
- adapter readiness checkpoint
- one-round live shadow smoke readiness
- non-authoritative live shadow adapter chain

Forbidden labels:

- autonomous runner
- production AI sandbox
- real AI campaign progression
- live automated Keeper
- production local provider enabled
- canonical auto-run
