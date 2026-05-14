# AI Sandbox Actual HTTP Transport Design

## Scope

This is a design doc, not an implementation.

The goal is to design a future minimal actual HTTP transport for the dev-only one-round real localhost dry-run smoke. This phase does not implement transport, does not call localhost/provider, does not start shim/model, does not read or write DB files, and does not connect production API/UI/table-loop paths.

Future transport remains copied-DB-only, artifact-only, non-authoritative, and review-gated. It must not mutate canonical state, enqueue review, approve actions, or table-loop.

## Why This Phase Exists

Phase 16Y implemented the `--real-transport` flag gate while still using mocked HTTP transport. Phase 16Z visually validated real-transport-shaped mocked artifacts. Phase 17A checkpoint concluded that the next step should be actual HTTP transport implementation design, not manual provider smoke.

The next risk is real HTTP behavior: raw body handling, timeout enforcement, connection failure, non-200 response mapping, invalid JSON handling, response size limits, and no-retry guarantees.

## Transport Placement

Actual HTTP transport should live behind the existing dry-run client adapter injected transport boundary. The dry-run client adapter should continue to receive an `AiSandboxLiveDryRunTransport` implementation and should not know how to start or supervise shim/model processes.

The CLI should select transport by explicit flags:

- `--mock-transport` selects the existing mocked transport.
- `--real-transport` selects the actual HTTP transport only in a later implementation phase.

Transport code must not import API routes, table-loop services, DB services, SessionService, repositories, review/approve modules, process managers, or provider runtime startup code. The transport must not provide a direct production provider path.

## Proposed Transport Type

Use a small stdlib-only `urllib.request` based transport, preferably as a project-local internal transport class or function that implements the existing transport protocol.

Design details:

- method: POST
- URL: explicit localhost `base_url`
- request body: JSON encoded bytes
- timeout: explicit `timeout_seconds` with hard cap enforced before calling `urllib`
- headers:
  - `Content-Type: application/json`
  - `Accept: application/json`
  - optional internal dev marker header only if useful
- response: existing `AiSandboxLiveDryRunHttpResponse` shape
- retries: no retries

Avoid new third-party dependencies in the first actual transport. Keeping the first implementation stdlib-only reduces packaging and runtime surface area.

## Raw Body Boundary

raw bytes/text may exist inside transport function local scope only.

The transport may read raw bytes from `urllib`, decode text locally, and parse JSON into a dict. After parsing or failure mapping, the raw text is discarded. The response object must not expose raw text body.

Errors must return safe error code/message categories only. No raw body may appear in exception repr, stdout, result metadata, artifacts, traces, or logs. The dry-run client and collector should only see sanitized JSON candidates or safe failure categories.

Tests must inject response bodies containing forbidden markers and prove they do not escape the transport, result metadata, stdout, artifacts, or log payloads.

## Error Mapping

- HTTP 200 with valid JSON maps to a sanitized JSON candidate.
- HTTP non-200 maps to `provider_error`.
- Connection refused maps to `endpoint_unavailable`.
- Timeout maps to `timeout`.
- Invalid JSON maps to `invalid_json`.
- Body too large maps to `provider_error` or `response_too_large`.
- Unsafe marker in JSON maps to `safety_stop` after adapter scan.
- `canonical_state_mutated=true` maps to `validation_rejected` or `safety_stop`.
- State version drift maps to `validation_rejected` or `collector_mismatch`.

All failure paths are fail-closed, no-retry, and must still allow the surrounding one-round service to run DB post-check and write a safe artifact when possible.

## Request Payload Boundary

The request payload should contain only non-authoritative dry-run metadata:

- `session_id`
- `actor_id`
- `role`
- `round_index`
- `dry_run_only=true`
- `no_auto_approve=true`
- `no_table_loop=true`
- `no_review_enqueue=true`
- `state_version`
- `context_fingerprint`
- `summary_fingerprint`
- `synthetic_memory_fingerprint`

