# AI Sandbox Shadow Preview Readiness Checkpoint

## Scope

This is a readiness checkpoint, not an implementation.

The current shadow preview is a local artifact and synthetic memory pipeline. It
does not call a model, write DB state, integrate with provider/shim/API/UI
runtime paths, run table-loop automation, create canonical actors, enqueue
review, approve proposals, or progress canonical state.

There is no real multi-round runner yet. The goal of this checkpoint is to
decide whether the shadow preview work is ready for prototype design, not to
claim that multi-round play is implemented.

## Current Shadow Preview Chain

```text
AiSandboxShadowPreviewRequest / Plan
-> synthetic AiSandboxShadowMemoryEntry
-> AiSandboxShadowPreviewReadModelBridge
-> ai_sandbox_shadow_preview CLI
-> shadow read-model JSON / Markdown
-> ai_sandbox_shadow_report_html
-> shadow HTML report
-> visual_smoke_sandbox_shadow_report
```

| Step | Source file | Output artifact | Safety boundary |
| ---- | ----------- | --------------- | --------------- |
| Shadow request and plan | `src/coc_runner/application/ai_sandbox_shadow_preview_contract.py` | `AiSandboxShadowPreviewRequest`, plan, round plans, stop policy, synthetic memory entries | pure contract; no DB, no model, no provider/shim/API/UI |
| Synthetic memory bridge | `src/coc_runner/application/ai_sandbox_shadow_preview_read_model.py` | `AiSandboxRunReadModel` plus shadow battle report lines | maps fake memory only; safety-stops unsafe markers; no canonical timeline events |
| Artifact CLI | `src/coc_runner/cli/ai_sandbox_shadow_preview.py` | `build-artifacts/local-model-baseline/phase15i/shadow-preview-read-model.json` and `shadow-preview.md` | built-in sample or JSON input only; no runtime loop |
| HTML renderer | `src/coc_runner/cli/ai_sandbox_shadow_report_html.py` | `build-artifacts/local-model-baseline/phase15j/shadow-preview-report.html` | standalone local HTML; escaped Markdown/text; no raw JSON dump by default |
| Visual smoke | `scripts/visual_smoke_sandbox_shadow_report.py` | `build-artifacts/local-model-baseline/phase15k/shadow-report-1280x720.png` and JSON smoke result | source checks and local screenshot only; no backend/model/shim startup |

## Evidence

### Phase 15G Contract

- Defines request, plan, synthetic memory, round plan, stop policy, structured
  validation result, and violations.
- Enforces `max_rounds <= 5`.
- Requires `drift_warning_acknowledged`.
- Keeps every round on the same `base_state_version`.
- Encodes `not_authoritative`, `canonical_state_mutated=false`, and
  `requires_human_review`.
- Includes stop vocabulary for `max_rounds_reached`,
  `repeated_action_loop`, `combat_or_san_required`,
  `shadow_memory_budget_exhausted`, `safety_stop`, and related boundary stops.

### Phase 15H Bridge

- Maps synthetic memory to the sandbox read model.
- Preserves round indexes and base state version metadata.
- Emits shadow battle report lines with drift warning and not-authoritative
  wording.
- Safety-stops on unsafe markers such as raw context/model/provider markers,
  secret markers, direct mutation markers, `not_authoritative=false`, and
  canonical event metadata.

### Phase 15I Artifact CLI

- Generates fake multi-round shadow preview artifacts.
- Normal sample stop reason is `max_rounds_reached`.
- Normal sample actors are `keeper`, `ai-investigator-1`, and
  `ai-investigator-2`.
- Output boundary is artifact-only: no DB write, no model call, and no
  provider/shim/API/UI/table-loop integration.
- Evidence: `build-artifacts/local-model-baseline/phase15i/shadow-preview-generation-report.md`.

### Phase 15J HTML

- Renders the shadow read-model JSON and escaped Markdown source into local
  HTML.
- Output:
  `build-artifacts/local-model-baseline/phase15j/shadow-preview-report.html`
- Output size: `14796` bytes.
- Round count: `2`.
- Battle report lines: `7`.
- Source scan found required text present, forbidden raw/secret/provider/direct
  markers absent, and misleading production/autonomous wording absent.

### Phase 15K Visual Smoke

- Screenshot:
  `build-artifacts/local-model-baseline/phase15k/shadow-report-1280x720.png`
- Smoke JSON:
  `build-artifacts/local-model-baseline/phase15k/shadow-report-1280x720.json`
