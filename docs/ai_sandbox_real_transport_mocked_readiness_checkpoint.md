# AI Sandbox Real-Transport Mocked Readiness Checkpoint

## Scope

This is a readiness checkpoint, not an implementation.

The current chain is real-transport-shaped but still uses mocked HTTP transport. The `--real-transport` flag gate has been implemented, but real network call execution remains disabled.

This checkpoint does not call a provider, does not start shim/model processes, does not use production DB access, and does not write canonical state. Its goal is to decide whether the project can enter manual real provider smoke implementation design without jumping straight into execution.

## Current Chain

```text
copied sqlite DB fixture
→ real read-only DB probe
→ fake visible summary
→ real dry-run client adapter
→ mocked HTTP transport
→ real collector
→ fake synthetic memory
→ real artifact adapter
→ real-transport mocked visual smoke
```

Source and test evidence:

- Phase 16R design: `docs/ai_sandbox_real_localhost_dry_run_design.md`
- Phase 16S response contracts: `tests/test_ai_sandbox_real_localhost_response_contract.py`
- Phase 16T service wiring: `tests/test_ai_sandbox_one_round_real_localhost_mocked_service.py`
- Phase 16U CLI design: `docs/ai_sandbox_real_localhost_cli_design.md`
- Phase 16V CLI scaffold: `src/coc_runner/cli/ai_sandbox_one_round_real_localhost_dry_run_smoke.py`
- Phase 16W manual smoke runbook: `docs/ai_sandbox_manual_real_localhost_smoke_runbook.md`
- Phase 16X flag design: `docs/ai_sandbox_real_transport_flag_design.md`
- Phase 16Y CLI flag implementation tests: `tests/test_ai_sandbox_one_round_real_localhost_dry_run_smoke_cli.py`
- Phase 16Z visual helper: `scripts/visual_smoke_real_transport_mocked.py`
- Phase 16Z visual tests: `tests/test_ai_sandbox_real_transport_mocked_visual_smoke.py`
- Phase 16Z artifact evidence: `build-artifacts/local-model-baseline/phase16z/`

## Evidence

- Phase 16R designed the real localhost dry-run smoke boundary before implementation.
- Phase 16S proved mocked real-localhost response contracts, sanitizer behavior, collector compatibility, raw body non-persistence, and no retry behavior.
- Phase 16T proved service-level mocked localhost wiring with real DB probe, fake visible summary, real dry-run client adapter, real collector, fake synthetic memory, and real artifact adapter.
- Phase 16U designed the dev-only CLI boundary for copied DB, localhost acknowledgement, no process manager, no retry, and artifact-only output.
- Phase 16V added the mocked real-localhost-shaped CLI scaffold.
- Phase 16W documented manual smoke prerequisites while keeping real transport unimplemented.
- Phase 16X designed the `--mock-transport` / `--real-transport` flag gate.
- Phase 16Y implemented real transport flag gating while keeping the transport mocked.
- Phase 16Z visually validated the real-transport-shaped mocked artifact surface.

Latest reported Phase 16Z evidence:

- visual tests `15 passed`
- CLI tests `43 passed`
- targeted `59 passed`
- safety subset `368 passed`
- screenshot `1280x720`, `304540` bytes
- production DB touched: no
- real provider touched: no

## What Works Now

- The CLI has an explicit transport mode gate.
- Exactly one of `--mock-transport` or `--real-transport` is required.
- `--real-transport` requires additional acknowledgement flags.
- `--real-transport` still uses mocked HTTP transport.
- stdout and artifacts show `real_transport=true`.
- stdout and artifacts show `mocked_http_transport=true`.
- stdout and artifacts show `real_network_call=false`.
- The copied DB guard is enforced.
- The localhost `base_url` guard is enforced.
- The flow remains no process manager.
- The flow remains no retry.
- The raw body never persisted boundary is visible in stdout and artifacts.
- Real-ish response contract tests cover sanitized success and fail-closed paths.
- The collector accepts sanitized mocked output and rejects malformed output.
- The artifact visual smoke proves the first-screen wording is clear.
- DB pre/post remains part of the service design.
- No production DB, provider, shim, or model path is part of this chain.

## What Is Still Not Proven

- There is no actual HTTP transport implementation.
- No real provider call has been made.
- No real `endpoint_unavailable` has been observed from the network.
- No real timeout has been observed from the network.
- No real invalid JSON has been received from a provider.
- No real non-200 provider body has been handled.
- No actual raw provider body has passed through the transport stack.
- No shim/model readiness or health check integration exists.
- No manual smoke against a running shim/model has been performed.
- No copied real DB manual smoke with a real provider has been performed.
- No real visible summary path is proven in this chain.
- No review-gated handoff is implemented.
- No canonical progression is implemented.

## Risk Assessment Before Real Provider Implementation

| Risk | Why it matters | Mitigation |
| ---- | -------------- | ---------- |
| actual HTTP client accidentally persists raw body | Provider output may include unsafe or secret-adjacent content. | Design the actual HTTP transport so raw body stays inside the transport stack and only sanitized metadata exits. |
| actual network call hangs | A hanging localhost request can block the smoke. | Require a hard timeout cap and no retry before the first real call. |
| actual endpoint unavailable | A missing shim must fail closed without continuing the actor chain. | Map connection failure to `endpoint_unavailable` and still run DB post-check. |
| shim returns unexpected schema | The collector may reject real output or accept unsafe partial output. | Keep schema validation before collector handoff and fail closed on missing essentials. |
| shim returns unsafe marker | Unsafe model content must not reach artifacts or progression. | Scan before collector handoff and map unsafe markers to `safety_stop`. |
| collector rejects real output | Real provider output may differ from mocked fixtures. | Treat collector mismatch as a safe failure and preserve artifacts for review. |
| DB changes during real provider call | The smoke must remain non-authoritative even when a provider is involved. | Keep DB pre/post mandatory and stop with `db_mutation_detected`. |
| operator uses production DB | A real provider smoke against production DB would violate the copied-DB boundary. | Keep explicit copied DB acknowledgement and reject `data/coc_runner.db`. |
| model/shim process manager creep | Starting or supervising model processes would expand the safety surface. | Require manually started shim/model and keep no process manager. |
| retry storm | Repeated local model calls can overload the machine and hide failures. | Keep no retry and assert single-call behavior in tests. |
| artifact mistaken for canonical progression | Operators could misread smoke artifacts as campaign state. | Keep artifact-only, not-authoritative, requires-human-review, and no canonical mutation wording prominent. |

## Go / No-Go

Go for design:

- The project can proceed to **Phase 17B: actual HTTP transport implementation design**.
- That phase should remain docs-only or design-first.
- It should still make no provider call.

No-go for execution:

- do not run manual provider smoke yet.
- do not implement a process manager.
- do not auto-start shim/model.
- do not touch `data/coc_runner.db`.
- do not enable production `agent=local`.
- do not enqueue, approve, or table-loop.

## Recommended Next Step

Next should be **Phase 17B: actual HTTP transport implementation design**.

It should be docs-only first. It should design how to replace mocked HTTP transport with a minimal actual HTTP transport inside the dry-run client adapter while still requiring copied DB only, manual shim/model startup, no process manager, no retry, timeout hard cap, raw body never persisted, and artifact-only output.

Implementation should come only after that design is reviewed.

## Commit / Release Guidance

Safe labels:

- real transport mocked readiness
- real-localhost-shaped mocked smoke
- readiness before actual HTTP transport
- non-authoritative artifact smoke

Forbidden labels:

- real provider smoke
- production local provider
- autonomous campaign runner
- real AI progression
- canonical local AI
