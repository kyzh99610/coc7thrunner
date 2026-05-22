# AI Sandbox Internal Shell Artifact Browser Design

## Scope

This is docs/design-first work for the internal shell artifact browser.

This phase does not implement a UI route, Electron route, file-system reader, file watcher, DB write, provider call, review enqueue, or canonical state mutation. It designs the browser shape and the contract that future UI work can consume.

## Purpose

The artifact browser should let the operator see sandbox artifacts without making those artifacts a source of truth.

It should support:

- Seeing sandbox artifacts in one place.
- Grouping artifacts by source mode, artifact kind, and safety status.
- Inspecting JSON / Markdown / HTML / visual smoke / replay-export / handoff package refs.
- Seeing safety badges and boundary cards before opening artifacts.
- Providing future entry points for artifact viewer, launcher, replay viewer, and handoff viewer.
- Preserving artifact-only and non-authoritative boundaries.

## Browser Data Model

Planned artifact row shape:

- `artifact_id`
- `display_name`
- `artifact_kind`
- `source_mode`
- `run_id`
- `scenario_id` optional
- `party_id` optional
- `path_label`
- `path_fingerprint`
- `content_fingerprint` optional
- `byte_size` optional
- `created_at_label` optional
- `safety_status`
- `forbidden_marker_count`
- `misleading_wording_count`
- `not_authoritative`
- `canonical_state_mutated`
- `db_written`
- `review_enqueued`
- `table_loop_used`
- `behavior_memory_updated`
- `source_manifest_id` optional
- `related_report_id` optional
- `related_replay_package_id` optional
- `related_handoff_package_id` optional
- `metadata`

The row should be fingerprint-first. It should never require raw provider body, raw model output, raw context, private notes, or canonical session data.

## Source Mode Groups

The browser should support these source mode groups:

- fake full-auto sandbox.
- provider-backed one-round mocked.
- provider real-mode fake-server evidence.
- manual provider smoke skipped / optional evidence.
- review handoff preview.
- replay/export package.
- visual smoke reports.

Badge copy:

- `Ready artifact source`
- `Provider-shaped evidence`
- `Fake-server transport evidence`
- `Optional evidence`
- `Review-ready evidence only`
- `Replay/export metadata`

## Artifact Kind Filters

Artifact kind filters:

- run JSON.
- Markdown preview.
- run summary.
- HTML report.
- visual smoke JSON.
- visual smoke PNG.
- visual smoke Markdown.
- replay package.
- export package.
- review handoff package.
- skip report.

## Safety Badges

Badge states:

- safe.
- warning.
- failed scan.
- skipped.
- unknown.

Exact copy:

- `Safe to inspect`
- `Source check only`
- `Screenshot unavailable`
- `Skipped optional smoke`
- `Unsafe marker found`
- `Not authoritative`
- `No canonical mutation`
- `No review enqueue`

## Row Actions and Boundaries

Allowed future actions:

- View metadata.
- Open report.
- Open containing folder.
- Copy path.
- Copy command.
- Compare fingerprints.
- View related manifest.
- View related replay package.
- View related handoff preview.

Disabled/future-gated actions:

- Enqueue review.
- Approve action.
- Apply canonical mutation.
- Resume production session.
- Update behavior memory.
- Start real provider run.

Each disabled action must show a local explanation. For example: `Disabled because this artifact is not authoritative and cannot enqueue review`.

## Sorting and Filtering

Filters:

- source mode.
- artifact kind.
- safety status.
- run id.
- `created_at_label`.
- review-ready only.
- visual smoke success/failure.
- skipped optional evidence.

Sorting:

- newest first by label when available.
- source mode grouping.
- safety failures first optional.
- run id grouping.

## Empty / Error States

Empty states:

- no artifacts found.
- artifact folder not configured.
- file discovery not implemented yet.
- source visual smoke skipped.
- screenshot unavailable.
- optional manual provider smoke skipped.

All empty states must preserve artifact-only and non-authoritative copy.

## Security / Boundary Rules

- No raw provider body display.
- No raw model output display.
- No raw context display.
- No secret/private markers.
- No production DB path.
- No canonical progression wording.
- No automatic review enqueue; exact boundary copy may use `no review enqueue`.
- No behavior memory update.
- No artifact can mutate canonical state; exact boundary copy may use `no canonical mutation`.

## Contract Mapping

The future browser should map to existing contracts:

- `AiSandboxRunArtifactManifest`
- `AiSandboxRunArtifactRef`
- `AiSandboxReportArtifactRef`
- `AiSandboxSafetyScanSummary`
- `AiSandboxRunHistoryEntry`
- `AiSandboxReplayPackageRef`
- `AiSandboxExportPackageManifest`
- `AiSandboxReviewHandoffPackage`
- future browser item contract.

## Future Implementation Plan

- Phase 21C: artifact browser item contract tests / static fixtures.
- Phase 21D: landing/browser static HTML mock.
- Phase 21E: visual smoke for static mock.
- Phase 21F: route/component implementation design.
- Phase 21G+: dev-only UI implementation behind internal shell flag.

## Go / No-Go

Go:

- Proceed to browser item contract.
- Proceed to static mock after contract.
- Keep artifact-only.

No-Go:

- No route implementation in Phase 21B.
- No filesystem scanning.
- No DB read/write.
- No provider.
- No review enqueue.
- No canonical mutation.
- No table-loop.

## Recommended Next Step

Next should be **Phase 21C: artifact browser item contract and static fixtures**.

It should be pure dataclasses/tests. It should not read files or implement a UI route.
