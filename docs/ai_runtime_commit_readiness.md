# AI Runtime Commit Readiness Report

This report is a commit-readiness audit for the supervised AI runtime work
through Phase 7A. It does not perform a git commit. It is intended to help a
human operator decide whether to create one large checkpoint commit or first do a
small no-behavior cleanup pass.

## Summary

The current AI runtime work is broad but has a consistent safety chain:

- AI proposes drafts or dry-run proposals only.
- Human review remains the only path to authoritative state mutation.
- Provider-shaped input and output are both treated as untrusted.
- Player-facing context, provider envelopes, traces, API responses, and CLI
  output are tested against Keeper-only leakage.
- Production HTTP provider is disabled; production HTTP remains fake-only for AI
  agents.
- Manual localhost smoke CLI is dry-run only and is not a gameplay endpoint.

Latest relevant broader regression before this report: 415 passing tests in the
targeted AI/runtime regression set.

## What Changed

The work spans several architectural layers:

- Domain and canonical projection support for Keeper-only projection data and
  `keeper_operator_turn_snapshot`.
- Application services for supervised AI single-step, provider adapters,
  validation, provenance, stale guards, table-loop orchestration, stop policy,
  and resume.
- API routes for supervised single-step AI and hard-gated internal table-loop
  calls.
- Keeper read surfaces for operator snapshot and compact AI provenance.
- Manual CLI for localhost dry-run smoke.
- Regression tests covering secret isolation, review gate safety, provider
  boundaries, local provider seams, stale approval policy, table-loop stop/resume,
  and CLI guardrails.
- Documentation for supervised runtime safety chain and manual local smoke usage.

## Safety Chain Status

Checklist status:

- AI cannot directly mutate canonical state: covered by supervised step, table
  loop, API, CLI, and authoritative execution tests.
- Dry-run creates no draft: covered by single-step, provider, local HTTP, and CLI
  tests.
- `enqueue_review` creates review draft only: covered by AI turn loop and table
  loop tests.
- Approve path still goes through `review_draft_action(... approve)`: covered by
  authoritative execution and stale approve tests.
- Stale AI drafts block normal approve: covered by AI turn loop and
  authoritative execution tests.
- Stale override requires explicit reason and only applies to stale: covered by
  stale override tests.
- Player context / envelope / trace / CLI output does not expose Keeper-only
  fields: covered by AI turn loop, API, CLI, and secret isolation tests.
- Provider transport only receives sanitized envelope: covered by provider
  envelope and local HTTP transport tests.
- Production HTTP `agent=local` remains disabled: covered by supervised API,
  table-loop API, and CLI route-regression tests.
- Table-loop HTTP is disabled by default: covered by table-loop API tests.
- Manual localhost CLI is dry-run only: covered by CLI tests and this runbook.
- No OpenAI/Anthropic SDK import: covered by source-scan tests.
- No API key / env auto-enable for provider runtime: covered by source-scan
  tests.
- No automatic retry, scheduler, or autonomous loop: covered by current service
  shape and stop-policy tests.

## Changed-File Categories

This section groups the currently relevant changed or new files. Some unrelated
dirty files exist in the working tree; they are not blockers unless they cause
test failures or conflicts.

### Domain Models / Canonical State

- `src/coc_runner/domain/canonical_state.py`
- `src/coc_runner/domain/models.py`
- `src/coc_runner/domain/secrets.py`
- `src/coc_runner/domain/effects.py`
- `src/coc_runner/domain/scenario_runtime.py`

Purpose: canonical projection state, review-gate entities, visibility / secret
contracts, and runtime domain support.

### Application Services

- `src/coc_runner/application/session_service.py`
- `src/coc_runner/application/session_projection_service.py`
- `src/coc_runner/application/ai_turn_loop_service.py`
- `src/coc_runner/application/ai_table_turn_loop_service.py`
- `src/coc_runner/application/canonical_state_service.py`
- `src/coc_runner/application/effect_resolution_service.py`
- `src/coc_runner/application/scenario_runtime_service.py`
- `src/coc_runner/application/local_llm_service.py`

Purpose: orchestration, projections, supervised AI runtime, provider safety
chain, review provenance, stale guards, table-loop start/stop/resume, and
existing local LLM support.

### API Routes

- `src/coc_runner/api/routes/sessions.py`
- `src/coc_runner/api/routes/playtest.py`
- `src/coc_runner/api/routes/web_app.py`

Purpose: supervised single-step AI endpoint, hard-gated internal table-loop
endpoint, Keeper dashboard/read surfaces, and app shell read surfaces.

### CLI

- `src/coc_runner/cli/__init__.py`
- `src/coc_runner/cli/local_provider_smoke.py`

Purpose: manual localhost dry-run-only smoke command.

