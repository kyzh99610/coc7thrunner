# AI Sandbox Artifact Discovery Pipeline Readiness Checkpoint

## Scope

This is a docs-only checkpoint, not implementation.

It summarizes the Phase 22A-22E artifact discovery pipeline. Current work has no runtime discovery, no filesystem scan, no file watcher, no DB read/write, no provider call, no review enqueue, and no canonical mutation.

The goal is to decide whether the project is ready to enter artifact discovery runtime design without accidentally jumping straight into real artifact scanning or runtime loading.

## Current Chain

```text
artifact discovery contract
-> static discovery fixtures
-> discovery result to browser view-model adapter
-> discovery-derived internal shell static mock
-> discovery-derived static mock visual/source smoke
```

## Evidence

- Phase 22A artifact discovery contract defined source roots, discovery requests, path candidates, manifest candidates, discovery summary/result, validation result, violations, and policy.
- Phase 22A targeted suite: `149 passed`.
- Phase 22B artifact discovery fixtures added static in-memory roots, requests, candidates, manifest candidates, summary, and deterministic result fingerprint.
- Phase 22B targeted suite: `202 passed`.
- Phase 22C discovery browser adapter converted discovery results into artifact browser view models with deterministic adapter fingerprints.
- Phase 22C targeted suite: `256 passed`.
- Phase 22D discovery-derived shell mock rendered the in-memory discovery pipeline through the browser adapter and internal shell props adapter.
- Phase 22D tests: `68 passed`.
- Phase 22D targeted suite: `300 passed`.
- Phase 22D artifact: `19520` bytes.
- Phase 22E discovery-derived shell visual smoke checked required text, discovery-only boundaries, forbidden markers, and misleading wording.
- Phase 22E tests: `44 passed`.
- Phase 22E targeted suite: `291 passed`.
- Phase 22E source-only smoke artifacts: HTML `19520` bytes, JSON `2244` bytes, Markdown `707` bytes.
- screenshot skipped by explicit `--skip-screenshot`.
- files/artifact directories read: explicit target HTML only.
- filesystem scan: no.
- sqlite DB created: no.
- FastAPI service started: no.
- provider/model/shim touched: no.
- Electron default route changed: no.
- review enqueue/canonical mutation/behavior memory update: no.

## What Works Now

- discovery source root contract.
- discovery request contract.
- path candidate contract.
- manifest candidate contract.
- discovery summary/result contract.
- no-runtime-read validation flags.
- static discovery fixtures.
- source kind coverage.
- candidate kind coverage.
- manifest candidate grouping.
- deterministic discovery fingerprints.
- discovery result -> browser view model adapter.
- discovery-derived internal shell HTML mock.
- discovery-only/not-source-of-truth boundary copy.
- source-level visual smoke for discovery-derived mock.
- forbidden marker checks.
- misleading wording checks.

## What Is Still Not Proven

- runtime artifact discovery.
- filesystem scanning.
- safe root allowlist implementation.
- artifact directory traversal hardening against real paths.
- file watcher.
- incremental discovery.
- real artifact metadata extraction.
- browser UI consuming runtime discovery result.
- route integration with runtime discovery.
- DB-backed artifact index.
- production packaging behavior.
- review handoff runtime integration.
- replay viewer runtime integration.

## Product Readiness Assessment

| Area | Status | Notes |
| ---- | ------ | ----- |
| Discovery contract | ready | Phase 22A defines the pure shape and validation policy. |
| Static discovery fixtures | ready | Phase 22B covers source kinds and required candidate kinds without runtime reads. |
| Discovery-to-browser adapter | ready | Phase 22C proves in-memory conversion to artifact browser view models. |
| Discovery-derived shell mock | ready | Phase 22D proves the adapter chain can drive internal shell props and static HTML. |
| Visual smoke | ready | Phase 22E source checks pass with explicit target HTML only. |
| Runtime discovery | not proven | No runtime artifact discovery exists yet. |
| Filesystem scanning | no-go | No scan implementation exists and none should be added before design. |
| File watcher | no-go | Watcher behavior remains out of scope. |
| Real artifact metadata extraction | not proven | Current data is fingerprint/ref-only fixture data. |
| UI runtime integration | partial | Static mock and dev-only route surfaces exist, but runtime discovery is not integrated. |
| DB/index persistence | no-go | No DB/index persistence should be added yet. |
| Review/canonical integration | no-go | Discovery artifacts remain not authoritative and cannot enqueue review or mutate canonical state. |

## Go / No-Go

Go:

- Proceed to **Phase 23A: artifact discovery runtime design**.
- Keep Phase 23A design only first.
- Runtime design must specify safe roots, no production DB, no provider, no review enqueue, and no canonical mutation.
- The first runtime implementation must be read-only explicit root only and test with `tmp_path`.

No-Go:

- No runtime filesystem scan yet.
- No file watcher yet.
- No DB/index persistence yet.
- No production artifact roots yet.
- No review enqueue.
- No canonical mutation.
- No provider/model startup.
- No Electron default route change.

## Recommended Phase 23A Boundary

Phase 23A should be docs/design-only:

- explicit source root allowlist.
- read-only path traversal protection.
- no production DB path.
- no provider/model/shim.
- no review enqueue.
- no canonical mutation.
- `tmp_path`-only tests before any real artifact root.
- no watcher.
- no DB index.
- no route integration yet.

## Recommended Next Step

Next should be **Phase 23A: artifact discovery runtime design**.

It must be docs/design-only. It must not implement scanning yet. It must define the first safe read-only discovery runtime boundary.
