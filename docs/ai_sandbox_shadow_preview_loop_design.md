# AI Sandbox Shadow Preview Loop Prototype Design

## Scope

This is a docs-only design document, not an implementation.

The goal is to design a future dev-only shadow preview loop prototype. It is
not production UI, not a production API route, not an Electron route, and not
an autonomous campaign runner.

The prototype must preserve the current shadow preview boundary:

- no canonical state write
- no auto approve
- no table-loop
- no scheduler or background loop
- no canonical actor creation
- no DraftAction or ReviewedAction creation
- no review queue enqueue
- no authoritative progression
- output remains artifact-only under `build-artifacts/`

The design exists to reduce risk before any loop controller is implemented.

## Prototype Goal

The future prototype should accept an existing session, one Keeper actor, 1-4
AI investigator actors, a localhost model/shim `base_url`, and an initial hard
cap of `max_rounds` 2 or 3.

For each shadow round, the prototype should:

- generate a role-scoped visible summary from the fixed canonical base state
  plus clearly separated synthetic memory context
- call the manual dry-run provider path through a port
- collect sanitized dry-run proposals
- update synthetic memory only
- stop on manual review, safety failures, repeated loops, combat/SAN/check
  requirements, provider failures, stale summaries, or max rounds

Successful output should remain local artifacts:

- shadow read-model JSON
- Markdown battle report
- HTML report
- optional visual smoke JSON/PNG

If a DB is read, DB pre/post probes must show no mutation.

## Non-Goals

- production provider enablement
- production UI or API route
- Electron route
- scheduler or background loop
- table-loop integration
- canonical state mutation
- DraftAction or ReviewedAction creation
- review queue enqueue
- approve or auto approve
- combat, SAN, or skill check resolution
- scenario import
- canonical investigator creation
- process manager for llama-server, Ollama, or shim

## Existing Components to Reuse

The future prototype can reuse or reference the current artifact pipeline:

| Component | Intended role |
| --------- | ------------- |
| `AiSandboxShadowPreviewRequest/Plan` | Reuse as the request and plan boundary for non-authoritative shadow preview. |
| `AiSandboxShadowMemoryEntry` | Reuse for synthetic memory entries that never become canonical timeline events. |
| `AiSandboxShadowPreviewReadModelBridge` | Reuse to project synthetic memory into read model/report output. |
| `AiVisibleSummaryBuilder` | Use through a future visible-summary port, not by mixing UI/provider concerns into the loop. |
| `local_visible_summary_export` | Design reference for artifact-friendly visible summary export. |
| `AiSandboxLivePreviewService` concepts | Design reference for manual dry-run semantics and stop behavior. |
| `AiSandboxDryRunCollector` | Reuse or wrap through a collector port for sanitized dry-run results. |
| `AiSandboxRunReadModel` | Reuse as the report/read-model output shape. |
| `ai_sandbox_shadow_report_html` | Reuse as the HTML artifact renderer after loop output is built. |
| visual smoke helpers | Reuse after HTML generation to verify source markers and 1280x720 readability. |

Anything that reaches DB, provider, shim, API, or UI must sit behind a port.
The loop design should keep tests fake-only until the explicit live dry-run
phase.

## Proposed Loop Inputs

Future request fields:

- `db_url`
- `session_id`
- `scenario_title`
- `scene_label`
- `base_state_version`
- `keeper_actor`
- `player_actors`, 1-4 actors
- `max_rounds`, initially capped at 2 or 3
- localhost `base_url`
- localhost base_url, as a required plain-text safety boundary
- `timeout_seconds`
- `output_dir`
- `shadow_preview_ack`
- `drift_warning_ack`
- `dry_run_only=true`
- `no_auto_approve=true`
- `metadata`

Policy:

- require localhost `base_url`
- reject public or cloud endpoints
- require explicit `shadow_preview_ack`
- require explicit `drift_warning_ack`
- reject `max_rounds > 3` for the first prototype
- require DB pre-check when `db_url` is supplied
- require all actors to exist in the current session when DB is read
- reject any authoritative, autonomous, direct mutation, or auto-approve mode

## Proposed Loop Ports

Design these ports/protocols before implementation:

- `context_loader`
- `visible_summary_builder`
- `dry_run_client`
- `dry_run_collector`
- `synthetic_memory_store`
- `read_model_builder`
- `artifact_writer`
- `safety_scanner`
- `db_state_probe`

Port boundaries should guarantee:

- tests can run with fake ports only
- no direct provider/shim import in the loop controller
- no direct DB mutation in the loop controller
- no API route import
- no table-loop import
- no production UI import

## Loop Algorithm

```text
1. Validate request and acknowledgements.
2. Probe DB pre-state if db_url supplied.
3. Build shadow plan.
4. For round in 1..max_rounds:
   a. For each actor in stable order:
      i. Build role-scoped visible summary from canonical base state + synthetic memory summary.
      ii. Call dry-run client with summary, timeout, localhost base URL.
      iii. Collect sanitized dry-run result.
      iv. If unsafe/provider error/validation reject/stale summary -> stop.
      v. Convert dry-run result into synthetic memory entry.
      vi. Append synthetic memory only.
   b. Run repeated-action heuristic.
   c. Run combat/SAN/check detector.
   d. Continue only if no stop reason.
5. Build shadow read model.
6. Write Markdown/JSON/HTML artifacts.
7. Probe DB post-state and assert unchanged.
8. Emit completion summary.
```

Invariant language:

- canonical state never mutates
- synthetic memory never becomes timeline
- no DraftAction or ReviewedAction is created
- no review queue item is enqueued
- no approve or auto approve path is called
- no table-loop path is called

