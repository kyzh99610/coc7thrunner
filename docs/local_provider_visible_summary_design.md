# Local Provider Visible Summary Opt-In Design

## Scope

This is a design document, not an implementation plan already in progress. The
goal is to design a future developer-only opt-in path that can provide a small,
role-scoped visible summary to localhost local-model dry-run smoke tests.

The feature would exist to improve manual local provider proposal quality while
preserving the current safety chain:

- Production provider agents remain disabled.
- Production `agent=local` remains disabled.
- AI output still requires adapter parsing, validator policy checks, and human
  review before any authoritative state change.
- Manual local smoke remains dry-run-only unless a separate reviewed feature is
  explicitly built later.
- The shim remains a developer-only localhost compatibility helper, not a
  gameplay endpoint.

## Non-Goals

- No raw canonical state in prompt.
- No raw context dump.
- No hidden clue leak.
- No KP-only data to player.
- No production `agent=local`.
- No enqueue, approve, table-loop, resume, scheduler, or autonomous loop.
- No validator loosening.
- No provider envelope or secret-boundary loosening.
- No DB schema migration.
- No projection schema change in the first experiment.
- No attempt to make local-model output authoritative.

## Current Problem

The current shim upstream prompt intentionally sends compact metadata and
context shape instead of raw context values:

- role
- actor id
- state version
- context fingerprint
- allowed proposal kinds
- sanitized context shape metadata
- safety rules

That design has been useful. Both `qwen3:14b` through Ollama and
`Qwen3.6-35B-A3B-Q4_K_M` through llama.cpp can produce stable minimal proposal
JSON under this contract. The downside is quality ceiling: because the model
does not see scene facts, it tends to produce safe but generic review/checking
proposals rather than concrete Call of Cthulhu table help.

The next quality step is therefore not just a larger model. It is a carefully
designed visible-summary opt-in layer that can provide a short, role-scoped
summary without exposing raw state or hidden information.

## Existing Safe Context Boundaries

Current context and provider-envelope code already define useful boundaries:

- Keeper context can include current scene metadata, participant summaries,
  visible draft summaries, keeper workflow summary, pending review summary, and
  a keeper operator snapshot/digest.
- Player context can include current scene metadata, participant summaries,
  the actor's own character state, recent visible timeline, and visible draft
  summaries.
- The provider envelope reduces context to sanitized compact fields, caps long
  text, and exposes only role, actor, state version, context fingerprint,
  allowed proposal kinds, sanitized context, and safety rules.
- Player output validation rejects keeper-only or secret-looking markers such as
  `keeper_operator_turn_snapshot`, `source_index`, `relation`,
  `typed_relation_group`, `coverage`, `typed_coverage_group`,
  `owner_coverage`, `secret_state_refs`, `private_notes`,
  `AI_PLAYER_SECRET_MARKER`, `raw_context`, raw model output, and raw provider
  envelope references.

These boundaries should be treated as the source of truth for any future visible
summary experiment.

## Proposed Opt-In Concept

A future implementation should be explicitly opt-in. Possible interfaces:

- `--include-visible-summary`
- `--visible-summary-mode role-scoped`
- shim-only `--visible-summary-file <path>`

This design recommends starting with `--visible-summary-file` before generating
summaries from runtime context.

A visible summary should be:

- small
- role-scoped
- generated from an existing safe projection/context or provided by a human in
  the first shim-only experiment
- explicitly whitelisted
- capped in length
- tagged with role, actor id, state version, and source scope
- logged by fingerprint and length, not by full text by default
- disabled unless explicitly enabled
- unavailable to production provider routes unless a later reviewed design
  explicitly enables it

## Role-Specific Summary Policy

### Keeper Visible Summary

Keeper visible summary may include:

- public current scene title or beat
- current objectives
- pending review count and broad draft types
- visible recent timeline summary
- keeper operator snapshot digest that is already keeper-only
- risk, recovery, or checkpoint digest

Keeper visible summary should still avoid raw secret dumps. If future keeper-only
dry-runs include keeper-only facts, they must be clearly labeled as keeper-only
and must never be reused for player prompts.

### Player Visible Summary

Player visible summary may include only:

- player-visible scene summary
- the investigator's own visible/public status
- public clues already visible to that investigator
- recent player-visible timeline
- available low-risk actions such as observe, ask, inspect, or move

Player visible summary must not include:

