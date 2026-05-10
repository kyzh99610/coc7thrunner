# AI Sandbox Product UI Design

## Scope

This is a product UI design doc, not an implementation. It describes a future
AI Sandbox flow for the exe / internal desktop shell, but it does not add UI
code, server routes, API endpoints, Electron navigation, React components, model
calls, DB writes, or provider integration.

The current state remains internal, supervised, and artifact-first. The product
goal is to make the existing internal developer pipeline understandable as a
future user flow without turning it into production AI sandbox or an autonomous
campaign runner.

The UI must preserve these boundaries:

- no canonical investigator creation in this phase
- no production local provider enablement
- no table-loop automation
- no auto approve
- no authoritative mutation
- all AI output remains dry-run/proposal until a future review gate

## Design Principles

- human-readable first
- safety boundaries visible
- artifact-only vs canonical state clearly separated
- local model/process status explicit
- no hidden/KP-only leak to player/public views
- all AI outputs remain dry-run/proposal until review gate
- dangerous actions disabled by default
- diagnostics collapsible, not first-screen clutter

The first screen should explain what the user can safely do next. It should not
open with debug JSON, raw prompts, raw model output, raw provider envelopes, or
canonical state dumps.

## Future Navigation

```text
Launcher / Electron shell
-> AI Sandbox
  -> Selection Setup
  -> Investigator Preview
  -> Model / Runtime Check
  -> Sandbox Preview
  -> Battle Report
  -> Export / Handoff
```

This navigation is a design target only. Current work must not implement an
Electron route, production route, React component, or app-shell navigation item.

## Screen 1: AI Sandbox Landing

Purpose: orient the operator and make the safety state impossible to miss.

Status cards:

- Internal developer mode
- Production provider disabled
- Production agent=local remains disabled
- No auto approve
- No authoritative mutation
- Artifact-only preview, not canonical actors

Primary actions:

- New Selection Preview
- Load Existing Session Preview
- Open Last Artifacts
- Read Runbook

Disabled or future actions:

- Multi-round Shadow Preview
- Review-gated Progression
- Production Auto-run

Suggested visible copy:

```text
AI Sandbox is currently an internal developer preview pipeline.
Dry-run only. 未写入权威状态。
AI 输出等待人工审核，不会自动 approve。
```

## Screen 2: Scenario Selection

Purpose: choose or inspect scenario metadata without creating canonical state.

Scenario card:

- title
- public premise
- recommended player count
- tone / era / location
- safety / content notes

Collapsed diagnostics:

- KP-only premise, labeled Keeper-only
- hidden facts, labeled Keeper-only
- source metadata
- scenario fingerprint

Warning:

```text
Selecting a scenario here does not create canonical state.
KP-only premise and hidden facts must not enter player/public previews.
```

The player-facing portion should include only public premise and visible setup
facts. The Keeper-only section may be available to the Keeper/operator, but it
must be collapsed and clearly labeled.

## Screen 3: AI Investigator / Party Setup

Purpose: preview a party of 1-4 AI investigators as artifact plans.

Controls:

- investigator count selector, hard capped at 1-4
- seed field for deterministic preview
- generate/preview button
- future lock/edit buttons

Investigator cards:

- display name
- archetype / occupation
- public background
- investigation style
- motivation
- model profile

Collapsed sections:

- private background per actor
- private preview metadata
- runner actor plans
- party fingerprint

Required warning:

```text
These investigators are artifact-only preview, not canonical actors.
No canonical investigator is created until a future review-gated creation flow exists.
```

The public card must not show private background, hidden clues, KP-only premise,
or other investigator private information.

## Screen 4: Model / Runtime Check

Purpose: keep local runtime expectations explicit before any dry-run call.

Runtime status:

- llama-server expected host/port: `127.0.0.1:8080`
- dev-only shim expected host/port: `127.0.0.1:11500`
- model profile
- Qwen3.6 baseline
- `--reasoning off` requirement
- production `agent=local` disabled

Checks:

- localhost only
- `/v1/models` reachable
- shim reachable
- upstream URL is localhost
- model profile contains no API key or bearer token

Actions:

- copy llama-server start command
- copy dev-only shim start command
- run probe
- continue only if healthy

Product note:

```text
No process orchestration yet. Start and stop llama-server / shim manually.
```

The UI should not silently start model processes in the first product pass.

## Screen 5: Single-Round Sandbox Preview

Purpose: run one non-authoritative dry-run round and collect a report.

Visible context:

- selected scenario/session
- selected actors
- `state_version`
- DB pre-check status
- localhost model/shim status

Primary action:

- Run Single-Round Dry-Run Preview

Expected result:

- `stop_reason=manual_review_required`
- `can_continue=false`
- no DB mutation
- no draft/reviewed/authoritative action created
- dry-run / waiting human review / not authoritative