### UI / Read Surfaces

- `src/coc_runner/api/keeper_operator_snapshot_panel.py`
- `src/coc_runner/api/ai_provenance_panel.py`
- `src/coc_runner/api/routes/playtest.py`
- `src/coc_runner/api/routes/web_app.py`

Purpose: Keeper-only snapshot display and compact AI provenance display.

### Config / Main App Construction

- `src/coc_runner/config.py`
- `src/coc_runner/main.py`
- `src/coc_runner/internal_local_launcher.py`

Purpose: app settings, default-disabled internal table-loop gate, app lifespan
state wiring, and existing internal launcher behavior.

### Docs

- `docs/ai_supervised_runtime.md`
- `docs/ai_runtime_commit_readiness.md`

Purpose: safety-chain documentation, manual smoke runbook, commit readiness
report, and no-behavior refactor plan.

### Tests

- `tests/test_ai_turn_loop.py`
- `tests/test_supervised_ai_api.py`
- `tests/test_ai_table_turn_loop.py`
- `tests/test_ai_table_turn_loop_api.py`
- `tests/test_manual_local_provider_smoke_cli.py`
- `tests/test_secret_isolation.py`
- `tests/test_authoritative_execution.py`
- `tests/test_rollback.py`
- `tests/test_checkpoint_ui.py`
- `tests/test_session_progression.py`
- `tests/test_keeper_dashboard_ui.py`
- `tests/test_web_app_shell_ui.py`
- Existing auxiliary tests such as `tests/test_local_llm_service.py`,
  `tests/test_internal_local_launcher.py`, and `tests/helpers.py`.

### Unrelated Dirty Files / Build Artifacts

- `CoCRunnerInternalLauncher.exe`
- `_internal/`
- `build-artifacts/`
- `desktop/`

These are not assessed as AI runtime blockers in this report. They should be
handled separately if the human operator wants a clean commit scope.

## Changed-File Risk Map

### High-Risk Files

- `src/coc_runner/application/session_service.py`
  - Why risky: owns review, approval, stale AI provenance blocker, override
    behavior, and authoritative mutation path.
  - Safety contracts covered: AI drafts do not mutate state; stale AI approve
    blocks; explicit stale override requires reason; manual drafts unaffected.
  - Tests: `tests/test_authoritative_execution.py`,
    `tests/test_ai_turn_loop.py`, `tests/test_session_progression.py`,
    `tests/test_rollback.py`.

- `src/coc_runner/application/session_projection_service.py`
  - Why risky: builds canonical projections and Keeper-only snapshot.
  - Safety contracts covered: Keeper snapshot deterministic and Keeper-only;
    investigator projection does not expose snapshot.
  - Tests: `tests/test_session_progression.py`,
    `tests/test_secret_isolation.py`, `tests/test_keeper_dashboard_ui.py`,
    `tests/test_checkpoint_ui.py`.

- `src/coc_runner/application/ai_turn_loop_service.py`
  - Why risky: centralizes AI context, provider contracts, model output adapter,
    proposal validator, lifecycle trace, local provider seams, and supervised
    single-step service.
  - Safety contracts covered: role-scoped context; provider envelope sanitation;
    proposal validation; provider error taxonomy; dry-run/enqueue split; stale
    guard; no direct authoritative mutation.
  - Tests: `tests/test_ai_turn_loop.py`,
    `tests/test_supervised_ai_api.py`,
    `tests/test_manual_local_provider_smoke_cli.py`,
    `tests/test_secret_isolation.py`.

- `src/coc_runner/application/ai_table_turn_loop_service.py`
  - Why risky: orchestrates Keeper/Player phases and explicit resume.
  - Safety contracts covered: no scheduler; stop on pending review; explicit
    resume; no direct AI mutation; provider failure/validation/stale stops.
  - Tests: `tests/test_ai_table_turn_loop.py`,
    `tests/test_ai_table_turn_loop_api.py`.

- `src/coc_runner/api/routes/sessions.py`
  - Why risky: exposes supervised AI HTTP endpoints and table-loop hard gate.
  - Safety contracts covered: production fake-only, `agent=local` disabled,
    table-loop API disabled by default, sanitized responses.
  - Tests: `tests/test_supervised_ai_api.py`,
    `tests/test_ai_table_turn_loop_api.py`,
    `tests/test_manual_local_provider_smoke_cli.py`.

- `src/coc_runner/domain/canonical_state.py`
  - Why risky: projection schema and Keeper-only canonical snapshot are core
    state contracts.
  - Safety contracts covered: projection serialization, secret isolation,
    checkpoint / rollback compatibility.
  - Tests: `tests/test_session_progression.py`,
    `tests/test_secret_isolation.py`,
    `tests/test_checkpoint_ui.py`,
    `tests/test_rollback.py`.

