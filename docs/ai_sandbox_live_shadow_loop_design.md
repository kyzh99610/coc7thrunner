# AI Sandbox Dev-Only Live Shadow Loop Design

## Scope

This is a docs-only design document, not an implementation.

The goal is a future dev-only live dry-run shadow loop. It is not production UI,
not production local provider enablement, not a production API route, not an
Electron route, and not an autonomous campaign runner.

The future loop must preserve the current shadow preview boundary:

- no canonical mutation
- no auto approve
- no table-loop
- no scheduler or background loop
- no canonical actor creation
- no DraftAction or ReviewedAction creation
- no review queue enqueue
- no approve path
- no model/shim process manager
- artifacts only under `build-artifacts/`

This design exists to prevent the fake loop from accidentally becoming a live
autonomous runner.

## Goal

The future prototype should accept an existing session, one Keeper actor, 1-4
players, a localhost base URL, and `max_rounds=2` initially.

For each round and actor, the loop should:

- generate a role-scoped visible summary
- add a clearly separated synthetic memory digest
- call a localhost manual dry-run path
- collect a sanitized proposal
- run safety scans
- append synthetic memory only

The loop ends on max rounds or the first safety stop. DB pre/post state must be
unchanged. Outputs remain JSON, Markdown, HTML, run-summary, and smoke artifacts
under `build-artifacts/`. The loop must not enqueue review, approve, table-loop,
or mutate canonical state.

## Non-Goals

- production provider enablement
- production UI/API route
- Electron route
- scheduler/background loop
- table-loop integration
- canonical state mutation
- DraftAction/ReviewedAction creation
- review queue enqueue
- approve/auto approve
- combat/SAN/check resolution
- scenario import
- canonical investigator creation
- model/shim process manager
- cloud provider support

## Mapping From Fake Ports to Live Dev-Only Pieces

| Fake port | Future live dev-only implementation | Boundary |
| --------- | ----------------------------------- | -------- |
| context loader | Read existing session/context through a read-only context adapter. | No mutation methods; no raw canonical state in logs or artifacts. |
| visible summary port | Use `AiVisibleSummaryBuilder` or `local_visible_summary_export`, extended by adapter to include a synthetic memory digest. | Role-scoped output only; player summaries exclude Keeper-only and other actor-private synthetic memory. |
| dry-run client | Call the manual localhost dry-run path through an adapter or subprocess wrapper with `dry_run_only`. | localhost only; no enqueue, approve, table-loop, or production provider path. |
| collector | Reuse `AiSandboxDryRunCollector` to collect sanitized dry-run output. | No raw provider output; safety-stop on validation or marker failure. |
| synthetic memory store | In-memory store for this dev-only loop. | Synthetic memory never becomes canonical timeline or session history. |
| read model builder | Build a shadow read model from sanitized actor steps and synthetic memory. | Report wording remains not authoritative and review-required. |
| artifact writer | Reuse `AiSandboxShadowLoopArtifactRenderer`. | Writes only under `build-artifacts/`; scans before full writes. |
| safety scanner | Reuse forbidden marker vocabulary from existing artifact and smoke helpers. | Stop on raw/secret/provider/direct mutation or misleading production/autonomous wording. |
| DB state probe | Read-only snapshot adapter for version, counts, and optional fingerprint. | No mutation method; compare pre/post and stop on change. |

CLI subprocess calls may be acceptable for the first dev-only prototype around
`local_visible_summary_export` and the manual dry-run CLI. Longer-term code
should prefer application ports so tests remain fake-only and dependency
boundaries stay explicit.

## Live Request Shape

Future request fields:

- `db_url`
- `session_id`
- `scenario_title`
- `scene_label`
- `base_state_version`
- `keeper_actor_id`
- `player_actor_ids`
- `max_rounds`, initially fixed or capped at `2`
- localhost `base_url`
- `timeout_seconds`
- `output_dir`
- `shadow_preview_ack`
- `drift_warning_ack`
- `allow_localhost_provider`
- `dry_run_only`
- `no_auto_approve`
- `no_table_loop`
- `no_review_enqueue`
- `metadata`

