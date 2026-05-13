# AI Sandbox Live Adapter Implementation Design

## Scope

This is a design doc, not an implementation.

The goal is a future dev-only live adapter implementation plan. This is not
production provider enablement, not a production UI/API, not an autonomous
runner, and not a live campaign progression feature.

This phase does not call a model, read or write DB state, start a shim/model
process, run table-loop, enqueue review, approve actions, create canonical
actors, or advance canonical state. The design keeps future work constrained to
isolated adapters and tests before any live loop CLI exists.

## Why This Design Exists

The fake live pipeline proved adapter-shaped control flow and artifact shape:
live adapter contracts, fake live orchestration, fake live CLI artifacts, and
HTML visual smoke.

Real adapters still carry risks that the fake pipeline cannot prove:

- DB reads can accidentally touch mutation services.
- Visible summary freshness can drift from the expected state version.
- Localhost provider calls can timeout or leak raw provider text.
- Collector inputs can differ from the sanitized shape.
- Real session actors can mismatch fake actor assumptions.
- Users can mistake live-shaped artifacts for canonical campaign progress.

This design fixes the implementation order and tests-first boundaries before
any real adapter implementation begins.

## Recommended Adapter Order

| Order | Adapter | Reason | First implementation boundary |
| ----- | ------- | ------ | ----------------------------- |
| 1 | read-only DB probe adapter | Lowest-risk adapter and the core safety tripwire for canonical mutation detection. | Read only state version, draft/reviewed/authoritative counts, and fingerprint; no service mutation path. |
| 2 | visible summary export adapter | Required before any provider call because provider input must be role-scoped and fresh. | Build fingerprints and role-scoped metadata from existing context/summary code; no raw context dump. |
| 3 | localhost dry-run client adapter | Highest live-runtime risk because it touches localhost provider/shim behavior. | Test with fake HTTP or monkeypatch first; no retries, no process manager, no persisted raw output. |
| 4 | collector adapter | Converts sanitized provider shape into proposal metadata for the loop. | Accept sanitized results only; reject raw/direct/canonical mutation markers. |
| 5 | artifact adapter | Makes results inspectable after the isolated adapters are safe. | Reuse the existing renderer; write safe artifacts under `build-artifacts/` only. |

The first implementation batch should not implement the whole live loop. Start
with DB probe and visible summary adapter isolated tests. The localhost dry-run
client belongs in a second stage and should still not enter the loop. The full
one-round loop CLI comes last.

## Adapter 1: Read-Only DB Probe

Input:

- `db_url`
- `session_id`
- optional `expected_state_version`

Output:

- `state_version`
- `draft_count`
- `reviewed_count`
- `authoritative_count`
- optional fingerprint

Requirements:

- Use a read-only connection when feasible.
- Do not import or call session mutation services.
- Do not import or call review services.
- Do not import or call approve services.
- Do not import or call table-loop services.
- Do not expose any write method.
- Compare pre/post snapshots deterministically.

Failure mapping:

- missing session -> actor/session error
- expected state mismatch -> `state_version_mismatch`
- count or fingerprint change -> `db_mutation_detected`

Testing:

- Use a fake sqlite fixture or existing test DB fixture only.
- Assert the probe performs no writes.
- Assert read-only connection behavior when feasible on the test platform.
- Assert no mutation/review/approve/table-loop service imports.
- Assert draft, reviewed, and authoritative count changes are detected.

## Adapter 2: Visible Summary Export

Use existing role-scoped `AiTurnContext` / `AiVisibleSummaryBuilder` behavior
through an application adapter rather than shelling out by default. A CLI wrapper
can remain a manual transitional tool, but the tested adapter should prefer an
application boundary so dependency imports and return shapes stay explicit.

Input:

- `db_url`
- `session_id`
- `actor_id`
- `role`
- `base_state_version`
- `synthetic_memory_digest`

Output:

- `state_version`
- `context_fingerprint`
- `summary_fingerprint`
- `synthetic_memory_fingerprint`
- log metadata
- optional visible summary file path for a later shim-compatible smoke path

Player boundary:

- No Keeper-only synthetic memory.
- No private notes.
- No hidden clues.
- No raw context dump.

Keeper boundary:

- Keeper summaries may include review/safety focus.
- Keeper summaries still must not include raw provider output or raw model
  output.

Failure mapping:

- actor missing -> `actor_missing`
- state mismatch -> `state_version_mismatch`
- stale summary -> `visible_summary_stale`
- scoped data leak -> `secret_boundary_violation`

Testing:

- Use a fake or frozen session fixture.
- Scan player output for forbidden Keeper/private markers.
- Test synthetic memory digest scoping for Keeper, public, and actor-private
  entries.
- Test freshness mismatch behavior.
- Assert logs contain fingerprints/lengths only, not raw context.

## Adapter 3: Localhost Dry-Run Client

The localhost dry-run client should be implemented after DB probe and visible
summary export are proven in isolation. It should prefer an application-level
HTTP client boundary with fake HTTP tests. Calling an existing manual CLI via
subprocess is acceptable only as a temporary smoke bridge, and only if stdout is
parsed into sanitized results and raw text is never persisted.

Input:

