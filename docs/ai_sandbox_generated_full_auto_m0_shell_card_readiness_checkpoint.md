# AI Sandbox Generated Full-Auto M0 Shell Card Readiness Checkpoint

## Scope

This is a lightweight docs-only checkpoint. It does not extend runtime generation,
the full-auto loop, artifact discovery, routes, provider transport, review flow,
or canonical state. It records that the generated full-auto M0 demo is now
visible from the dev-only internal shell card and covered by static/route source
smoke.

## M0 Demo Bundle Status

The generated full-auto M0 demo bundle can be rebuilt with:

```powershell
.\.venv\Scripts\python.exe scripts\build_generated_full_auto_m0_demo_bundle.py `
  --output-dir build-artifacts\local-model-baseline\phase26a `
  --players 3 `
  --max-rounds 3 `
  --mock-provider `
  --sandbox-only-ack `
  --artifact-only-ack `
  --generated-scenario-ack `
  --generated-party-ack `
  --non-authoritative-ack `
  --no-db-write `
  --no-real-provider `
  --no-review-enqueue `
  --no-canonical-mutation `
  --no-table-loop `
  --skip-screenshot
```

The generated full-auto M0 demo visual smoke can be rerun with:

```powershell
.\.venv\Scripts\python.exe scripts\visual_smoke_generated_full_auto_m0_demo_bundle.py `
  --index-html build-artifacts\local-model-baseline\phase26a\generated-full-auto-m0-demo-index.html `
  --manifest-json build-artifacts\local-model-baseline\phase26a\generated-full-auto-m0-demo-manifest.json `
  --report-html build-artifacts\local-model-baseline\phase26a\generated-provider-full-auto-report.html `
  --output-dir build-artifacts\local-model-baseline\phase26b `
  --width 1280 `
  --height 720 `
  --skip-screenshot
```

Open this local index after rebuilding the bundle:

```text
build-artifacts\local-model-baseline\phase26a\generated-full-auto-m0-demo-index.html
```

## Internal Shell Card Status

The dev-only internal shell now exposes a static M0 demo entry with:

- title: `Generated Full-Auto M0 Demo`
- status: `Ready`
- subtitle: `Mock-provider cyber-cricket preview`
- path label for `generated-full-auto-m0-demo-index.html`
- path label for the generated M0 manifest
- command label for `build_generated_full_auto_m0_demo_bundle.py`
- command label for `visual_smoke_generated_full_auto_m0_demo_bundle.py`

The card proves the operator-facing entry exists for:

- generated scenario
- generated party
- AI KP + AI PL multi-round run
- HTML report
- visual smoke
- index/manifest

## Shell, Static, And Route Coverage

The M0 shell card is covered across these dev-only surfaces:

- view-model adapter props include the M0 demo card.
- static mock HTML renders the M0 demo card.
- static mock visual smoke requires the M0 demo card text and disabled actions.
- dev-only route source smoke requires the M0 demo card text.

This proves the M0 entry is not only a data object; it is visible in both the
static mock and the dev-only route HTML when the internal shell flag is enabled.

## Safety Boundaries

The M0 shell card and bundle remain:

- sandbox only
- mock provider only
- artifact-only
- non-authoritative
- no DB write
- no real provider
- no review enqueue
- no canonical mutation
- no table-loop
- requires human review for handoff

No production DB, provider, route promotion, review enqueue, canonical mutation,
table-loop, process manager, or behavior memory update is proven or enabled by
this checkpoint.

## Remaining Real-Provider Handoff

Real-provider evidence still requires a separate operator-controlled handoff:

- operator-provided localhost endpoint
- operator-verified endpoint
- shim/model manually started
- max 1-2 rounds first
- max 1–2 rounds first
- no process manager
- no retry
- raw body never persisted
- no DB write
- no review enqueue
- no canonical mutation
- no table-loop

The existing manual handoff remains the correct entry point when the operator is
ready:

```powershell
.\.venv\Scripts\python.exe scripts\run_generated_provider_full_auto_real_provider_manual_smoke.py `
  --base-url http://127.0.0.1:<PORT>/<ENDPOINT> `
  --players 2 `
  --max-rounds 1 `
  --output-dir build-artifacts\local-model-baseline\phase25g `
  --localhost-provider-ack `
  --shim-model-already-running-ack `
  --operator-verified-endpoint-ack `
  --raw-body-never-persisted-ack `
  --no-process-manager `
  --no-retry `
  --no-db-write `
  --no-review-enqueue `
  --no-canonical-mutation `
  --no-table-loop `
  --skip-screenshot
```

## Next Decision

Choose one direction:

- run one manual real-provider smoke with explicit endpoint and acknowledgements,
- continue productizing internal shell dev-only navigation,
- start improving scenario/party quality for the M0 demo.