- Dimensions: `1280x720`.
- Size: `323515` bytes.
- Runtime: Microsoft Edge headless.
- Required shadow/not-authoritative text passed.
- Forbidden raw/secret/provider/direct marker scan passed.
- Misleading production/autonomous wording scan passed.
- Wrapping check passed.
- First screen shows the shadow report header, not-authoritative boundary,
  summary cards, and drift warning.
- No white screen and no obvious horizontal overflow.
- Latest safety subset reported: `475 passed`.

## What Works Now

- Non-authoritative shadow preview contract.
- Synthetic memory entries.
- Round plans pinned to the same `base_state_version`.
- Hard max round cap vocabulary.
- Drift warning vocabulary.
- `repeated_action_loop` and `combat_or_san_required` stop vocabulary.
- Fake multi-round artifact generation.
- Shadow read-model projection.
- Shadow Markdown report.
- Shadow HTML report.
- Shadow visual smoke.
- Safety scans for raw, secret, provider, direct mutation, and misleading
  production/autonomous markers.

## What It Still Does Not Prove

- no actual model loop
- no generated per-round visible summaries
- no per-round dry-run provider calls
- no loop controller
- no repeated action detector implementation
- no combat/SAN/check detector implementation
- no artifact persistence beyond files
- no UI route
- no review-gated handoff
- no canonical state progression

## Prototype Risk Assessment

| Risk | Why it matters | Mitigation before/inside prototype |
| ---- | -------------- | ---------------------------------- |
| action repetition | The canonical state does not advance, so actors can repeat the same intent. | Add repeated action heuristic and stop as `repeated_action_loop`. |
| synthetic memory drift | Shadow memory can diverge from canonical truth. | Keep drift warning visible and attach every round to the fixed base state version. |
| hallucinated state progression | Reports can sound like events happened. | Require not-authoritative wording on every round and never claim canonical mutation. |
| hidden clue leakage | Synthetic memory could accidentally place KP-only facts in public output. | Reuse secret marker scans and stop on public secret boundary violations. |
| provider timeout | A future loop could stall on model calls. | Add per-call timeout and stop reason before any implementation. |
| raw output leakage | Provider or prompt artifacts could leak into reports. | Keep raw output out of logs and artifacts; safety-stop raw markers. |
| runaway loop | A multi-round controller can accidentally become scheduler-like. | Require explicit max rounds and no background scheduler. |
| confusing artifact vs canonical wording | Users may mistake shadow preview for real play. | Keep artifact-only, not canonical, no DB write, and human-review copy first-screen. |
| combat/SAN/checks incorrectly resolved | Deterministic rules must not be replaced by LLM narration. | Stop as `combat_or_san_required`; do not auto-resolve. |
| stale visible summary | Future per-round summaries could mismatch state version/context. | Require freshness checks and stop as `visible_summary_stale`. |
| user mistaking shadow preview for real play | Shadow reports are readable and can feel authoritative. | Use explicit local artifact labels and forbid production/autonomous wording. |

## Recommended Prototype Boundary

The next phase should be **Phase 15M: shadow preview loop prototype design**,
docs-only first.

Do not implement a runner next. The artifact/read-model/HTML/visual smoke
evidence is now enough to show that a multi-round shadow preview can be
presented clearly, but the real loop still needs a design for:

- loop inputs
- synthetic memory updates
- per-round visible summary generation
- provider dry-run calls
- safety stops
- hard max rounds
- repeated loop heuristic
- artifact output
- cleanup
- no DB mutation verification

Prototype implementation should wait until that design is reviewed.

## If Implementation Follows Later

Implementation constraints for any later prototype:

- Start with `max_rounds` hard cap `2` or `3`, not `5`.
- Provide only a dev-only CLI.
- Require explicit `--shadow-preview-ack`.
- Require explicit localhost base URL.
- Stop on any unsafe marker.
- Write all artifacts under `build-artifacts/`.
- Print no raw provider output.
- Never call approve, review, table-loop, scheduler, or authoritative mutation.
- Require DB pre/post checks if DB is read.
- Do not manage processes initially; model/shim must already be running.
- Do not expose production UI.

## Commit / Release Guidance

Safe labels:

- multi-round shadow preview artifact pipeline
- synthetic memory observer report
- local non-authoritative shadow report
- developer-only preview

Forbidden labels:

- autonomous runner
- production AI sandbox
- production UI
- real campaign progression
- automated Keeper
- auto-running CoC session

## Recommended Next Step

Do **Phase 15M: shadow preview loop prototype design** next.

It should be docs-only. It should specify a future dev-only loop controller
without implementing it. Do not implement a runner until the design is reviewed.
