# AI Runtime Post-Extraction Scope Review

## Summary

Phase 8A through Phase 8E split the supervised AI runtime boundary code out of
`src/coc_runner/application/ai_turn_loop_service.py` without intended behavior
changes. The checkpoint baseline remains:

`4c8ed40 checkpoint: supervised AI runtime and internal desktop shell`

This review is a scope guide for a small refactor checkpoint. It is not a commit
record, and no `git add` or `git commit` was performed as part of this review.

Recommended checkpoint name:

`refactor: split supervised AI runtime provider and context modules`

## Extraction Phases Covered

- Phase 8A: provider contracts, provider errors, provider envelope.
- Phase 8B: local provider and local HTTP seam.
- Phase 8C: proposal validator.
- Phase 8D: fake/scripted/provider agents, model output adapter, registry.
- Phase 8E: role-scoped AI turn context and context builder.

## New Module Map

- `ai_provider_contracts.py`
  - Provider/model dataclasses, protocols, `AiTableRole`, stable JSON and
    fingerprint helpers.
- `ai_provider_errors.py`
  - Provider failure taxonomy, sanitized provider failure payload, retry-deny
    shape, and adapter-error mapping helpers.
- `ai_provider_envelope.py`
  - Sanitized provider request envelope, envelope builder, role-scoped provider
    safety rules, and envelope fingerprinting.
- `ai_local_provider.py`
  - Local provider settings, localhost URL validation, local HTTP request and
    response seam, localhost client, local transport adapter, and manual helper.
- `ai_turn_validation.py`
  - AI turn proposal dataclass, proposal validator, policy violations, and
    validation result payloads.
- `ai_turn_agents.py`
  - Fake/scripted/provider agents, model output adapter, provider-like turn
    adapter, provider registry, and disabled-provider error.
- `ai_turn_context.py`
  - Role-scoped AI turn context dataclass, context builder, and keeper/player
    projection summarization helpers.
- `ai_turn_loop_service.py`
  - Now primarily supervised turn orchestration: trace/result construction,
    stale guard handling, provider/adapter failure result handling,
    dry-run/enqueue-review flow, provenance, and review queue interaction.

Line-count snapshot after Phase 8E:

- `ai_turn_loop_service.py`: approximately 674 lines.
- `ai_provider_contracts.py`: approximately 94 lines.
- `ai_provider_errors.py`: approximately 141 lines.
- `ai_provider_envelope.py`: approximately 240 lines.
- `ai_local_provider.py`: approximately 422 lines.
- `ai_turn_validation.py`: approximately 442 lines.
- `ai_turn_agents.py`: approximately 460 lines.
- `ai_turn_context.py`: approximately 340 lines.

## Behavior Contracts Verified Unchanged

The Phase 8 extraction is intended to be no-behavior. The following contracts
were covered by targeted and broader regression tests during the extraction:

- Fake keeper/player dry-run still works.
- Fake `enqueue_review` still creates review drafts through the supervised path.
- Scripted, provider-shaped, and local mock paths still run through the adapter,
  validator, and review gate.
- Provider envelope fingerprints and sanitized request semantics remain stable.
- Player context/envelope still excludes keeper-only fields, private notes,
  secret refs, raw context, raw provider envelope, and secret markers.
- Validation reject still creates no draft and mutates no canonical state.
- Provider failure remains sanitized, deterministic, non-retry, and no-draft.
- Production HTTP provider agents remain disabled for local/openai/anthropic/
  provider/scripted agent values.
- Table-loop API remains disabled by default and fake-only when explicitly
  enabled for internal tests.
- Manual local provider smoke CLI remains dry-run only.
- Stale expected-version guard still rejects before agent/provider work.
- Stale AI draft approve blocker still blocks normal approve.
- Explicit stale human override semantics remain limited to stale approvals.
- No OpenAI or Anthropic SDK import was introduced.
- No API key lookup or provider env auto-enable was introduced.
- Desktop packaging and visual smoke tests still pass.

Most recent broader regression for Phase 8E:

`457 passed`

## Test Matrix

- `tests/test_ai_turn_loop.py`
  - Supervised single-step AI loop, fake/scripted/provider/local paths,
    validation rejects, provider failures, context/envelope stability.
- `tests/test_supervised_ai_api.py`
  - HTTP supervised-step behavior, disabled provider paths, sanitized response
    shape, stale behavior.
- `tests/test_secret_isolation.py`
  - Keeper/player boundary, hidden-field exclusion, raw context/output/envelope
    non-disclosure.
- `tests/test_manual_local_provider_smoke_cli.py`
  - Manual localhost smoke CLI remains explicit opt-in and dry-run only.
- `tests/test_ai_table_turn_loop.py`
  - Service-level table-loop start/stop/resume behavior and review gating.
