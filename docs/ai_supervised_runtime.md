# AI Supervised Runtime Safety Chain

This document summarizes the current supervised AI runtime boundary through Phase
6D. It is an audit and runbook, not a claim that production real-provider play is
enabled.

## Current Status Summary

The project has a supervised AI turn skeleton for Keeper and Player roles. AI can
build role-scoped context, produce a typed proposal, pass a deterministic policy
gate, and either return a dry-run result or create a human-review draft. The AI
path cannot directly mutate authoritative session state. Authoritative mutation
still requires the existing human review path.

Production HTTP provider selection remains fake-only. Real/cloud/local provider
agents are disabled in production routes. The manual localhost CLI added in
Phase 6D is dry-run only and is not a gameplay endpoint.

## Phase Map

- Phase 1 established the keeper-only projection spine and secret-scoped views.
- Phase 2 added `keeper_operator_turn_snapshot` and read-only Keeper surfaces.
- Phase 3A-3C added supervised single-step AI context, proposal, fake agents,
  review enqueue, and the proposal validator / role policy gate.
- Phase 3D-3H added provider-neutral agent boundaries, scripted output adapter,
  lifecycle trace, AI review provenance, and compact Keeper review display.
- Phase 3I-3K added state-version stale guards, stale AI approve blocking, and
  explicit human override with reason for stale-only AI drafts.
- Phase 4A-4C added provider-shaped adapters, sanitized provider request
  envelopes, and provider failure taxonomy with retry denied.
- Phase 5A-5D added supervised single-turn table loop start, stop policy, and
  explicit resume after human review.
- Phase 6A-6D added hard-gated local provider seams, explicit localhost
  transport, and dry-run-only manual smoke CLI.

## Core Principle: AI Drafts, Humans Approve

AI output is not trusted input. It may produce a proposal or a draft, but it does
not become authoritative history until a human operator reviews and approves it.

Allowed AI state flow:

1. Build role-scoped context.
2. Generate proposal through fake, scripted, provider-shaped, or local manual
   provider agent.
3. Normalize provider output into an `AiTurnProposal`.
4. Validate the proposal with `AiProposalValidator`.
5. Return dry-run metadata or enqueue a review draft.
6. Mutate authoritative state only through `review_draft_action(... approve)`.

## Projection And Secret Boundary

Keeper context may include Keeper-only projection data and the compact Keeper
operator snapshot. Player / investigator context must not include Keeper-only
snapshot, source index, relation, coverage, owner coverage, private notes, secret
refs, or hidden pending review details.

The investigator projection continues to expose no Keeper operator snapshot.

## Keeper Operator Snapshot

`keeper_operator_turn_snapshot` is a deterministic, Keeper-only, projection-time
snapshot. It is visible in Keeper read surfaces and may inform Keeper AI context.
It is not exposed to player context, player provider envelopes, player traces, or
manual player CLI output.

## AI Turn Context

`AiTurnContextBuilder` builds role-scoped AI context from existing session views.
It does not call a model, mutate state, or use checkpoint repositories. Context
serialization and fingerprints are deterministic.

## Agent And Provider Boundary

`AiAgentRegistry` keeps production HTTP fake-only. Non-fake providers such as
`openai`, `anthropic`, `provider`, `llm`, `scripted`, or `local` are rejected by
normal HTTP routes unless an explicit service-level test seam is used.

Provider-shaped agents implement `AiTurnAgent` and can only return proposals to
`SupervisedAiTurnLoopService`. They cannot enqueue drafts or approve actions
directly.

## Provider Request Envelope

Provider transports receive `AiProviderRequestEnvelope`, not raw canonical state,
raw projection, or raw `AiTurnContext`. The envelope contains whitelisted,
compact, deterministic, role-scoped context fields and safety rules.

Player provider envelopes must not contain:

- `keeper_operator_turn_snapshot`
- source index / relation / coverage spine fields
- owner coverage
- private notes
- secret refs
- injected secret markers
- raw context, raw projection, or raw canonical state

## Model Output Adapter

Provider raw output is treated as untrusted data. `AiModelOutputAdapter` accepts
only the small proposal-shaped JSON/text schema:

```json
{
  "kind": "keeper_supervised_turn_hint",
  "summary": "Short human-readable summary.",
  "action": {
    "type": "ai_keeper_fake_turn_proposal",
    "suggested_action": "inspect_keeper_coverage"
  },
  "rationale": "Short rationale for human review.",
  "review_required": true
}
```

Player proposals use `kind: "player_supervised_intent"` and a player-safe
`action` payload. Unknown fields, missing fields, invalid JSON, oversized output,
role mismatch, direct execution requests, or secret-looking content are rejected
with sanitized errors.

## Proposal Validator

`AiProposalValidator` is mandatory for fake, scripted, provider-shaped, local
mock, and manual localhost proposals. It enforces:

- allowed proposal kinds by role
- required summaries and payload fields
- review-required supervision
- no direct authoritative execution requests
- no player-visible Keeper-only fields or secret markers

Invalid proposals create no draft and mutate no state.

## Review Queue And AI Provenance

