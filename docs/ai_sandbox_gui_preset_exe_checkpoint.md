# GUI preset packaged EXE checkpoint

## GUI 预设打包 EXE 检查点

This checkpoint records the dev-only GUI preset milestone. It is not a runtime
feature, dashboard, checklist, release index, installer, signed distribution, or
production UI plan. The purpose is to mark that the operator can configure a
scenario/party preset from the GUI and that the packaged EXE can run that same
preset flow through the localhost cyber-cricket launcher.

## Commit evidence

- Phase62A commit: `328d554f feat: add GUI scenario and party presets`
- Phase62B commit: `170d6b20 fix: support GUI preset real smoke`
- Phase62C evidence: packaged EXE preset real smoke succeeded.

## Phase62C packaged preset evidence

- provider=`ollama-generate`
- model=`qwen2.5:1.5b`
- players=3
- variant_choice=all-three
- player_archetype_hints includes journalist / doctor / detective
- launcher_completed=true
- gameplay_eval_completed=true
- completed_runs=3
- success_rate=1.0
- max_rounds_reached=3
- overall_depth_label=good-demo-investigation
- continuity_depth_label=continuity-supported
- npc_memory_depth_label=npc-memory-good-demo
- clue_graph_depth_label=clue-graph-good-demo
- actor_order includes keeper + investigator-1/2/3
- timeline_item_count=9
- safe_to_open_path_count=5
- forbidden_marker_hits=[]

## Phase62B fixes captured

- Windows stdout ASCII escape for Chinese hints, so bilingual public-safe hints
  do not cause a successful artifact run to exit as a failed subprocess.
- Generation service uses operator request players as the deterministic
  boundary, so provider party payload cannot override a 3-player GUI request.

## Safety

- raw_provider_body_persisted=false
- Localhost provider only
- No production DB
- No canonical mutation
- No review enqueue
- No table-loop
- No behavior memory update
- Dev-only local GUI/EXE, not authoritative game state

## What this milestone means

- A human operator can configure scenario and party choices from the GUI.
- GUI presets can preserve public-safe run choices.
- Investigator role hints can reach artifacts as public-safe metadata.
- The packaged EXE path can run the same preset flow.
- A 3-player operator request is respected over provider party payload.
- Save, load, and reset preset actions are available for local dev runs.

## What this milestone does NOT mean

- It is not production UI.
- It is not signed distribution.
- It is not an installer.
- It is not canonical character creation.
- It is not private backstory generation.
- It is not a review-gated table-loop.
- It is not long campaign memory.
- It does not make LLM output authoritative.

## Stop doing for now

- Stop repeating packaged preset smoke unless behavior regresses.
- Stop EXE packaging polish unless usability breaks.
- Stop distribution or migration planning.
- Stop dashboard, checklist, and release-index polish.

## Next options

1. M2-dev: live observer narration polish.
2. M2-dev: scenario pack editor / local scenario JSON import.
3. M2-quality: less templated narration and richer scene prose.
4. M2-safety: review-gated canonical/table-loop design.

Recommended next direction:

- Pause briefly.
- If continuing GUI work, choose live observer narration polish or scenario pack
  editor.
- Do not start distribution yet.
