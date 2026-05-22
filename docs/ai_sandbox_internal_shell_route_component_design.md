# AI Sandbox Internal Shell Route and Component Implementation Design

## Scope

This is docs/design-only.

This document designs a future internal shell route/component implementation for the AI Sandbox surface. It does not implement a route, write a component, change Electron routing, read the filesystem, add a file watcher, write DB state, call providers, enqueue review, or mutate canonical state.

The design keeps the future route dev-only, artifact-only, and non-authoritative. It describes the boundary that must be satisfied before any implementation work begins.

## Current Static Mock Evidence

Phase 21D added a static HTML mock for the internal shell AI Sandbox landing/browser surface. The mock consumes the Phase 21C in-memory artifact browser fixture view model and renders:

- Header / Mode Banner.
- Safety Boundary Cards.
- Available Sandbox Modes.
- Artifact Browser group table.
- Run Launcher Placeholder.
- Run History / Replay Placeholder.
- Observer Report Viewer Placeholder.
- Review Handoff Viewer Placeholder.
- Diagnostics / Safety Scan Panel.

Phase 21E added visual smoke validation for the static mock. The visual smoke source checks passed, and a screenshot was captured at `1280x720`.

This evidence proves static artifact rendering and visual smoke coverage only. It is artifact-only evidence, not UI route evidence, not Electron route evidence, and not production UI evidence.

## Future Route Boundary

The future route should be a dev-only internal shell route hidden behind explicit internal flag configuration.

Boundary requirements:

- Dev-only internal shell route.
- Hidden behind explicit internal flag.
- No production exposure.
- No provider calls.
- No DB write.
- No review enqueue.
- No canonical mutation.
- No behavior memory update.
- Initial route consumes static fixture/view model only.
- Later route may consume a file-discovery contract, but not in the first implementation.
- Future provider-backed launch affordances remain disabled until explicit preflight.

The first route implementation should be a pure render surface. It must not become a source of truth and must not own any authoritative session progression.

## Proposed File/Component Structure

This section is design-only and does not create files.

Proposed future structure:

- internal shell route entry.
- `AiSandboxLandingPage` component.
- `SafetyBoundaryCards` component.
- `SandboxModeCards` component.
- `ArtifactBrowserTable` component.
- `RunLauncherPlaceholder` component.
- `RunHistoryReplayPlaceholder` component.
- `ObserverReportPlaceholder` component.
- `ReviewHandoffPreviewPanel` component.
- `DiagnosticsSafetyPanel` component.
- shared boundary copy constants.
- view model adapter from `AiSandboxArtifactBrowserViewModel`.

The route entry should stay thin. It should select the dev-only view model source, pass props to the page component, and avoid mutation callbacks.

## Data Flow

Phase 1 implementation should use `build_sample_artifact_browser_view_model()`.

Data flow:

```text
explicit internal flag
-> dev-only internal shell route
-> build_sample_artifact_browser_view_model()
-> pure view model adapter
-> AI Sandbox landing components
-> inert disabled/future-gated actions
```

Rules:

- No file reads.
- No DB reads.
- No network.
- Props are fingerprint/ref-only.
- Route render is pure.
- Disabled actions are inert buttons or links with explanation text.
- No mutation callbacks.
- No provider preflight or process manager call.
- No review handoff execution.

The view model adapter should preserve source modes, artifact kinds, safety statuses, boundary flags, and fingerprints from `AiSandboxArtifactBrowserViewModel`.

## UI Safety Requirements

The future route/component implementation must render these exact boundary phrases:

- `Sandbox only`
- `Artifacts only`
- `Not authoritative`
- `No canonical mutation`
- `No DB write`
- `No review enqueue`
- `No behavior memory update`
- `Requires human review`
- `Review handoff package is evidence only`
- `Disabled until explicit preflight`
- `not DraftAction`
- `not ReviewedAction`

The route must not display wording that implies production AI is enabled, autonomous canonical progression is active, review was enqueued, canonical state was updated, behavior memory was updated, or a real provider was started.

## Disabled/Future-Gated Action Policy

These actions must be disabled or future-gated in the initial route:

- Start real provider run.
- Enqueue review.
- Approve action.
- Apply canonical mutation.
- Resume production session.
- Update behavior memory.
- Start process manager.
- Open production DB.

Each disabled action requires local explanatory copy. The explanation must be shown next to the disabled control, not hidden in external documentation.

Example copy:

- `Disabled until explicit preflight; this sandbox surface is artifact-only.`
- `Disabled because this package is evidence only and does not enqueue review.`
- `Disabled because canonical state mutates only after human review.`

## Testing Strategy

Future implementation tests should include:

- Route hidden unless internal flag enabled.
- Renders static fixture view model.
- Renders all sections from the static mock.
- Renders all source mode groups.
- Renders all safety boundary cards.
- Disabled actions are disabled.
- Disabled actions include explanatory copy.
- No provider/shim/model imports.
- No DB service imports.
- No table-loop/review/approve imports.
- No route mutates canonical state.
- No behavior memory update.
- Source text visual smoke.
- Screenshot smoke if browser is available.

The first implementation test should assert that route rendering consumes only `build_sample_artifact_browser_view_model()` and does not read files.

## Visual Smoke Strategy

The future route should reuse Phase 21E source checks.

Visual smoke requirements:

- Add route-rendered HTML source checks later.
- Required text remains the same as the static mock.
- Forbidden marker scan remains the same as the static mock.
- Misleading production/review/provider/canonical wording scan remains the same as the static mock.
- Screenshot is optional but preferred when a browser is available.
- Missing browser is not a blocker if source checks pass.

The visual smoke result should report whether UI route behavior changed, provider was touched, DB was touched, review was enqueued, canonical state mutated, or behavior memory updated. All must remain false for the first route implementation.

## Go / No-Go

Go:

- Proceed to Phase 21G static component fixture contract or implementation design refinement.
- Proceed to a dev-only route scaffold only after a design checkpoint.
- Keep initial rendering static fixture/view-model driven.
- Keep disabled/future-gated actions inert.

No-Go:

- No route implementation in this phase.
- No Electron route change.
- No filesystem scanning.
- No DB read/write.
- No provider.
- No review enqueue.
- No canonical mutation.
- No table-loop.

## Recommended Next Step

Next should be **Phase 21G: component/view-model adapter contract**.

This is recommended over jumping directly into route implementation. It should remain pure dataclasses/tests, define the props shape that components will consume from `AiSandboxArtifactBrowserViewModel`, and not implement a route.
