# AI Sandbox Internal Shell Landing Page Design

## Scope

This is docs/design-only.

The goal is to design the internal shell / exe AI Sandbox landing page. This phase does not implement a UI route, Electron integration, a file watcher, DB read/write, provider calls, shim/model startup, review enqueue, or canonical state mutation.

The page is a design for artifact-driven sandbox surfaces. It should make existing sandbox artifacts understandable without turning them into production actions.

## Design Goals

- Give the operator a clear AI Sandbox home page.
- Summarize fake full-auto sandbox artifacts, provider-shaped one-round artifacts, and review handoff previews.
- Emphasize artifact-only and non-authoritative boundaries.
- Show safety boundaries before any launcher or viewer affordance.
- Support future artifact browser, run launcher, observer report viewer, replay viewer, and handoff package viewer surfaces.
- Keep all canonical progression review-gated.

## Landing Page Sections

### 1. Header / Mode Banner

The top banner should identify the surface as:

- AI Sandbox.
- Internal shell.
- artifact-only.
- non-authoritative.
- no canonical mutation.

Suggested zh-CN default labels:

- `AI 沙盒`
- `内部工具`
- `仅 artifact`
- `非权威`
- `不变更正式状态`

### 2. Safety Boundary Cards

The first visible card row should show:

- no DB write.
- no provider required.
- no auto approve.
- no table-loop.
- no review enqueue.
- no behavior memory update.
- requires human review for handoff.

These cards should stay visible even when future launcher controls are added.

### 3. Available Sandbox Modes

Mode cards should group the current artifact sources:

- Fake full-auto sandbox.
- Provider-backed one-round mocked.
- Provider real-mode fake-server evidence.
- Review handoff preview.
- Manual provider smoke optional/skipped.

Each card should include a status badge:

- `Ready artifact source` for fake full-auto and review handoff previews.
- `Provider-shaped evidence` for mocked/fake-server provider modes.
- `Optional evidence` for manual provider smoke.
- `Disabled until preflight` for any future real-provider launch action.

### 4. Artifact Browser Preview

The landing page should preview the future artifact browser with these artifact classes:

- run JSON.
- Markdown preview.
- run summary.
- HTML report.
- visual smoke report.
- replay/export package.
- review handoff package.

The first implementation should use explicit artifact list contracts rather than scraping directories ad hoc.

### 5. Run Launcher Placeholder

The landing page can reserve space for a launcher, but Phase 21A does not implement it.

Planned launcher controls:

- fake full-auto sample launcher.
- players 2-4.
- rounds 1-5.
- scripted stops.
- future-only provider-backed launcher disabled until explicit preflight.

Disabled launcher actions must explain the boundary, for example: `Requires explicit operator preflight and remains artifact-only`.

### 6. Run History / Replay Placeholder

This section should show the planned shape for:

- run history entries.
- pause/resume checkpoints.
- replay/export refs.
- no canonical session snapshot.

It should make clear that replay metadata is not production session resume.

### 7. Observer Report Viewer Placeholder

The observer viewer should be designed around:

- timeline events.
- memory entries.
- proposed consequences.
- observer summary.

It should show summaries and fingerprints before any raw text surfaces. Future expanded detail views must preserve secret isolation and review-gated boundaries.

### 8. Review Handoff Viewer Placeholder

The handoff viewer should state:

- review-ready evidence/ref only.
- not DraftAction.
- not ReviewedAction.
- not authoritative.
- no review enqueue.
- explicit future user action required to start review flow.

The copy must avoid implying that a handoff package has entered the real review workflow. It is a preview artifact until a user explicitly starts a future review flow.

### 9. Diagnostics / Safety Scan Panel

The diagnostics panel should summarize:

- forbidden marker count.
- misleading wording count.
- source visual smoke result.
- screenshot status.
- artifact fingerprint.

This panel should help operators understand whether an artifact is safe to inspect or share.

## Data Sources

The landing page should map UI sections to existing artifact contracts:

- `AiSandboxRunArtifactManifest`
- `AiSandboxRunHistoryEntry`
- `AiSandboxPauseCheckpointRef`
- `AiSandboxReplayPackageRef`
- `AiSandboxExportPackageManifest`
- `AiSandboxReviewHandoffPackage`
- CLI artifacts from fake full-auto / provider-shaped one-round / review handoff preview.

Initial Phase 21A only designs these mappings. It does not add runtime loading, a file watcher, a DB store, or route/component code.

## User Actions and Boundaries

Allowed future actions:

- open artifact folder.
- view report.
- inspect run summary.
- inspect replay metadata.
- inspect handoff package preview.
- export artifact bundle.
- copy command.

Disabled or future-gated actions:

- start real provider run.
- enqueue review.
- approve action.
- apply canonical mutation.
- resume production session.
- update behavior memory.

Every disabled action should explain why. The explanation should be local to the control, not hidden in documentation.

## Visual / UX Requirements

- Use zh-CN default labels where appropriate.
- Prefer clear cards for mode and safety boundaries.
- Use warning badges for disabled/future-gated actions.
- Use compact artifact tables for ids, kinds, source modes, fingerprints, and safety status.
- Keep the layout operator-first: "What can I inspect?", "What is safe?", "What is disabled and why?"
- Use no scary "production AI enabled" wording.
- Use no "autonomous canonical progression" wording.
- Keep clear "sandbox only / not authoritative" copy.

## Safety Copy

Exact wording candidates:

- `Sandbox only`
- `Not authoritative`
- `Artifacts only`
- `No canonical mutation`
- `No DB write`
- `No review enqueue`
- `Requires human review`
- `Review handoff package is evidence only`

Suggested zh-CN companion copy:

- `仅沙盒`
- `非权威`
- `仅 artifact`
- `不变更正式状态`
- `不写 DB`
- `不进入 review 队列`
- `需要人工 review`
- `handoff package 只是证据/ref`

## Future Implementation Plan

- Phase 21B: internal shell artifact browser contract.
- Phase 21C: landing page static mock / HTML artifact.
- Phase 21D: visual smoke for landing mock.
- Phase 21E: route/component implementation design.
- Phase 21F+: implementation behind dev-only internal shell flag.

The implementation sequence should keep artifact contracts ahead of UI runtime wiring. This keeps the UI from becoming a hidden source of truth.

## Go / No-Go

Go:

- Proceed to Phase 21B artifact browser contract/design.
- Proceed to a static mock after design.
- Keep artifact-only.

No-Go:

- No Electron route implementation in Phase 21A.
- No file watcher.
- No DB read/write.
- No provider.
- No review enqueue.
- No canonical mutation.
- No table-loop.

## Recommended Next Step

Next should be **Phase 21B: internal shell artifact browser contract/design**.

It should remain docs/contracts first. It should define artifact list item shape, filters, safety badges, and source mode grouping. It should not implement a UI route yet.
