# AI Sandbox Product Readiness Checkpoint

## Scope

This is a readiness checkpoint, not an implementation. It summarizes the current
internal developer AI sandbox preview pipeline and identifies what still blocks
an exe-level "one click cyber-cricket" product flow.

Current status:

- This is an internal developer flow, not production UI.
- This is not production AI sandbox.
- There is no canonical actor creation.
- Production `agent=local` remains disabled.
- There is no production local provider enablement.
- There is no table-loop automation.
- There is no auto approve.
- There is no direct canonical mutation.
- There is no authoritative state progression.

The goal of this checkpoint is to prevent scope confusion. The project now has
strong artifact and dry-run building blocks, but it is not yet an autonomous
campaign runner, production UI feature, or review-gated progression system.

## Current Internal Developer Flow

### Selection Preview Chain

```text
sample/json scenario input
-> AiSandboxScenarioPlan / AiInvestigatorPlan / AiSandboxPartyPlan
-> ai_sandbox_selection_preview
-> selection JSON/Markdown artifact
-> ai_sandbox_selection_report_html
-> selection HTML artifact
-> visual_smoke_sandbox_selection_report
```

| step | source | output | safety boundary |
| ---- | ------ | ------ | --------------- |
| Scenario and actor planning | `src/coc_runner/application/ai_sandbox_scenario_selection.py` | artifact-only scenario, investigator, party, and model profile contracts | no DB write, no canonical actors, no model call |
| Selection preview CLI | `src/coc_runner/cli/ai_sandbox_selection_preview.py` | selection JSON and Markdown artifacts | public preview excludes KP-only premise, hidden facts, and private background |
| Selection HTML renderer | `src/coc_runner/cli/ai_sandbox_selection_report_html.py` | standalone local HTML artifact | escaped dynamic text, Keeper-only details collapsed, not production UI |
| Selection visual smoke | `scripts/visual_smoke_sandbox_selection_report.py` | 1280x720 screenshot and smoke JSON | source scan for hidden/private/raw/secret/provider markers and misleading autonomous wording |

Evidence:

- Phase 14F generated selection JSON and Markdown artifacts for the fog-hotel
  sample.
- Phase 14G rendered the selection HTML artifact.
- Phase 14H captured a 1280x720 selection screenshot with Microsoft Edge
  headless. Required text, public forbidden marker scan, global raw/secret/provider
  marker scan, misleading production/autonomous wording scan, and wrapping checks
  passed.

### Live Preview / Battle Report Chain

```text
existing session + actor IDs
-> AiVisibleSummaryBuilder
-> local_visible_summary_export
-> dev-only shim + local model dry-run
-> AiSandboxDryRunCollector
-> AiSandboxRunReadModel
-> ai_sandbox_preview / ai_sandbox_live_preview
-> ai_sandbox_report_html
-> visual_smoke_sandbox_report
```

| step | source | output | safety boundary |
| ---- | ------ | ------ | --------------- |
| Visible summary contract and builder | `src/coc_runner/application/ai_visible_summary.py`, `src/coc_runner/application/ai_visible_summary_builder.py` | role-scoped `AiVisibleSummary` bound to `state_version` and `context_fingerprint` | validated summaries, freshness checks, forbidden marker policy |
| Visible summary export | `src/coc_runner/cli/local_visible_summary_export.py` | shim-compatible visible-summary JSON | dev-only export, metadata by default, no DB mutation |
| Single-round live preview service | `src/coc_runner/application/ai_sandbox_live_preview_service.py` | service result with read model and artifacts | injected ports, no DB/session service/provider/shim/API/table-loop dependency in service |
| Live preview CLI | `src/coc_runner/cli/ai_sandbox_live_preview.py` | generated summary artifacts, dry-run JSON, battle report markdown/JSON | requires existing localhost base URL, does not start model or shim |
| Dry-run collector | `src/coc_runner/application/ai_sandbox_dry_run_collector.py` | sanitized `AiSandboxTurnRecord` values | rejects mutation claims, raw markers, direct-execution markers, and secret markers |
| Sandbox read model | `src/coc_runner/application/ai_sandbox_run_read_model.py` | `AiSandboxRunReadModel` and battle-report lines | labels dry-run, waiting human review, not authoritative |
| Battle report preview/rendering | `src/coc_runner/cli/ai_sandbox_preview.py`, `src/coc_runner/cli/ai_sandbox_report_html.py` | Markdown, JSON, and local HTML artifacts | sanitized fields only, markdown escaped as text |
| Battle report visual smoke | `scripts/visual_smoke_sandbox_report.py` | 1280x720 screenshot and smoke JSON | source scan for raw/secret/provider markers and misleading autonomous wording |