- `tests/test_ai_table_turn_loop_api.py`
  - Internal table-loop API hard gate, fake-only restriction, sanitized result.
- `tests/test_authoritative_execution.py`
  - Review/approve path remains the only authoritative mutation path.
- `tests/test_rollback.py`
  - Rollback compatibility after review-approved changes.
- `tests/test_checkpoint_ui.py`
  - Checkpoint UI/read-surface compatibility.
- `tests/test_session_progression.py`
  - Session progression behavior remains stable.
- `tests/test_keeper_dashboard_ui.py`
  - Keeper server-rendered workspace compatibility.
- `tests/test_web_app_shell_ui.py`
  - App shell/read-surface compatibility.
- `tests/test_internal_local_launcher.py`
  - Internal launcher behavior remains stable.
- `tests/test_app_workspace_visual_smoke.py`
  - 1280x720 workspace visual smoke coverage remains stable.
- `tests/test_desktop_internal_shell_packaging.py`
  - Desktop internal shell packaging/runbook assumptions remain stable.

## Files To Include

Recommended source scope for the post-extraction checkpoint:

```powershell
git add src/coc_runner/application/ai_provider_contracts.py
git add src/coc_runner/application/ai_provider_errors.py
git add src/coc_runner/application/ai_provider_envelope.py
git add src/coc_runner/application/ai_local_provider.py
git add src/coc_runner/application/ai_turn_validation.py
git add src/coc_runner/application/ai_turn_agents.py
git add src/coc_runner/application/ai_turn_context.py
git add src/coc_runner/application/ai_turn_loop_service.py
git add docs/ai_runtime_post_extraction_scope_review.md
```

Include tests or docs only if they were intentionally changed for import
compatibility or module-path notes.

## Files To Exclude By Default

Do not stage generated or binary artifacts by default:

```powershell
# Do not stage by default:
# CoCRunnerInternalLauncher.exe
# _internal/
# build-artifacts/
# desktop/electron/node_modules/
# test-artifacts/
# visual smoke PNG/JSON artifacts
```

These can be handled separately as release artifacts if the human operator
explicitly wants to publish binaries or screenshots.

## Suggested Commit Message

Title:

`refactor: split supervised AI runtime provider and context modules`

Body:

```text
Split the supervised AI runtime boundary modules without behavior changes:

- move provider contracts into ai_provider_contracts
- move provider failure taxonomy into ai_provider_errors
- move provider request envelope builder into ai_provider_envelope
- move local provider / local HTTP seam into ai_local_provider
- move proposal validator into ai_turn_validation
- move fake/scripted/provider agents and model output adapter into ai_turn_agents
- move role-scoped context builder into ai_turn_context
- keep SupervisedAiTurnLoopService as the orchestration layer

Behavior boundaries remain unchanged:

- production provider agents remain disabled
- manual local smoke remains dry-run only
- AI output still requires adapter + validator + human review
- stale approve blocker and explicit stale override semantics unchanged
- no scheduler/autonomous loop added
```

## Human Pre-Commit Checklist

1. Confirm staging is empty before selecting files:

   ```powershell
   git diff --cached --stat
   ```

2. Stage only the extraction source modules and this scope-review doc.

3. Confirm generated artifacts are not staged:

   ```powershell
   git status --short
   git diff --cached --stat
   ```

4. Run targeted tests:

   ```powershell
   .\.venv\Scripts\python.exe -m pytest tests\test_ai_turn_loop.py tests\test_supervised_ai_api.py tests\test_secret_isolation.py tests\test_manual_local_provider_smoke_cli.py tests\test_ai_table_turn_loop.py tests\test_ai_table_turn_loop_api.py -q
   ```

5. Run broader regression:

   ```powershell
   .\.venv\Scripts\python.exe -m pytest tests\test_manual_local_provider_smoke_cli.py tests\test_ai_table_turn_loop.py tests\test_ai_table_turn_loop_api.py tests\test_ai_turn_loop.py tests\test_supervised_ai_api.py tests\test_authoritative_execution.py tests\test_secret_isolation.py tests\test_rollback.py tests\test_checkpoint_ui.py tests\test_session_progression.py tests\test_keeper_dashboard_ui.py tests\test_web_app_shell_ui.py tests\test_internal_local_launcher.py tests\test_app_workspace_visual_smoke.py tests\test_desktop_internal_shell_packaging.py -q
   ```

## Known Limitations / Next Extraction Candidates

- This checkpoint should stop the Phase 8 extraction series rather than continue
  peeling modules in the same working set.
- `SupervisedAiTurnLoopService` intentionally remains the orchestration layer.
- Future extraction candidates, if needed, should be handled in separate
  no-behavior phases:
  - lifecycle trace/result helpers;
  - stale guard/result helpers;
  - AI review provenance helpers.
- Do not combine the next extraction with behavior work, provider enablement, UI
  changes, or desktop packaging changes.
