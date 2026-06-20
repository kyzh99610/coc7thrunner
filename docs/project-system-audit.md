# Project system audit

Audit baseline: `e5dd84a5 feat: add observer artifact badges`  
Audit date: 2026-06-20

## Executive verdict

CoC Runner is no longer merely a backend skeleton. It has a substantial
deterministic/session product and a separately mature AI Sandbox demo. The
short-term internal M3 demo is close; the original networked MVP is not.

Rough readiness estimates:

- **Internal operator M3 demo:** about 80%.
- **Original MVP in `MVP_SPEC.md`:** about 50-60%.
- **Production readiness:** materially lower because identity/auth, deployment,
  migration, and authoritative AI integration are intentionally unfinished.

The main problem is now consolidation, not another artifact wrapper.

## What the product does today

### Supervised session product

- FastAPI application with 129 registered routes.
- Deterministic dice, checks, combat, wounds, sanity, effects, clue progression,
  and fail-forward behavior.
- Structured `DraftAction`, `ReviewDecision`, `ReviewedAction`, canonical action,
  and visibility models.
- KP, investigator, recap, setup, knowledge, checkpoint, import, rollback, and
  review-gate browser workflows.
- SQLite repositories and text/Markdown knowledge ingestion.
- Chinese-first defaults and scoped keeper/investigator projections.

### AI Sandbox cyber-cricket

- Generated scenarios and AI parties with deterministic variant/seed support.
- Mock-provider and real localhost Ollama paths.
- Profiled real run with `ollama-generate` and `qwen2.5:1.5b`.
- Three demo variants plus public-safe local scenario pack import.
- Three/five-round quality evaluation.
- Investigation continuity ledger, named NPC claim memory, and clue graph
  consistency.
- Tkinter GUI and demonstrated PyInstaller portable build.
- Replay, search, session outline, diagnostics, and public-safe artifacts.

### Demo-ready

- A local operator can run the dev GUI against an already-running localhost
  Ollama endpoint.
- The generated full-auto loop can complete three variants and produce readable
  Chinese-first replay/report artifacts.
- The supervised browser app demonstrates deterministic session progression,
  secret views, review decisions, save/load, and rollback.
- Both paths have extensive safety and regression evidence.

### Dev-only or prototype

- AI Sandbox output is not connected to authoritative session state.
- The observer workspace is represented by 34 safe artifacts, including 15 HTML
  pages. Many are development aids rather than user-facing product surfaces.
- The portable EXE is unsigned and has no installer/update/runtime migration
  story.
- Run index persistence is dev-only and separate from the production session DB.
- Internal shell, fake-server matrices, readiness cards, and many checkpoint
  pages are scaffolding/evidence, not product UX.

## Architecture audit

### Strengths

- Domain models encode deterministic truth, fail-forward clues, review status,
  language, and visibility explicitly.
- Provider transport is bounded, localhost-only in the AI Sandbox real-provider
  path, single-attempt, size-limited, and discards error/raw text bodies.
- Scenario pack validation rejects remote URLs, external absolute references,
  secret markers, canonical claims, and oversized content.
- Generated outputs are JSON-first and rendered from public-safe structures.
- The review-gated session path and the non-authoritative sandbox path remain
  separated.

### Structural debt

- `api/routes/web_app.py` is about 13k lines.
- `application/ai_sandbox_gui_observer_playback.py` is about 12k lines.
- `application/session_service.py` is about 10k lines.
- `scripts/run_ai_sandbox_cyber_cricket_gui.py` owns config, process launch, UI,
  artifact generation, rendering, and smoke reporting.
- The normal local LLM service and AI Sandbox provider adapters form two related
  but separate provider stacks.
- UI strategy is split among server-rendered FastAPI pages, an Electron shell,
  bundled React assets, and a Tkinter demo launcher.
- Phase identifiers still leak into defaults and smoke mode labels.

The next refactor should split by responsibility, not introduce a new framework.

## Safety and boundary audit

