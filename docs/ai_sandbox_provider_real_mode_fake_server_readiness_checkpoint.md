# AI Sandbox Provider Real-Mode Fake-Server Readiness Checkpoint

## Scope

This is a readiness checkpoint, not an implementation.

It summarizes the `--real-provider` flag gate, actual HTTP transport, provider turn HTTP adapter, and fake HTTP server evidence. The current chain still has not called a real provider, has not started shim/model, has not read or written DB files, has not connected production API/UI/table-loop paths, and has not mutated canonical state.

The goal is to decide whether the project can enter an optional manual local provider one-round smoke without overstating fake-server evidence as real provider success.

## Current Chain

```text
provider real-provider flag design
-> real-provider flag scaffold
-> actual HTTP transport
-> controlled fake HTTP server
-> provider turn HTTP adapter
-> provider-backed one-round service
-> JSON / Markdown / summary artifacts
-> HTML report renderer
-> visual smoke
```

This chain uses `--real-provider` mode only against a test HTTP server. It proves the transport wiring shape, actor ordering, artifact labeling, and visual smoke wording. It does not prove real provider readiness.

## Evidence

- Phase 19F-design real-provider flag design.
- Phase 19F-impl real-provider flag scaffold with fake-server tests.
- Phase 19G real-mode fake-server smoke and visual smoke.
- Phase 19F-impl updated CLI tests `94 passed`.
- Phase 19F-impl targeted suite `180 passed`.
- Phase 19F-impl safety subset `236 passed`.
- Phase 19G targeted `170 passed`.
- Phase 19G safety subset `259 passed`.
- Screenshot `1280x720`, `392447` bytes, `success=true`.
- Production DB touched: no.
- Real provider touched: no.
- Fake HTTP server only.
- Canonical mutation: no.

## What Works Now

- `--mock-provider` path remains available.
- `--real-provider` flag gate exists.
- Exactly one provider mode is required.
- Real-provider mode requires localhost `base_url`.
- Real-provider mode requires `--timeout-seconds`.
- Real-provider mode requires endpoint, shim/model, operator, raw-body, no-process, no-retry, and no-review ack flags.
- Actual HTTP transport is invoked against a controlled test server.
- Actor order is keeper -> investigator-1 -> investigator-2.
- Fake server call count = 3.
- KP failure skips PLs.
- PL1 failure skips PL2.
- PL2 failure writes safe artifact.
- Artifacts mark `real_provider_mode=true`.
- Artifacts mark `actual_http_transport=true`.
- Artifacts mark `test_http_server=true`.
- Artifacts mark not real provider success.
- Artifacts mark `raw_provider_body_persisted=false`.
- Artifacts mark no DB write.
- Artifacts mark no process manager.
- Artifacts mark no retry.
- Artifacts mark no auto approve.
- Artifacts mark no table-loop.
- HTML report surfaces real-mode fake-server boundaries.
- Visual smoke passes and rejects misleading production/autonomous wording.

## What Is Still Not Proven

- Actual real provider output.
- Actual shim/model readiness.
- Actual localhost provider endpoint behavior.
- Real `endpoint_unavailable` from a real shim.
- Real timeout from a real provider/model.
- Real invalid JSON from a real provider.
- Real non-200 provider body from a real provider.
- Real provider body non-persistence against actual provider output.
- Provider prompt quality.
- KP/PL semantic usefulness.
- Copied DB manual smoke.
- Review handoff package.
- Canonical progression.
- Multi-round provider-backed autonomy.

## Risk Assessment Before Manual Provider Smoke

| Risk | Why it matters | Mitigation |
| ---- | -------------- | ---------- |
| Real provider returns unexpected schema | Fake-server responses may be cleaner than model-backed responses. | Keep dry-run adapter validation, collector validation, and fail-closed stop reasons. |
| Real provider leaks KP-only truth to PL | Secret isolation is a core product boundary. | Keep visibility-scoped actor context and stop on first unsafe event. |
| Raw provider body leaks into artifact | Artifacts must remain shareable and non-secret. | Keep raw provider body inside transport only; assert `raw_provider_body_persisted=false`; scan outputs. |
| Real endpoint hangs | Manual smoke should not stall development or start retry loops. | Require explicit timeout hard cap and no retry. |
| Operator accidentally uses production DB | A manual smoke must not touch canonical campaign data. | Use no DB write; if copied DB mode later exists, reject `data/coc_runner.db`. |
| Manual smoke mistaken for production feature | A one-round smoke is evidence, not product enablement. | Keep artifact-only and non-authoritative labels prominent. |
| Actual provider output triggers `safety_stop` before PLs | First unsafe output should stop the run, not continue. | Assert KP failure skips PLs and PL1 failure skips PL2. |
| Fake-server evidence overstated as real provider evidence | This can create false confidence before manual preflight. | Label Phase 19G as test HTTP server evidence and not real provider success. |

## Go / No-Go

Go:

- Proceed to Phase 19I optional manual local provider one-round smoke only if operator preflight is satisfied.
- One round only.
- 1 AI KP + 2 AI PL only.
- Fake scenario / fake party only.
- Localhost `base_url` only.
- No process manager.
- No retry.
- Artifact-only.
- Non-authoritative.
- No DB write.
- Stop on first unsafe event.

No-Go:

- No automatic provider smoke.
- No multi-round provider-backed loop.
- No generated scenario via provider.
- No generated party via provider.
- No process manager.
- No production API/UI.
- No canonical mutation.
- No auto approve.
- No table-loop.
- No claim of real provider success from fake server.

## Phase 19I Preflight Requirements

- Operator confirms shim/model already manually started.
- Operator confirms endpoint manually verified.
- Explicit localhost `base_url`.
- One round only.
- 1 AI KP + 2 AI PL.
- Fake scenario / fake party.
- Output under `build-artifacts`.
- No process manager.
- No retry.
- No DB write, or explicit copied DB path only if copied DB mode exists.
- Never `data/coc_runner.db`.
- Raw provider body never persisted.
- Stop on first unsafe event.
- If any preflight missing, skip and write skip report.

## Recommended Phase 19I Command Shape

This command shape should only be run in an explicit manual smoke phase after preflight is satisfied.

```powershell
.\.venv\Scripts\python.exe -m coc_runner.cli.ai_sandbox_provider_backed_one_round_preview `
  --sample fog-hotel-provider-one-round `
  --output-dir build-artifacts\local-model-baseline\phase19i `
  --real-provider `
  --base-url http://127.0.0.1:11500/generate `
  --timeout-seconds 30 `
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

Do not run unless Phase 19I manual smoke is explicitly authorized and preflight is satisfied. Do not include `--mock-provider`. Do not use production DB. Do not auto-start shim/model. If endpoint is missing, skip.

## Recommended Next Step

Next should be **Phase 19I: optional manual local provider one-round smoke** only if operator preflight is available.

If preflight is missing, skip safely and continue the non-provider roadmap. Do not block future design work on manual provider smoke.
