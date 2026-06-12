# Packaged local scenario pack checkpoint

## 打包 GUI 本地团本检查点

This checkpoint records the packaged local scenario pack milestone for the AI
Sandbox cyber-cricket demo. It is a dev-only readiness marker, not a runtime
feature, dashboard, release index, installer, signed distribution, production
scenario library, or canonical integration plan.

## Commit evidence

- Phase64A commit: `69a3f4d6 feat: add local scenario pack support`
- Phase64B commit: `b55d15f2 fix: support local scenario pack real smoke`

## Phase64C packaged EXE evidence

- packaged GUI local scenario pack smoke succeeded
- EXE rebuild success
- provider=`ollama-generate`
- model=`qwen2.5:1.5b`
- local scenario pack=`fog-library-demo`
- launcher_completed=true
- gameplay_eval_completed=true
- completed_runs=3
- success_rate=1.0
- max_rounds_reached=3
- good-demo-investigation
- continuity-supported
- npc-memory-good-demo
- clue-graph-good-demo
- scenario pack content hits=11
- forbidden marker hits=[]
- process cleanup success

## Local scenario pack content evidence

- Fog Library Demo
- 雾中图书馆 Demo
- fog-library-demo
- old library
- reading room
- archive desk
- librarian
- night guard
- missing card
- wet footprint
- torn index slip

## Phase64B fix captured

Artifacts previously only showed scenario pack title/id/count, which proved the
pack was loaded but did not prove the public scenario details reached the
operator-facing display layer. Phase64B added public-safe label metadata so
preview/report/replay artifacts now display scenario pack details such as
location labels, NPC labels, and clue seed labels.

## Safety

- raw_provider_body_persisted=false
- Localhost provider only
- No production DB
- No canonical mutation
- No review enqueue
- No table-loop
- No behavior memory update
- Dev-only local scenario pack, not authoritative scenario canon

## What this milestone means

- An operator can select a local dev-only scenario JSON pack.
- GUI and launcher paths can pass the local scenario pack through.
- The packaged EXE can run the local scenario pack flow.
- Artifacts can prove public-safe pack details reached display.
- Cyber-cricket can now be guided by user-provided original scenario seed
  material.

## What this milestone does NOT mean

- It is not bundled copyrighted scenario support.
- It is not a production scenario library.
- It is not signed distribution.
- It is not an installer.
- It is not canonical scenario ingestion.
- It is not hidden-solution support.
- It is not a review-gated table-loop.
- It is not long campaign memory.
- It does not make LLM output authoritative.

## Stop doing for now

- Stop repeating packaged local scenario pack smoke unless behavior regresses.
- Stop EXE, distribution, and migration work.
- Stop dashboard, checklist, and release-index polish.
- Stop production or canonical work without an explicit M2-safety plan.

## Next options

1. M2-dev: richer GUI observer playback controls.
2. M2-quality: less templated narration and richer scene prose.
3. M2-dev: local scenario pack editor UI fields instead of file-only import.
4. M2-safety: review-gated canonical/table-loop design.

Recommended next direction:

- Pause briefly.
- If continuing GUI work, choose richer observer playback controls.
- Do not start distribution yet.
