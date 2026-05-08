# Local Provider Visible Summary Runtime Readiness Review

## Scope

This is a runtime integration readiness review, not an implementation. It
evaluates whether future service-generated, role-scoped visible summaries can be
derived safely from existing `AiTurnContext`, projection, provider-envelope, and
keeper snapshot surfaces.

The current boundary stays in place:

- Production provider agents remain disabled.
- Production `agent=local` remains disabled.
- Manual local provider smoke remains dry-run only unless a later,
  separately-reviewed feature changes that boundary.
- The runtime integration candidate must preserve no enqueue/approve/table-loop
  behavior unless a separate review-gated feature explicitly changes it.
- AI output still requires adapter parsing, proposal validation, and human
  review before any authoritative state change.
- This review does not add runtime visible-summary generation.

## Current Proven Result

Recent shim-only experiments proved the quality value of visible summaries
without touching runtime state:

- Compact prompt: safe and schema-stable, but generic.
- Player visible summary: makes Player proposals concrete while preserving the
  player secret boundary.
- Structured Keeper visible summary: makes Keeper proposals concrete when
  `review_focus`, `visible_risks`, `pending_decisions`, `suggested_checks`, and
  `scene_pressure` are human-authored visible review fields.
- All model calls were manual dry-runs.
- No draft, reviewed action, authoritative action, table-loop, resume, or
  scheduler path was invoked.
- No DB, runtime context builder, provider envelope, or production route
  integration exists yet.

## Proposed Runtime Summary Types

These shapes are target concepts only. They should not be implemented as part of
this review.

### Keeper Runtime Visible Summary

Potential fields:

- `summary_text`
- `review_focus`
- `visible_risks`
- `pending_decisions`
- `suggested_checks`
- `scene_pressure`
- `source_scope`
- `redaction_policy`
- `state_version`
- `context_fingerprint`
- `summary_fingerprint`

### Player Runtime Visible Summary

Potential fields:

- `summary_text`
- `available_safe_intents`
- `visible_clues`
- `own_status`
- `recent_visible_events`
- `source_scope`
- `redaction_policy`
- `state_version`
- `context_fingerprint`
- `summary_fingerprint`

## Field Mapping from Existing Context

| target field | keeper source candidate | player source candidate | allowed? | notes |
| ------------ | ----------------------- | ----------------------- | -------- | ----- |
| `summary_text` | `AiTurnContext.context_payload.current_scene`, `recent_visible_timeline`, and keeper `operator_snapshot_digest` | `AiTurnContext.context_payload.current_scene`, `recent_visible_timeline`, and `own_character_state` | yes, with caps | Use role-scoped context only; do not paste raw canonical state. |
| `review_focus` | `pending_review_summary`, `visible_draft_actions`, `keeper_workflow`, `suggested_operator_next_actions` | not allowed | keeper only | First version should use broad review/checking language, not executable draft payloads. |
| `visible_risks` | keeper `operator_snapshot_digest` counts, unresolved consequence digest, stale/pending review counts | only public risk wording if explicitly visible | keeper first | Avoid hidden clue text; use "check visibility before revealing" style wording. |
| `pending_decisions` | pending review summary, current scene phase, suggested operator actions | not allowed | keeper only | Keep as human KP decisions, not automatic rulings. |
| `suggested_checks` | derived from visible action categories or human-authored mapping | not first version | keeper first | Do not overfit mechanics or hardcode scene secrets. |
| `scene_pressure` | current scene title/summary/phase plus keeper-only pressure digest if already keeper-scoped | player-visible scene tone only | yes, role-scoped | Player wording must not imply hidden truth. |
| `available_safe_intents` | not first priority | static low-risk intents such as observe, ask, inspect, move | player only | These are intent labels, not direct execution. |
| `visible_clues` | not first priority | only clues visible to that actor in the role-scoped projection | player only with tests | Never include hidden clues, source index keys, or keeper consequence spine. |
| `own_status` | not needed | `own_character_state` HP/MP/SAN/status fields | player only | Use the same reduced fields already present in player context/provider envelope. |
| `recent_visible_events` | `recent_visible_timeline` | `recent_visible_timeline` | yes | Limit count and text length. |
| `source_scope` | explicit whitelist labels | explicit whitelist labels | yes | Examples: `keeper_context_digest`, `player_visible_context`, `recent_visible_timeline`. |
| `redaction_policy` | `keeper_role_scoped_context_only` | `investigator_visible_context_only` | yes | Treat as a required visible contract marker. |
| `state_version` | `AiTurnContext.state_version` | `AiTurnContext.state_version` | yes | Must match the request state version. |
| `context_fingerprint` | `AiTurnContext.fingerprint` | `AiTurnContext.fingerprint` | yes | Required for staleness/provenance checks. |
| `summary_fingerprint` | stable fingerprint of summary payload | stable fingerprint of summary payload | yes | Record fingerprint, not raw summary text, in logs/provenance. |

