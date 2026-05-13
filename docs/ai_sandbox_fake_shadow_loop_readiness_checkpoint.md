# AI Sandbox Fake Shadow Loop Readiness Checkpoint

## Scope

This is a readiness checkpoint, not an implementation.

The current fake shadow loop is a fake-port and artifact pipeline. It does not
perform a live provider call, model call, real DB read, DB write,
provider/shim/API/UI integration, table-loop automation, review enqueue,
approve, resume, scheduler work, or canonical state progression.

There is no production runner. The goal of this checkpoint is to decide whether
the fake-port pipeline is ready to move into dev-only live dry-run shadow loop
design, not to claim that live multi-round AI play exists.

## Current Fake Shadow Loop Chain

```text
AiSandboxShadowLoopRequest / ports
-> AiSandboxShadowLoopService with fake ports
-> AiSandboxShadowLoopArtifactRenderer
-> ai_sandbox_shadow_loop_preview CLI
-> shadow-loop JSON / Markdown / HTML / run-summary / smoke-placeholder
-> visual_smoke_sandbox_shadow_loop
```

| Step | Source file | Output artifact | Safety boundary |
| ---- | ----------- | --------------- | --------------- |
| Contracts and ports | `src/coc_runner/application/ai_sandbox_shadow_loop_contract.py` | `AiSandboxShadowLoopRequest`, plan, port set, DB probe snapshot, artifact manifest | pure dataclasses/protocols; no DB service, no model, no provider, no shim, no API/UI |
| Fake loop orchestration | `src/coc_runner/application/ai_sandbox_shadow_loop_service.py` | `AiSandboxShadowLoopServiceResult`, trace, fake synthetic memory entries | injected ports only; no concrete network, DB, provider, shim, or table-loop dependency |
| Artifact rendering | `src/coc_runner/application/ai_sandbox_shadow_loop_artifacts.py` | JSON, Markdown, HTML, run-summary, smoke-placeholder files | local artifact writer; safety scan before full writes; safe failure summary on scan failure |
| Dev-only CLI | `src/coc_runner/cli/ai_sandbox_shadow_loop_preview.py` | `build-artifacts/local-model-baseline/phase15q/*` | built-in `fog-hotel-loop` fake ports only; requires shadow/drift acknowledgement flags |
| Visual smoke | `scripts/visual_smoke_sandbox_shadow_loop.py` | `build-artifacts/local-model-baseline/phase15r/shadow-loop-1280x720.png` and JSON | local source scan and screenshot only; no backend, model, shim, provider, or production UI |

## Evidence

### Phase 15N Contracts/Ports

- Defines request, plan, actor step, round result, run result, DB probe
  snapshot, artifact manifest, validation result, stop policy, and fake-testable
  ports.
- Caps the first loop prototype contract at `max_rounds` 1..3.
- Requires a localhost `base_url`.
- Requires explicit `shadow_preview_ack` and `drift_warning_ack`.
- Preserves `not_authoritative=true`, `canonical_state_mutated=false`, and
  `requires_human_review=true`.
- Defines artifact manifest targets for JSON, Markdown, HTML, smoke, and
  run-summary outputs.

### Phase 15O Fake Service

- Runs deterministic actor and round order through injected ports.
- Preserves Keeper-first actor order, followed by players.
- Appends synthetic memory only after completed actor steps.
- Stops on context, visible summary, provider, collector, safety scanner,
  memory budget, repeated action, combat/SAN, and DB mutation signals.
- Prevents later actor calls after a safety stop.
- Compares DB pre/post snapshots through a fake port only.

### Phase 15P Artifact Renderer

- Writes JSON, Markdown, HTML, run-summary, and smoke-placeholder artifacts.
- Preserves fake-port, shadow loop, synthetic memory, not-authoritative,
  no-DB-write, no-model-call, no-auto-approve, and no-table-loop wording.
- Safety scans generated output before full writes.
- Writes only a safe failure summary when artifact safety checks fail.

### Phase 15Q CLI

- Provides the built-in `fog-hotel-loop` sample.
- Runs 2 rounds with 2 fake AI investigators in the generated baseline artifact.
- Normal stop reason is `max_rounds_reached`.
- Run summary records `db_unchanged=true`.
- Generates:
  - `build-artifacts/local-model-baseline/phase15q/shadow-loop-read-model.json`
  - `build-artifacts/local-model-baseline/phase15q/shadow-loop-preview.md`
  - `build-artifacts/local-model-baseline/phase15q/shadow-loop-report.html`
  - `build-artifacts/local-model-baseline/phase15q/shadow-loop-run-summary.md`
  - `build-artifacts/local-model-baseline/phase15q/shadow-loop-smoke-placeholder.json`

