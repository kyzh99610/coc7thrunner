# AI Sandbox Generated Full-Auto M0 Status And Real-Provider Handoff

## M0 Status

The generated full-auto M0 demo is now a reproducible local mock-provider cyber-cricket demo:

- generated scenario works with mock provider
- generated party works with mock provider
- full-auto AI KP + 2-4 AI PL multi-round run works with mock provider
- JSON/MD/HTML report works
- visual smoke works
- demo index/manifest works
- the bundle remains sandbox only, artifact-only, and non-authoritative

## Rebuild Command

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

## Visual Smoke Command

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

## File To Open

```text
build-artifacts\local-model-baseline\phase26a\generated-full-auto-m0-demo-index.html
```

## Current Boundaries

- sandbox only
- mock provider only
- artifact-only
- non-authoritative
- no DB write
- no review enqueue
- no canonical mutation
- no table-loop
- no production UI route
- no Electron default route change
- no behavior memory update

## Real-Provider Handoff Checklist

Before a real local provider smoke, the operator must:

- start shim/model manually
- verify endpoint manually
- provide localhost base URL
- run max 1-2 rounds first
- confirm raw body never persisted
- confirm no process manager
- confirm no retry
- confirm no DB write
- confirm no review enqueue
- confirm no canonical mutation
- confirm no table-loop

Use the existing manual smoke helper:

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

## No-Go

- do not guess endpoint
- do not start model from tool
- do not start shim/Ollama/llama.cpp from tool
- do not use non-localhost
- do not touch production DB
- do not promote to production UI
- do not enqueue review
- do not mutate canonical state

## Next Recommendation

One direction only: either the operator provides endpoint/acks for one manual smoke, or continue productizing the M0 demo into a dev-only internal shell link/card.
