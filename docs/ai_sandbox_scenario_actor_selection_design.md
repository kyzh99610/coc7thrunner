# AI Sandbox Scenario and Actor Selection Design

## Scope

This is a design document, not an implementation. It describes how a future AI
sandbox runner should select a scenario, prepare AI investigator plans, bind
actor and model profiles, and preserve visibility boundaries before any
single-round or multi-round preview is started.

The first stage should be an artifact and planning layer only. It should not
create canonical investigators, write DB state, call a model, start the shim,
enter production API/UI, run table-loop automation, or auto approve proposals.
The generated actors are not canonical actors until a separate review-gated
creation flow exists.

This design exists to keep the long-term "AI KP + AI PL cyber-cricket" path
safe. It should help the product move toward scenario and party selection
without smuggling KP-only truth into player profiles.

## Current Starting Point

The current sandbox stack can already work from an existing session and
manually supplied actor IDs:

- An existing session can be selected manually by `session_id`.
- Existing investigators can be passed manually to `ai_sandbox_live_preview`.
- `AiVisibleSummaryBuilder` can generate role-scoped visible summaries.
- `local_visible_summary_export` can export generated summaries for a selected
  Keeper or Player role.
- `AiSandboxLivePreviewService` can run one dry-run round through injected
  ports and stop at `manual_review_required`.
- `AiSandboxDryRunCollector` can turn sanitized dry-run outputs into read-model
  turns.
- `AiSandboxRunReadModel`, `ai_sandbox_preview`, `ai_sandbox_report_html`, and
  the visual smoke helper can produce battle report artifacts.

The missing pieces are scenario picker, scenario-pack metadata, AI investigator
generator, actor profile plan, party composition, and a safe preview of what
will become player-visible versus Keeper-only.

## Target Future UX

Long-term, the local app may support this flow:

```text
打开 exe
选择 AI Sandbox
选择团本 / scenario pack
选择调查员数量 1-4
选择 AI investigator archetypes or random
选择 local model profile
点击生成队伍
预览 AI 调查员
点击 Start Sandbox Preview
看到 Round 1 战报
继续 / 暂停 / 导出
```

This is a product direction, not the current implementation target. The next
implementation should still be contract-only and test-first.

## Scenario Selection Model

Future scenario selection should describe a scenario without requiring immediate
canonical session creation. A proposed `AiSandboxScenarioPlan` should be able to
carry:

- `scenario_id`
- `title`
- `language`
- `opening_scene_id`
- `recommended_player_count`
- `tone`
- `era`
- `location`
- `available_investigator_hooks`
- `public_premise`
- `kp_only_premise`
- `initial_visible_facts`
- `initial_hidden_facts`
- `safety_content_notes`
- `source_path`
- `scenario_pack_metadata`

The player-facing plan may include the public premise, public title, tone, era,
location, opening hook, and visible starting facts. The Keeper plan may include
the KP-only premise and hidden facts, but those fields must never be projected
into player actor plans or public battle reports.

The first version can select from an existing session rather than implement
scenario pack import. Future scenario pack design must separate public premise
from KP-only premise at the schema level before any model prompt can use it.

## AI Investigator Selection Model

Future AI investigator selection should produce an artifact plan first, not a
canonical character. A proposed `AiInvestigatorPlan` may include:

- `actor_id`
- `display_name`
- `occupation`
- `archetype`
- `public_background`
- `private_background`
- `motivation`
- `risk_tolerance`
- `investigation_style`
- `speaking_style`
- `skill_focus`
- `relationship_hooks`
- `model_profile`
- `visibility_scope`

Rules:

- Player-visible profile text must not include KP-only secrets.
- `private_background` belongs only to that investigator and the Keeper unless
  explicitly shared later.
- Other investigator private information is not visible by default.
- Hidden clues must not be generated as player motivations.
- Generated actor IDs must be stable actor IDs so artifacts, summaries, and
  future dry-run records remain comparable.
- Sandbox party size is capped at 1-4 AI investigators.
- First implementation should create artifact plans, not canonical actors.

## Party Composition

A proposed `AiSandboxPartyPlan` should keep party selection explicit and
repeatable:

- `count` from 1-4
- `random_seed` for deterministic generation
- `investigators` as ordered `AiInvestigatorPlan` entries
- optional locked investigators that the user has edited
- coverage hints for social, investigation, physical, and occult or academic
  roles
- duplicate-archetype policy
- party-level public hook summary
- sanitized preview metadata