The request payload must not contain:

- raw context
- raw canonical state
- hidden clues
- private notes
- raw `session_json`
- authoritative action payloads

## Response Schema Boundary

Expected response schema remains:

- `result_status`
- `proposal.kind`
- `proposal.summary`
- `proposal.rationale`
- `proposal.actions`
- `validation.is_valid`
- `validation.warnings`
- `trace.state_version_before`
- `trace.state_version_after`
- `trace.canonical_state_mutated`
- `trace.context_fingerprint`
- `canonical_state_mutated=false`
- optional `provider_error`

Unknown or missing essential fields fail closed before collected proposal metadata is accepted.

## Test Strategy Before Manual Smoke

Future implementation tests must use a fake local HTTP server or monkeypatched stdlib opener, not a real provider:

- success 200 JSON
- non-200 with unsafe raw body
- connection refused
- timeout
- invalid JSON
- huge body
- unsafe marker
- canonical mutation
- state drift
- no retry call count
- raw body never persisted
- headers/body shape
- localhost-only URL validation
- non-localhost rejection
- no process manager imports
- no shim/model startup imports
- no DB/service imports

The fake local HTTP server path should be test-only and must not be confused with a manual provider smoke. If monkeypatching `urllib` is simpler and more deterministic, prefer that for unit-level transport tests, then reserve a fake local HTTP server for one small integration-shaped test.

## Manual Smoke Gate After Implementation

Before any real provider call:

- actual HTTP transport implementation committed
- implementation tests pass
- manual smoke runbook reviewed
- copied DB prepared by the operator
- shim/model manually started
- endpoint manually verified
- one Keeper + one Player only
- `max_rounds=1`
- no retry
- no process manager
- timeout hard cap
- output under `build-artifacts`
- stop on first unsafe event

## Risk Assessment

| Risk | Why it matters | Mitigation |
| ---- | -------------- | ---------- |
| raw body leaks through exception | Exception text can accidentally echo provider content. | Catch transport exceptions and expose only safe error codes. |
| urllib error body gets logged | `HTTPError` can carry response body details. | Read and discard body locally; never attach it to result metadata. |
| timeout not enforced | A hung local model call can block developer workflows. | Enforce hard timeout cap before every `urllib` call. |
| non-localhost URL accepted | Real transport could reach unintended networks. | Keep localhost-only validation and explicit ack flags. |
| retry accidentally added | Retries can overload local model processes and hide failures. | Keep no retries and assert call count in tests. |
| large response consumes memory | A shim bug can return unexpectedly large content. | Add a response size cap and safe `response_too_large` mapping. |
| shim returns schema drift | Real output may not match mocked response contracts. | Validate response schema before collector handoff. |
| unsafe model output reaches collector | Unsafe content must not become proposal metadata. | Scan JSON before collector and map unsafe markers to `safety_stop`. |
| DB mutation during network call | The smoke must stay non-authoritative. | Keep DB pre/post mandatory and stop on `db_mutation_detected`. |
| artifact mistaken for canonical progression | Reports can be misread as campaign progress. | Keep artifact-only, not-authoritative, and requires-human-review wording. |

## Recommended Implementation Sequence

1. Phase 17C: actual HTTP transport scaffold with fake HTTP server tests.
2. Phase 17D: wire actual HTTP transport into CLI behind `--real-transport`, still tests only.
3. Phase 17E: manual smoke runbook update with exact command.
4. Phase 17F: optional one manual provider smoke with copied DB and shim already running.
5. Phase 17G: visual smoke for real provider artifact.
6. Phase 17H: readiness checkpoint before real visible summary.

## Recommended Next Step

Next should be **Phase 17C: actual HTTP transport scaffold with fake HTTP server tests**.

Still no manual provider smoke. Still no shim/model startup. Still no production DB. Tests must prove raw body non-persistence and no retry before any manual provider call is allowed.
