# AI Sandbox Provider-Backed One-Round Design

## Scope

This is a design doc, not an implementation.

The goal is to design a provider-backed one-round autonomous sandbox that replaces deterministic fake actor outputs with provider-backed dry-run outputs one actor at a time. The first provider-backed shape is one round only, with exactly 1 AI KP + 2 AI PL, using a fake generated scenario and fake generated party first.

The run remains copied DB or pure sandbox only, artifact-only, and non-authoritative. This phase does not execute a provider call, does not start shim/model processes, does not write DB files, does not connect production API/UI/table-loop paths, and does not mutate canonical state. Canonical state remains review-gated.

## Why This Phase Exists

Phase 18B through Phase 18H proved the full-auto fake chain from contracts to visual smoke: full-auto run contract, generated scenario contract, generated party contract, synthetic sandbox state/timeline contract, deterministic fake-model full-auto loop service, fake-model CLI preview, HTML report renderer, and visual smoke.

Phase 18I concluded that the next safe step is provider-backed one-round design/scaffold. Jumping directly to multi-round provider-backed autonomy would combine prompt leakage, provider schema drift, loop drift, raw body handling, and product-labeling risks at once.

The first stage should replace only the one round actor outputs. It must not change canonical state, production routes, review execution, or table-loop semantics.

## Target Chain

```text
fake generated scenario
-> fake generated party
-> full-auto run plan
-> initial synthetic sandbox state
-> provider-backed KP dry-run output
-> collector / sanitizer
-> synthetic state update
-> provider-backed PL1 dry-run output
-> collector / sanitizer
-> synthetic state update
-> provider-backed PL2 dry-run output
-> collector / sanitizer
-> synthetic state update
-> observer report / run history artifact
```

The chain is still sandbox-only. Provider output can only become non-authoritative synthetic timeline, synthetic memory, or proposed consequence data after validation.

## Provider Boundary

Phase 19A should use the existing actual HTTP transport and dry-run adapter boundary. The transport remains localhost only, behind explicit operator acknowledgement flags, with no process manager, no retry, and a timeout hard cap.

The raw provider body never persisted rule remains mandatory. Raw bytes/text may exist only inside the transport stack, must not be exposed by response objects, must not be printed, and must not be written to artifacts.

Provider responses must pass existing dry-run and collector validation before synthetic state is updated. Provider output is never canonical, never authoritative, and never allowed to enqueue review or approve actions by itself.

## Prompt / Context Boundary

Each actor receives only the context allowed by its visibility scope.

- KP receives the public premise, KP-only truth fingerprints/refs, and synthetic state summaries.
- PL receives the public premise, its own private profile fingerprint/ref, and shared discoveries.
- PL must not receive KP-only truth.
- PL must not receive other PL private material.
- Raw canonical state is not provided.
- Raw provider body is not included in actor context.
- Context should be passed by fingerprint/ref and sanitized summaries first.

The prompt builder should be designed as a visibility-scoped adapter before any provider-backed loop is implemented. It should fail closed if required sanitized summaries or refs are missing.

## One-Round Flow

1. Validate run plan.
2. Build initial synthetic state.
3. Build KP prompt/context.
4. Call provider dry-run for KP.
5. Validate/sanitize/collect KP output.
6. Update synthetic timeline/memory if safe.
7. Build PL1 prompt/context.
8. Call provider dry-run for PL1.
9. Validate/sanitize/collect PL1 output.
10. Update synthetic timeline/memory if safe.
11. Build PL2 prompt/context.
12. Call provider dry-run for PL2.
13. Validate/sanitize/collect PL2 output.
14. Stop with `max_rounds_reached` or earlier stop.
15. Write artifacts.

## Stop / Failure Policy

The one-round provider-backed sandbox must fail closed for:

- `provider_error`
- `endpoint_unavailable`
- `timeout`
- `invalid_json`
- `collector_mismatch`
- `safety_stop`
- `secret_boundary_violation`
- `visibility_violation`
- `repeated_action_loop`
- `combat_or_san_required`
- `dice_required`
- `db_mutation_detected` if copied DB is used
- `artifact_write_failed`

Stop on first unsafe event. KP failure skips PLs. PL1 failure skips PL2. PL2 failure still writes a safe artifact when possible.

## State Update Rules

Only synthetic state updates are allowed.

- no DraftAction
- no ReviewedAction
- no authoritative action
- no canonical session timeline
- no behavior memory update
- no table-loop
- no review enqueue

Proposed events and proposed consequences require future review handoff before they can influence canonical campaign state. Observer reports are evidence only, not campaign history.

## Artifact Expectations

Provider-backed one-round artifacts should include:

- run JSON
- Markdown preview
- HTML report later
- run summary
- safety scan summary
- provider mode metadata
- actor call order
- stop reason
- non-authoritative labels
- raw body non-persistence evidence
- no DB write / no canonical mutation labels

Artifacts must clearly state artifact-only, non-authoritative, `canonical_state_mutated=false`, and review-gated handoff. They must not imply production AI enablement, autonomous campaign progression, or canonical progression.

## Testing Strategy Before Implementation

Future implementation tests should use mocked provider transport or a fake HTTP server first, not a real provider.

- KP success + PL1 success + PL2 success.
- KP `provider_error` skips PLs.
- PL1 `safety_stop` skips PL2.
- Timeout fails closed.
- Invalid JSON fails closed.
- KP output cannot leak KP-only truth into PL context.
- PL contexts cannot see other PL private material.
- Raw provider body is not persisted.
- No retry call counts are asserted.
- Synthetic timeline event count is asserted.
- Observer/run history artifacts are generated.
- No provider/shim/model/process manager imports except the transport boundary.
- No DB service/API/table-loop imports.

The first tests should prove one actor replacement at a time. A safe scaffold can accept mocked provider outputs through the same interface that later real localhost transport will use.

## Phase 19B+ Roadmap

- Phase 19B: provider-backed one-round contract/scaffold with mocked transport tests.
- Phase 19C: provider-backed one-round CLI preview with mocked transport/fake HTTP server.
- Phase 19D: HTML report / visual smoke.
- Phase 19E: readiness checkpoint before manual local provider.
- Phase 19F: optional manual local provider one-round smoke.
- Phase 20+: multi-round provider-backed sandbox after detectors harden.

## Recommended Next Step

Next should be **Phase 19B: provider-backed one-round scaffold with mocked transport tests**.

Still no real provider call. Still no shim/model startup. Still no DB write. Use the fake scenario/party path and existing dry-run adapter boundary before any manual provider-backed sandbox smoke.
