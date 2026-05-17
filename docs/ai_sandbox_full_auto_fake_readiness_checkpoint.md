# AI Sandbox Full-Auto Fake Readiness Checkpoint

## Scope

This is a readiness checkpoint, not an implementation.

It summarizes the full-auto fake-model sandbox chain. The current milestone is still fake-model only. It has no provider call, no model or shim startup, no DB read/write, no production API/UI/table-loop integration, and no canonical mutation.

The goal is to decide whether the project can proceed toward a local provider-backed one-round autonomous sandbox design/scaffold without jumping straight into uncontrolled provider-backed autonomy.

## Current Chain

```text
full-auto run contract
-> generated scenario contract
-> generated party contract
-> synthetic sandbox state/timeline contract
-> deterministic fake-model full-auto loop service
-> fake-model full-auto CLI preview
-> HTML report renderer
-> visual smoke
```

This chain is artifact-only and non-authoritative. It proves the shape of the future AI cyber-cricket flow before any provider-backed turn is allowed to replace deterministic fake actor outputs.

## Evidence

Phase 18B added the full-auto run contract with run request, run plan, actor order, model profile refs, loop policy, safety policy, stop policy, and non-authoritative guarantees.

Phase 18C added the generated scenario contract with public premise, KP-only fingerprint refs, locations, NPCs, clues, clue graph, red herrings, content notes, public preview, KP preview metadata, and conversion to the full-auto scenario ref.

Phase 18D added the generated party contract with one AI KP profile, 2–4 AI PL investigator profile refs, model bindings, public party preview, KP preview metadata, player-private preview metadata, generated party ref conversion, actor plan conversion, and model profile ref conversion.

Phase 18E added the synthetic sandbox state/timeline contract with synthetic actor state, clue exposure state, synthetic timeline events, synthetic memory, proposed consequences, observer report snapshot, run history snapshot, pause/resume checkpoint metadata, and strict non-authoritative validation.

Phase 18F added the deterministic fake-model full-auto loop service. It runs one AI KP plus 2–4 AI PL actors in deterministic order, updates synthetic timeline/memory/proposed consequences, creates observer/run-history snapshots, and supports scripted stops.

Phase 18G added the fake-model full-auto CLI preview with built-in `fog-hotel-full-auto` scenario/party samples, `players=2..4`, `rounds=1..5`, scripted stop support, JSON artifacts, Markdown preview, and run summary.

Phase 18H added the HTML report renderer and visual smoke. It renders standalone HTML from Phase 18G JSON/Markdown, escapes dynamic text, uses no external script/image/remote assets, and verifies first-screen safety wording plus forbidden marker scans.

Latest reported evidence:

- Phase 18G targeted `253 passed`.
- Phase 18H targeted `130 passed`.
- Phase 18H safety subset `304 passed`.
- Screenshot `1280x720`, `338795` bytes.
- Production DB touched: no.
- Real provider touched: no.
- Canonical mutation: no.

## What Works Now

- Built-in fake scenario.
- Built-in fake party.
- 1 AI KP.
- 2–4 AI PL.
- Rounds `1..5`.
- Deterministic actor order.
- Synthetic timeline.
- Synthetic memory.
- Proposed consequences.
- Observer report snapshot.
- Run history snapshot.
- Scripted stops.
- JSON / Markdown artifacts.
- Standalone HTML report.
- Visual smoke.
- Non-authoritative guarantees.
- Review-gated handoff wording.
- No DB / no provider / no auto approve / no table-loop wording.

## What Is Still Not Proven

- No real model output.
- No provider-backed KP turn.
- No provider-backed PL turn.
- No live local provider loop.
- No prompt construction for full-auto scenario/party/state.
- No actual scenario generation with model.
- No actual investigator generation with model.
- No real visible summary integration for full-auto sandbox.
- No process manager.
- No run history persistence store.
- No pause/resume runtime.
- No internal shell UI.
- No review handoff package implementation.
- No canonical progression.

## Risk Assessment Before Provider-Backed Full-Auto

| Risk | Why it matters | Mitigation |
| ---- | -------------- | ---------- |
| Model leaks KP-only truth to PL | Secret isolation is a non-negotiable product requirement. | Keep KP/PL prompts visibility-scoped, scan outputs, stop on first visibility violation. |
| Model produces raw/private/secret markers | Raw or private text could leak into artifacts or actor context. | Reuse forbidden-marker scans and fail closed before collector/state update. |
| Provider response schema mismatch | Collector and synthetic state updates require structured JSON. | Start with one actor at a time and schema-contract tests before any manual provider smoke. |
| Full-auto loop drifts/stalls | Autonomous fake success does not prove model behavior quality. | Keep one round first, add repeated-action and drift detectors before multi-round provider mode. |
| Repeated action loops | Provider actors may cycle without progress. | Preserve `repeated_action_loop` stop policy and add call-count / output-delta tests. |
| Combat/SAN/dice needed but ignored | Deterministic rules must not be overwritten by model text. | Stop on `combat_or_san_required` / `dice_required`; route rules to deterministic systems later. |
| Raw provider body persistence | Raw provider text could contain secrets or unsafe content. | Keep raw body local to transport, never returned, printed, logged, or written to artifact. |
| Artifact mistaken for canonical progression | Users may over-trust polished reports. | Keep explicit fake-model, artifact-only, non-authoritative, review-gated handoff labels. |
| Provider-backed run mutates DB accidentally | Sandbox autonomy must not affect campaign truth. | Pure sandbox or copied DB only; no DB write; mandatory scans; no production DB path. |
| User confuses fake sandbox with production AI | Product labels can mislead if not explicit. | Continue visual smoke checks for misleading production/autonomous wording. |

## Go / No-Go

Go:

- Proceed to Phase 19A design/scaffold for local provider-backed one-round autonomous sandbox.
- One round only.
- One AI KP + two AI PL first.
- Copied DB or pure sandbox only.
- Still artifact-only.
- Still no canonical mutation.

No-Go:

- No multi-round provider-backed loop yet.
- No 4 PL provider-backed run yet.
- No generated scenario via provider yet.
- No generated party via provider yet.
- No process manager.
- No production API/UI.
- No canonical state mutation.
- No auto approve.
- No table-loop.

## Recommended Phase 19A Boundary

Phase 19A should be provider-backed one-round autonomous sandbox design or scaffold.

It should use the existing actual HTTP transport / dry-run adapter boundary, start with fake generated scenario and fake generated party artifacts, and run only one AI KP plus two AI PL actors with `max_rounds=1`.

It must stay copied DB or pure sandbox only, artifact-only, no DB write, no process manager, no retry, stop on first unsafe event, raw provider body never persisted, no canonical mutation, and no review enqueue / approve / table-loop.

## Recommended Next Step

Next should be **Phase 19A: local provider-backed one-round autonomous sandbox design**.

It should be docs-only first, or pure adapter contract/scaffold if design already exists. It should not call a real provider yet. It should define how full-auto fake loop actor outputs will be replaced by provider-backed KP/PL dry-run outputs one actor at a time while preserving sandbox-only, non-authoritative, review-gated handoff boundaries.
