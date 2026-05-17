# AI Sandbox Provider Real-Provider Flag Design

## Scope

This is a design doc, not an implementation.

The goal is to design the future `--real-provider` flag gate for the provider-backed one-round CLI. The current `--mock-provider` path remains the safe default test path. This phase does not implement `--real-provider`, does not call localhost/provider, does not start shim/model, does not read or write DB files, does not connect production API/UI/table-loop paths, and does not write canonical state.

The future flag gate must keep the provider-backed one-round sandbox dev-only, artifact-only, non-authoritative, and review-gated.

## Current State

- Phase 19B service scaffold uses an injected mocked provider turn port.
- Phase 19C CLI preview uses mocked provider outputs.
- Phase 19D HTML/visual smoke validates mocked provider-shaped artifacts.
- Phase 19E checkpoint says real-provider manual smoke is only allowed after preflight.
- Current CLI real-provider command shape is not necessarily implemented.

The current CLI exposes `--mock-provider`; it does not yet expose a usable `--real-provider` path.

## Future Provider Modes

Future provider mode flags are mutually exclusive:

- `--mock-provider`
- `--real-provider`

Rules:

- Exactly one provider mode must be provided.
- `--mock-provider` remains the test-safe path.
- `--real-provider` is never default.
- `--mock-provider` and `--real-provider` together are rejected.
- Neither provider mode is rejected.
- Real provider mode remains dev-only.
- Production provider paths remain disabled.

## Required Flags For `--real-provider`

Future `--real-provider` mode must require:

- `--one-round-only`
- `--sandbox-only-ack`
- `--non-authoritative-ack`
- `--provider-backed-shape-ack`
- `--raw-body-never-persisted-ack`
- `--localhost-endpoint-ack`
- `--shim-model-already-running-ack`
- `--operator-verified-endpoint-ack`
- `--no-db-write`
- `--no-process-manager`
- `--no-retry`
- `--no-auto-approve`
- `--no-table-loop`
- `--no-review-enqueue`
- explicit localhost `--base-url`
- explicit timeout hard cap
- optional copied DB path only if copied DB mode later exists, never `data/coc_runner.db`

The real-provider path must not infer defaults that could touch production DB, start a process manager, or call a non-localhost endpoint.

## Rejected Inputs

The future flag gate must reject:

- missing provider mode
- both provider modes
- real-provider without localhost `base_url`
- non-localhost `base_url`
- missing endpoint ack
- missing shim/model already running ack
- missing operator verified endpoint ack
- missing raw body ack
- missing no-process-manager
- missing no-retry
- process manager/start-shim/start-model flags
- retry flags
- DB write flags
- review enqueue / approve / table-loop flags
- `data/coc_runner.db`
- production/autonomous wording

## Real Provider Safety Contract

- Actual HTTP transport may see raw body only inside the transport stack.
- Raw body must never be persisted.
- Raw body must never be printed.
- Raw body must never be written to artifacts.
- Response must pass dry-run adapter validation.
- Response must pass collector/sanitizer validation.
- Output can only update synthetic timeline/memory/consequences.
- Output is never canonical.
- Stop on first unsafe event.
- KP failure skips PLs.
- PL1 failure skips PL2.
- PL2 failure still writes safe artifact.

The raw body must never be persisted requirement is the core real-provider boundary. It must be asserted with fake HTTP server and monkeypatch tests before manual smoke.

## CLI Runtime Boundary

Future real-provider runtime remains:

- one round only
- exactly 1 AI KP + 2 AI PL
- fake generated scenario first
- fake generated party first
- artifact-only
- non-authoritative
- no DB write
- no process manager
- no retry
- no auto approve
- no table-loop
- no review enqueue
- no canonical mutation

The real-provider flag must not unlock multi-round autonomy, generated scenario via provider, generated party via provider, production APIs, or canonical handoff.

## Expected Artifacts

Artifacts must include:

- provider mode metadata
- `real_provider_called=true` only if a real provider call actually happened
- `one_round_only=true`
- `1 AI KP + 2 AI PL`
- actor call order
- `provider_called_count`
- `stop_reason`
- `raw_provider_body_persisted=false`
- `db_written=false`
- `process_manager_used=false`
- `retry_used=false`
- `auto_approved=false`
- `table_loop_used=false`
- `review_enqueued=false`
- `canonical_state_mutated=false`
- `requires_human_review_for_handoff=true`

Artifacts must not include:

- raw provider body
- raw model output
- raw context
- raw session_json
- hidden clues
- private notes
- secret markers
- production AI enabled
- canonical progression

## Test Plan Before Manual Smoke

Future implementation tests must use fake HTTP server / monkeypatch first:

- mock-provider path still works
- real-provider flag path with fake HTTP server succeeds
- missing mode rejected
- both modes rejected
- missing ack flags rejected
- non-localhost rejected
- `provider_error` fail closed
- `endpoint_unavailable` fail closed
- `timeout` fail closed
- `invalid_json` fail closed
- `safety_stop` fail closed
- no retry call count
- raw body never persisted
- KP failure skips PLs
- PL1 failure skips PL2
- no provider/shim/model/process-manager imports except transport boundary
- no DB service/API/table-loop imports

The fake HTTP server tests must prove the same one-round actor order: KP, PL1, PL2, with stop-on-first-unsafe behavior.

## Manual Smoke Gate

Before any manual real provider smoke:

- real-provider flag implementation committed
- fake HTTP server / monkeypatch tests pass
- manual runbook reviewed
- operator manually starts shim/model
- operator manually verifies endpoint
- `base_url` is localhost
- one round only
- 1 AI KP + 2 AI PL only
- output under `build-artifacts`
- no process manager
- no retry
- stop on first unsafe event
- if any preflight missing, skip and write skip report

Manual smoke is optional evidence, not a blocker for non-provider design work.

## Recommended Next Step

Next should be **Phase 19F-impl: real-provider flag scaffold with fake HTTP server tests**.

Still no manual provider smoke. Still no shim/model startup. Still no production DB. Implementation should only add the flag gate and fake-server-tested actual transport wiring.
