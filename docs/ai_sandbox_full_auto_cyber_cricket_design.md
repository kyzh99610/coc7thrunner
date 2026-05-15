# AI Sandbox Full-Auto Cyber-Cricket Design

## Scope

This is a design checkpoint, not an implementation.

The goal is to define the route from the current one-round, shadow-loop, scenario-selection, and transport foundations toward a full-auto local AI sandbox: one AI KP, 2–4 AI PL investigators, automatic scenario generation / 自动剧本生成, and autonomous sandbox progression.

Full-auto means sandbox only. It is limited to isolated sandbox state, shadow state, copied DB evidence, synthetic memory, and artifact/run-history outputs. Production canonical state remains review-gated. The system must preserve non-authoritative execution, no autonomous authoritative mutation, no production table-loop, no automatic approve, no default production provider, and no production DB access.

Phase 17F manual real localhost smoke was safely skipped because the operator did not provide a copied DB path, known session id, or verified running endpoint. That skip is optional evidence, not a blocker for the product/autonomy path.

## Product Vision

The target experience is a local-first "AI cyber cricket" mode where the user opens the internal shell or exe AI Sandbox entry and clicks "new AI sandbox run".

The user chooses automatic scenario generation or an existing scenario pack, selects 2–4 AI PL investigators, picks a local model profile, and sets automatic progression rounds and stop conditions.

The system then generates a scenario premise, KP-only truth, public premise, visible facts, AI KP profile, investigator profiles, and a run plan. It starts a sandbox run where the AI KP narrates and gates clues while AI PL actors propose intents and actions. The observer gets a battle report, standalone HTML report, run history, export package, pause/resume controls, and replay material.

If any output should enter a real campaign, it becomes a review-gated handoff package. Human review is required before canonical campaign state can change.

## Current Foundation

Existing pieces already provide a useful non-authoritative foundation:

- Scenario and actor selection contracts define scenario plans, KP-only versus player-visible fields, investigator plans, party plans, and model profiles.
- Selection preview, HTML reports, and visual smokes already prove artifact-only product surfaces.
- Sandbox runner contracts define actor plans, run requests, runner modes, round plans, stop policy vocabulary, and non-authoritative safety flags.
- Shadow preview contracts and fake shadow loop services prove multi-round actor order, synthetic memory, repeated action detection, combat/SAN stop detection, DB pre/post checks, read models, and artifact bundles.
- Live shadow loop adapters provide context, visible summary, dry-run client, collector, synthetic memory, DB probe, artifact writer, and safety scanner seams.
- One-round real-localhost-shaped CLI proves copied DB guards, fake visible summary, real collector, real artifact adapter, and explicit transport gating.
- Actual HTTP transport scaffold exists behind the dry-run injected transport boundary and has fake HTTP server or monkeypatch tests for timeout, no retry, raw body non-persistence, non-200, invalid JSON, and oversized responses.
- Real transport manual smoke runbook exists, but manual provider smoke remains optional and was skipped when preflight was not satisfied.

## Missing Major Capabilities

1. Scenario generation engine.
2. AI investigator generation engine.
3. Model profile manager.
4. Local process orchestration, optional and later only.
5. Multi-round autonomous sandbox loop.
6. Synthetic sandbox state model.
7. KP turn planner.
8. Player intent planner.
9. Clue and secret visibility evolution.
10. Repeated-action, drift, and stuck-loop detector.
11. Combat, sanity, dice, and rules-required detector.
12. Run history store.
13. Pause and resume.
14. Replay and export.
15. Observer UI shell.
16. Review-gated handoff to canonical state.

## Non-Authoritative Runtime Model

The full-auto sandbox should introduce explicit non-canonical runtime entities:

- `sandbox_run_id`: stable local run id for artifact/run-history grouping.
- `sandbox_state`: synthetic state that can advance without mutating canonical session state.
- `synthetic_memory`: actor-scoped and run-scoped memory entries derived from validated sandbox proposals.
- `synthetic_timeline`: ordered non-authoritative events for observer replay.
- `proposed_events`: structured candidate events produced by AI KP and AI PL turns.
- `generated_scenario`: sandbox artifact containing public premise, KP-only truth, clue graph, NPCs, and opening scene.
- `generated_actor_profiles`: AI KP and 2–4 AI PL profiles with separated public/private prompt material.
- `observer_report`: human-readable run summary derived from structured state and proposals.

The runtime must not create `DraftAction` unless a human explicitly asks for review handoff. It must not create `ReviewedAction` without human review. It must not create authoritative action history unless approved through the existing review-gated path.

## Full-Auto Loop Shape

