# AI Sandbox Real Transport Flag Design

## Scope

This is a design/checkpoint, not an implementation.

The goal is to design how the future CLI moves from mocked transport to reviewed real transport. This phase does not implement real transport, does not call a provider, does not start shim/model, does not read or write DB files, and does not change runtime code.

Future real transport remains dev-only, copied-DB-only, artifact-only, non-authoritative, and review-gated.

## Current State

- Phase 16V CLI requires `--mock-transport`.
- Phase 16W runbook says future real transport mode is not implemented yet.
- The dry-run client adapter already supports an injected transport boundary.
- Mocked transport tests prove response shape and raw body non-persistence.
- Manual provider smoke is still blocked.

## Future Transport Modes

The future CLI should expose two mutually exclusive transport modes:

```text
--mock-transport
--real-transport
```

Rules:

- exactly one transport mode must be provided.
- `--mock-transport` remains the default-safe test path.
- `--real-transport` is never default.
- `--real-transport` requires additional explicit acknowledgements.
- `--mock-transport` and `--real-transport` together are rejected.
- Neither transport flag is rejected.
- Production provider paths remain disabled.

## Required Flags For Real Transport

Future `--real-transport` mode must require:

- `--copied-db-ack`
- `--allow-localhost-provider`
- `--localhost-endpoint-ack`
- `--shim-model-already-running-ack`
- `--operator-verified-endpoint-ack`
- `--dry-run-only`
- `--no-auto-approve`
- `--no-table-loop`
- `--no-review-enqueue`
- `--no-process-manager`
- `--no-retry`
- `--raw-body-never-persisted-ack`
- explicit `--timeout-seconds`
- explicit localhost `--base-url`
- explicit copied `--db-url`

## Rejected Inputs

The future CLI must reject:

- real transport without localhost `base_url`
- non-localhost `base_url`
- real transport without copied DB acknowledgement
- real transport with `data/coc_runner.db`
- real transport with process manager, start-shim, or start-model flags
- real transport with retry enabled
- real transport with missing timeout
- timeout too high
- review enqueue, approve, or table-loop flags
- production or autonomous wording
- `--mock-transport` and `--real-transport` together

## Real Transport Safety Contract

The transport may see raw HTTP response body internally, but the boundary is strict:

- raw body must never be returned in result metadata.
- raw body must never be printed to stdout.
- raw body must never be written to artifact.
- response JSON must be scanned before collector handoff.
- unsafe marker maps to `safety_stop`.
- invalid JSON maps to `invalid_json` or `validation_rejected`.
- non-200 maps to `provider_error`.
- connection failure maps to `endpoint_unavailable`.
- timeout maps to `timeout`.
- no retry.

## CLI Runtime Boundary With Real Transport

Future real transport runtime still uses:

- `max_rounds=1`
- one Keeper + one Player
- fake visible summary first
- real read-only DB probe
- real localhost dry-run client adapter
- real collector adapter
- fake synthetic memory
- real artifact adapter
- DB pre/post mandatory
- artifact-only
- no canonical mutation

## Stdout / Artifact Requirements

stdout must include:

- `real_transport=true`
- `copied_db=true`
- `real_localhost_dry_run=true`
- `not_authoritative=true`
- `canonical_state_mutated=false`
- `requires_human_review=true`
- `no_process_manager=true`
- `no_retry=true`
- `stop_reason`
- artifact paths

stdout and artifacts must not include:

- raw provider body
- raw model output
- raw context
- raw session_json
- hidden clues
- private notes

Artifacts must remain visibly non-authoritative evidence and must not be mistaken for canonical campaign progression.

## Testing Plan For Future Implementation

Future implementation tests must cover:

- missing transport mode rejected
- both mock and real transport rejected
- real transport requires all extra acknowledgement flags
- non-localhost `base_url` rejected
- `data/coc_runner.db` rejected
- retry, process manager, start-shim, and start-model flags rejected
- mocked real transport success through fake HTTP transport
- mocked non-200 maps to `provider_error`
- mocked connection refused maps to `endpoint_unavailable`
- mocked timeout maps to `timeout`
- mocked invalid JSON maps to `invalid_json` or `validation_rejected`
- unsafe marker maps to `safety_stop`
- raw body not in stdout, artifacts, or log metadata
- no retry call count
- DB pre/post still wraps provider call
- no shim/model startup imports
- no production API/UI/table-loop imports

## Manual Smoke Gate

Before any manual provider smoke:

- design reviewed
- real transport flag implementation committed
- tests pass
- runbook reviewed
- operator manually starts shim/model
- operator manually verifies endpoint
- copied DB prepared
- output directory under `build-artifacts`
- one Keeper + one Player only
- `max_rounds=1` only

## Recommended Next Step

Next should be **Phase 16Y: real transport flag implementation with mocked HTTP transport tests**.

Still no manual provider call. Still no shim/model startup. Still no production DB. The implementation should only add flag gating and mocked real-transport wiring, not execute a real endpoint.
