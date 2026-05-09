# AI Sandbox Scenario Runner Design

## Scope

This is a design document, not an implementation. It describes a future
developer-only AI sandbox scenario runner that can coordinate AI Keeper and AI
Player dry-run proposals into a readable observer report.

The first usable runner stage should produce dry-run proposals, sandbox read
models, battle reports, and local artifacts only. It must not write canonical
state, automatically approve proposals, enqueue review, enter production API/UI,
or become a complete autonomous campaign engine.

The runner is a bridge from the current single-round sandbox preview toward a
future "cyber-cricket" observation workflow. It is not a production table-loop
replacement and is not an authoritative Call of Cthulhu session runner.

## Current Building Blocks

| component | current responsibility | boundary |
| --------- | ---------------------- | -------- |
| `AiVisibleSummary` | Role-scoped visible-summary contract with `state_version`, `context_fingerprint`, `summary_fingerprint`, caps, and forbidden-marker policy. | No model call, no provider path, no DB writes. |
| `AiVisibleSummaryBuilder` | Builds validated summaries from already role-scoped context-like input. | Does not read raw canonical state directly and does not call providers. |
| `local_visible_summary_export` | Dev-only CLI that builds `AiTurnContext`, generates `AiVisibleSummary`, and writes shim-compatible JSON. | Reads DB through existing service setup, prints metadata only, does not mutate state. |
| dev-only shim | Localhost-only manual provider shim with visible-summary file/inline support. | Developer tool only; production `agent=local` remains disabled. |
| `local_provider_smoke` | Manual local provider dry-run CLI. | Dry-run only unless separately invoked in review mode elsewhere; Phase 13 usage does not enqueue. |
| `AiSandboxDryRunCollector` | Converts sanitized dry-run result dictionaries into sandbox turn records. | No DB, provider, shim, API, or table-loop imports. |
| `AiSandboxRunReadModel` | Read-only run/round/turn/battle-report model. | Redacts dangerous text and never represents proposals as authoritative. |
| `ai_sandbox_preview` | File-based preview from existing sanitized dry-run JSON files. | Does not call model or DB. |
| `ai_sandbox_live_preview` | Dev-only wrapper for generated summary export, manual dry-run, collector, and battle report. | Requires an already-running localhost base URL; does not start llama.cpp, Ollama, or shim. |
| `ai_sandbox_report_html` | Renders sanitized read-model JSON as standalone local HTML. | Artifact-only, not production UI/Electron route. |
| `visual_smoke_sandbox_report` | Local screenshot/source smoke for HTML artifacts. | Does not start backend, model, shim, provider, API, or table-loop. |

The existing supervised table-loop service has useful concepts: phase traces,
stop reasons, stale-context checks, pending-review blockers, resume
preconditions, and fixed phase limits. It cannot be directly reused as the
sandbox runner because it is designed around draft/review creation and, in test
mode, human-review approval paths. A no-mutation sandbox runner must stay
outside that service until a review-gated integration is explicitly designed.

## Target User Flow Eventually

Long-term, the local app may support this experience:

```text
打开 exe
选择 AI Sandbox
选择团本
选择 AI 调查员数量 1-4
选择 local model / profile
点击 Start Sandbox Preview
看到 Round 1 战报
继续下一轮 / 暂停 / 导出 / 回放
```

This flow is a product direction, not the current implementation target. Early
phases should stay developer-only and artifact-first until the safety model is
proven.

## Runner Modes

### `read_model_only`

This mode reads existing sanitized dry-run JSON files and renders a sandbox read
model or battle report. It does not call models, read DB, enqueue review,
approve, or write canonical state.

### `single_round_live_preview`

This is the closest existing capability from Phases 13D and 13E. It exports
generated visible summaries, calls an already-running localhost shim through the
manual dry-run path, collects dry-run outputs, and renders battle reports. It
does not write canonical state and should stop at `manual_review_required`.

### `multi_round_shadow_preview`

This future mode would run multiple dry-run rounds without canonical state
mutation. Because the real world state does not advance, it must be explicitly
called a shadow preview. It can use synthetic round memory only as an observer
artifact, not as truth.

This mode is useful for brainstorming, model comparison, and "cyber-cricket"
observation. It is not suitable for formal campaign progression.

### `review_gated_sandbox`

This mode would move closer to real play by putting each AI proposal behind the
existing review gate. Human approval would be required before canonical state
advances and before the next context is built from the updated projection.

This is the safest path toward real semi-automated play.

### `autonomous_authoritative`

This mode is a non-goal and is not allowed for now. The system must not run a
multi-round autonomous authoritative campaign that directly applies LLM outputs
to canonical state.

## Multi-Round Problem

If the runner does not write canonical state, a multi-round sandbox faces
structural limits:

- World state does not advance.
- AI actors may repeat actions because the canonical projection is unchanged.
- Clues, statuses, HP/MP/SAN, inventory, and locations do not actually change.
- Combat, SAN loss, skill checks, and fail-forward clue delivery cannot be
  authoritatively resolved.
- Synthetic memory can drift from canonical state.
- Generated reports can look like play, but they are only shadow preview.