Evidence:

- Phase 13E ran a real localhost live preview smoke against
  `session-bd09b19a8aeb4d07a915a707444a2713` for scenario `雾港旅店的低语`.
- Phase 13E produced three turns, stopped at `manual_review_required`, and
  returned `can_continue=false`.
- Phase 13E DB verification stayed unchanged: `state_version=2`, draft actions
  `0`, reviewed actions `0`, authoritative actions `1` pre-existing and unchanged.
- Phase 13F rendered a battle report HTML artifact.
- Phase 13G captured a 1280x720 battle report screenshot and passed source,
  forbidden marker, misleading wording, and wrapping checks.

## What Works Now

- Artifact-only scenario, party, and AI investigator previews can be generated.
- The selection planning layer supports 1-4 investigators, deterministic seeds,
  stable actor IDs, localhost-only model profiles, and sanitized previews.
- Selection JSON/Markdown artifacts can be rendered as a local HTML report.
- The selection report passed 1280x720 screenshot smoke.
- Generated visible summaries work on a richer existing scenario.
- A real llama.cpp Qwen3.6 single-round live preview smoke passed through the
  dev-only shim and manual dry-run path.
- The live preview smoke produced concrete Keeper and Player battle report lines.
- The live preview smoke verified no DB mutation.
- `AiSandboxDryRunCollector` and `AiSandboxRunReadModel` can project sanitized
  dry-run outputs into non-authoritative battle reports.
- Battle report JSON/Markdown can be rendered as local HTML.
- The battle report HTML passed 1280x720 screenshot smoke.
- Smoke scans found no raw context/model/provider markers and no secret markers.
- Safety tests cover visible summaries, selection contracts, runner contracts,
  live preview service, collectors, read models, preview CLIs, HTML renderers,
  visual smoke helpers, turn loop behavior, supervised API behavior, and secret
  isolation.

## What Is Still Not Product-Ready

- No exe navigation for AI Sandbox.
- No production route or UI button.
- No canonical scenario picker.
- No canonical AI investigator creation.
- No scenario pack import.
- No model profile manager.
- No product process management for llama-server or shim.
- No multi-round runner.
- No review-gated progression integration.
- No combat, SAN, or check automation.
- No persistent sandbox run history.
- No human pause/resume controls for sandbox runs.
- No rollback/export product controls specific to sandbox runs.
- No installer/product packaging for this feature.
- No production local provider enablement.

## Gap Matrix

