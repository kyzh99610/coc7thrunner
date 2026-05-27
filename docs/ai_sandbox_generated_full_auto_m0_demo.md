# AI Sandbox Generated Full-Auto M0 Demo

## What This Demo Proves

This M0 demo proves a local, dev-only, mock-provider generated full-auto chain:

- mock-provider generated scenario
- mock-provider generated party
- AI KP + AI PL full-auto multi-round run
- generated JSON-first run artifact
- Markdown preview and run summary
- standalone HTML report
- visual smoke report
- generated full-auto M0 demo index
- manifest with artifact sizes and fingerprints
- artifact-only / non-authoritative boundaries

It is designed as a stable local demo bundle that can be rebuilt, opened, and shown without touching production state.

## What This Demo Does Not Prove

This M0 demo does not prove:

- real provider quality
- real localhost provider integration
- production route integration
- DB or canonical mutation
- review enqueue behavior
- table-loop integration
- Electron default route behavior
- model/shim/Ollama/llama.cpp startup

It is not production route evidence and not real provider proof.

## Build The Bundle

Run from the repository root:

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

## Run Bundle Visual Smoke

Run from the repository root:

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

## Open The Demo

Open this generated file locally:

```text
build-artifacts\local-model-baseline\phase26a\generated-full-auto-m0-demo-index.html
```

The index links to the run JSON, Markdown preview, run summary, HTML report, visual smoke report, and manifest.

## Safety Boundary

- Sandbox only
- Mock provider only
- Artifact-only / non-authoritative
- Requires human review for handoff
- No real provider
- No DB write
- No review enqueue
- No canonical mutation
- No table-loop
- No behavior memory update
- Keep generated artifacts unstaged

Generated artifacts under `build-artifacts/` are local evidence only and should not be committed.
