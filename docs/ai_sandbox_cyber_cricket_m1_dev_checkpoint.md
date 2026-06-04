# Cyber-cricket M1-dev checkpoint

## 塞博斗蛐蛐 M1-dev 检查点

This is a milestone boundary note, not another dashboard, checklist, or release
index. The goal is to mark the short-term cyber-cricket M1-dev target as reached
and prevent scope creep into more shell/card/report polish.

## Evidence

- Phase50A commit: `fdfeca2d feat: add real-provider cyber-cricket dev launcher`
- Phase50B final smoke artifact path:
  `build-artifacts/local-model-baseline/phase50b/`
- `launcher_completed=true`
- `gameplay_eval_completed=true`
- `completed_runs=3`
- `success_rate=1.0`
- `stop_reason_counts max_rounds_reached=3`
- `overall_depth_label=basic-investigation`
- `raw_provider_body_persisted=false`

## Safety

- No production DB
- No canonical mutation
- No review enqueue
- No table-loop
- No behavior memory update
- Localhost provider only
- No model, shim, or background process was started by Codex
- No downloads or installs were performed

## What M1-dev means

- A one-command dev launcher exists for the AI Sandbox cyber-cricket flow.
- The real localhost Ollama path works with `ollama-generate`.
- `qwen2.5:1.5b` can run three variants for three rounds:
  `fog-hotel`, `locked-museum`, and `midnight-train`.
- The run reaches `max_rounds_reached` for all three variants.
- Readable JSON, Markdown, report, replay, and evaluation artifacts are
  generated for operator review.
- The flow remains dev-only, non-production, artifact-oriented, and
  non-canonical.

## What M1-dev does NOT mean

- It is not production-ready.
- It is not canonical game-state integration.
- It is not a multiplayer UI.
- It is not a review-gated real table-loop.
- It is not long campaign memory.
- It does not make LLM output authoritative.

## Stop doing for now

- Stop dashboard/checklist/release-index/shell-card polish.
- Stop provider discovery churn unless the local model path breaks.
- Stop production/canonical integration work without an explicit design.
- Stop adding more artifact wrappers before choosing an M2 track.

## Next milestone options

1. M2-dev: interactive local UI / launcher integration.
2. M2-quality: better investigation depth / NPC memory / clue consistency.
3. M2-safety: review-gated canonical integration design.

Recommended next direction:

- Pause feature churn briefly, then choose one M2 track intentionally.