Policy:

- require localhost base URL
- require `--allow-localhost-provider`
- require `--shadow-preview-ack`
- require `--drift-warning-ack`
- reject `max_rounds > 2` for the first live prototype
- require DB pre-check before the first actor call
- require DB post-check after every round or at the end
- stop if DB changed
- require existing Keeper and player actors
- reject cloud or public endpoints

## Per-Round Algorithm

```text
1. Validate request.
2. DB pre-check: version, counts, fingerprint.
3. Build shadow plan from base_state_version.
4. For each round 1..max_rounds:
   a. Build synthetic memory digest from prior shadow entries.
   b. For each actor in Keeper-first stable order:
      i. Load role-scoped context read-only.
      ii. Build visible summary with canonical context + synthetic memory digest.
      iii. Verify summary freshness.
      iv. Call local dry-run client with localhost base URL and timeout.
      v. Collect sanitized dry-run result.
      vi. Scan output.
      vii. Convert sanitized result to synthetic memory entry.
      viii. Append synthetic memory only.
      ix. Stop immediately on unsafe/error.
   c. Run repeated action heuristic.
   d. Run combat/SAN/check detector.
   e. Optionally DB post-check after each round.
5. DB final post-check.
6. Build read model and artifacts.
7. Print summary and artifact paths.
```

Invariants:

- no canonical mutation
- no DraftAction/ReviewedAction
- no review queue
- no approve
- no auto approve
- no table-loop
- no raw provider output

## Synthetic Memory Digest Design

The synthetic memory digest is small, explicit, and separate from canonical
timeline data. It is marked as shadow, synthetic, and not-authoritative.

Rules:

- Keeper can see all synthetic memory.
- Players can see public synthetic memory and their own actor-private memory.
- Actor-private memory is scoped by `actor_id`.
- Each entry has an entry fingerprint.
- Each digest has a synthetic memory fingerprint.
- Each entry carries drift risk metadata.
- Memory has an entry and character budget.
- Raw provider output is never stored.

## Visible Summary With Synthetic Memory

The base canonical context remains read-only. Every summary binds to
`state_version` and `context_fingerprint`.

The synthetic memory digest is included separately as a shadow section, not as
canonical history. Player summaries exclude Keeper-only synthetic memory and
other actor-private entries. If summary state version, context fingerprint, or
synthetic memory fingerprint mismatches expectations, stop as
`visible_summary_stale`.

No raw context dump is allowed in logs, artifacts, or provider prompts.

## Dry-Run Client Design

- Use localhost-only base URL.
- Require `allow_localhost_provider`.
- Use a per-actor timeout.
- Do not retry initially.
- Use no network except localhost.
- Send no enqueue, approve, auto approve, table-loop, or authoritative flags.
- Sanitize output before the collector consumes it.
- Never persist raw provider output.
- Map provider failures to `provider_error`.
- Map local timeout to `timeout`.

## DB Pre/Post Probe Design

The DB probe is read-only and has no mutation method.

It captures:

- `state_version`
- `draft_count`
- `reviewed_count`
- `authoritative_count`
- optional fingerprint

Run a DB pre-check before the first actor call. Run a DB post-check after each
round or at final completion. If post-state differs from pre-state, stop
`db_mutation_detected` and write only a safe failure artifact. The probe must
not call review, approve, table-loop, or mutation services.

## Stop Policy