- `keeper_operator_turn_snapshot`
- `source_index`
- `relation`
- `typed_relation_group`
- `coverage`
- `typed_coverage_group`
- `owner_coverage`
- `secret_state_refs`
- `private_notes`
- `AI_PLAYER_SECRET_MARKER`
- raw relation/coverage spine
- hidden clues
- KP-only snapshot or operator digest
- other investigator private info unless already shared or public
- raw context
- raw model output
- raw provider envelope

## Suggested Data Shape

Keeper example:

```json
{
  "visible_summary_version": "v0",
  "role": "keeper",
  "actor_id": null,
  "state_version": 1,
  "summary_text": "短中文摘要，不超过 N 字。",
  "summary_fingerprint": "...",
  "source_scope": ["current_scene", "pending_review", "recent_visible_timeline"],
  "redaction_policy": "role_scoped_projection_only"
}
```

Player example:

```json
{
  "visible_summary_version": "v0",
  "role": "player",
  "actor_id": "investigator-1",
  "state_version": 1,
  "summary_text": "只包含该调查员可见信息。",
  "summary_fingerprint": "...",
  "source_scope": ["player_visible_scene", "player_visible_clues", "own_status"],
  "redaction_policy": "investigator_visible_projection_only"
}
```

## Prompt Placement

If implemented later, the visible summary should be added as a clearly labeled
optional section in the shim prompt. It should not replace the existing compact
metadata.

Prompt rules should remain:

- Return only minimal proposal JSON.
- Do not include markdown fences.
- Do not include chain-of-thought.
- Do not request direct execution, approval, mutation, table-loop, resume, or
  scheduler behavior.
- Do not cite hidden sources.
- Do not infer hidden truth from visible text.
- Keep Chinese-first output concise and human-review-friendly.

## Safety Gates

Future implementation must preserve:

- adapter still parses minimal proposal JSON
- validator still validates role, payload, source, and direct-execution policy
- dry-run remains no draft/no mutation
- enqueue remains review-only if ever enabled later
- stale guard remains unchanged
- stale approve blocker remains unchanged
- explicit stale override semantics remain unchanged
- player secret boundary tests are expanded before implementation
- provider failure remains sanitized and non-retry by default
- provenance records summary fingerprint and length, not raw summary text, if
  provenance recording is needed

## Proposed Tests Before Implementation

Before any code change that passes visible summary text to a model, add tests
for:

- Keeper visible summary appears only when the opt-in flag is set.
- Player visible summary excludes keeper snapshot, source spine, relation,
  coverage, `private_notes`, and `secret_state_refs`.
- Player summary cannot include `AI_PLAYER_SECRET_MARKER`.
- Summary length is capped.
- Summary file role must match requested AI role.
- Player summary file actor id must match requested player actor id.
- Prompt logs summary fingerprint and length, not raw full text.
- Dry-run with visible summary remains no draft/no mutation.
- Production HTTP provider remains disabled.
- Existing compact prompt path is unchanged when the flag is off.
- llama.cpp Qwen3.6 remains valid with summary opt-in.
- Validation reject remains no draft/no mutation.

## Experiment Plan

Phase A: docs and tests only.

Phase B: shim-only visible summary from a human-provided summary file.

Phase C: service-generated role-scoped visible summary from existing context
builder outputs or provider-envelope sanitized fields.

Phase D: compare `qwen3:14b` and llama.cpp Qwen3.6 with and without visible
summary.

Phase E: only then consider supervised endpoint integration, still disabled by
default and still review-gated.

## Recommended First Implementation

The safest first implementation is shim-only `--visible-summary-file`.

The summary file should be human-created or test-created. It should not be
generated from the DB or runtime service in the first experiment. This allows
local-model output quality to be tested before any runtime/projection surface is
changed.

The shim should require the file to be explicit and role-tagged:

- `visible_summary_version`
- `role`
- `actor_id`
- `state_version`
- `summary_text`
- `summary_fingerprint` or enough content to compute it
- `source_scope`
- `redaction_policy`

The shim should reject:

- role mismatch
- missing actor id for player summaries
- actor mismatch for player summaries
- over-length summary text
- non-localhost upstream URL
- summary text containing known player-forbidden markers

This first implementation should prove whether a visible summary materially
improves Keeper and Player proposal usefulness before connecting summary
generation to `AiTurnContextBuilder` or the provider envelope.