| Capability | Current status | Evidence | Next phase |
| ---------- | -------------- | -------- | ---------- |
| Scenario selection | artifact-only sample/json planning | `ai_sandbox_selection_preview`, Phase 14F report | Phase 15B runbook, then product UI design |
| AI investigator planning | artifact-only `AiInvestigatorPlan` and party plan | `ai_sandbox_scenario_selection.py`, selection tests | Phase 15B runbook |
| Selection preview HTML | local artifact renderer exists | `ai_sandbox_selection_report_html.py`, Phase 14G report | Phase 15B runbook |
| Visible summary generation | role-scoped builder/export exists | `AiVisibleSummaryBuilder`, `local_visible_summary_export` | Phase 15B runbook |
| Local model dry-run | dev-only manual path proven | Phase 13E real localhost smoke | Phase 15B runbook |
| Single-round live preview service | application service with injected ports exists | `AiSandboxLivePreviewService` tests | Phase 15B runbook |
| Battle report read model | read-only turn/round/run model exists | `AiSandboxRunReadModel`, collector tests | Phase 15B runbook |
| Battle report HTML | local artifact renderer exists | Phase 13F report | Phase 15B runbook |
| Visual smoke | selection and battle report visual smoke exist | Phase 13G and Phase 14H reports | Phase 15B runbook |
| Multi-round shadow preview | contract/design only | Phase 14A design, runner contract modes | Phase 15E |
| Review-gated progression | design direction only | runner design and stop policy | Phase 16+ |
| Production UI | not implemented | no production route/UI wiring | Phase 15C design doc first |
| Canonical actor creation | not implemented by design | selection contracts are artifact-only | future review-gated actor creation design |
| Model process orchestration | not productized | live preview requires existing localhost base URL | future dev process orchestration design |
| Safety boundaries | strong test coverage and artifact scans | safety subsets, visual smokes, secret isolation tests | keep as release gate |

## Safety Boundary Checklist

- [x] no direct canonical mutation
- [x] no auto approve
- [x] no production agent=local
- [x] no table-loop automation
- [x] visible summaries bind state/context
- [x] player path excludes KP-only info
- [x] public reports exclude hidden facts/private backgrounds
- [x] raw context/model/provider excluded
- [x] localhost-only local provider for live dry-run path
- [x] artifact-only actors not canonical
- [x] max 1-4 investigators in selection planning
- [x] forbidden autonomous_authoritative mode

## Recommended Phase Plan

### Phase 15B: Internal sandbox flow runbook

- Create one document with exact commands for:
  - selection preview
  - selection HTML
  - selection visual smoke
  - live preview
  - battle report HTML
  - battle report visual smoke
- Keep it docs/test only unless tiny formatting corrections are unavoidable.
- Do not add new runtime behavior.

### Phase 15C: Product UI design doc

- Design the future exe AI Sandbox flow.
- Cover selection, actor preview, model profile selection, start preview, pause,
  export, and review-gated handoff.
- No implementation.

### Phase 15D: Dev-only AI Sandbox landing page artifact

- Static local HTML combining selection preview and battle report links.
- Artifact-only.
- No production UI route.

### Phase 15E: Multi-round shadow preview contract

- Dataclasses and tests only.
- No model call.
- No DB write.
- Explicit drift warning and hard max round cap.
- This is the first place to formalize multi-round shadow preview as a
  non-authoritative mode.

### Phase 15F: Multi-round shadow preview prototype

- Synthetic memory only.
- Hard max rounds.
- repeated_action_loop detection.
- No canonical state mutation.

### Phase 16+: Review-gated progression

- Only after shadow preview remains safe.
- AI proposals enter the review queue.
- Human approval is required before canonical state changes.
- Next turn context is rebuilt from approved authoritative state.

## Commit / Release Guidance

It is safe to checkpoint the current internal developer flow with docs and
guard tests. It is not safe to market or label this as a finished product
feature.

Do not describe the current state as:

- production AI sandbox
- complete React migration
- autonomous campaign runner
- production local provider
- AI auto-run campaign mode
- no-review tabletop automation

Use these labels instead:

- internal developer AI sandbox preview pipeline
- artifact-only selection preview
- dev-only single-round local model dry-run preview
- local battle report artifact preview

## True Blockers

There is no immediate code blocker for the current internal developer flow.

Product blockers remain:

- no product UI
- no scenario import
- no canonical actor creation
- no model process orchestration
- no multi-round progression
- no review-gated mutation path for sandbox
- no product run history or pause/resume controls

## Recommended Next Step

Next should be **Phase 15B: Internal sandbox flow runbook**.

Reason: before adding another feature layer, the human operator needs one
complete, reproducible command runbook that goes from selection preview through
selection HTML, live preview, battle report HTML, and both visual smokes. That
runbook becomes the internal product readiness rail and makes future UI design
less guessy.