### Phase 15R Visual Smoke

- Screenshot:
  `build-artifacts/local-model-baseline/phase15r/shadow-loop-1280x720.png`
- Smoke JSON:
  `build-artifacts/local-model-baseline/phase15r/shadow-loop-1280x720.json`
- Report:
  `build-artifacts/local-model-baseline/phase15r/shadow-loop-visual-smoke.md`
- Dimensions: `1280x720`.
- Screenshot size: `277717` bytes.
- Runtime: Microsoft Edge headless.
- Required fake shadow loop text passed.
- Forbidden marker scan passed.
- Misleading production/autonomous wording scan passed.
- Wrapping check passed.
- First screen shows fake-port and safety cards.
- Latest safety subset reported: `621 passed`.

## What Works Now

- Pure loop contracts and ports.
- Fake-port loop orchestration.
- Deterministic actor order.
- Stop vocabulary for safety, provider, validation, repeated action,
  combat/SAN, timeout, and DB mutation conditions.
- Fake DB pre/post comparison.
- Synthetic memory append through fake ports.
- Artifact rendering to JSON, Markdown, HTML, run-summary, and smoke placeholder.
- Fake end-to-end artifact CLI.
- Visual smoke for the generated HTML report.
- Source scans for raw, secret, provider, direct mutation, and misleading
  production/autonomous markers.

## What It Still Does Not Prove

- no live provider call
- no real visible summary export inside loop
- no real dry-run collector path inside loop
- no real DB read or DB pre/post check
- no real timeout behavior
- no real provider error from network
- no real stale summary detection
- no real repeated-action detector with model outputs
- no real combat/SAN/check detector with model outputs
- no process management
- no review-gated handoff
- no canonical progression

## Risk Assessment Before Live Dry-Run Design

| Risk | Why it matters | Design mitigation |
| ---- | -------------- | ----------------- |
| live provider timeout | A local provider or shim can hang and make a loop appear scheduler-like. | Require per-call timeout, no retry storm, and immediate stop on timeout. |
| raw provider leakage | Future provider responses could include material that should not enter artifacts. | Store sanitized summaries only and forbid raw provider output in artifacts/logs. |
| visible summary freshness | Live summaries can become stale relative to the fixed base state. | Require state version and fingerprint checks before each actor call. |
| DB mutation detection | A future live path might accidentally touch review or canonical state. | Make DB pre/post probe mandatory before and after any live dry-run loop. |
| actor existence mismatch | Real sessions may lack expected Keeper/player actors. | Validate actor existence before the first provider call. |
| repeated action loop | Without canonical progression, actors may repeat low-information actions. | Keep deterministic repeated-action heuristic and stop as `repeated_action_loop`. |
| combat/SAN/check auto-resolution | LLM output must not replace deterministic rules. | Detect combat, SAN, dice, and check terms, then stop as `combat_or_san_required`. |
| synthetic memory drift | Synthetic memory can diverge from canonical truth over rounds. | Keep drift warning visible and bind every round to one base state version. |
| artifact vs canonical confusion | Readable reports can look like real play happened. | Keep fake-port, not-authoritative, no DB write, and no auto approve wording first-screen. |
| partial run cleanup | Stopped runs can leave confusing partial artifacts. | Write explicit stopped summaries and never enqueue review or approve. |
| port/shim process assumptions | A future live phase might accidentally start or manage processes. | Require model/shim already running and make process management a non-goal. |

## Recommended Next Step

Next should be **Phase 15T: dev-only live dry-run shadow loop design**.

It should be docs-only first. The design should specify how the fake ports map
to real dev-only commands and adapters:

- context loader / local visible summary export
- manual dry-run client / shim base URL
- collector
- memory store
- artifact writer
- DB pre/post probe

Do not implement the live loop yet. The next phase should decide the live
boundary before any provider call or DB read is wired into a loop controller.

## If Implementation Comes Later

- Start with `max_rounds=2` initially.
- Require explicit `--shadow-preview-ack`.
- Require explicit `--drift-warning-ack`.
- Require explicit `--allow-localhost-provider`.
- Accept localhost base URL only.
- Make DB pre/post verification mandatory.
- Do not add a process manager.
- Require model/shim already running.
- Stop on the first unsafe event.
- Do not retry in a storm.
- Do not write raw provider output into artifacts.
- Never call review queue, approve, table-loop, scheduler, resume, or
  authoritative mutation paths.

## Commit / Release Guidance

Safe labels:

- fake-port shadow loop pipeline
- developer-only fake shadow loop artifact CLI
- non-authoritative shadow loop artifact
- no live provider

Forbidden labels:

- autonomous runner
- production AI sandbox
- live campaign runner
- real multi-round AI play
- automated Keeper
- production local provider