| Boundary | Result | Caveat |
| --- | --- | --- |
| AI Sandbox real provider is localhost-only | Confirmed | General app `local_llm_base_url` is configurable and needs a separate deployment policy. |
| Raw provider body is not persisted | Confirmed in sandbox transport/artifacts | Continue testing error and oversized-body paths. |
| Raw model output is not persisted publicly | Confirmed by contracts/smokes | Provider text exists transiently in memory for JSON extraction. |
| Smoke/preview flows avoid production DB | Confirmed | Starting the normal FastAPI app intentionally creates/uses configured DB tables. |
| Sandbox avoids canonical mutation/review/table-loop/memory | Confirmed | The supervised app intentionally supports those operations behind explicit flows. |
| Observer renderers avoid filesystem scan/copy/archive/upload/email/commands | Confirmed | The GUI itself intentionally launches a runner and can open a selected file after user action. |
| Scenario content is original/generated | Confirmed by current fixtures and copy | Do not import copyrighted modules into tracked packs. |
| Generated artifacts/EXE are not tracked | Confirmed | `.gitignore` was missing these paths before this audit and is now hardened. |

No audit-time provider call, DB access, EXE build, or runtime artifact scan was
needed.

## Test audit

Current collection: **6831 tests** across **253 test files** and roughly **97k
test lines**.

Central suites:

- deterministic/session truth: dice, authoritative execution, scenario
  progression, rollback, checkpoint/import;
- secret isolation and projection;
- review-gated AI turns and table-loop policies;
- provider transport/JSON contracts and real-provider preflight;
- local scenario packs;
- cyber-cricket launcher, GUI, observer playback, and narration.

Debt:

- Five very large test modules account for a disproportionate share of code.
- `test_web_app_shell_ui.py` is about 6900 lines.
- observer playback and GUI tests are about 7200 lines combined.
- 51 documentation-oriented test files contain 131 mostly literal-text tests.
- Repeated assertions for the same safety booleans inflate the count without
  equivalent behavioral coverage.
- Many smoke tests validate labels and filenames rather than user outcomes.

Missing or underrepresented integration coverage:

- operator-driven recovery after provider timeout/invalid JSON mid-run;
- resume from partial multi-variant output without repeating completed variants;
- corruption/partial-write handling for the full GUI artifact set;
- migration/compatibility of saved presets and scenario packs;
- end-to-end identity enforcement for remote keeper/investigator requests;
- authoritative handoff from reviewed sandbox output into a session.

The raw count is useful as a regression signal, but it overstates independent
behavioral coverage.

## Product UX audit

The observer artifact stack is useful as an evidence/export layer and
over-engineered as a primary user journey.

Recommended paths:

- **Inside the GUI:** default to one Observer Workspace with Overview, Replay,
  Search/Outline, and Diagnostics.
- **Exported run folder:** keep `Start Here` as the portable entrypoint.
- **Home:** use as the landing summary inside the integrated workspace.
- **Advanced/debug only:** Navigator, Guided Tour, Quick Find standalone page,
  TOC, Map, Breadcrumbs, README, manifest, index, and badges.

These advanced artifacts may remain generated for compatibility while the GUI
stops presenting them as peer-level destinations.

## Short-term goal and blockers

Likely short-term goal: a repeatable internal M3 demo where one operator can
author/select a safe scenario pack, run a local model, watch a coherent session,
inspect failures, and locate output without understanding the artifact graph.

Top blockers:

1. Observer UX is fragmented across too many pages.
2. Provider failure is safe but recovery is mostly “rerun everything”.
3. AI Sandbox and authoritative review-gated session workflows are disconnected.
4. Keeper/operator identity is string-based, not authenticated.
5. Giant modules and repetitive tests make changes increasingly risky.

Polish-only gaps:

- visual consistency, signed installer, richer badge styling, more checkpoint
  prose, and additional artifact metadata.

Real missing product work:

- integrated observer workspace;
- explicit partial-run recovery;
- scenario authoring validation/save-as workflow;
- authenticated remote identities;
- reviewed handoff design between sandbox suggestions and session state.

## Recommended next deep work

Start **M3 Observer Workspace Consolidation**.

Do not delete legacy artifacts immediately. First make the GUI consume existing
safe models and render one coherent workspace. After that, deprecate standalone
pages based on actual usage and tests.
