# M2-quality NPC memory checkpoint

## M2-quality NPC 说法记忆检查点

This checkpoint marks the second concrete M2-quality milestone for the AI
Sandbox cyber-cricket work. It is a concise readiness note, not another
dashboard, checklist, release index, shell-card polish pass, or runtime
surface.

## Evidence

- Phase55A commit: `9989b991 feat: add NPC claim memory tracking`
- Phase55A added public-safe NPC claim memory:
  - named NPC claim memory exists.
  - NPC claims are attributed to named/public-role NPCs.
  - NPC followups are tracked.
  - possible contradictions are linked to NPC claims.
  - compact NPC claim context can feed future turns.
  - report, replay, preview, launcher, and eval artifacts expose NPC memory.
- Phase55B stability evidence:
  - 3/3 real-provider launcher runs.
  - success_rate=1.0 for all.
  - good-demo-investigation 3/3.
  - continuity-supported 3/3.
  - npc-memory-good-demo 3/3.
  - named_npc_count_total=9 for all.
  - npc_claim_count_total=7 for all.
  - npc_claim_followup_count_total=6 for all.
  - npc_claim_possible_contradiction_count_total=3 for all.
- Phase55B quality evaluator evidence:
  - overall_investigation_quality_score=94.
  - overall_investigation_quality_label=good-demo-continuity.
  - npc_claim_attribution_score_avg=97.
  - npc_claim_followup_score_avg=88.
  - npc_contradiction_linkage_score_avg=70.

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

- Per-run NPC claim memory exists.
- Named/public-role NPC claims are tracked.
- Followups are tracked.
- Possible contradictions are linked to NPC claims.
- NPC memory context can feed future turns.
- Report, replay, preview, launcher, and eval artifacts expose NPC memory.
- Repeated real localhost launcher runs maintained `npc-memory-good-demo`.
- The deterministic quality evaluator rates the NPC claim memory quality as
  good enough for the current demo layer.

## What this milestone does NOT mean

- It is not long campaign memory.
- It is not perfect NPC psychology.
- It is not canonical truth tracking.
- It is not production/canonical integration.
- It is not review-gated authoritative memory.
- It is not multiplayer UI.
- It does not make LLM output authoritative.

## Stop doing for now

- Stop more NPC memory stability reruns unless behavior regresses.
- Stop more dashboard/checklist polish.
- Stop adding more evaluator surfaces without a new quality question.
- Stop production/canonical integration without an explicit M2-safety plan.

## Next options

1. M2-quality next: clue graph consistency and clue dependency validation.
2. M2-quality next: NPC personality/stance drift control.
3. M2-dev next: local UI integration for the launcher.
4. M2-safety next: review-gated canonical memory design.

Recommended next direction:

- Pause briefly.
- If continuing M2-quality, choose clue graph consistency and clue dependency
  validation.
