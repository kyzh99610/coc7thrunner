# AI Sandbox Fake Live Shadow Loop Readiness Checkpoint

## Scope

This is a readiness checkpoint, not an implementation.

The current fake live shadow loop is a fake-adapter and artifact pipeline. It
does not perform a real DB read/write, live provider call, model call,
provider/shim/API/UI integration, table-loop automation, review enqueue,
approval, resume, scheduler work, or canonical state progression.

There is no production runner. The goal of this checkpoint is to decide whether
the fake live-shaped pipeline is ready to move into real dev-only localhost
dry-run loop adapter implementation design, not to claim that a live multi-round
AI runner exists.

## Current Fake Live Shadow Loop Chain

```text
AiSandboxLiveShadowLoopRequest / live adapters
-> AiSandboxLiveShadowLoopService with fake adapters
-> ai_sandbox_live_shadow_loop_preview CLI
-> live-shadow-loop JSON / Markdown / HTML / run-summary / smoke-placeholder
-> visual_smoke_sandbox_live_shadow_loop
```

| Step | Source file | Output artifact | Safety boundary |
| ---- | ----------- | --------------- | --------------- |
| Live adapter contracts | `src/coc_runner/application/ai_sandbox_live_shadow_loop_adapters.py` | `AiSandboxLiveShadowLoopRequest`, adapter refs, DB snapshots, artifact plan | pure dataclasses/protocols; no DB service, no provider, no shim, no API/UI |
| Fake live orchestration | `src/coc_runner/application/ai_sandbox_live_shadow_loop_service.py` | `AiSandboxLiveShadowLoopService` result and trace | injected fake adapters only; no real file, network, DB, model, provider, shim, or table-loop dependency |
| Dev-only CLI | `src/coc_runner/cli/ai_sandbox_live_shadow_loop_preview.py` | `build-artifacts/local-model-baseline/phase15w/live-shadow-loop-*` | built-in `fog-hotel-live-fake` adapters only; localhost base-url and acknowledgement flags required |
| Visual smoke | `scripts/visual_smoke_sandbox_live_shadow_loop.py` | `build-artifacts/local-model-baseline/phase15x/live-shadow-loop-1280x720.png` and JSON | local source scan and screenshot only; no backend, model, DB, provider, shim, or production UI |

## Evidence

### Phase 15U Adapter Contracts

- Defines live request validation and adapter return shapes.
- Requires `db_url`, session, Keeper, 1-4 players, unique actors, and
  `max_rounds` 1..2.
- Requires a localhost base_url and `allow_localhost_provider`.
- Requires `shadow_preview_ack` and `drift_warning_ack`.
- Requires `dry_run_only`, `no_auto_approve`, `no_table_loop`, and
  `no_review_enqueue`.
- Exposes fingerprints and sanitized metadata without raw context, raw provider
  output, raw model output, or raw memory text fields.

### Phase 15V Fake Live Service

- Runs deterministic Keeper-then-player actor order across rounds.
- Calls DB probe, context, visible summary, dry-run, collector, safety,
  synthetic memory, and artifact adapters.
- Passes synthetic memory fingerprints into visible summaries and dry-run
  requests.
- Stops on DB mutation, pre-check mismatch, actor missing, state mismatch,
  stale visible summaries, provider errors, timeouts, validation rejects,
  unsafe markers, memory budget exhaustion, repeated actions, and combat/SAN
  requirements.
- Invalid requests return validation results without calling adapters.

### Phase 15W CLI

- Provides the built-in `fog-hotel-live-fake` sample.
- Requires localhost `--base-url`.
- Requires `--allow-localhost-provider`.
- Requires `--shadow-preview-ack` and `--drift-warning-ack`.
- Generates live-shadow-loop JSON, Markdown, HTML, run-summary, and
  smoke-placeholder artifacts.
- Generated artifacts preserve live-adapter-fake, shadow loop, synthetic memory,
  not-authoritative, no-DB-write, no-model-call, no-auto-approve, no-table-loop,
  and localhost boundary wording.
- No DB/model/provider/shim/API/table-loop behavior was added.

### Phase 15X Visual Smoke

- Screenshot:
  `build-artifacts/local-model-baseline/phase15x/live-shadow-loop-1280x720.png`
- Smoke JSON:
  `build-artifacts/local-model-baseline/phase15x/live-shadow-loop-1280x720.json`
- Report:
  `build-artifacts/local-model-baseline/phase15x/live-shadow-loop-visual-smoke.md`