Valid `enqueue_review` AI proposals attach sanitized provenance under
`DraftAction.structured_action["ai_provenance"]`. Provenance includes fingerprints,
validation status, state versions, result status, agent source, and human approval
requirements. It does not include raw context, raw provider envelope, raw model
output, prompt text, private notes, or secret values.

Manual / non-AI drafts have no AI provenance and continue to use the existing
review flow.

## Stale Context Guard

Supervised AI steps accept optional `expected_state_version`. If the expected
version differs from current session state, the service returns
`rejected_stale_context` before agent work when practical. After the agent returns,
the service checks that current state still matches the context version before
enqueue.

Stale attempts create no draft and mutate no state.

## Stale Approve Blocker And Human Override

AI-generated drafts with stale, future, unknown, or malformed provenance are
checked before authoritative execution. Normal approve blocks stale AI drafts.

Only stale AI provenance can be overridden. The reviewer must explicitly pass an
override flag and a non-empty reason. Future / unknown / malformed AI provenance
cannot be overridden. Manual drafts are unaffected.

Override metadata is stored in reviewed action decision metadata and does not
become executable structured action.

## Table-Loop Start, Stop, And Resume

`SupervisedAiTableTurnLoopService` composes existing supervised single-step and
review APIs. It does not build proposals directly, bypass validators, bypass stale
guards, or directly mutate canonical state.

Current table-loop behavior is single-turn and supervised:

- `enqueue_review_only` starts with Keeper draft enqueue and stops for human
  review.
- `enqueue_and_approve_for_test` is service-level test mode only.
- Stop policy records deterministic reasons such as pending human review, stale
  context, provider error, adapter error, validation rejection, existing pending
  review, or safety phase limit.
- Resume is explicit, stateless, and fresh-state based. It does not rely on a
  process-local loop cache.

This is not a scheduler and not an autonomous loop.

## Manual Local Provider Smoke CLI

The manual smoke command is a developer-only dry-run wrapper:

```powershell
python -m coc_runner.cli.local_provider_smoke `
  --session-id <session-id> `
  --role keeper `
  --base-url http://127.0.0.1:11434 `
  --allow-network
```

Player example:

```powershell
python -m coc_runner.cli.local_provider_smoke `
  --session-id <session-id> `
  --role player `
  --actor-id ai-1 `
  --base-url http://localhost:11434 `
  --allow-network
```

Required arguments:

- `--session-id`
- `--role keeper|player`
- `--base-url`
- `--allow-network`

Player smoke also requires `--actor-id` or `--investigator-id`.

Optional arguments:

- `--db-url`
- `--endpoint-path`
- `--timeout-seconds`
- `--expected-state-version`
- `--print-status`

Manual CLI guardrails:

- localhost-only URL: `http://localhost`, `http://127.0.0.1`, or `http://[::1]`
- dry-run only
- no review item creation
- no human approve
- no table-loop start
- no resume
- no production HTTP provider enablement
- sanitized JSON output only

Allowed CLI output includes status, state versions, proposal kind/summary/
fingerprint, validation result, trace fingerprints/status, and provider error
metadata. It does not print raw context, raw projection, raw provider envelope,
raw local HTTP request body, raw model output, Keeper snapshot body, private
notes, secret refs, or API keys.

## Manual Smoke Troubleshooting

- Missing `--allow-network`: the command exits before service or client work.
- Missing `--base-url`: the command exits before service or client work.
- Public or cloud URL: rejected by localhost URL validation.
- Invalid JSON: returned as a sanitized provider/model output error.
- Provider timeout: returned as `provider_timeout`, retry is not automatic.
- Validation reject: proposal is reported invalid, no draft is created.
- Stale expected version: returns stale context status before provider work when
  practical.

## Production-Disabled Provider Policy

Normal HTTP routes remain conservative:

- `/sessions/{id}/ai/supervised-step` defaults to fake agents.
- `/sessions/{id}/ai/supervised-step agent=local` is rejected.
- `/sessions/{id}/ai/supervised-table-turn` is disabled by default.
- Table-loop HTTP only allows fake agents when its internal gate is enabled.
- Production routes do not instantiate `LocalhostHttpClient`.

## Explicit Non-Goals

The current implementation does not provide:

- production real provider enablement
- OpenAI or Anthropic calls
- automatic local LLM gameplay
- CLI enqueue, approve, table-loop, or resume behavior
- streaming
- tool calling
- automatic retry
- scheduler
- autonomous campaign loop
- UI provider controls
- projection schema changes
- database migrations

## Known Limitations And Recommended Next Phase

The implementation is intentionally conservative. Manual localhost smoke is only
for developer dry-run checks against an existing session. It is not a public API
and not a gameplay control surface.

`ai_turn_loop_service.py` now holds many contracts and is large enough to justify
a later extraction pass. Reasonable future modules:

- `ai_provider_contracts.py`
- `ai_provider_envelope.py`
- `ai_provider_errors.py`
- `ai_local_provider.py`
- `ai_turn_validation.py`

Recommended next phase: consolidate module boundaries with no behavior change,
after a checkpoint or commit is made.
