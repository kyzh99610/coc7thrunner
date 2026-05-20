# AI Sandbox Non-Provider Product Roadmap

## Scope

This is a roadmap/design doc, not an implementation.

Phase 19I manual provider smoke was safely skipped because operator preflight was not satisfied. The manual provider smoke is optional evidence, not blocker for the non-provider product roadmap.

The project should continue non-provider productization without calling a provider, starting shim/model processes, reading or writing DB files, connecting production API/UI/table-loop paths, or writing canonical state.

The next product direction is to turn the existing fake/full-auto/provider-shaped scaffolds into inspectable sandbox product surfaces while keeping production canonical state review-gated and forbidding autonomous authoritative mutation.

## Current Milestones

- Full-auto run contract.
- Generated scenario contract.
- Generated party contract.
- Synthetic state/timeline contract.
- Fake full-auto loop service.
- Fake full-auto CLI preview.
- Fake full-auto HTML visual smoke.
- Provider-backed one-round design, service, CLI, and HTML visual smoke.
- Real-provider flag gate.
- Real-mode fake-server visual smoke.
- Optional manual provider smoke skipped.

These milestones prove strong non-provider and provider-shaped foundations: deterministic/fake sandbox execution, fingerprint-first artifacts, HTML reporting, visual smoke, safety scans, and explicit non-authoritative boundaries.

## Product Goal

The non-provider product goal is to let the user open an internal shell / exe AI Sandbox landing page and run sandbox experiences without depending on a live provider.

The product should support:

- Run fake/full-auto sandbox from UI.
- Choose a sample scenario or generated scenario artifact.
- Choose 2-4 AI PL investigators.
- Run deterministic/fake-model sandbox.
- Inspect observer report.
- Inspect run history.
- pause/resume a sandbox run.
- Replay completed runs.
- Export artifacts.
- Prepare a review handoff package.
- Preserve no canonical mutation without review.

This product surface should make the sandbox feel usable before real provider smoke becomes available. Provider work can resume later as optional evidence, not as a gate.

## Non-Provider Priority Order

1. Run artifact manifest contract.
2. Run history store contract.
3. Pause/resume checkpoint contract.
4. Replay/export package contract.
5. Review handoff package contract.
6. Internal shell page design.
7. Internal shell artifact browser.
8. Internal shell run launcher.
9. Internal shell observer report viewer.
10. Full-auto fake run end-to-end product smoke.

This order keeps the product grounded in file artifacts and contracts before adding UI launch surfaces. It also gives future UI work a stable manifest and history shape instead of scraping ad hoc JSON files.

## Recommended Phase 20B

Phase 20B should be **sandbox run artifact manifest and run history contract**.

It should be pure dataclasses/tests. It should not write DB, call providers, launch UI, enqueue review, approve actions, run table-loop, or mutate canonical state.

Phase 20B should define:

- `run_id`
- artifact paths
- report paths
- state fingerprint
- run history snapshot refs
- replay/export refs
- safety scan summary
- non-authoritative guarantees
- source mode metadata for fake full-auto and provider-shaped one-round artifacts
- review handoff readiness metadata without creating a review action

The contract should consume outputs from fake full-auto and provider-shaped one-round artifacts later, but the first phase should stay pure and file-path/fingerprint-oriented.

## Review Handoff Boundary

A sandbox run can prepare a handoff package only. The handoff package is not `DraftAction` unless the user explicitly starts the review flow.

Canonical state mutates only after human review. Human-approved final versions can update session history, character behavior memory, campaign state, clue ownership, or future action tendencies.

Rejected or ignored sandbox outputs do not affect behavior memory. Sandbox-only proposed events, timeline entries, and consequences remain evidence until reviewed.

No auto approve and no table-loop are allowed. The product shell may show handoff candidates, but it must not execute authoritative progression.

## Manual Provider Smoke Policy

Phase 19I can be retried later if operator preflight is available.

The manual provider smoke requires:

- Operator-confirmed shim/model already running.
- Operator-verified endpoint.
- Explicit localhost `base_url`.
- No automatic shim/model startup.
- No process manager.
- No retry.
- No production DB.
- No DB write.

If preflight is missing, skip. Manual provider smoke is optional evidence, not blocker for Phase 20 productization. The roadmap should continue toward run history, replay/export, and review handoff contracts.

## Go / No-Go

Go:

- Continue Phase 20B artifact/run history contract.
- Continue HTML/report/product shell design.
- Continue review handoff package design.
- Continue fake/full-auto sandbox product smoke work.

No-Go:

- No real provider run.
- No process manager.
- No production API/UI.
- No canonical mutation.
- No auto approve.
- No table-loop.
- No multi-round provider-backed autonomy.

## Recommended Next Step

Next should be **Phase 20B: sandbox run artifact manifest and run history contract**.

It should be pure dataclasses/tests. It should not write DB or launch UI. It should consume outputs from fake full-auto and provider-shaped one-round artifacts later, while preserving artifact-only, non-authoritative, review-gated boundaries.
