# Cyber-cricket GUI EXE checkpoint

## 塞博斗蛐蛐 GUI EXE 检查点

This checkpoint records the local human-use GUI EXE milestone. It is not a new
runtime feature, dashboard, checklist, release index, installer, or production
distribution plan. The purpose is to mark that the dev-only GUI can be opened by
a human operator, packaged locally, and used to trigger the real localhost
cyber-cricket smoke path while staying non-authoritative.

## Commit evidence

- Phase60A commit: `499132ce feat: add cyber-cricket GUI launcher`
- Phase60C commit: `a20c65dc build: add cyber-cricket GUI exe packaging`
- Phase60D commit: `bc0adf83 fix: support packaged GUI real-run smoke`

## GUI capabilities

- Tkinter GUI opens.
- Bilingual title exists:
  - `CoC Cyber-cricket Dev Launcher`
  - `克苏鲁跑团塞博斗蛐蛐启动器`
- Human-readable sections exist:
  - Model
  - Scenario
  - Investigators
  - Run
  - Results
  - Artifacts
  - Log
- Safety banner visible.
- Artifact buttons exist for output folder, status Markdown, gameplay report,
  replay viewer, and HTML report.

## EXE packaging evidence

- PyInstaller available.
- Tkinter import ok.
- Packaged EXE build succeeded.
- EXE launch smoke succeeded.
- EXE real-run smoke succeeded.

## Phase60D real-run evidence

- provider=`ollama-generate`
- model=`qwen2.5:1.5b`
- players=2
- max_rounds=3
- variants=all-three
- launcher_completed=true
- gameplay_eval_completed=true
- completed_runs=3
- success_rate=1.0
- stop_reason_counts={"max_rounds_reached": 3}
- overall_depth_label=good-demo-investigation
- continuity_depth_label=continuity-supported
- npc_memory_depth_label=npc-memory-good-demo
- clue_graph_depth_label=clue-graph-good-demo
- exit_code=0
- `ollama ps` ended empty

## Safety

- raw_provider_body_persisted=false
- Localhost provider only
- No production DB
- No canonical mutation
- No review enqueue
- No table-loop
- No behavior memory update
- Dev-only local launcher, not authoritative game state

## What this milestone means

- A human operator can open a GUI instead of typing the launcher command.
- The GUI can build safe localhost-only command lines.
- The GUI can trigger a real localhost cyber-cricket run.
- The GUI status parser can summarize the run outcome.
- The GUI can locate output artifacts.
- The packaged EXE can start and run the smoke path.

## What this milestone does NOT mean

- It is not an installer.
- It is not signed distribution.
- It is not a portable release.
- It is not production UI.
- It is not multiplayer UI.
- It is not canonical game-state integration.
- It is not a review-gated table-loop.
- It is not long campaign memory.
- It does not make LLM output authoritative.

## Stop doing for now

- Stop more EXE launch smoke unless packaging regresses.
- Stop dashboard/checklist/release-index polish.
- Stop model migration/distribution planning.
- Stop production/canonical work without an explicit M2-safety plan.

## Next options

1. M2-dev next: make GUI more observer-friendly with live progress/timeline.
2. M2-dev next: add scenario/party preset editor inside GUI.
3. M2-quality next: longer observer replay polish and less templated narration.
4. M2-safety next: review-gated canonical/table-loop design.

Recommended next direction:

- Pause briefly.
- If continuing GUI work, choose live progress/timeline before distribution.
- Do not start migration/distribution yet.
