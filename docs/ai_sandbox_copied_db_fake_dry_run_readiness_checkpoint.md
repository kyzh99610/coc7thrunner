# AI Sandbox Copied-DB Fake Dry-Run Readiness Checkpoint

## Scope

This is a readiness checkpoint, not an implementation.

The current chain is a copied DB + fake dry-run artifact smoke. It uses a real read-only DB probe, fake visible summary, fake dry-run, fake collector, fake synthetic memory, and the real artifact adapter.

It does not call a real provider, does not start shim/model processes, does not touch `data/coc_runner.db`, and does not write canonical state. The goal is to decide whether the project can enter real localhost dry-run design next.

## Current Chain

```text
copied sqlite DB fixture
→ real read-only DB probe
→ fake visible summary
→ fake dry-run
→ fake collector
→ fake synthetic memory
→ DB post-check
→ real artifact adapter
→ copied-DB fake dry-run visual smoke
```

Source and test evidence:

- Phase 16L design: `docs/ai_sandbox_real_db_probe_fake_dry_run_smoke_design.md`
- Phase 16M service wiring tests: `tests/test_ai_sandbox_real_db_fake_dry_run_service.py`
- Phase 16N CLI: `src/coc_runner/cli/ai_sandbox_one_round_real_db_fake_dry_run_smoke.py`
- Phase 16N CLI tests: `tests/test_ai_sandbox_one_round_real_db_fake_dry_run_smoke_cli.py`
- Phase 16O runbook: `docs/ai_sandbox_copied_db_fake_dry_run_smoke_runbook.md`
- Phase 16P visual helper: `scripts/visual_smoke_copied_db_fake_dry_run.py`
- Phase 16P visual tests: `tests/test_ai_sandbox_copied_db_fake_dry_run_visual_smoke.py`
- Phase 16P artifacts: `build-artifacts/local-model-baseline/phase16p/`

## Evidence

- Phase 16L designed the mixed real/fake smoke with real DB probe and fake dry-run.
- Phase 16M wired the real read-only DB probe into the one-round fake actor flow with `tmp_path` sqlite fixtures.
- Phase 16N added a dev-only CLI that requires explicit `--db-url`, rejects `data/coc_runner.db`, and rejects provider/base-url flags.
- Phase 16O added the copied-DB-only runbook and made the human-provided copied DB path explicit.
- Phase 16P added copied-DB fake-dry-run artifact visual smoke.

Latest reported Phase 16P evidence:

- visual tests `13 passed`
- targeted `48 passed`
- safety subset `981 passed`
- screenshot `1280x720`, `291858` bytes
- production DB touched: no
- real provider touched: no

## What Works Now

- A real read-only DB probe can surround a one-round fake actor flow.
- The smoke uses a tmp/copy sqlite fixture path.
- The CLI requires explicit `db_url`.
- The CLI rejects `data/coc_runner.db`.
- The fake dry-run path requires no `--base-url`.
- The real artifact adapter writes the live-shadow-loop artifact bundle.
- HTML visual smoke validates the copied-DB fake dry-run artifact surface.
- DB pre/post unchanged detection is covered.
- `db_mutation_detected` behavior is covered.
- Missing session, missing table, and malformed JSON fail safely.
- Raw `session_json` is not written into artifacts.
- Provider/shim/model imports are absent from this path.
- Review enqueue, approve, and table-loop remain out of scope.

## What It Still Does Not Prove

- No real localhost provider call has been made.
- No real shim response has been observed.
- No real model output has been parsed.
- No real provider timeout has occurred.
- No real invalid JSON over HTTP has been handled.
- No real provider_error body shape has been validated.
- No real raw output leakage from shim has been tested.
- No real collector compatibility with actual dry-run output has been proven.
- No real visible summary from actual session context has flowed through this chain.
- No process availability check exists.
- No copied real DB manual smoke against an operator-provided copied DB is proven unless performed separately.
- No review-gated handoff exists.
- No canonical progression exists.

## Risk Assessment Before Real Localhost Dry-Run Design

| Risk | Why it matters | Mitigation before/inside real localhost design |
| ---- | -------------- | ---------------------------------------------- |
| real provider output shape mismatch | The collector may reject actual provider-shaped output. | Design a strict provider response schema and mocked transport tests first. |
| raw provider/model output leakage | Provider bodies can contain unsafe or secret-adjacent content. | Ensure raw provider body never persisted and scan sanitized output only. |
| endpoint unavailable | A missing shim must fail closed rather than hang. | Add explicit provider_error stop behavior before actor calls continue. |
| timeout hangs | A hung localhost request can block smoke execution. | Require a hard timeout cap and no retry. |
| retry storm | Repeated calls can overload local shim/model. | Keep no retry in the first real localhost design. |
| shim returns unsafe marker | Unsafe content must not reach artifacts. | Stop on first unsafe marker and write a safe failure artifact. |
| collector rejects real output | Actual dry-run response may differ from fake fixtures. | Add mocked real-shape collector tests before any manual provider call. |
| DB changes during provider call | A supposedly non-authoritative smoke must not mutate DB. | Keep DB pre/post mandatory and stop with `db_mutation_detected`. |
| operator accidentally uses production DB | Real copied DB smoke can be mistaken for production DB smoke. | Keep copied DB only and reject `data/coc_runner.db`. |
| fake visible summary diverges from actual context | Provider prompts may not represent real actor visibility. | Decide explicitly whether first design uses fake or real visible summary. |
| artifact implies canonical progression | Reports can be misread as campaign progress. | Keep not-authoritative, artifact-only, and no review enqueue wording prominent. |
| process manager creep | Starting shim/model would expand scope and risk. | Require shim/model already running and no process manager. |

## Recommended Next Step

Next should be **Phase 16R: real localhost dry-run design**.

It should still be docs-only first and should not implement provider calls yet. The design should specify:

- copied DB only
- real read-only DB probe
- whether the first real localhost design uses fake visible summary or real visible summary
- real localhost dry-run client adapter with fake/mocked transport first
- shim/model already running
- no process manager
- no retry
- timeout hard cap
- raw provider body never persisted
- DB pre/post mandatory
- artifact-only
- stop on first unsafe event

## Go / No-Go For Real Localhost Design

Go for design:

- copied DB fake dry-run visual smoke passed
- DB guard/runbook exists
- artifact safety passed
- no production DB touched
- no real provider touched

No-Go for implementation:

- do not implement real provider call until design is reviewed
- do not touch `data/coc_runner.db`
- do not start shim/model automatically
- do not introduce retries
- do not enqueue/approve/table-loop

## Commit / Release Guidance

Safe labels:

- copied DB fake dry-run readiness
- real DB probe fake dry-run smoke
- readiness before real localhost design
- non-authoritative artifact smoke

Forbidden labels:

- real local provider smoke
- production AI sandbox
- autonomous campaign runner
- real AI campaign progression
- production DB smoke