The policy should avoid duplicate exact archetypes unless requested. It should
prefer useful coverage across social, investigative, physical, and
occult/academic angles, while still allowing intentionally lopsided parties for
testing. Users should be able to lock or edit investigators before any sandbox
preview starts.

No secret should be introduced into generated motivations simply to make the
party more dramatic. Drama belongs in player-visible hooks or Keeper-only truth,
not in mixed-scope fields.

## Model/Profile Selection

Model profile selection should be explicit metadata, not hidden runtime state.
Future fields may include:

- `keeper_model_profile`
- `player_model_profile`
- per-actor `model_profile` override
- fast profile for live play
- quality profile for offline sandbox
- local provider compatibility label
- max timeout profile
- visible-summary mode

First version should be localhost-only for any live local provider path. Model
profile artifacts must not contain API keys, bearer tokens, raw endpoint
secrets, or cloud URLs. Logs should show profile names and fingerprints, not
raw secrets.

## Visibility and Secret Boundaries

The selection layer must preserve the same secret boundaries as session views
and visible summaries:

- Scenario public premise can go to players.
- KP-only premise cannot go to players.
- Initial hidden facts cannot go to player profiles.
- Hidden clues cannot be placed in player backgrounds.
- Actor private info is scoped to that actor and Keeper.
- Other investigator private info is not visible by default.
- Generated visible summaries must bind to actor visibility.
- Battle report public view cannot include KP-only notes.
- No raw canonical state dumps.
- No raw context dump, raw provider envelope, raw model output, source index,
  relation spine, coverage spine, `private_notes`, or `secret_state_refs`.

The existing `SessionState` already has `scenario`, `current_scene`,
`participants`, `character_states`, and visibility-scoped fields. Existing
tests also verify that investigator views do not receive other investigators'
private state and do not receive Keeper-only operator snapshots. The sandbox
selection layer should build on those boundaries rather than bypass them.

## Relationship to Existing Runner Contract

Phase 14B introduced a runner contract that should remain the execution-facing
shape:

- `AiSandboxActorPlan`
- `AiSandboxRunRequest`
- mode selection
- actor order
- `model_profile`
- `review_gate_required`
- `shadow_preview_acknowledged`

Scenario and actor selection should feed this contract, not replace it. A future
selection contract can produce actors that become `AiSandboxActorPlan` entries
when a dry-run preview is requested.

Possible future runner-contract extensions include profile source IDs, party
plan fingerprints, scenario plan fingerprints, and actor plan fingerprints.
Those extensions are not required in this design round.

## First Implementation Candidate

The safest next implementation is **Phase 14E: sandbox scenario/actor selection
contract**.

That phase should add pure dataclasses and tests only:

- `AiSandboxScenarioPlan`
- `AiInvestigatorPlan`
- `AiSandboxPartyPlan`
- `AiSandboxModelProfile`
- `AiSandboxScenarioSelectionPolicy`

It should use fake scenario metadata fixtures, validate caps and visibility
rules, and emit sanitized artifact payloads. It should do no DB write, no model
call, no UI work, no canonical investigator creation, and no provider/shim
integration.

## What Not To Do

Do not immediately:

- directly auto-create canonical investigators
- put KP secrets into player profiles
- generate hidden clues as player motivations
- integrate production UI
- enable production local provider
- implement full scenario import
- implement combat/SAN generation
- implement a multi-round runner
- auto approve any proposal
- write DB state from the selection layer
- treat artifact plans as authoritative campaign truth

Machine-readable boundary phrase: no auto approve; no DB write; not canonical
actors.

## Required Tests Before Implementation

Before any implementation beyond this design, tests should cover:

- Public premise can be included in player-facing plan.
- KP-only premise is excluded from player-facing plan.
- Hidden clues are excluded from investigator backgrounds.
- 1-4 investigator cap.
- Stable actor IDs.
- Duplicate actor IDs rejected.
- Random seed determinism.
- No API key in model profile.
- No public/cloud endpoint unless a future review explicitly allows it.
- Local-only provider profile first.
- Profile log metadata excludes raw secrets.
- Party plan can export sanitized preview.
- No DB/session service dependency.
- No provider/shim/API/table-loop dependency.
- No auto approve and no canonical state mutation.

## Recommended Next Implementation

Next should be **Phase 14E: sandbox scenario/actor selection contract**.

That phase should only add dataclasses, validation helpers, and tests for
scenario plans, investigator plans, party plans, model profiles, visibility
rules, deterministic seeds, and dependency boundaries. Do not jump directly to
UI, scenario import, canonical investigator creation, or multi-round live
runner.