Progress panel:

- Keeper visible summary export
- Keeper dry-run
- Player visible summaries
- Player dry-runs
- collector/read model
- artifact paths

Safety panel:

- forbidden marker scan
- DB post-check equals pre-check
- visible summary state/context freshness
- player/public output excludes KP-only info

Start Preview must be disabled if the model/shim health check fails or if the
base URL is not localhost.

## Screen 6: Battle Report / Observer View

Purpose: present the run as an observer artifact, not as applied campaign truth.

Battle report cards:

- Keeper proposed adjudication
- Player proposed intents
- dry-run labels
- not authoritative labels
- waiting human review labels

Timeline / round view:

- round index
- actor order
- speaker
- summary/action label
- validation status
- stop reason

Export buttons:

- Markdown
- JSON
- HTML
- screenshot

Collapsed diagnostics:

- fingerprints
- artifact paths
- validation details
- warning codes
- state version

The report must not show raw model output, raw provider envelope, raw context,
source index, relation/coverage spine, private notes, or secret state refs.

## Screen 7: Export / Handoff

Purpose: make artifact export safe and prepare future review-gated progression.

Actions:

- export artifact bundle
- open build-artifacts folder
- compare DB pre/post
- copy run summary

Future handoff:

- send selected proposals to review queue
- only in review-gated mode
- never auto approve
- human approval required before canonical state changes

The export screen should distinguish artifact-only outputs from canonical
campaign records. Nothing on this screen should imply that dry-run output has
been applied.

## Button / State Model

Button states:

- `enabled`: safe action can run now
- `disabled`: required data or health check missing
- `future`: visible but unavailable planned capability
- `danger-confirm`: requires explicit human confirmation
- `running`: operation in progress
- `failed-safe`: stopped without mutation after validation/provider/safety failure

Examples:

- Start Preview is disabled if model/shim is unhealthy.
- Review-gated handoff is disabled until a future mode exists.
- Multi-round Shadow Preview is future until Phase 15E / Phase 15F.
- Production Auto-run is absent or disabled; it should not be a normal visible
  action.
- Auto-run authoritative is not rendered.

## Safety Copy

Exact visible copy examples:

```text
Dry-run only. 未写入权威状态。
AI 输出等待人工审核，不会自动 approve。
这些调查员是 artifact-only preview, not canonical actors。
Production agent=local remains disabled。
KP-only 信息不会进入 player/public preview。
```

These lines should appear near the relevant action, not hidden only in
diagnostics.

## Information Architecture

- First screen should show product state, next action, and safety boundary.
- Diagnostics belong in `<details>` style collapsed regions.
- Long IDs and fingerprints must wrap.
- 1280x720 is the first layout target.
- Chinese-first copy should be used for user-facing guidance, with key English
  technical labels preserved where helpful.
- Debug dumps should not appear first.
- Artifact links and file paths should be visible, but raw JSON should not be
  dumped by default.

## Non-Goals

- production provider enablement
- autonomous authoritative campaign runner
- full React migration
- scenario import system
- canonical investigator creation
- model process manager
- combat/SAN automation
- review-gated mutation
- multi-round runner implementation
- production API route
- Electron route wiring in this phase

## Implementation Phases

### Phase 15D: Dev-only AI Sandbox landing page artifact

- Static local HTML combining links to selection and battle report artifacts.
- Shows current pipeline state and safety boundaries.
- No route.
- No runtime execution.
- No production UI.

### Phase 15E: Multi-round shadow preview contract

- Dataclasses and tests only.
- Explicit drift warning.
- Hard max round cap.
- No model call.

### Phase 15F: Multi-round shadow preview prototype

- Synthetic round memory only.
- Dry-run reports only.
- No canonical state mutation.

### Phase 16A: Review-gated handoff design

- Design how selected proposals could enter review queue.
- Human approval required before canonical state changes.
- No auto approve.

### Phase 16B+: Production UI route only after safety gates

- Only after artifact flow, health checks, secret boundaries, and review-gated
  handoff are proven.
- Production local provider remains disabled until explicitly reviewed.

## Acceptance Criteria Before Product UI

- Runbook reproducible.
- Selection visual smoke stable.
- Battle report visual smoke stable.
- Local model health check design reviewed.
- Live preview DB pre/post remains unchanged.
- No forbidden marker scan failures.
- Clear product labels on every screen.
- Human can distinguish artifact-only vs canonical state.
- Product UI design reviewed.
- Review-gated handoff design exists before any authoritative progression UI.

## Recommended Next Step

Next should be **Phase 15D: Dev-only AI Sandbox landing page artifact**.

It should be a static local HTML artifact that links to or summarizes the
selection preview and battle report outputs. It should not be a production UI
route, should not create canonical actors, should not call a model, and should
not write DB state.