## Red Lines

Absolutely not allowed in generated summaries:

- Raw canonical state.
- Raw provider envelope.
- Raw context dump.
- Source index.
- Relation spine.
- Typed relation groups.
- Coverage, typed coverage, owner coverage.
- `secret_state_refs`.
- `private_notes`.
- Hidden clues.
- Keeper snapshot to player.
- Other investigator private info unless already shared or public.
- Raw model output.
- Raw chain-of-thought.
- Draft executable payload as summary text.
- Unreviewed AI output as a future summary source, unless separately approved.
- Any prompt path that turns a visible summary into direct execution,
  approval, enqueue, table-loop, resume, scheduler, or autonomous behavior.

## First Runtime Integration Candidate

The first candidate should be conservative and tests-first:

- Add an `AiVisibleSummary` dataclass or explicit dict contract.
- Add an `AiVisibleSummaryBuilder`.
- Add a `VisibleSummaryPolicy` for role-specific allowlists, caps, and
  forbidden markers.
- Keep the builder outside the provider adapter.
- Consume only already role-scoped `AiTurnContext`.
- Attach only to the developer/manual local dry-run path behind explicit opt-in.
- Keep the feature off by default.
- Log summary fingerprint and length, source scope, and field counts only.
- Do not persist raw summary text.
- Do not alter canonical state.
- Do not alter projection schema.
- Do not alter DB schema.
- Do not enable production `agent=local`.

This means the first implementation can be done without DB migration and without
projection schema changes. Existing role-scoped context is enough for a minimal
contract test, but quality will depend on how carefully the summary builder
chooses whitelisted fields.

## Why Not Directly Use Shim Summary Files Forever

Shim summary files are useful for experiments, but they are not a durable
runtime boundary:

- They prove model quality before runtime integration.
- They can drift from the current `state_version`.
- They have no automatic `context_fingerprint` freshness guarantee.
- They rely on human discipline rather than a repeatable builder policy.
- They do not prove that future summaries can be generated from role-scoped
  context safely.

A runtime builder can later bind summaries to `state_version` and
`context_fingerprint`, enforce role/actor matching, and make stale summaries
rejectable before provider calls.

## Required Tests Before Implementation

Tests that should exist before implementation:

- Builder is off by default.
- Existing compact prompt remains unchanged when the opt-in flag is off.
- Keeper summary is generated from Keeper context only.
- Player summary is generated from player-visible context only.
- Player summary excludes `keeper_operator_turn_snapshot`, source index,
  relation spine, coverage fields, `private_notes`, `secret_state_refs`, and
  `AI_PLAYER_SECRET_MARKER`.
- Player summary actor id must match.
- Summary length and list caps are enforced.
- Summary fingerprint is stable.
- Logs include summary fingerprint and length, not raw summary text.
- Dry-run remains no draft/no mutation.
- Validation reject remains no draft/no mutation.
- Production HTTP local provider remains disabled.
- Rollback/checkpoint does not reuse stale summaries.
- State version mismatch rejects summary use.
- Context fingerprint mismatch rejects summary use.
- Existing secret isolation tests still pass.

## Staleness and Provenance

Visible summaries must be freshness-bound:

- The summary should bind to `state_version`.
- The summary should bind to `context_fingerprint`.
- If `state_version` changes, the summary is stale.
- If `context_fingerprint` changes, the summary is stale.
- Future AI provenance may record `summary_fingerprint`, summary length, and
  source scope.
- Future AI provenance should not record raw summary text by default.
- A stale summary must never make an AI draft approvable without the existing
  review gate and stale provenance checks.

## Recommended Phase Plan

Phase 12A: docs/readiness only.

Phase 12B: tests-first `AiVisibleSummary` contract, no model call.

Phase 12C: builder from existing role-scoped `AiTurnContext`, no shim
integration.

Phase 12D: dev-only manual local dry-run opt-in, still no production provider.

Phase 12E: compare compact vs generated summary vs human summary.

Phase 12F: only then consider API/UI exposure, still review-gated.

## Decision

The project is ready for the next step only as a tests-first
`AiVisibleSummary` contract. It is not ready for direct provider-envelope or
production route integration.

The recommended next implementation should define the data contract,
fingerprint/staleness policy, role-specific red lines, and tests before any
model call or runtime wiring.
