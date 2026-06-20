# Short-term roadmap

## Target

The next milestone is an **internal M3 operator demo**, not production release:

1. choose a built-in variant or public-safe local scenario pack;
2. verify a localhost provider/model;
3. run a bounded cyber-cricket session;
4. watch progress and replay in one GUI workspace;
5. understand and recover from a failed stage;
6. export a small, navigable, public-safe bundle.

The original remote multiplayer MVP remains a later milestone.

## Immediate next 1-3 commits

### 1. Consolidate the observer workspace

Proposed commit: `refactor: consolidate observer workspace`

- Add one GUI workspace with Overview, Replay, Search/Outline, and Diagnostics.
- Reuse current public-safe view models.
- Keep standalone artifacts generated but move them under Advanced/Export.
- Make Home the GUI landing summary.
- Keep Start Here as the exported bundle entrypoint.

### 2. Add operator-driven failure recovery

Proposed commit: `feat: add resumable local provider run recovery`

- Persist a small stage manifest after scenario, party, and each variant.
- Resume only from known public-safe structured artifacts.
- Never automatically retry provider calls.
- Let the operator explicitly retry or skip a failed variant.
- Preserve `retry_count=0` for automatic behavior.

### 3. Split the highest-risk modules and tests

Proposed commit: `refactor: split observer artifact rendering`

- Extract badge/index/navigation renderers from the 12k-line playback module.
- Extract headless artifact writing from the GUI script.
- Replace repeated safety assertions with shared contract helpers.
- Keep contract tests for IDs, ordering, escaping, and forbidden markers.

## One-week plan

### Days 1-2

- Implement the consolidated observer workspace.
- Add a single end-to-end headless test for the recommended user path.
- Define which legacy artifacts are Advanced/Export only.

### Days 3-4

- Add partial-run stage manifest and operator-driven recovery.
- Cover timeout, invalid JSON, missing model, endpoint unavailable, and one
  failed variant after earlier variants completed.

### Day 5

- Run one fresh real localhost three-variant smoke.
- Run one intentional failure/recovery smoke.
- Update the M3 runbook section in README or one dedicated current guide.

### Days 6-7

- Split observer/GUI modules without behavior changes.
- Deduplicate smoke assertions.
- Measure test duration and define a fast PR suite plus a full regression suite.

## M3 readiness checklist

- [ ] One obvious GUI entrypoint.
- [ ] One recommended observer workspace.
- [ ] Scenario pack validation errors are actionable.
- [ ] Local provider/model health is visible before run.
- [ ] Partial failure is visible and recoverable by explicit operator action.
- [ ] Three variants complete in a fresh real localhost smoke.
- [ ] Replay/search/outline work inside the GUI.
- [ ] Exported Start Here opens the recommended viewer path.
- [ ] Raw provider body/model output never appears in public artifacts.
- [ ] No production DB/canonical/review/table-loop/memory side effect.
- [ ] Generated artifacts and EXEs remain ignored.
- [ ] A short runbook can be followed on a clean Windows machine.

## Risk register

| Risk | Impact | Mitigation |
| --- | --- | --- |
| Artifact/UI fragmentation | Users cannot find the real product path | Consolidate before adding features |
| Giant modules | Regression risk and slow review | Extract by responsibility with characterization tests |
| Small-model JSON fragility | Runs fail unpredictably | Keep narrow contracts, show stage failure, explicit resume |
| Split provider stacks | Divergent safety/config behavior | Define one shared localhost/provider policy |
| String-only operator identity | Unsafe remote deployment | Keep local-only; design auth before networking |
| Test-count inflation | False confidence and slow maintenance | Track behavioral suites and deduplicate literal checks |
| Packaging drift | Dev EXE works only on the build machine | Add clean-machine runbook before distribution work |

## Do not do yet

- Another standalone artifact wrapper, badge, index, map, or checkpoint.
- Installer/signing/update work before the GUI path is consolidated.
- Automatic provider retry or background model startup.
- Canonical mutation from AI Sandbox output.
- Remote exposure before actor-bound authentication exists.
- More real-provider benchmark loops without a new quality question.

## Delete or deprecate

- Deprecated now: root agent prompt files and Phase2 scratch/session dumps
  removed by the audit.
- Deprecate next: standalone Navigator, Guided Tour, TOC, Map, Breadcrumbs, and
  badges as primary user entrypoints.
- Consolidate later: historical design/checkpoint docs and their literal-text
  tests into an indexed archive.
- Remove later: tracked `src/coc_runner.egg-info` generated metadata.

## Must preserve

- deterministic rules and effect application;
- secret-scoped projections;
- review-gated authoritative mutation;
- core-clue fail-forward behavior;
- Chinese-first language metadata and copy;
- JSON-first generated contracts;
- localhost/raw-body/provider safety boundaries;
- safe scenario pack validation;
- rollback/checkpoint/import behavior;
- current real-provider success fixtures and failure-mode tests.
