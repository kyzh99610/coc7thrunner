# AI Sandbox Internal Shell Route Electron Smoke Skip Checkpoint

## Scope

This is a docs-only checkpoint, not implementation.

It summarizes the Phase 21M Electron smoke preflight and skip result. It does not change the Electron harness, does not change the Electron default route, does not read or write DB state, does not call a provider, does not enqueue review, and does not mutate canonical state.

The goal is to prevent future work from treating this skip as a product blocker while preserving why the current Electron smoke cannot run inside the no DB write boundary.

## Current Route Chain

```text
explicit internal flag
-> dev-only GET route
-> TestClient route source smoke
-> Electron smoke preflight
-> fail-closed skip because harness writes smoke sqlite DB
```

The route remains `/app/internal/ai-sandbox`, GET-only, flag-gated, and static fixture driven.

## Phase 21M Evidence

- Helper path: `scripts/visual_smoke_internal_shell_route_electron.py`.
- Test path: `tests/test_ai_sandbox_internal_shell_route_electron_smoke.py`.
- Focused tests: `27 passed`.
- Targeted suite: `326 passed`.
- Preflight found `--smoke-target-url`.
- Electron smoke skipped.
- Skip reason: the current harness creates smoke sqlite DB state, which is a DB write.
- Skip report paths:
- `build-artifacts/local-model-baseline/phase21m/ai-sandbox-route-electron-smoke-skip.md`.
- `build-artifacts/local-model-baseline/phase21m/ai-sandbox-route-electron-smoke-skip.json`.
- Electron default route changed: no.
- production DB touched: no.
- real provider touched: no.
- canonical mutation: no.
- behavior memory updated: no.

## Why Skip Is Correct

- Phase 21L allowed Electron smoke only if explicit target URL could be used safely.
- Phase 21M retained the no DB write boundary.
- The existing harness creating smoke sqlite DB state violates that boundary.
- Running it anyway would blur test evidence and DB-write boundary.
- fail-closed skip preserves safety.
- skip is evidence of boundary enforcement, not product failure.

## What Still Works

- Route disabled by default.
- Route enabled via explicit internal flag.
- `/app/internal/ai-sandbox`.
- GET-only.
- no POST.
- Source route visual smoke.
- Required text checks.
- Forbidden marker checks.
- Misleading wording checks.
- Static fixture/view model render.
- No file discovery.
- No DB/provider/review/table-loop route coupling.

## What Is Still Not Proven

- Electron screenshot of route output.
- Electron packaged route behavior.
- no-DB Electron smoke harness.
- Browser-level route rendering under app shell.
- Artifact runtime discovery.
- Review handoff UI runtime.
- Replay viewer UI runtime.
- Production-safe packaging behavior.

## Go / No-Go

Go:

- Continue non-Electron product hardening.
- Consider future no-DB Electron smoke harness design.
- Keep route source smoke as current route safety evidence.

No-Go:

- Do not run existing Electron smoke if it writes DB.
- Do not weaken no-DB boundary just to get screenshot.
- Do not change Electron default route.
- Do not add file discovery.
- Do not promote route to production.
- Do not add review enqueue or canonical mutation.

## Recommended Next Step

Next should be **Phase 21O: no-DB Electron smoke harness design** if the goal is browser screenshot evidence.

This should be docs/design-only first. It should design a smoke mode that attaches to an already-running flag-enabled test app or consumes saved static route HTML, without creating sqlite DB.

Do not implement it yet.
