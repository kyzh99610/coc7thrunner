# AI Sandbox Landing Readiness Checkpoint

## Scope

This is a readiness checkpoint, not an implementation. It summarizes the
current AI Sandbox landing artifact and decides the next technical direction
after the landing visual smoke.

The current landing is a local artifact, not production UI. There is no
Electron route, production route, React screen, production API endpoint, DB
write, canonical actor creation, auto approve, table-loop automation, or
authoritative mutation path.

The goal is to decide whether the internal developer flow is now clear enough
to support the next design and contract phase. It is not a product launch
checklist and must not be read as production AI sandbox readiness.

## Current Landing Artifact

The landing artifact is rendered by:

- `src/coc_runner/cli/ai_sandbox_landing_html.py`

Inputs are file paths for existing artifacts:

- selection HTML
- selection visual smoke
- battle report HTML
- battle report visual smoke
- runbook

The current output is:

- `build-artifacts/local-model-baseline/phase15d/ai-sandbox-landing.html`

Behavior:

- Renders graceful missing artifact state as `not generated yet`.
- Shows status cards for internal developer mode, not production UI,
  production `agent=local` disabled, no auto approve, no authoritative
  mutation, and artifact-only actors not canonical.
- Shows flow cards for selection preview, selection visual smoke, battle report
  HTML, battle report visual smoke, and the runbook.
- Shows future/disabled cards for multi-round shadow preview, review-gated
  progression, and production auto-run.
- Escapes dynamic path and title text.
- Performs no runtime behavior.
- Does not read DB state.
- Does not start model, provider, shim, API, Electron route, or table-loop code.

## Landing Visual Smoke Evidence

Phase 15E produced local visual smoke evidence for the landing artifact:

- Screenshot:
  `build-artifacts/local-model-baseline/phase15e/ai-sandbox-landing-1280x720.png`
- Smoke JSON:
  `build-artifacts/local-model-baseline/phase15e/ai-sandbox-landing-1280x720.json`
- Report:
  `build-artifacts/local-model-baseline/phase15e/ai-sandbox-landing-visual-smoke.md`
- Dimensions: `1280x720`
- Size: `361788` bytes
- Runtime: Microsoft Edge headless
- Required landing text checks: passed
- Forbidden raw/secret/provider marker scan: passed
- Misleading production/autonomous wording scan: passed
- Wrapping check: passed

Visual notes:

- First screen shows the AI Sandbox landing header and safety cards.
- Flow overview is visible for selection preview, battle report artifacts,
  visual smoke, and runbook.
- The page clearly labels itself as internal/developer-only and not production
  UI.
- There was no white screen.
- There was no obvious horizontal overflow.

## End-to-End Internal Flow Status

| Flow segment | Artifact / tool | Status | Evidence |
| ------------ | --------------- | ------ | -------- |
| Selection preview | `ai_sandbox_selection_preview` | works as artifact-only planning output | selection JSON/Markdown path in runbook |
| Selection HTML | `ai_sandbox_selection_report_html` | works as local HTML artifact | Phase 14G renderer and tests |
| Selection visual smoke | `visual_smoke_sandbox_selection_report.py` | passed 1280x720 source/screenshot smoke | `build-artifacts/local-model-baseline/phase14h/selection-report-visual-smoke.md` |
| Live preview | `ai_sandbox_live_preview` and `AiSandboxLivePreviewService` | works as single-round dev-only dry-run when local prerequisites are started manually | Phase 13E smoke, no DB mutation |
| Battle report HTML | `ai_sandbox_report_html` | works as local observer artifact | Phase 13F renderer and tests |
| Battle report visual smoke | `visual_smoke_sandbox_report.py` | passed 1280x720 source/screenshot smoke | `build-artifacts/local-model-baseline/phase13g/sandbox-report-visual-smoke.md` |
| Landing HTML | `ai_sandbox_landing_html` | works as artifact-only overview page | `build-artifacts/local-model-baseline/phase15d/ai-sandbox-landing.html` |
| Landing visual smoke | `visual_smoke_ai_sandbox_landing.py` | passed 1280x720 source/screenshot smoke | `build-artifacts/local-model-baseline/phase15e/ai-sandbox-landing-visual-smoke.md` |
| Runbook | `docs/ai_sandbox_internal_flow_runbook.md` | documents the reproducible internal command chain | Phase 15B docs guard |
| Safety tests | sandbox safety subset | passing | Phase 15E safety subset: `394 passed` |

