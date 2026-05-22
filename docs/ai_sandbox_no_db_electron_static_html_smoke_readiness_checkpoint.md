# AI Sandbox No-DB Electron Static HTML Smoke Readiness Checkpoint

## Scope

This is a docs-only checkpoint, not implementation.

It summarizes the Phase 21P no-DB saved-static-html smoke helper and its evidence. It does not change the Electron default route, does not start FastAPI, does not create sqlite DB state, does not read production DB state, does not call provider/model/shim code, does not enqueue review, does not mutate canonical state, and does not update behavior memory.

The checkpoint also prevents overclaiming: the captured screenshot is visual evidence for static HTML rendering, not app route integration evidence.

## Phase 21P Evidence

- saved-static-html file mode has been implemented.
- Helper path: `scripts/visual_smoke_no_db_electron_static_html.py`.
- Test path: `tests/test_ai_sandbox_no_db_electron_static_html_smoke.py`.
- Required guards: `--smoke-no-db` and `--smoke-no-service-start`.
- Source-only smoke works with `--skip-screenshot`.
- Optional Edge screenshot works.
- Screenshot evidence: `1280x720`, `236024` bytes.
- no sqlite DB created.
- FastAPI service started: no.
- Electron default route changed: no.
- Production DB touched: no.
- Real provider touched: no.
- Canonical mutation: no.
- Behavior memory updated: no.

## What This Proves

- A saved static AI Sandbox shell HTML artifact can be checked with no DB writes.
- The helper can enforce `--smoke-no-db`.
- The helper can enforce `--smoke-no-service-start`.
- The helper can reject remote URL targets, path traversal, and `data/coc_runner.db`.
- Required safety text can be verified before screenshot capture.
- Forbidden marker checks can fail closed.
- Misleading wording checks can fail closed.
- Local browser screenshot capture can render the static HTML surface without starting FastAPI.
- The screenshot is useful visual evidence for the static shell surface.

## What This Does Not Prove

- This is not app route integration evidence.
- This is not proof of `/app/internal/ai-sandbox` being served inside Electron.
- This is not packaged route behavior evidence.
- This is not artifact discovery runtime evidence.
- This is not review handoff UI runtime evidence.
- This is not replay viewer UI runtime evidence.
- This is not production route promotion evidence.

Route source smoke remains the route safety evidence. Static HTML screenshot evidence remains visual evidence only.

## Go / No-Go

Go:

- Continue product hardening from the static visual evidence base.
- Keep route source smoke as route safety evidence.
- Proceed to artifact discovery contract/design before runtime artifact loading.
- Keep generated screenshots and smoke reports unstaged.

No-Go:

- Do not treat the static screenshot as app route integration evidence.
- Do not add artifact runtime discovery yet.
- Do not add a file watcher.
- Do not start FastAPI from this helper.
- Do not create sqlite DB state.
- Do not change the Electron default route.
- Do not enqueue review.
- Do not mutate canonical state.

## Recommended Next Step

Next should be **Phase 22A: artifact discovery contract**.

It should remain pure dataclasses/tests first. It should define artifact discovery inputs, source roots, manifest candidates, safety badges, and no-runtime-read boundaries without reading real artifacts yet.