Therefore, the first multi-round sandbox should explicitly use
`multi_round_shadow_preview` terminology. It should show drift warnings,
synthetic-memory provenance, and a hard round cap. It must not be described as a
true campaign runner.

Real progression requires review-gated mutation. The handoff point is:
proposal -> validation -> human review -> approved authoritative path -> rebuilt
projection -> next role-scoped context.

## Proposed Phase Plan

### Phase 14B: sandbox runner contract

- Add dataclasses only.
- Define `AiSandboxRunRequest`.
- Define `AiSandboxRunPlan`.
- Define `AiSandboxRunnerMode`.
- Define `AiSandboxRoundPlan`.
- Define `AiSandboxActorPlan`.
- Add tests for modes, stop policy, caps, and no dependency on DB/model/provider.
- No model call.
- No DB write.

### Phase 14C: single-round live preview service

- Wrap the existing Phase 13D CLI logic into an application service.
- Still dev-only.
- Still no DB mutation.
- Still no production route.
- Preserve `manual_review_required` as the normal stop reason.

### Phase 14D: scenario/actor selection design

- Design how to choose 1-4 AI investigators.
- Define actor profiles, display names, role order, and model/profile selection.
- Do not auto-create investigators yet.
- Keep KP-only and player-visible background separation explicit.

### Phase 14E: shadow multi-round prototype

- Add synthetic round memory only.
- Add explicit drift warnings.
- Add max round cap.
- Add repeated action loop detection.
- Keep all turns dry-run and not authoritative.
- Do not mutate canonical state.

### Phase 14F: review-gated progression

- Only after human review/approve.
- Advance state via the existing authoritative path.
- Rebuild projection and role-scoped context after each approved turn.
- Preserve stale guard and rollback/checkpoint semantics.

## Stop Policy

Future sandbox runner stop reasons should include:

- `manual_review_required`
- `safety_stop`
- `provider_error`
- `validation_rejected`
- `visible_summary_stale`
- `state_version_mismatch`
- `actor_missing`
- `max_rounds_reached`
- `repeated_action_loop`
- `secret_boundary_violation`
- `combat_or_san_required`
- `human_pause`
- `scenario_complete_candidate`

`manual_review_required` should be the default successful stop for
single-round live preview. `max_rounds_reached` should be the default successful
stop for bounded shadow preview. Any secret boundary, direct execution marker,
raw output marker, or mutation claim should become `safety_stop`.

## Safety Boundaries

The runner must preserve these rules:

- All model outputs remain proposals.
- All proposals are parsed and validated.
- No direct canonical mutation.
- No auto approve.
- Machine-readable boundary phrase: no auto approve; no direct canonical mutation.
- No hidden clue to player.
- No raw prompt, raw model output, raw provider envelope, or raw context dump in
  reports.
- All generated summaries bind to `state_version` and `context_fingerprint`.
- Visible-summary stale checks must reject mismatches before model use.
- `summary_fingerprint` and `proposal_fingerprint` may appear in metadata; raw
  summary text should not appear in default logs.
- Hard max round cap.
- No retry storm.
- No scheduler/autonomous loop.
- Production local provider remains disabled.

## Battle Report Model

Future battle reports should include:

- Round index.
- Turn order.
- Keeper proposed adjudication.
- Player proposed intents.
- Validation status and provenance.
- `context_fingerprint`.
- `visible_summary_fingerprint`.
- `proposal_fingerprint`.
- Safety flags.
- Stop reason.
- Not-authoritative status.
- Export paths.

The wording should continue to say "dry-run", "waiting human review", and "not
authoritative" until an explicit review-gated mode changes that behavior.

## Scenario / AI Investigator Creation Gap

The current sandbox preview does not solve scenario or AI investigator creation.
Future work must design:

- Scenario pack format.
- Scenario setup and current-scene initialization.
- Investigator generator.
- Occupations, skills, bonds, injuries, and background hooks.
- Player-visible versus KP-only background fields.
- Stable actor IDs.
- Party composition for 1-4 AI investigators.
- Secret isolation between investigators.
- How generated investigators condition behavior without leaking KP-only truth.

AI investigator creation must not place KP-only secrets into player profiles.
Private investigator information must stay scoped to that investigator unless it
is explicitly shared or public.

## What Should Not Happen Next

Do not immediately implement:

- Production UI integration.
- Automatic canonical state mutation.
- Multi-round autonomous authoritative runner.
- Combat/SAN automation.
- Scenario import system rewrite.
- Big React migration.
- Production `agent=local` enablement.
- Provider-envelope runtime wiring for sandbox runner.
- Scheduler/autonomous loop.

## Recommended Next Implementation

The next implementation should be **Phase 14B: sandbox runner contract**.

That phase should add only dataclasses and tests for the runner request/plan,
actor plan, round plan, mode enum, stop-policy vocabulary, and dependency
boundaries. It should not call a model, write DB state, enqueue review, approve,
table-loop, or expose a production route.

Do not jump directly to a multi-round live runner. The contract needs to make
`read_model_only`, `single_round_live_preview`, `multi_round_shadow_preview`,
`review_gated_sandbox`, and forbidden `autonomous_authoritative` distinct before
any orchestration code is added.
