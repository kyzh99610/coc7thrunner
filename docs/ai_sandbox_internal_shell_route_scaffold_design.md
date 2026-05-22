# AI Sandbox Internal Shell Route Scaffold Design

## Scope

This is a docs/design-only refinement.

This phase does not implement a route, change Electron routing, write a component, read the filesystem, write DB state, call a provider, enqueue review, or mutate canonical state.

The goal is to lock the smallest safe plan for a future Phase 21J route scaffold implementation.

## Prior Audit Summary

Phase 21I-audit found reusable infrastructure, but not enough route isolation evidence for immediate implementation.

- Electron wrapper found.
- FastAPI `/app` routes found.
- Experimental React shell found.
- TestClient route tests found.
- Visual smoke patterns found.
- AI Sandbox-specific dev-only child route not proven.
- Explicit internal flag not proven.
- Fixture-only route render path not proven.
- Immediate implementation was No-Go.

## Proposed Scaffold Boundary

The future scaffold should be a dev-only route only.

Boundary:

- Hidden behind explicit internal flag.
- No production exposure.
- Route consumes only `build_sample_artifact_browser_view_model()`.
- Route uses `AiSandboxInternalShellViewModelAdapter`.
- Route renders static fixture view only.
- No file reads.
- No DB reads.
- No network.
- No provider.
- No review enqueue.
- No mutation callbacks.
- Disabled actions inert.
- No canonical mutation.
- No behavior memory update.

The scaffold must stay a read-only display surface. It must not discover artifacts, execute review actions, start local providers, or become a source of truth.

## Proposed Flag Design

Future flag candidate:

- `enable_internal_ai_sandbox_shell`
- default false
- explicit opt-in only
- test override allowed only through TestClient/app settings fixture
- production default false
- route returns 404 or disabled page when false
- route visible only when true

This stage does not implement the flag.

Next implementation tests must prove:

- disabled by default
- enabled only with explicit setting
- no provider/DB imports when disabled if feasible
- production default remains false

## Proposed Route Registration

Prefer a new isolated route module:

- `src/coc_runner/api/routes/ai_sandbox_internal_shell.py`

Avoid adding AI Sandbox scaffold logic directly into existing supervised demo route paths.

Proposed route shape:

- path: `/app/internal/ai-sandbox`
- GET-only render route
- No POST routes
- no mutation endpoints
- no review/action endpoints
- no file discovery endpoint
- no artifact runtime loader

If the existing app includes routers unconditionally, the route handler itself must reject when `enable_internal_ai_sandbox_shell` is false.

If a separate router can be registered conditionally without production exposure, that is preferred, but the disabled-by-default behavior must still be covered by tests.

## Proposed Render Strategy

Generate HTML from internal shell props/view model.

Render strategy:

- Reuse copy and section structure from the Phase 21D static mock.
- Use `build_sample_artifact_browser_view_model()` as the only data source.
- Adapt through `AiSandboxInternalShellViewModelAdapter`.
- Return simple static HTML for the first scaffold.
- No React runtime required in the first scaffold unless later architecture review proves it safer.
- HTML escape dynamic text.
- No external JS.
- No file reads.
- No network.

Route output must include:

- AI Sandbox
- Sandbox only
- Artifacts only
- Not authoritative
- No canonical mutation
- No DB write
- No provider required
- No review enqueue
- No behavior memory update
- Disabled until explicit preflight
- not DraftAction
- not ReviewedAction

## Import Boundary

Future route module may import:

- `build_sample_artifact_browser_view_model`
- `AiSandboxInternalShellViewModelAdapter`
- safe stdlib HTML escaping helpers
- FastAPI router types only if needed

Future route module must not import:

- `SessionService`
- repositories
- DB/session state service
- provider/shim/model process modules
- local LLM service
- review/approve/action execution modules
- table-loop modules
- production local-provider enablement modules

The route must not depend on `build-artifacts/`, `data/coc_runner.db`, or any production DB path.

## Test Plan

Future implementation tests must cover:

- route disabled by default
- route enabled only with explicit flag
- route returns HTML when enabled
- route source contains required safety text
- route source includes all sections
- disabled actions inert
- no POST/mutation route
- import boundary source scan
- no DB/provider/review/table-loop imports
- no file reads
- no canonical mutation wording
- no behavior memory update wording
- TestClient route tests
- route visual smoke source checks
- optional screenshot smoke through Electron smoke target URL

The first test should prove that the route uses only static fixture/view-model data.

## Visual Smoke Plan

Future route smoke should reuse Phase 21E required text checks.

Add route-specific checks:

- `route_enabled=true` only in test/dev config
- `ui_route_changed=true` only for dev-only scaffold
- `production exposure=false`
- route still reports no DB/provider/review/canonical/behavior-memory activity

Screenshot behavior:

- screenshot optional
- missing browser is not a blocker if source checks pass
- Electron should be used only through smoke target URL
- do not change Electron default launch route in the first scaffold

## Implementation No-Go Conditions

Do not implement route if:

- flag injection path is unclear
- route registration requires production exposure
- implementation requires importing DB/provider/review/table-loop code
- implementation requires reading artifact files
- implementation requires Electron routing changes
- implementation requires mutation callbacks
- TestClient cannot prove disabled-by-default behavior

## Recommended Phase 21J

If no blocker:

- implement `enable_internal_ai_sandbox_shell`
- add isolated GET route scaffold
- render static fixture view only
- add TestClient tests
- add source visual smoke
- no file discovery
- no route POSTs
- no Electron default route change

If blocker:

- create another audit/design phase instead

## Go / No-Go

Go:

- proceed to Phase 21J route scaffold only if flag and isolated GET route can be added safely

No-Go:

- no file discovery
- no artifact runtime loader
- no React runtime work
- no production exposure
- no provider
- no DB
- no review enqueue
- no canonical mutation

## Recommended Next Step

Next should be **Phase 21J: dev-only AI Sandbox internal shell GET route scaffold** only if the design can be implemented with isolated flag + GET route + static fixture view.

Otherwise continue design/audit.

Do not implement file discovery or runtime artifact loading yet.