| Stop reason | Meaning |
| ----------- | ------- |
| `max_rounds_reached` | The loop reached the explicit live prototype round cap. |
| `manual_review_required` | A generated proposal requires human review before real progression. |
| `safety_stop` | Safety scanner found unsafe output or boundary confusion. |
| `provider_error` | Local dry-run provider returned an error or unusable response. |
| `timeout` | A visible-summary or provider call exceeded the configured timeout. |
| `validation_rejected` | Structured dry-run output or collected proposal failed validation. |
| `visible_summary_stale` | Visible summary state/version/context no longer matches the base state. |
| `state_version_mismatch` | DB/context state version differs from `base_state_version`. |
| `actor_missing` | Keeper or player actor is absent from the session/context. |
| `repeated_action_loop` | Deterministic repetition heuristic found low-information repetition. |
| `secret_boundary_violation` | Output would expose Keeper-only or private data to the wrong actor. |
| `combat_or_san_required` | The proposal implies deterministic combat, SAN, dice, chase, or check resolution. |
| `shadow_memory_budget_exhausted` | Synthetic memory exceeded entry or character budget. |
| `drift_warning_not_acknowledged` | The required drift warning acknowledgement is absent. |
| `db_mutation_detected` | DB post-state differs from pre-state. |
| `human_pause` | Human operator paused the dev-only prototype. |

Any stop must prevent later actor calls.

## Repeated Action Heuristic

The first live design should use a deterministic text/fingerprint heuristic:

- compare the same actor across the last 2 rounds
- normalize `action_label` and summary
- treat repeated low-information actions as `repeated_action_loop`
- do not use LLM judgment
- include compared fingerprints in sanitized metadata only

## Combat/SAN/Check Detector

The detector is a deterministic token scanner. Stop on tokens that imply rule
resolution:

- attack
- damage
- combat
- chase
- SAN
- sanity
- dice
- roll
- skill check
- 攻击
- 伤害
- 战斗
- 追逐
- 理智
- 掷骰
- 检定

The live loop must not resolve combat, SAN, dice, chase, or skill checks. It
must stop as `combat_or_san_required` and require human review.

## Artifact Outputs

Future outputs:

- `live-shadow-loop-read-model.json`
- `live-shadow-loop-preview.md`
- `live-shadow-loop-report.html`
- `live-shadow-loop-run-summary.md`
- `live-shadow-loop-smoke-placeholder.json`
- later visual smoke PNG/JSON

All outputs stay under `build-artifacts/` and must not be committed.

## Process Assumptions

- llama-server is already running.
- shim is already running.
- no process manager is added.
- no automatic start or stop is attempted.
- the loop probes only localhost endpoints.
- if the local endpoint is unavailable, stop before the first actor call.

This phase intentionally keeps process management as a non-goal.

## Logging

Log only:

- fingerprints
- counts
- statuses
- stop reasons
- artifact paths

Do not log:

- raw provider output
- raw context
- hidden clues in player logs
- unsafe text after a safety stop

If unsafe text is detected, redact it and record only marker counts or violation
codes.

## Testing Plan Before Implementation

Future implementation tests should cover:

- fake adapter over existing local visible summary export
- fake dry-run client
- fake collector
- DB pre/post same
- DB mutation detected
- provider timeout
- provider error
- visible summary stale
- actor missing
- safety marker
- repeated loop
- combat/SAN/check
- no later actor call after stop
- artifacts written
- no raw markers
- dependency boundary

## Recommended Implementation Sequence

1. Phase 15U: live shadow loop contracts extension / adapter interfaces.
2. Phase 15V: fake live-port loop service using adapters, no real DB/provider.
3. Phase 15W: dev-only live shadow loop CLI with `--dry-run-smoke-only`,
   `max_rounds=1` or `2`.
4. Phase 15X: local smoke with existing session and localhost shim.
5. Phase 15Y: HTML + visual smoke.
6. Only later: review-gated handoff design.

## Recommended Next Step

Next should be **Phase 15U: live shadow loop adapter contract**.

Still do not implement against a real model. First define adapter boundaries for
local visible summary export, manual dry-run client, collector, DB probe, and
artifact writer.
