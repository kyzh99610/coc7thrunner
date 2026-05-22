# AI Sandbox Internal Shell Route Visual Readiness Checkpoint

## Scope

This is a readiness checkpoint, not implementation.

It summarizes the dev-only route scaffold and route source visual smoke. There is currently no Electron default route change, no file discovery, no DB/provider/review/canonical mutation, and no production UI promotion.

The goal is to decide whether the route can proceed to Electron smoke target URL validation.

## Current Chain

```text
route scaffold design
-> explicit internal flag
-> isolated GET route scaffold
-> static fixture/view model render
-> route source visual smoke
```

The current chain keeps the AI Sandbox route dev-only, flag-gated, GET-only, and static fixture driven.

## Evidence

Phase evidence:

- Phase 21J dev-only GET route scaffold.
- Phase 21K route visual/source smoke.

Reported evidence:

- Phase 21J targeted suite `372 passed`.
- Phase 21K route smoke tests `51 passed`.
- Phase 21K targeted suite `397 passed`.
- disabled default route: 404.
- enabled route: HTML source checks pass.
- no POST endpoint.
- no Electron default route change.
- no production DB touched.
- no real provider touched.
- no canonical mutation.
- no behavior memory update.

## What Works Now

- `enable_internal_ai_sandbox_shell` exists.
- default false.
- explicit opt-in route behavior.
- `/app/internal/ai-sandbox`.
- GET-only static route.
- disabled route does not build fixture.
- enabled route uses `build_sample_artifact_browser_view_model()`.
- enabled route uses `AiSandboxInternalShellViewModelAdapter`.
- source visual smoke required text checks.
- forbidden marker checks.
- misleading wording checks.
- no file discovery.
- no DB/provider/review/table-loop coupling.
- no POST/mutation endpoint.

## What Is Still Not Proven

- Electron smoke target URL for this route.
- browser screenshot of route output.
- route-level screenshot smoke.
- route packaged behavior in internal launcher.
- file discovery runtime.
- artifact folder opening.
- real artifact browser runtime data.
- review handoff UI runtime.
- replay viewer UI runtime.
- production-safe packaging behavior.

## Electron Smoke Boundary

- Electron smoke may only use explicit `--smoke-target-url`.
- Do not change Electron default route.
- Do not add Electron route registration.
- Do not start provider/model.
- Do not read production DB.
- Missing browser should not block source-level readiness.
- Screenshot smoke is evidence only, not production UI promotion.

## Go / No-Go

Go:

- Proceed to Phase 21M Electron smoke target URL only if the existing harness can point to the enabled dev-only route safely.
- Route must stay behind explicit flag.
- No Electron default route change.
- No file discovery.
- No provider.
- No DB.
- No review enqueue.
- Boundary phrase: no review enqueue.
- No canonical mutation.
- Boundary phrase: no canonical mutation.

No-Go:

- No production UI promotion.
- No default Electron route change.
- No artifact runtime loader.
- No file watcher.
- No POST route.
- No review handoff execution.
- No canonical progression.

## Recommended Phase 21M

If safe:

- Run Electron smoke target URL against `/app/internal/ai-sandbox` with explicit internal flag/test server config.
- Capture screenshot if browser available.
- Source checks remain mandatory.
- Write artifacts under `build-artifacts/local-model-baseline/phase21m/`.
- Do not stage artifacts.

If route cannot be enabled in Electron smoke without unsafe config:

- Write skip report and continue route design/product work.

## Recommended Next Step

Next should be **Phase 21M: Electron smoke target URL for dev-only AI Sandbox route** if the harness supports explicit target URL and a flag-enabled test app.

Otherwise skip safely and continue non-Electron product work.