## What This Enables

The human operator can now:

- Follow the runbook.
- Generate selection preview artifacts.
- Render selection HTML.
- Run selection visual smoke.
- Start local model and dev-only shim manually for live preview.
- Run a single-round live preview.
- Render battle report HTML.
- Run battle report visual smoke.
- Open the landing artifact as a local overview page.
- See missing artifact states without the landing renderer failing.
- Verify safety boundaries with source scans and visual smoke artifacts.

This is enough for an internal developer preview pipeline. It is not enough for
production UI or autonomous gameplay.

## What It Still Does Not Enable

- no production UI
- no exe navigation
- no Electron route
- no scenario picker route
- no canonical investigator creation
- no model process manager
- no multi-round runner
- no review-gated progression
- no persistent run history
- no pause/resume controls
- no combat/SAN/check automation
- no production local provider
- no auto-run campaign

## Product Gap After Landing

| Gap | Why it matters | Suggested next phase |
| --- | -------------- | -------------------- |
| Multi-round shadow preview contract | The current flow is single-round; product decisions need explicit non-authoritative multi-round vocabulary before a runner exists. | Phase 15G |
| Landing artifact screenshot stable but not route | The landing page proves information hierarchy, not product navigation. | Later product UI route after contracts |
| Product UI route design not implemented | A route would create product expectations and must wait for safer runtime contracts. | Phase 16B+ |
| Review-gated handoff not designed | Authoritative progression must be human-reviewed before state can change. | Phase 16A |
| Model process orchestration missing | The runbook still requires manual llama-server and shim lifecycle. | Future process design |
| Scenario import missing | Selection preview currently uses sample/json artifacts, not canonical scenario packs. | Future scenario import design |
| Canonical actor creation missing | Investigator plans are artifact-only actors not canonical actors. | Future review-gated actor creation design |
| Persistent sandbox history missing | Artifact outputs are file-based and not a durable product run history. | Future sandbox history design |

## Safety Boundary Checklist

- [x] no direct canonical mutation
- [x] no auto approve
- [x] production agent=local disabled
- [x] artifact-only actors not canonical
- [x] no DB write from landing
- [x] no model/shim startup from landing
- [x] no table-loop automation
- [x] no raw/secret/provider markers in visual smoke
- [x] misleading production/autonomous wording rejected
- [x] selection and battle report remain artifact outputs

## Recommended Next Step

Next should be **Phase 15G: Multi-round shadow preview contract**, not more
landing polish.

Reasoning:

- The landing artifact plus visual smoke is sufficient to prove the internal
  overview page information hierarchy.
- A production UI route is still too early because multi-round behavior and
  review-gated handoff are not stable contracts yet.
- The next useful technical boundary is a non-authoritative multi-round shadow
  preview contract.

Phase 15G should be dataclasses/tests only:

- no model call
- no DB write
- synthetic memory contract
- explicit drift warning
- hard max round cap
- repeated_action_loop detection vocabulary
- no canonical state mutation
- no production UI route

UI route work should wait until multi-round shadow preview and review-gated
handoff designs are stable.

## Commit / Release Guidance

It is safe to commit this docs/test checkpoint.

Do not label the current state as:

- production UI
- production AI sandbox
- autonomous runner
- autonomous campaign runner
- production local provider
- review-gated progression

Use these labels instead:

- internal AI sandbox landing artifact
- internal developer preview pipeline
- artifact-only overview
- no-runtime local HTML status page