- `base_url`
- `role`
- `actor_id`
- `session_id`
- visible summary reference or file
- `timeout_seconds`
- `dry_run_only=true`
- `no_auto_approve=true`
- `no_table_loop=true`

Output:

- sanitized result dict
- provider error code
- elapsed milliseconds
- proposal fingerprint
- status

Boundary:

- localhost only
- require `allow_localhost_provider`
- no cloud endpoints
- no enqueue/approve/table-loop flags
- no retries initially
- no raw provider output in persisted logs
- model and shim are already running; no process manager

Failure mapping:

- endpoint unavailable -> `provider_error` before first actor call
- timeout -> `timeout`
- invalid response -> `validation_rejected` or `provider_error`
- unsafe marker -> `safety_stop`

Testing:

- Use a fake HTTP server or monkeypatched client.
- Cover timeout behavior.
- Reject non-localhost URLs.
- Assert raw provider output is not persisted.
- Assert there is no retry storm.

## Adapter 4: Collector Adapter

Input:

- sanitized dry-run result

Output:

- collected proposal summary
- `action_label`
- `rationale_summary`
- `validation_status`
- `proposal_fingerprint`
- warnings

The adapter should reuse `AiSandboxDryRunCollector`.

Boundary:

- no raw model output
- no raw provider envelope
- no secret markers
- no canonical mutation claim

Failure mapping:

- invalid sanitized result -> `validation_rejected`
- unsafe marker -> `safety_stop`

Testing:

- Valid sanitized result.
- Invalid result.
- Raw marker rejected.
- Direct mutation marker rejected.
- No hidden marker in player output.

## Adapter 5: Artifact Adapter

The artifact adapter should reuse `AiSandboxShadowLoopArtifactRenderer`.

Input:

- live loop result
- collected steps
- DB probe snapshots
- `output_dir`

Output:

- `live-shadow-loop-read-model.json`
- `live-shadow-loop-preview.md`
- `live-shadow-loop-report.html`
- `live-shadow-loop-run-summary.md`
- `live-shadow-loop-smoke-placeholder.json`

Boundary:

- artifacts only under `build-artifacts/`
- scan before write
- safe failure summary on marker detection
- no raw provider output
- no raw context dump

Testing:

- Reuse the fake artifact renderer expectations plus live adapter metadata.
- Safe failure artifact on marker detection.
- Output directory traversal rejection.

## First Real Smoke Shape

- `max_rounds=1`
- one Keeper and one Player first
- localhost base URL only
- model/shim already running
- DB pre/post mandatory
- fail if the endpoint is unavailable
- no retry
- stop on the first unsafe event
- write artifacts only
- no visual smoke required in the first adapter implementation
- visual smoke comes later

The first real smoke is intentionally one round and two actors because it tests
every live boundary without multiplying timeout, stale-summary, synthetic memory,
and user-confusion risks.

## Future CLI Shape

Design target only; do not implement this CLI in Phase 15Z.

```powershell
.\.venv\Scripts\python.exe -m coc_runner.cli.ai_sandbox_live_shadow_loop_smoke `
  --db-url sqlite:///./data/coc_runner.db `
  --session-id <id> `
  --keeper-actor keeper `
  --player-actor investigator-1 `
  --base-url http://127.0.0.1:11500/generate `
  --max-rounds 1 `
  --output-dir build-artifacts\local-model-baseline\phase-live-shadow `
  --shadow-preview-ack `
  --drift-warning-ack `
  --allow-localhost-provider `
  --dry-run-only `
  --no-auto-approve `
  --no-table-loop `
  --no-review-enqueue
```

The CLI should come only after the individual adapters are tested and after the
DB probe can prove pre/post state stability.

## Safety Invariants

- production `agent=local` remains disabled
- localhost-only
- no process manager
- no auto approve
- no table-loop
- no review enqueue
- no canonical mutation
- DB pre/post unchanged
- no raw provider output
- no raw context
- player secret boundary
- `max_rounds=1` first
- explicit acknowledgement flags
- artifacts under `build-artifacts/` only

## Testing Plan

Future implementation tests:

- DB probe read-only snapshot
- DB probe detects count changes
- DB probe dependency boundary
- visible summary player boundary
- visible summary synthetic memory scoping
- visible summary freshness mismatch
- dry-run localhost-only
- dry-run timeout
- dry-run endpoint unavailable
- collector valid result
- collector rejects invalid/raw/direct markers
- artifact adapter safe output
- integrated one-round fake real-adapter smoke with monkeypatched adapters
- no service imports for mutation/table-loop/provider enablement

## Recommended Implementation Sequence

1. Phase 16A: DB probe adapter contract + tests or implementation design finalization.
2. Phase 16B: read-only DB probe adapter implementation.
3. Phase 16C: visible summary export adapter implementation.
4. Phase 16D: localhost dry-run client adapter implementation.
5. Phase 16E: collector/artifact adapter wiring tests.
6. Phase 16F: one-round dev-only live shadow loop smoke CLI.
7. Phase 16G: local smoke with shim already running.
8. Phase 16H: HTML/visual smoke.
9. Only later: review-gated handoff design.

## Recommended Next Step

Next should be **Phase 16A: read-only DB probe adapter implementation design/test scaffold**.

Still do not implement the whole live loop. Start with the lowest-risk, most
verifiable adapter: the read-only DB probe.