### Medium-Risk Files

- `src/coc_runner/api/routes/playtest.py`
  - Why medium: Keeper playtest read surface can accidentally leak or duplicate
    HTML behavior.
  - Tests: `tests/test_keeper_dashboard_ui.py`.

- `src/coc_runner/api/routes/web_app.py`
  - Why medium: app shell Keeper read surface and player/investigator surfaces
    share nearby rendering code.
  - Tests: `tests/test_web_app_shell_ui.py`.

- `src/coc_runner/api/keeper_operator_snapshot_panel.py`
  - Why medium: renders Keeper-only snapshot; must not be reused in player
    surfaces.
  - Tests: `tests/test_keeper_dashboard_ui.py`,
    `tests/test_web_app_shell_ui.py`.

- `src/coc_runner/api/ai_provenance_panel.py`
  - Why medium: renders sanitized AI provenance from draft metadata.
  - Tests: `tests/test_keeper_dashboard_ui.py`,
    `tests/test_web_app_shell_ui.py`.

- `src/coc_runner/config.py` and `src/coc_runner/main.py`
  - Why medium: default-disabled internal AI table-loop gate lives here.
  - Tests: `tests/test_ai_table_turn_loop_api.py`.

- `src/coc_runner/cli/local_provider_smoke.py`
  - Why medium: manual command can touch live localhost if explicitly enabled.
  - Safety contracts covered: dry-run only, localhost-only, explicit
    `--allow-network`, no draft/no mutation, sanitized output.
  - Tests: `tests/test_manual_local_provider_smoke_cli.py`.

### Low-Risk / Docs / Tests Files

- `docs/ai_supervised_runtime.md`
- `docs/ai_runtime_commit_readiness.md`
- `tests/test_ai_turn_loop.py`
- `tests/test_ai_table_turn_loop.py`
- `tests/test_ai_table_turn_loop_api.py`
- `tests/test_supervised_ai_api.py`
- `tests/test_manual_local_provider_smoke_cli.py`
- UI/read-surface regression tests and broader rollback/checkpoint/session tests.

Why low-risk: these do not change runtime behavior by themselves, but they are
important for reviewability and confidence.

## Test Matrix

| Test file | Main contract covered | Why it matters | Type |
| --- | --- | --- | --- |
| `tests/test_ai_turn_loop.py` | AI context, fake/scripted/provider/local agents, adapter, validator, stale guard, provenance, provider failures | Central single-step safety chain | Targeted |
| `tests/test_supervised_ai_api.py` | `/ai/supervised-step` request/response, provider-disabled paths, secret-safe API output | Production HTTP must remain fake-only and sanitized | Targeted |
| `tests/test_ai_table_turn_loop.py` | Table-loop service start/stop/resume, provider-shaped agents, stale/provider/validation stops | Prevents accidental scheduler or direct mutation | Targeted |
| `tests/test_ai_table_turn_loop_api.py` | Hard-gated internal table-loop API, fake-only agent policy, disabled-by-default behavior | Prevents production table-loop exposure | Targeted |
| `tests/test_manual_local_provider_smoke_cli.py` | Manual localhost CLI dry-run, guardrails, output sanitation, docs/argparse consistency | Ensures manual smoke remains safer than gameplay API | Targeted |
| `tests/test_secret_isolation.py` | Keeper/player/investigator secret boundaries, projection hiding | Guards against hidden Keeper data leakage | Regression |
| `tests/test_authoritative_execution.py` | Human review approval path, stale approve blocker, override behavior | Ensures authoritative mutation remains review-gated | Regression |
| `tests/test_rollback.py` | Rollback with snapshot/projection/AI changes | Ensures state-version safety survives rollback | Regression |
| `tests/test_checkpoint_ui.py` | Checkpoint/export-import read surface and Keeper snapshot compatibility | Guards process-cache assumptions | Regression |
| `tests/test_session_progression.py` | Session progression, projection rebuild, deterministic snapshot behavior | Guards core state consistency | Regression |
| `tests/test_keeper_dashboard_ui.py` | Playtest Keeper dashboard snapshot/provenance display and secret boundaries | Guards Keeper read surface behavior | Regression |
| `tests/test_web_app_shell_ui.py` | App shell Keeper/player/investigator surfaces | Guards non-playtest UI/read surface behavior | Regression |

## Known Limitations

- Production real-provider enablement is not implemented.
- Local provider is not available through production HTTP.
- Manual localhost CLI is dry-run only.
- Table-loop is supervised and explicit; it is not a scheduler.
- No streaming, tool calling, retry scheduler, vector memory, or autonomous loop
  is implemented.
- `ai_turn_loop_service.py` is large and should be split later.