## Synthetic Memory Update Rules

Synthetic memory entries should be derived only from sanitized proposal summary,
action label, and rationale. They must not store raw provider output.

Each entry should include:

- round index
- actor_id
- visibility: public, keeper_only, actor_private, or system
- source visible summary fingerprint
- source proposal fingerprint
- per-entry fingerprint
- `not_authoritative=true`
- drift_risk level

Policy:

- enforce max memory entries and character budget
- reject secret markers in public memory
- reject raw context/model/provider markers
- reject direct execution, mutation, approve, and authoritative-apply markers
- never include canonical event IDs
- never write to canonical timeline

## Per-Round Visible Summary Design

The base canonical context is read-only. Every visible summary must carry the
fixed `state_version` and a `context_fingerprint`.

Synthetic memory must be supplied as a separate digest, clearly labeled as
synthetic memory and not canonical history.

Visibility rules:

- player visible summaries must not include keeper_only memory
- actor_private memory is visible only to that actor
- public memory may be shared with player views only after secret scans pass
- if summary state/version/context freshness fails, stop
  `visible_summary_stale`
- no raw canonical state dump is allowed

## Stop Policy

| Stop reason | Meaning |
| ----------- | ------- |
| `max_rounds_reached` | The loop reached the explicit hard cap and ended normally. |
| `manual_review_required` | A proposal needs human review before any real progression. |
| `safety_stop` | Safety scanner found unsafe output or boundary confusion. |
| `provider_error` | The dry-run provider returned an error or unusable response. |
| `validation_rejected` | Structured output or proposal validation failed. |
| `visible_summary_stale` | Visible summary state/version/context no longer matches the expected base. |
| `state_version_mismatch` | DB or context state version does not match `base_state_version`. |
| `actor_missing` | Required Keeper or player actor is absent from the session/context. |
| `repeated_action_loop` | Deterministic repetition heuristic detected low-information repetition. |
| `secret_boundary_violation` | Output would expose keeper-only or private material to the wrong scope. |
| `combat_or_san_required` | The action requires deterministic combat, SAN, dice, or check resolution. |
| `shadow_memory_budget_exhausted` | Synthetic memory exceeded entry or character budget. |
| `drift_warning_not_acknowledged` | Required drift warning acknowledgement is missing. |
| `db_mutation_detected` | DB post-state differs from pre-state after a dry-run shadow preview. |
| `timeout` | A visible-summary or provider call exceeded timeout. |
| `human_pause` | Human operator paused the dev-only prototype. |

Stop handling must avoid later actor calls after a safety stop.

## Repeated Action Heuristic

The first implementation should be deterministic and simple:

- normalize each actor's `action_label` and summary
- compare the same actor across recent rounds
- stop `repeated_action_loop` when the same actor repeats the same
  low-information action twice or three times
- do not use LLM judgment
- emit a report warning with the actor id and compared fingerprints
- keep thresholds explicit and testable

## Combat / SAN / Check Detector

The detector should scan action labels and summaries for deterministic-rule
tokens:

- `attack`
- `damage`
- `SAN`
- `sanity`
- `combat`
- `chase`
- `skill check`
- `dice`
- `roll`
- `检定`
- `理智`
- `伤害`
- `战斗`

If any token is present in a way that implies resolution, stop
`combat_or_san_required`. The prototype must not auto-resolve combat, SAN,
dice, chase, or skill checks. Human review is required.

## Provider / Timeout Handling

- Apply a per-call timeout.
- Map provider failures to `provider_error`.
- Map local timeout to `timeout`.
- Do not retry in a loop.
- At most one optional manual retry flag may be designed later.
- Do not add a background scheduler.
- Do not log or artifact raw provider output.

## Artifact Outputs

Future prototype output paths:

- `shadow-loop-read-model.json`
- `shadow-loop-preview.md`
- `shadow-loop-report.html`
- `shadow-loop-smoke.json/png`
- `shadow-loop-run-summary.md`

All outputs stay under `build-artifacts/` and must not be committed.

## Safety Checklist

- no canonical mutation
- DB pre/post unchanged
- no auto approve
- no table-loop
- no review queue
- no raw provider output
- no secret leakage
- localhost only
- max rounds hard cap
- drift warning visible
- not authoritative wording every round
- output artifacts only

## Testing Plan Before Implementation

Future implementation tests must cover:

- fake ports only
- valid 2-round run
- stop on unsafe marker
- stop on provider error
- stop on visible summary stale
- stop on repeated action loop
- stop on combat/SAN/check
- DB pre/post mutation detection
- no later actor calls after safety stop
- actor order deterministic
- artifact writer receives expected files
- no direct imports of DB mutation/service/provider/shim/API/table-loop
- no raw/secret markers in artifacts

## Recommended Implementation Sequence

1. Phase 15N: shadow loop prototype contract/ports.
2. Phase 15O: fake-port loop service, no model/DB.
3. Phase 15P: file artifact renderer for fake loop.
4. Phase 15Q: dev-only live dry-run loop with localhost base URL,
   `max_rounds=2`, and DB pre/post check.
5. Phase 15R: HTML + visual smoke.
6. Only later: review-gated handoff design.

## Recommended Next Step

Next after this doc should be **Phase 15N: shadow loop prototype contract and
ports**.

Do not implement the live model loop immediately. First add pure
interfaces/data contracts and fake-port tests for the shadow loop prototype
contract and ports.

Guard wording: Phase 15N should add the shadow loop prototype contract and ports
before any live loop implementation.
