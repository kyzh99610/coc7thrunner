# Packaged GUI observer playback checkpoint

## 打包 GUI 观战回放检查点

This checkpoint records the packaged GUI observer playback milestone for the AI
Sandbox cyber-cricket demo. It is a dev-only readiness marker, not a runtime
feature, dashboard, checklist, release index, installer, signed distribution,
production UI, or canonical integration plan.

## Commit evidence

- Phase65A commit: `44c53815 feat: add GUI observer playback controls`
- Phase65B evidence: Python GUI real observer playback smoke succeeded.
- Phase65C evidence: packaged GUI observer playback smoke succeeded.

## Phase65B Python GUI evidence

- Python GUI real observer playback smoke succeeded.
- playback summary generated from real safe artifacts.
- Timeline, selected beat, investigator highlights, NPC claim highlights, clue
  highlights, narration, and safe artifact links were visible.
- Local scenario pack content remained visible through playback.

## Phase65C packaged EXE evidence

- packaged GUI observer playback smoke succeeded
- EXE rebuild success
- packaged_exe_path_used=true
- provider=`ollama-generate`
- model=`qwen2.5:1.5b`
- launcher_completed=true
- gameplay_eval_completed=true
- completed_runs=3
- success_rate=1.0
- max_rounds_reached=3
- good-demo-investigation
- continuity-supported
- npc-memory-good-demo
- clue-graph-good-demo
- run_state=completed
- timeline_item_count=9
- selected_timeline_detail_present=true
- investigator_action_highlights_present=true
- npc_claim_highlights_present=true
- clue_graph_highlights_present=true
- observer_narration_present=true
- safe_artifact_links_count=9
- spectator_readability_label=spectator-readable
- local scenario pack hits include fog-library, old library, librarian, wet footprint
- forbidden_marker_hits=[]
- process cleanup success

## Safety

- raw_provider_body_persisted=false
- Localhost provider only
- No production DB
- No canonical mutation
- No review enqueue
- No table-loop
- No behavior memory update
- Dev-only local observer playback, not authoritative game state

## What this milestone means

- The packaged GUI can show observer playback from safe artifacts.
- The operator can browse timeline and selected beat.
- Investigator, NPC, and clue highlights are available in GUI-facing playback.
- Observer narration and safe artifact links are available.
- Local scenario pack details remain visible through playback.
- Cyber-cricket is closer to a replay/observer console.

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

- Stop repeating packaged observer playback smoke unless behavior regresses.
- Stop EXE, distribution, and migration work.
- Stop dashboard, checklist, and release-index polish.
- Stop production or canonical work without an explicit M2-safety plan.

## Next options

1. M2-quality: less templated narration and richer scene prose.
2. M2-dev: local scenario pack editor UI fields instead of file-only import.
3. M2-dev: richer replay filtering/search controls.
4. M2-safety: review-gated canonical/table-loop design.

Recommended next direction:

- Pause briefly.
- If continuing, choose less templated narration / richer scene prose.
- Do not start distribution yet.