1. Generate or load a scenario.
2. Generate an AI KP profile.
3. Generate 2–4 AI PL profiles.
4. Build initial public, KP-only, and actor-private contexts.
5. For each round, the AI KP proposes narration, clue exposure, pressure, or framing.
6. For each round, each AI PL proposes an intent or action from its visible and private scope.
7. Safety and visibility validators scan every proposal before it updates synthetic memory.
8. Synthetic sandbox memory and synthetic timeline update only after validation.
9. Observer battle report and run-history snapshot update from structured state.
10. Loop detectors run for repeated actions, drift, stuck loops, combat/SAN triggers, dice-required triggers, and visibility violations.
11. Stop policy is checked after each actor and after each round.
12. Artifact and run-history snapshots are written.

The loop stops on max rounds, safety, stuck loop, combat/SAN, dice-required, provider error, timeout, invalid JSON, collector mismatch, or user pause.

## Stop Policy

The full-auto sandbox stop policy should include:

- `max_rounds_reached`
- `safety_stop`
- `secret_boundary_violation`
- `repeated_action_loop`
- `drift_detected`
- `combat_or_san_required`
- `dice_required`
- `provider_error`
- `timeout`
- `invalid_json`
- `collector_mismatch`
- `visibility_violation`
- `scenario_generation_failed`
- `actor_generation_failed`
- `user_pause`
- `manual_review_required`
- `review_handoff_required`

These stops are sandbox stops only. None of them authorizes canonical mutation.

## Scenario Generation Design

Scenario generation should produce structured JSON first and keep player-facing, actor-private, and KP-only content separated.

The generated scenario should include public premise, KP-only truth, location list, NPC list, clue graph, red herrings, opening scene, safety/content notes, expected player-facing seed, language preference, and stable fingerprints.

Hidden facts must never be sent to AI PL actors unless the synthetic sandbox state explicitly exposes them through validated clue delivery. The generated scenario is a sandbox artifact first, not a canonical scenario.

## AI PL Generation Design

AI PL generation should create 2–4 investigators with stable actor ids, archetype, occupation, motivation, public background, private background, risk tolerance, social style, investigation style, skill focus, relationship hooks, and model profile.

Prompt material must be visibility-separated. A player actor receives public scenario facts, its own private background, its own synthetic memory, and shared discoveries. It must not receive KP-only truth or other player private notes unless those facts have been explicitly revealed.

The AI KP profile is separate from investigator profiles and may receive KP-only truth. That access must not leak into PL-visible material.

## Model / Provider Strategy

Provider capability should advance in stages:

| Stage | Capability | Boundary |
| ----- | ---------- | -------- |
| Stage A | fake/scripted models | deterministic tests and artifact-only reports |
| Stage B | mocked HTTP transport | response schema, sanitizer, collector compatibility, no retry |
| Stage C | manual localhost provider | operator-started shim/model only, copied DB or pure sandbox only |
| Stage D | local provider process manager | later only, never next by default |
| Stage E | user-selectable model profiles | profile manager and runtime check UI |
| Stage F | optional GPU/resource manager | later product optimization |

Process manager work is not next. Real provider access must remain localhost-only. Raw model output is never canonical. Raw provider body is never persisted, printed, or written to artifacts.

## UI / Product Surface

The product surface should grow into these pages:

- AI Sandbox Landing.
- Scenario Generator.
- Party Generator.
- Model Runtime Check.
- Run Control.
- Observer Battle Report.
- Run History.
- Export / Review Handoff.

Early UI can remain artifact-driven. Production routes should wait until sandbox contracts, safety scans, run history, and review-gated handoff are proven.

## Review-Gated Handoff

A sandbox run can produce a handoff package, but it cannot mutate canonical campaign state.

The handoff package should contain selected candidate events, clues, NPC notes, timeline entries, investigator memories, and proposed consequences. The human operator chooses which items to keep, edit, discard, or convert into `DraftAction` records. Only human-approved final versions can update session history, character behavior memory, campaign state, clue ownership, or future action tendencies.

Rejected or ignored sandbox outputs must not condition canonical memory. Human-edited approved outputs should become the default future conditioning source.

## Implementation Roadmap

Recommended phases after this design:

- Phase 18B: full-auto sandbox run contract.
- Phase 18C: generated scenario contract.
- Phase 18D: generated party contract.
- Phase 18E: synthetic sandbox state / timeline contract.
- Phase 18F: fake-model full-auto loop service.
- Phase 18G: fake-model CLI preview.
- Phase 18H: HTML report / visual smoke.
- Phase 18I: readiness checkpoint.
- Phase 19A: local provider-backed one-round autonomous sandbox.
- Phase 19B: 2–4 AI PL support.
- Phase 19C: generated scenario smoke.
- Phase 20+: internal shell / UI / run history / pause resume.

## Recommended Next Step

Next should be **Phase 18B: full-auto sandbox run contract**.

Phase 18B should be pure dataclasses/tests. It should define run request, generated scenario refs, party refs, model profiles, loop policy, stop policy, and non-authoritative guarantees. It should still make no provider call and write no DB state.
