# Documentation and dev cleanup report

Cleanup date: 2026-06-20

## Inventory

Before cleanup:

- 68 tracked Markdown files under `docs/`;
- 34 checkpoint/readiness documents;
- 22 design documents;
- 3 runbooks;
- 51 documentation-oriented test files with 131 literal/document tests;
- root-level Phase2 plans, playtest notes, and three obsolete agent prompts;
- March session dumps and smoke notes under `notes/`.

## Kept current

- `AGENTS.md`
- `MVP_SPEC.md`
- `review_policy.md`
- `SCENARIO_AUTHORING.md`
- `house_rules.md`
- `DEV_SETUP_WINDOWS.md`
- `WINDOWS_PY312_REPAIR.md`
- `KNOWLEDGE_INGEST_LIMITATIONS.md`
- prompt files under `src/coc_runner/prompts/`
- knowledge fixtures under `tests/fixtures/knowledge/`

These are active policy, setup, runtime prompt, or test-fixture inputs.

## Added or updated

- `README.md`: updated from the early backend-only description to the current
  supervised app plus AI Sandbox state.
- `.gitignore`: now excludes generated artifacts, EXEs, PyInstaller output,
  `_internal/`, specs, and egg-info.
- `docs/project-system-audit.md`: current product, architecture, safety, test,
  and UX assessment.
- `docs/short-term-roadmap.md`: M3 target, immediate commits, one-week plan,
  readiness checklist, and risk register.
- `docs/cleanup-report.md`: this inventory and deletion record.

## Deleted obsolete

Root scratch/history:

- `.Rhistory`
- `PROMPT_CLAUDE.txt`
- `PROMPT_CODEX.txt`
- `PROMPT_GEMINI.txt`
- `PHASE2_PLAN.md`
- `PLAYTEST_DEMO_CHECKLIST.md`
- `PLAYTEST_RESULT_01.md`
- `PYTHON_VERSION_NOTES.md`

Superseded scope reviews:

- `docs/ai_runtime_post_extraction_scope_review.md`
- `docs/internal_checkpoint_scope_review.md`

Old local notes and generated session dumps:

- `notes/milestones/2026-03-11-full-smoke-status.md`
- `notes/session-dumps/IMPORT_SMOKE_RESULT.md`
- `notes/session-dumps/PHASE2_BASELINE_SUMMARY.md`
- `notes/session-dumps/session-780ce338274e4cb0a9b1f3de81498b2a-after-continue-snapshot.json`
- `notes/session-dumps/session-f3b59c640b1b47dcb70e2ff4030b239f-investigator.json`
- `notes/session-dumps/session-f3b59c640b1b47dcb70e2ff4030b239f-keeper.json`
- `notes/session-dumps/session-f3b59c640b1b47dcb70e2ff4030b239f-snapshot.json`

Rationale:

- no runtime or test references;
- superseded by AGENTS, current implementation, or this audit;
- represented one-off local evidence rather than maintained documentation;
- Git history remains the archive;
- session dumps carried public/private state snapshots that should not live as
  permanent repo notes.

## Deferred

### Historical docs bound to tests

Most `docs/ai_sandbox_*design.md` and `*checkpoint.md` files remain because
tests directly open them. Deleting only the docs would break the suite; deleting
the tests in this pass would violate the cleanup scope.

Recommended later migration:

1. create one indexed historical archive;
2. retain only current runbooks and architecture decisions as maintained docs;
3. replace literal-text document tests with link/index validation;
4. remove obsolete checkpoint tests and docs together in a dedicated commit.

### Generated package metadata

`src/coc_runner.egg-info/` is tracked generated metadata. It is now ignored for
future generation but should be removed in a separate packaging hygiene commit.

### Local generated output

`build-artifacts/`, `_internal/`, EXEs, models, caches, and PyInstaller output
were neither deleted nor staged. They are local operator assets and are now
covered by ignore rules.

## Classification summary

- **Keep current:** policy, setup, authoring, prompt, and fixture docs.
- **Update/merge:** README plus three current audit/roadmap/cleanup documents.
- **Delete obsolete:** 17 unreferenced scratch/history files.
- **Archive/defer:** tested historical checkpoints/designs and tracked egg-info.
