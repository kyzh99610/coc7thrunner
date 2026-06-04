# M2-quality continuity checkpoint

## M2-quality 调查连续性检查点

This checkpoint marks the first M2-quality milestone for the AI Sandbox
cyber-cricket work. It is a short readiness note, not another dashboard,
checklist, release index, or runtime surface.

## Evidence

- Phase52A commit: `e98da36d feat: add investigation continuity ledger`
- Phase53A continuity stability:
  - 3/3 runs completed.
  - `good-demo-investigation` 3/3.
  - `continuity-supported` 3/3.
  - `ledger_present/context` 3/3.
  - Ledger totals remained stable: open=3, clue=7, contradiction=3.
- Phase54A deterministic quality evaluation:
  - overall score=95.
  - overall label=`good-demo-continuity`.
  - fog-hotel=`good-demo-continuity`.
  - locked-museum=`good-demo-continuity`.
  - midnight-train=`good-demo-continuity`.

## Safety

- `raw_provider_body_persisted=false`
- No production DB
- No canonical mutation
- No review enqueue
- No table-loop
- No behavior memory update
- Dev-only artifact evidence, not authoritative game state.

## What this milestone means

- A per-run investigation continuity ledger exists.
- Public-safe ledger context feeds future turns in the generated full-auto loop.
- JSON, Markdown, HTML report, replay, and launcher artifacts show
  investigation continuity.
- Repeated real localhost launcher runs maintain `good-demo-investigation`.
- Deterministic evaluator rates the continuity quality as
  `good-demo-continuity`.
- The current M2-quality continuity layer is stable enough to stop measuring
  the same question repeatedly.

## What this milestone does NOT mean

- It is not production/canonical integration.
- It is not long campaign memory.
- It is not review-gated authoritative state.
- It is not multiplayer UI.
- It is not perfect NPC memory.
- It does not make LLM output authoritative.

## Stop doing for now

- Stop more dashboard/checklist polish.
- Stop adding more evaluator surfaces without a new question to answer.
- Stop production/canonical integration without an explicit M2-safety plan.
- Stop rerunning the same continuity benchmark unless behavior regresses.

## Next options

1. M2-quality next: NPC-specific memory / named NPC claim tracking.
2. M2-quality next: clue graph consistency and clue dependency validation.
3. M2-dev next: integrate launcher into local UI.
4. M2-safety next: review-gated canonical design.

Recommended next direction:

- Pause briefly.
- If continuing M2-quality, choose NPC-specific memory or clue graph
  consistency.
