# M2-quality clue graph checkpoint

## M2-quality 线索图一致性检查点

This checkpoint marks the third concrete M2-quality milestone for the AI
Sandbox cyber-cricket work. It consolidates the current investigation-quality
stack: investigation continuity ledger, NPC claim memory, and clue graph
consistency. It is a concise readiness note, not another dashboard, checklist,
release index, shell-card polish pass, or runtime surface.

## Evidence

- Phase57A commit: `194e5a93 feat: add clue graph consistency tracking`
- Phase57B stability evidence:
  - 3/3 real-provider launcher runs.
  - success_rate=1.0 for all.
  - clue-graph-good-demo 3/3.
  - clue_node_count_total=13 for all.
  - clue_edge_count_total=17 for all.
  - npc_claim_support_edge_count_total=1 for all.
  - npc_claim_challenge_edge_count_total=6 for all.
  - open_question_clue_link_count_total=3 for all.
- Phase57B quality evaluator evidence:
  - overall_investigation_quality_score=94.
  - overall_investigation_quality_label=good-demo-continuity.
- Prior M2-quality evidence:
  - continuity ledger reached continuity-supported.
  - NPC claim memory reached npc-memory-good-demo.
  - clue graph reached clue-graph-good-demo.

## Safety

- `raw_provider_body_persisted=false`
- Localhost provider only
- No production DB
- No canonical mutation
- No review enqueue
- No table-loop
- No behavior memory update
- Dev-only artifact evidence, not authoritative game state.

## What this milestone means

- A per-run clue graph exists.
- Clue nodes and dependency edges are tracked.
- Clue graph context can feed future turns.
- NPC claims can be supported/challenged by clue edges.
- Open questions can link to clues.
- Report, replay, preview, launcher, and eval artifacts expose clue graph
  consistency.
- Repeated real localhost launcher runs maintained clue-graph-good-demo.
- The M2-quality stack now has continuity, named NPC claim memory, and clue
  dependency evidence working together in the dev-only real-provider demo loop.

## What this milestone does NOT mean

- It is not a canonical truth graph.
- It is not a production clue database.
- It is not long campaign mystery state.
- It is not perfect mystery design.
- It is not review-gated authoritative state.
- It is not multiplayer UI.
- It does not make LLM output authoritative.

## Stop doing for now

- Stop more clue graph stability reruns unless behavior regresses.
- Stop more dashboard/checklist/release-index/shell-card polish.
- Stop adding evaluator surfaces without a new quality question.
- Stop production/canonical integration without an explicit M2-safety plan.

## Next options

1. M2-quality next: NPC personality/stance drift control.
2. M2-quality next: longer 5-round mystery coherence evaluation.
3. M2-dev next: local UI integration for the launcher.
4. M2-safety next: review-gated canonical memory/truth graph design.

Recommended next direction:

- Pause briefly.
- If continuing M2-quality, choose either NPC personality/stance drift control
  or longer 5-round mystery coherence evaluation.
- Do not continue measuring the same clue graph stability question.