## Not Production-Enabled Checklist

- Production provider is disabled.
- Production HTTP `agent=local` is disabled.
- Production table-loop local provider is disabled.
- Manual CLI requires `--allow-network`.
- Manual CLI requires explicit localhost URL.
- Manual CLI is dry-run only.
- Manual CLI cannot enqueue, approve, table-loop, or resume.
- No OpenAI/Anthropic SDK import is used.
- No API key or cloud provider env auto-enable is used for the supervised runtime.

## Manual Local Smoke Status

Manual smoke is available via:

```powershell
python -m coc_runner.cli.local_provider_smoke `
  --session-id <session-id> `
  --role keeper `
  --base-url http://127.0.0.1:11434 `
  --allow-network
```

It returns sanitized JSON and always uses `dry_run` mode. It is appropriate for a
developer's local smoke check only.

## Refactor Candidates

No refactor is implemented in this report. Suggested no-behavior extraction
order:

1. `ai_provider_contracts.py`
   - Move: `AiModelTurnRequest`, `AiRawModelOutput`, `AiProviderRawResponse`,
     provider protocol dataclasses, provider adapter protocols.
   - Import risk: low-to-medium; many imports but mostly data-only.
   - Tests after extraction: `tests/test_ai_turn_loop.py`,
     `tests/test_supervised_ai_api.py`.

2. `ai_provider_errors.py`
   - Move: `AiProviderErrorCode`, `AiProviderFailure`, provider failure mapping
     helpers.
   - Import risk: medium; adapter and service both use these helpers.
   - Tests after extraction: `tests/test_ai_turn_loop.py`,
     `tests/test_manual_local_provider_smoke_cli.py`.

3. `ai_provider_envelope.py`
   - Move: `AiProviderRequestEnvelope`,
     `AiProviderRequestEnvelopeBuilder`, sanitized context helpers.
   - Import risk: medium; depends on `AiTurnContext` or needs a narrow protocol.
   - Tests after extraction: provider envelope tests in `tests/test_ai_turn_loop.py`
     plus `tests/test_secret_isolation.py`.

4. `ai_local_provider.py`
   - Move: `LocalAiProviderSettings`, `LocalhostHttpClient`,
     `LocalHttpProviderTransport`, local URL validation, manual local agent
     helper, local status helper.
   - Import risk: medium; CLI and tests use these directly.
   - Tests after extraction: `tests/test_manual_local_provider_smoke_cli.py`,
     local provider sections of `tests/test_ai_turn_loop.py`.

5. `ai_turn_validation.py`
   - Move: `AiProposalValidator`,
     `AiProposalValidationResult`, `AiProposalPolicyViolation`.
   - Import risk: medium-to-high; service, tests, and validators share many
     constants and payload-source rules.
   - Tests after extraction: `tests/test_ai_turn_loop.py`,
     `tests/test_supervised_ai_api.py`,
     `tests/test_authoritative_execution.py`.

Recommended approach: extract one module at a time, run targeted tests after each
move, then run the broader AI/runtime regression.

## Recommended Commit Grouping

Two viable approaches:

### Option A: One Large Checkpoint Commit

Use one commit such as `supervised-ai-runtime-safety-chain` if splitting the
already-integrated work creates too much review overhead. This minimizes merge
risk but creates a large review diff.

### Option B: Carefully Staged Commits

1. Projection / Keeper snapshot.
2. Supervised single-step AI loop and validator.
3. Provider envelope / provider failure taxonomy / local provider seam.
4. Table-loop orchestration start / stop / resume.
5. Manual localhost smoke CLI.
6. Docs and tests.

Option B is cleaner for review but may be harder because many files are already
interdependent in the working tree.

## Pre-Commit Checklist

Before any large commit:

- Run targeted AI/runtime tests.
- Run broader AI/runtime regression.
- Confirm production HTTP `agent=local` rejects.
- Confirm table-loop HTTP is disabled by default.
- Confirm manual CLI remains dry-run only.
- Confirm no SDK / API key / provider env auto-enable was introduced.
- Confirm no unrelated build artifacts are accidentally staged unless the human
  operator explicitly wants them.
- Confirm no git commit is performed by automation without human instruction.

## Blockers vs Non-Blockers

True blockers:

- Failing targeted or broader tests.
- Import cycles after future extraction.
- Production provider exposure.
- Player/investigator secret leakage.
- AI direct authoritative mutation.
- Broken stale approve blocker.
- Broken human review gate.

Current true blockers found by this audit: none.

Non-blockers:

- Expected dirty worktree.
- Unrelated notes or build artifacts not involved in runtime tests.
- Large `ai_turn_loop_service.py` size while tests pass.
- Future no-behavior refactor candidates.

