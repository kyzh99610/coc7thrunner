# AI Sandbox Generated Full-Auto System Audit

## Executive Summary

- M0 mock-provider cyber-cricket demo: achieved / mostly achieved. The repo can
  generate scenario, generate party, run AI KP + 2-4 AI PL turns, write JSON/MD,
  render HTML, smoke the report, and build an index/manifest bundle.
- Real-provider full chain: fake-server proven, real localhost not proven.
- Product/internal shell: the M0 card is visible in dev-only shell props, static
  mock HTML, and dev-only route HTML, but there is no click-to-run launcher yet.
- Canonical/review integration: intentionally not implemented; all outputs stay
  artifact-only and non-authoritative.
- Short-term next implementation should prioritize real-provider smoke or a
  dev-only run launcher, not more docs.

## Current Capability Map

| Area | Status | Evidence | Gap |
| ---- | ------ | -------- | --- |
| Generated scenario | Working in mock-provider scaffold | `ai_sandbox_provider_generation_service.py` and tests validate scenario artifact/public preview | Scenario quality is still scripted/scaffold-like |
| Generated party | Working in mock-provider scaffold | generated party contract + provider generation tests | Investigator personality/mechanics depth still thin |
| Full-auto KP/PL loop | Working with injected provider port | `ai_sandbox_provider_full_auto_loop_service.py` covers order, stops, no raw body | CoC rules depth is limited |
| Integrated generated full-auto CLI | Working for mock provider and fake-server real-provider shape | `ai_sandbox_generated_provider_full_auto_preview.py` | No real localhost run yet |
| HTML report | Working | generated provider full-auto report renderer/tests | Report is static, not interactive |
| Visual smoke | Working | generated report, bundle, static shell, and route source smokes | Route screenshot/Electron route smoke is not the main proof yet |
| M0 bundle/index/manifest | Working | `build_generated_full_auto_m0_demo_bundle.py` and tests | Bundle is generated artifact, not production UI |
| Internal shell card | Working | view-model adapter, static mock, route HTML, source smoke | Actions are disabled/future-gated |
| Dev-only route source smoke | Working | route visual smoke tests require M0 card text | No production route promotion |
| Real-provider fake-server path | Working | generated full-auto fake-server smoke covers scenario + party + loop | Fake server is not real model quality |
| Manual real-provider preflight | Working and safe | manual smoke helper skips without endpoint/acks | Needs operator endpoint/acks |
| Real provider execution | Not proven | actual real provider smoke: not yet run | Requires localhost endpoint and manual model/shim readiness |
| Runtime UI launcher | Missing | card labels commands only | Need click-to-run or command-copy UX |
| Artifact discovery/runtime | Partially scaffolded | explicit-root metadata scanner + browser adapter | Not wired as a runtime open flow for M0 artifacts |
| Review handoff/canonical progression | Intentionally absent | guards keep review/canonical false | Future human-review integration must remain explicit |
| CoC rule mechanics quality | Partial | stop reasons exist for dice/SAN/combat | Deterministic roll/rules integration not yet gameplay-rich |
| Scenario/party quality | Partial | generated artifacts validate | Needs stronger prompts/fixtures/personality/clue quality |

## M0 Demo Status

A local mock-provider generated full-auto demo can be rebuilt and opened. It
proves generated scenario, generated party, AI KP + AI PL multi-round run,
JSON/MD/HTML report, visual smoke, index/manifest. It remains sandbox-only,
artifact-only, and non-authoritative.

## Real-Provider Status

- fake HTTP server evidence: proven for generated full-auto real-provider-shaped
  path, including scenario generation, party generation, and loop turns.
- manual real-provider preflight: implemented and safely skips if missing
  endpoint/acks.
- actual real provider smoke: not yet run.
- remaining requirement: operator-provided localhost endpoint, manually
  started/verified shim/model, max 1-2 rounds, no retry, raw body not persisted.

## Internal Shell / UI Status

- dev-only static M0 card exists.
- static mock renders it.
- dev-only route source smoke requires it.
- actions are disabled/future-gated.
- missing: actual click-to-run launcher, artifact open action, runtime artifact
  discovery/open flow, Electron route screenshot for the route, production
  packaging.

## Remaining Work Toward Short-Term Cyber-Cricket

1. Real provider manual smoke with explicit endpoint.
2. Dev-only internal shell button/card action to run M0 bundle command, still
   disabled until explicit ack or implemented as command-copy only.
3. Improve generated scenario/party quality.
4. Add simple CoC rules surface: dice-needed stop, SAN/combat detection, clue
   progression quality.
5. Add run launcher artifact generation from UI or CLI wrapper.
6. Add replay/observer report viewer from generated artifacts.
7. Optional: local provider adapter compatibility presets for Ollama,
   llama.cpp, or OpenAI-compatible endpoint.

## Recommended Next 5 Phases

- Phase 27B: M0 command-copy/runbook card polish or dev-only launcher design only
  if needed.
- Phase 27C: generated scenario/party quality pass with mocked provider fixtures.
- Phase 27D: CoC rule/stop policy enrichment for generated full-auto loop.
- Phase 27E: dev-only run launcher scaffold using existing M0 bundle helper, no
  DB/provider.
- Phase 27F: real-provider manual smoke if endpoint/acks are available; otherwise
  skip and continue UI launcher.

## Risks / Guardrails

- Do not promote to production UI.
- Do not add process manager.
- Do not auto-start model.
- Do not write canonical state.
- Do not enqueue review.
- Do not persist raw provider body.
- Keep generated artifacts unstaged.

## Bottom Line

How far are we? The mock-provider M0 cyber-cricket demo is essentially
showable; the real-model version is one explicit localhost endpoint/ack smoke
away from first evidence.

What should we do next? Either run the manual real-provider smoke when the
operator provides the endpoint, or build the dev-only launcher/open flow so the
demo is easier to operate.

What should we stop doing? Stop adding broad docs-only layers unless they
unblock an immediate implementation decision.
