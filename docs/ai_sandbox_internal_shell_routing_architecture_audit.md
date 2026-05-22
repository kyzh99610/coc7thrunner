# AI Sandbox Internal Shell Routing Architecture Audit

## Scope

This is an audit/design-only checkpoint for the existing routing, Electron, and internal shell architecture.

This phase does not implement a route, change Electron routing, write a component, read files as runtime behavior, write DB state, call a provider, enqueue review, or mutate canonical state.

The purpose is to decide whether a future AI Sandbox internal shell route scaffold can be safely isolated behind an explicit internal boundary.

## Search Method

The audit used repository-local source search and read-only inspection.

Search keywords included:

- Electron / electron / BrowserWindow / preload
- route / router / APIRouter / include_router
- internal shell / internal-shell
- dev-only / feature flag / feature_flag
- vite / react / tsx / jsx
- Static / html / app/
- visual smoke / static mock

Audited areas included:

- `desktop/electron/main.cjs`
- `desktop/electron/package.json`
- `desktop/react_renderer/react-shell-app.js`
- `src/coc_runner/main.py`
- `src/coc_runner/config.py`
- `src/coc_runner/api/routes/web_app.py`
- `tests/test_web_app_shell_ui.py`
- Phase 21 static mock, visual smoke, browser contract, fixtures, and view-model adapter files

## Existing Architecture Findings

- Electron wrapper: found. `desktop/electron/main.cjs` creates a `BrowserWindow`, starts or reuses the local FastAPI service, and loads a local HTTP URL.
- Electron smoke harness: found. The Electron entry supports `--smoke-json`, `--smoke-screenshot-file`, `--smoke-target-url`, and `--smoke-ready-text`, with local HTTP target restrictions.
- Existing React renderer shell: found. `desktop/react_renderer/react-shell-app.js` is served from `/app/experimental-ai-demo/react-shell-assets/...` and mounted by the experimental React shell page.
- Existing renderer route system: partial. `src/coc_runner/api/routes/web_app.py` owns `/app` and contains the existing experimental React shell routes.
- Existing internal shell route entry: partial. The current route is an experimental supervised review shell under `/app/experimental-ai-demo/react-shell`, not an AI Sandbox route.
- Existing dev-only feature flag pattern: partial/insufficient evidence. There is `enable_internal_ai_table_loop_api`, plus local LLM and smoke flags, but no clear reusable internal route flag pattern for a new AI Sandbox child route was found.
- Existing static render path: found for dev artifacts through CLI renderers, including the Phase 21D static HTML mock, but not as an app route.
- UI test harness: found. `tests/test_web_app_shell_ui.py` validates the existing web app and React shell routes.
- Visual smoke pattern: found. Electron smoke and Phase 21E static mock visual smoke both provide useful patterns.
- Production API/UI/table-loop coupling risk: found. `web_app.py` imports session service, local LLM service, and route handlers that can start sessions or run supervised demo actions. A future AI Sandbox route must avoid pulling those mutation paths into the new scaffold.

Findings not established:

- No proven AI Sandbox dev-only child route exists.
- No proven internal flag gate exists specifically for a new AI Sandbox route.
- No proven route implementation path exists that renders only `build_sample_artifact_browser_view_model()` without touching services.
- Do not implement scaffold until the route boundary is clarified.

## Route Isolation Assessment

| Area | Status | Evidence | Risk |
| ---- | ------ | -------- | ---- |
| dev-only flag | partial | Settings contains `enable_internal_ai_table_loop_api`; Electron smoke has local flags. | No reusable AI Sandbox route flag was proven. |
| route registration | partial | `src/coc_runner/main.py` includes `web_app_router`; `/app` routes are centralized. | Adding a route directly to `web_app.py` could expose it with the production app router. |
| renderer isolation | partial | React shell assets are local files with route-served assets. | Existing renderer is tied to experimental demo state and action endpoints. |
| Electron route exposure | partial | Electron can load a smoke target local URL. | A new route could be exposed if not gated before Electron points to it. |
| API boundary | partial | FastAPI route tests exist and dependencies are explicit. | Existing `/app` route module imports DB-backed services and local LLM dependencies. |
| DB/provider imports | partial | Static mock and adapter avoid DB/provider; existing `web_app.py` does not. | New scaffold must not import or call provider, DB, review, or table-loop paths. |
| visual smoke harness | ready | Electron smoke and Phase 21E visual smoke exist. | Route-level smoke still needs separate checks. |
| testability | ready | Existing TestClient and source visual smoke patterns are strong. | Tests must assert the new route is hidden unless explicitly enabled. |
| ability to render static fixture only | partial | `build_sample_artifact_browser_view_model()` and adapter exist. | No route-level adapter-only render path exists yet. |

## Safe Route Scaffold Requirements

Any future route scaffold must satisfy all of the following:

- hidden behind explicit internal flag
- consumes only `build_sample_artifact_browser_view_model()`
- uses `AiSandboxInternalShellViewModelAdapter`
- no file reads
- no DB reads
- no network
- no provider
- no review enqueue
- no mutation callbacks
- disabled actions inert
- source text tests
- import boundary tests
- visual smoke update
- no production route exposure
- no canonical mutation
- no behavior memory update

## Risks

- Accidentally exposing the route in a production build.
- Importing DB/provider/review modules into renderer or route code.
- Letting the route become a source of truth instead of an artifact/ref display surface.
- Disabled controls accidentally receiving mutation callbacks.
- File discovery sneaking into the first scaffold.
- Artifact browser output being mistaken for canonical session state.
- Review handoff preview being mistaken for review enqueue.
- Electron smoke target support being treated as proof that route isolation is already solved.
- Reusing existing experimental demo route code and inheriting session/service/local LLM coupling.

## Go / No-Go

Go only if:

- route isolation is clear
- dev-only flag pattern exists or can be introduced without production exposure
- route can render static fixture without file/network/DB
- tests can assert disabled actions inert
- import boundary can be enforced

No-Go if:

- Electron routing architecture is unclear
- dev-only flag architecture is absent or unclear
- route scaffold would require production routing changes
- scaffold would require file reads or DB/API access
- renderer imports provider/DB/review/table-loop modules

Current assessment: No-Go for immediate implementation. The repository has useful Electron, web app, React shell, TestClient, and visual smoke patterns, but the AI Sandbox-specific dev-only route isolation is still partial/unknown.

## Recommended Next Step

Next should be **Phase 21I-b: internal shell route scaffold design refinement**.

That phase should define the exact internal flag, route registration boundary, import boundary, fixture-only render adapter, and tests before any route/component implementation.
