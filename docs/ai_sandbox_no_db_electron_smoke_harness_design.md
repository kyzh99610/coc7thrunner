# AI Sandbox No-DB Electron Smoke Harness Design

## Scope

This is docs/design-only.

The goal is to design a future no-DB Electron smoke harness for browser screenshot evidence of the AI Sandbox dev-only route. This phase does not implement the harness, does not change Electron main, does not change the Electron default route, does not write DB state, does not read production DB state, does not call a provider, does not start shim/model processes, does not enqueue review, and does not mutate canonical state.

## Problem Statement

Phase 21M found that the existing Electron harness supports explicit `--smoke-target-url`.

The same harness currently creates a smoke sqlite DB when smoke mode starts. That violates the AI Sandbox route smoke `no DB write` boundary.

Phase 21N recorded the skip as correct fail-closed behavior. A future screenshot path is still useful, but it must not create sqlite DB state just to obtain browser evidence.

## Design Options

### Option A: attach-to-existing-server mode

Electron only opens an explicit `--smoke-target-url`.

It does not start FastAPI. It requires the operator or test harness to provide an already-running local URL. It must verify localhost-only targets and must not create DB state.

Evidence value: highest for route screenshot evidence when an external no-DB route server already exists.

Safety risk: medium, because the external server could be misconfigured or could point at a DB-backed app.

Implementation complexity: medium, because Electron smoke must skip service startup while still validating target safety.

What it proves: the Electron shell can render an already-served AI Sandbox route URL.

What it does not prove: that the packaged app can safely start and serve the route without DB writes.

### Option B: saved-static-html file mode

Electron opens a saved HTML file generated from the existing static mock or route source dump.

It does not start FastAPI and does not use DB state. It is useful for visual-only screenshot evidence and can reuse source checks before capture.

Evidence value: medium for visual/browser layout evidence.

Safety risk: low, because the file is explicit, local, and does not require app service startup.

Implementation complexity: low, because the existing static mock visual smoke already captures local files.

What it proves: Electron can render the AI Sandbox shell surface safely as browser-visible HTML.

What it does not prove: actual route serving or app route integration.

### Option C: no-DB ephemeral test server mode

A tiny static HTTP server serves already-rendered route HTML.

It does not start the app DB, does not import the FastAPI app, and does not call providers. It gives browser-shell screenshot evidence over HTTP without app integration.

Evidence value: medium for URL-based browser smoke.

Safety risk: low to medium, because it introduces a server process but avoids the app service and DB.

Implementation complexity: medium, because lifecycle, port choice, localhost validation, and cleanup must be tested.

What it proves: Electron can render the AI Sandbox shell surface from a local HTTP URL.

What it does not prove: actual route integration, route flagging, or packaged app behavior.

## Recommended Design

Recommended first: **saved-static-html file mode**.

It is the safest first step because it keeps the `no DB write` boundary, avoids FastAPI startup, avoids provider/model/shim startup, and does not change the Electron default route. It should keep screenshot evidence separate from route integration evidence and preserve route source smoke as the main route safety proof.

Attach-to-existing-server mode can follow later only if the existing server is explicitly known to be no-DB and flag-enabled. The no-DB ephemeral test server mode is a useful fallback if URL-based browser evidence becomes more important than file-mode evidence.

## Proposed Flags

Future Electron smoke flags should include these candidates:

- `--smoke-no-service-start`.
- `--smoke-no-db`.
- `--smoke-target-url`.
- `--smoke-target-file`.
- `--smoke-json`.
- `--smoke-screenshot-file`.
- `--smoke-ready-text`.

Behavior:

- `--smoke-no-db` fails closed if the harness would create sqlite DB state.
- `--smoke-no-service-start` prevents FastAPI startup.
- Exactly one of target URL or target file must be supplied.
- Target URL must be localhost HTTP.
- Target file mode must use an explicit local file path.
- No Electron default route changes.

## Safety Requirements

- No sqlite DB creation.
- No production DB access.
- No FastAPI service startup in no-service mode.
- No provider/model/shim startup.
- No review enqueue.
- No canonical mutation.
- No behavior memory update.
- Localhost-only URL.
- No remote URL.
- Explicit target only.
- No Electron default route change.
- Screenshot is evidence only, not production promotion.

## Source and Screenshot Checks

Required text:

- AI Sandbox.
- Sandbox only.
- Artifacts only.
- Not authoritative.
- No canonical mutation.
- No DB write.
- No provider required.
- No review enqueue.
- No behavior memory update.
- Requires human review.
- Artifact Browser.
- Disabled until explicit preflight.
- not DraftAction.
- not ReviewedAction.

Forbidden markers:

- raw_context.
- raw_provider_envelope.
- raw_model_output.
- session_json.
- private_notes.
- secret_state_refs.
- AI_PLAYER_SECRET_MARKER.
- authoritative_apply.
- enqueue_review.
- approve_action.
- table_loop.
- production_ai_enabled.
- autonomous_canonical.
- canonical_progression.
- production UI route enabled.
- real provider started.
- review was enqueued.
- canonical state updated.
- behavior memory updated.

## Test Plan for Future Implementation

- no-DB flag refuses DB creation.
- no-service flag does not start FastAPI.
- target URL required unless target file is provided.
- remote target URL rejected.
- target file path traversal rejected.
- Electron default route unchanged.
- smoke JSON written.
- screenshot path written when browser available.
- source checks pass on safe HTML.
- forbidden marker checks fail closed.
- missing browser can skip screenshot without failing source checks.
- helper source has no provider/DB/review/table-loop imports.

## Go / No-Go

Go:

- Proceed to implementation only for a no-DB smoke mode that does not start FastAPI or create sqlite DB state.
- Keep implementation optional/manual if environment-specific.
- Keep artifacts unstaged.

No-Go:

- No DB-writing Electron smoke for AI Sandbox route.
- No weakening no-DB boundary for screenshot.
- No production route promotion.
- No default route change.
- No provider/model startup.
- No review enqueue.
- No canonical mutation.

## Recommended Next Step

Next should be **Phase 21P: no-DB Electron smoke harness scaffold with saved-static-html mode**, only after this design is accepted.

It should be tested with temp HTML and source checks. It should not start FastAPI or create sqlite DB.
