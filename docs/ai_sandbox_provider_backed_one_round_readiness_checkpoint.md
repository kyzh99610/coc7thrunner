# AI Sandbox Provider-Backed One-Round Readiness Checkpoint

## Scope

This is a readiness checkpoint, not an implementation.

It summarizes the provider-backed-shaped one-round mocked chain. The current chain still uses mocked provider outputs only. It has no real provider call, no shim/model startup, no DB read/write, no production API/UI/table-loop integration, and no canonical mutation.

The goal is to decide whether the project can enter an optional manual local provider one-round smoke phase without jumping straight into uncontrolled provider-backed autonomy.

## Current Chain

```text
provider-backed one-round design
-> provider-backed one-round service scaffold
-> mocked provider turn port
-> synthetic state/timeline/memory update
-> provider-backed one-round CLI preview
-> JSON / Markdown / run summary artifacts
-> HTML report renderer
-> visual smoke
```

The chain remains one round only, with 1 AI KP + 2 AI PL, a fake generated scenario, a fake generated party, artifact-only output, and non-authoritative synthetic state.

## Evidence

Phase 19A through Phase 19D produced the current provider-backed-shaped one-round milestone.

- 19A provider-backed one-round design.
- 19B service scaffold with injected mocked provider turn port.
- 19C CLI preview with built-in `fog-hotel-provider-one-round`.
- 19D HTML report / visual smoke.

Latest reported evidence:

- Phase 19C new CLI tests `59 passed`.
- Phase 19C targeted suite `357 passed`.
- Phase 19D renderer tests `35 passed`.
- Phase 19D visual smoke tests `16 passed`.
- Phase 19D targeted suite `154 passed`.
- Phase 19D safety subset `411 passed`.
- Screenshot `1280x720`, `381223` bytes, `success=true`.
- Production DB touched: no.
- Real provider touched: no.
- Canonical mutation: no.

## What Works Now

- One round only.
- 1 AI KP + 2 AI PL.
- Fake generated scenario.
- Fake generated party.
- Mocked provider outputs.
- Actor call order.
- `provider_called_count`.
- Synthetic timeline updates.
- Synthetic memory entries.
- Proposed consequences.
- Observer report snapshot.
- Run history snapshot.
- JSON / Markdown / summary artifacts.
- Standalone HTML report.
- Visual smoke.
- Artifact-only labels.
- Non-authoritative guarantees.
- Raw provider body never persisted wording.
- No DB write.
- No real provider.
- No process manager.
- No retry.
- No auto approve.
- No table-loop.

Operator-facing boundary phrases remain: no DB write, no process manager, no retry, artifact-only, non-authoritative.

## What Is Still Not Proven

- Real provider output.
- Actual localhost endpoint call in this scaffold.
- Actual `endpoint_unavailable` from network.
- Actual timeout from provider.
- Actual invalid JSON from provider.
- Actual non-200 provider body through the transport stack.
- Real shim/model readiness.
- Prompt/context construction from the live provider path.
- Real provider schema drift handling in this CLI.
- Copied DB manual smoke.
- Real provider body non-persistence in this one-round artifact chain.
- Review handoff package.
- Canonical progression.

## Risk Assessment Before Manual Local Provider

| Risk | Why it matters | Mitigation |
| ---- | -------------- | ---------- |
| Real provider leaks KP-only truth to PL | Breaks secret isolation and invalidates the sandbox evidence. | Keep actor contexts visibility-scoped; scan PL contexts; stop on first unsafe event. |
| Provider returns malformed JSON | Could bypass mocked-output assumptions. | Fail closed as `invalid_json`; write safe summary only. |
| Provider times out or endpoint unavailable | A manual smoke should not hang or retry silently. | Timeout hard cap, no retry, explicit `endpoint_unavailable` / `timeout` reporting. |
| Provider response includes raw/private/secret markers | Unsafe text could leak into stdout or artifacts. | Collector/sanitizer gate before synthetic state update. |
| Raw provider body leaks into stdout/artifacts | Violates the transport boundary and makes artifacts unsafe to share. | Raw provider body never persisted; scan artifacts and stdout. |
| Provider output schema differs from mocked output | The one-round scaffold might accept shapes it cannot safely use. | Validate schema before state update; keep mocked and fake HTTP server tests first. |
| PL1 failure still calls PL2 accidentally | Stop-on-first-unsafe would be broken. | Assert provider call counts and actor call order. |
| DB path accidentally points to production DB | Could touch `data/coc_runner.db`. | Prefer pure sandbox; if copied DB mode is used, require explicit copied path and reject production DB. |
| Artifact mistaken for canonical progression | Users may think synthetic results changed campaign truth. | Keep artifact-only and non-authoritative labels prominent. |
| User mistakes provider-backed-shaped mocked smoke for real provider success | Readiness evidence could be overstated. | State that current evidence is mocked provider outputs only and real provider touched: no. |

## Go / No-Go

Go:

- Proceed to Phase 19F optional manual local provider one-round smoke only if operator preflight is satisfied.
- One round only.
- 1 AI KP + 2 AI PL only.
- Fake scenario / fake party only.
- Copied DB or pure sandbox only.
- Artifact-only.
- Non-authoritative.
- No DB write.
- No process manager.
- No retry.
- Stop on first unsafe event.

No-Go:

- No automatic provider smoke.
- No multi-round provider-backed loop.
- No 4 PL provider-backed run.
- No generated scenario via provider.
- No generated party via provider.
- No process manager.
- No production API/UI.
- No canonical mutation.
- No auto approve.
- No table-loop.

## Phase 19F Preflight Requirements

- Operator confirms shim/model already manually started.
- Operator confirms endpoint manually verified.
- Explicit localhost `base_url`.
- Explicit copied DB path if copied DB mode is used, never `data/coc_runner.db`.
- Or pure sandbox mode with no DB path.
- One round only.
- 1 AI KP + 2 AI PL.
- No process manager.
- No retry.
- Output under `build-artifacts`.
- Raw provider body never persisted; keep the exact operator-facing boundary as `raw provider body never persisted`.
- Stop on first unsafe event.
- If any preflight missing, skip and write a skip report.

## Recommended Phase 19F Command Shape

This command shape is not necessarily implemented yet. It is a future manual smoke shape, not a command to run during this checkpoint.

```powershell
.\.venv\Scripts\python.exe -m coc_runner.cli.ai_sandbox_provider_backed_one_round_preview `
  --sample fog-hotel-provider-one-round `
  --output-dir build-artifacts\local-model-baseline\phase19f `
  --real-provider `
  --one-round-only `
  --sandbox-only-ack `
  --non-authoritative-ack `
  --provider-backed-shape-ack `
  --raw-body-never-persisted-ack `
  --localhost-endpoint-ack `
  --shim-model-already-running-ack `
  --operator-verified-endpoint-ack `
  --no-db-write `
  --no-process-manager `
  --no-retry `
  --no-auto-approve `
  --no-table-loop `
  --no-review-enqueue
```

Do not run this until a later explicit Phase 19F manual smoke phase. Do not include `--mock-provider`. Do not use production DB. Do not auto-start shim/model.

## Recommended Next Step

Next should be **Phase 19F: optional manual local provider one-round smoke** or, if CLI real-provider flags are not implemented yet, **Phase 19F-design: real-provider CLI flag design**.

If an implementation gap exists, do design/scaffold first instead of smoke. If preflight is missing, skip safely and continue the non-provider roadmap.