- Dimensions: `1280x720`.
- Screenshot size: `280484` bytes.
- Runtime: Microsoft Edge headless.
- Required fake live shadow loop text passed.
- Forbidden raw/secret/provider/direct marker scan passed.
- Misleading production/autonomous wording scan passed.
- Wrapping check passed.
- First screen shows live-adapter-fake and safety cards.
- Latest safety subset reported: `733 passed`.

## What Works Now

- live adapter contracts
- fake live service orchestration
- deterministic actor order
- visible summary `synthetic_memory_fingerprint` propagation
- dry-run request flags for dry-run-only, no auto approve, and no table-loop
- fake DB pre/post comparison
- fake live artifact CLI
- live-shadow-loop artifact output
- HTML visual smoke
- source scans for raw, secret, provider, direct mutation, and misleading
  production/autonomous markers

## What It Still Does Not Prove

- no real DB read
- no real DB pre/post query
- no real visible summary export
- no real synthetic memory digest injection into visible summary
- no real manual dry-run client call
- no real localhost shim/provider call
- no real collector integration inside live loop
- no real timeout/provider error from network
- no real actor existence validation from session DB
- no real stale fingerprint handling
- no process management
- no review-gated handoff
- no canonical progression

## Risk Assessment Before Real Adapter Implementation

| Risk | Why it matters | Mitigation before/inside implementation |
| ---- | -------------- | --------------------------------------- |
| DB probe accidentally mutates or touches services | A read-only probe that reaches review or canonical services could break the core safety boundary. | Design the DB probe as read-only SQL/count/fingerprint access with no mutation methods and no service calls. |
| provider/shim subprocess leaks raw output | Raw provider text can contain invalid, hidden, or unsafe material. | Persist only sanitized result summaries and marker counts; redact raw text after safety stop. |
| local endpoint unavailable | A missing localhost endpoint could create confusing partial runs. | Probe localhost first and fail before the first actor call. |
| timeout handling incomplete | A hung provider can make a dev CLI feel like a scheduler. | Add per-call timeouts, no automatic retry, and immediate stop on timeout. |
| actor mismatch in real session | Fake actors may not map to real session participants. | Validate Keeper and player actors from the session before any provider call. |
| stale visible summary/context fingerprint | A real visible summary could drift from the fixed base state. | Bind every summary to state version, context fingerprint, and synthetic memory fingerprint. |
| synthetic memory digest leaks Keeper-only data | Player summaries must not receive Keeper-only or other actor-private synthetic memory. | Scope digest generation by role and actor id; add tests for Keeper-only and actor-private exclusion. |
| collector sees invalid shape | Real dry-run responses may not match the expected structured schema. | Stop as `validation_rejected` and write a safe artifact summary. |
| artifact writer accidentally logs raw provider output | Artifacts are readable and likely to be shared. | Scan generated artifacts and never include raw provider fields in artifact payloads. |
| user mistakes artifact for real campaign progress | Live-shaped reports can look authoritative. | Keep not-authoritative, no DB write, no auto approve, and human-review wording on the first screen. |
| process manager creep | Starting or managing llama/shim processes would expand this into runtime orchestration. | Keep model/shim already running as a precondition; no process manager. |
| retry storm | Automatic retries could become background automation. | No automatic retry in the first real adapter smoke. |

## Recommended Next Step

Next should be **Phase 15Z: real adapter implementation design** or **Phase 15Z:
DB probe and local dry-run adapter design**, docs-only first.

Do not implement real adapters immediately. Decide the exact first live adapter
order before touching runtime code:

1. read-only DB probe adapter
2. visible summary export adapter
3. localhost dry-run client adapter
4. collector adapter
5. artifact adapter

Keep `max_rounds=1` for the first real smoke, not 2. Keep model and shim
already running; do not add a process manager.

## If Implementation Comes Later

- start with `max_rounds=1`
- require `--allow-localhost-provider`
- require `--shadow-preview-ack`
- require `--drift-warning-ack`
- require localhost base URL
- make DB pre/post mandatory
- fail if local endpoint is unavailable
- no automatic retry
- no process manager
- no raw provider output in logs or artifacts
- no approve, review enqueue, or table-loop
- stop on the first unsafe event
- write artifacts only under `build-artifacts/`

## Commit / Release Guidance

Safe labels:

- fake live-adapter shadow loop pipeline
- developer-only fake live shadow loop artifact CLI
- non-authoritative live-shaped shadow loop artifact
- no real provider

Forbidden labels:

- live autonomous runner
- production AI sandbox
- real multi-round AI play
- production local provider
- automated Keeper
- real campaign progression
