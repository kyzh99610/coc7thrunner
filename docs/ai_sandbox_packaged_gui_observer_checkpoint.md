# Packaged GUI observer checkpoint

## 打包 GUI 观战进度检查点

This checkpoint records the packaged GUI observer milestone. It is not a runtime
feature, dashboard, checklist, release index, installer, signed distribution, or
production UI plan. The purpose is to mark that the dev-only packaged GUI can
trigger the localhost cyber-cricket run and then present observer-oriented
progress, timeline, quality, and safe artifact summaries.

## Commit evidence

- Phase61A commit: `a1b683ec feat: add GUI observer progress timeline`
- Phase61B evidence: Python GUI observer progress smoke succeeded.
- Phase61C evidence: packaged EXE observer progress smoke succeeded.

## Phase61C packaged evidence

- EXE rebuild success=true
- packaged EXE path used=true
- launcher_completed=true
- gameplay_eval_completed=true
- completed_runs=3
- success_rate=1.0
- max_rounds_reached=3
- run_state=completed
- current_milestone=`Run completed / 跑团完成`
- timeline_item_count=9
- safe_to_open_path_count=8
- overall_depth_label=good-demo-investigation
- continuity_depth_label=continuity-supported
- npc_memory_depth_label=npc-memory-good-demo
- clue_graph_depth_label=clue-graph-good-demo
- process_cleanup_success=true

## Observer panels

- `Live Progress / 实时进度`
- `Observer Timeline / 观战时间线`
- `Quality Summary / 调查质量摘要`

## Safety

- raw_provider_body_persisted=false
- Localhost provider only
- No production DB
- No canonical mutation
- No review enqueue
- No table-loop
- No behavior memory update
- Dev-only local observer console, not authoritative game state

## What this milestone means

- The packaged GUI can act as a local observer console.
- The operator can launch a run and see observer-oriented progress summaries.
- Timeline and quality labels are derived from safe local artifacts.
- Report, replay, and artifact paths can be located safely.
- The progress parser can read launcher status, gameplay eval, and variant
  artifacts without exposing raw provider or model bodies.

## What this milestone does NOT mean

- It is not production UI.
- It is not signed distribution.
- It is not an installer.
- It is not multiplayer UI.
- It is not canonical game-state integration.
- It is not a review-gated table-loop.
- It is not long campaign memory.
- It does not make LLM output authoritative.

## Stop doing for now

- Stop more packaged GUI observer smoke unless behavior regresses.
- Stop distribution or migration work.
- Stop dashboard, checklist, and release-index polish.
- Stop production or canonical work without an explicit M2-safety plan.

## Next options

1. M2-dev: scenario/party preset editor inside GUI.
2. M2-dev: live observer narration polish.
3. M2-quality: less templated narration / richer scene prose.
4. M2-safety: review-gated canonical/table-loop design.

Recommended next direction:

- Pause briefly.
- If continuing GUI work, choose scenario/party preset editor or live observer
  narration polish.
- Do not start distribution yet.
