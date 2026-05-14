# AI Sandbox Real Localhost Dry-Run Design

## Scope

This is a design doc, not an implementation.

The goal is a future dev-only one-round copied-DB smoke with a real localhost dry-run client. It is not production local provider enablement, not a production runner, and not a production API/UI route.

This design does not start shim/model processes, does not add a process manager, does not write canonical state, does not enqueue review, does not approve, does not table-loop, and does not touch `data/coc_runner.db`. Output remains artifact-only.

## Why This Phase Exists

The copied DB fake dry-run chain proved that the real read-only DB probe can surround a one-round fake actor flow and that the artifact path can report the result safely.

The next risk is different: real localhost response shape, timeout behavior, raw output leakage, and collector compatibility. This phase designs that boundary before any provider call is implemented.

## First Real Localhost Smoke Boundary

The first real localhost smoke must remain narrow:

- `max_rounds=1`
- one Keeper + one Player
- copied DB only
- real read-only DB probe
- fake visible summary
- real localhost dry-run client adapter
- mocked transport tests first
- shim/model already running only for a later manual smoke
- no process manager
- no retry
- timeout hard cap
- DB pre/post mandatory
- artifact-only
- no review enqueue, approve, or table-loop
- no canonical mutation

The first implementation should use fake visible summary first, not real visible summary. That isolates provider response shape, timeout handling, sanitization, and collector compatibility before adding real session-context loading. Real visible summary should follow only after localhost response handling is proven.

## Request/Policy

The future request must require:

- explicit copied `db_url`
- `session_id`
- Keeper and Player actor ids
- `max_rounds=1`
- localhost `base_url`
- `allow_localhost_provider`
- `shadow_preview_ack`
- `drift_warning_ack`
- `dry_run_only`
- `no_auto_approve`
- `no_table_loop`
- `no_review_enqueue`
- hard-capped `timeout_seconds`
- `output_dir` under `build-artifacts`
- explicit copied DB acknowledgement
- no process manager flag

The request must reject:

- non-localhost `base_url`
- missing copied DB acknowledgement
- `data/coc_runner.db`
- missing timeout
- timeout too high
- retry flags
- process manager, start-model, or start-shim flags
- review, approve, or table-loop flags
- production or autonomous wording

## Real Localhost Dry-Run Client Contract

The design uses the existing `AiSandboxLiveDryRunClientAdapter`. The first implementation should add mocked transport tests for real-ish response shapes. Manual real localhost smoke comes later.

Request payload fields:

- `session_id`
- `actor_id`
- `role`
- `round_index`
- `dry_run_only=true`
- `no_auto_approve=true`
- `no_table_loop=true`
- visible summary fingerprints
- synthetic memory fingerprint
- no raw context

Response handling:

- HTTP 200 + valid JSON maps to a sanitized result.
- non-200 maps to `provider_error`.
- transport timeout maps to `timeout`.
- connection refused maps to `provider_error` or `endpoint_unavailable`.
- invalid JSON maps to `invalid_json` or `validation_rejected`.
- unsafe marker maps to `safety_stop`.

There are no retries. Raw response text and raw provider body are never persisted.

## Expected Response Schema

The expected shim response schema is:

- `status` or `result_status`
- `proposal`
- `proposal.kind`
- `proposal.summary`
- `proposal.rationale`
- `proposal.actions`
- `validation`
- `validation.is_valid`
- `validation.warnings`
- `trace`
- `trace.state_version_before`
- `trace.state_version_after`
- `trace.canonical_state_mutated`
- `trace.context_fingerprint`
- optional `provider_error`
- `canonical_state_mutated=false`

Rejected/error shapes:

- `provider_error`
- `timeout`
- `validation_rejected`
- `safety_stop`

Any unknown or missing essential field fails closed. A raw provider envelope is forbidden.

## Sanitization Boundary

Raw provider body may exist only inside the transport stack. The adapter result stores only sanitized_result.

Logs and artifacts store only fingerprints, status, warning codes, violation codes, elapsed timing, and summarized proposal metadata. The explicit boundary is: raw provider body never persisted. Raw model output never persisted. Raw context never persisted.

The response JSON is scanned before collector handoff. The collector receives only sanitized result.

## Wiring Order For First Real Localhost Design

```text
1. Validate copied DB request and localhost flags.
2. DB pre-check using real read-only DB probe.
3. Fake Keeper visible summary.
4. Keeper real localhost dry-run client call.
5. Sanitize dry-run result.
6. Collector adapter.
7. Append synthetic memory.
8. Fake Player visible summary with updated digest.
9. Player real localhost dry-run client call.
10. Sanitize dry-run result.
11. Collector adapter.
12. Append synthetic memory.
13. DB post-check.
14. Compare DB pre/post.
15. Artifact adapter writes success/failure.
```

If the Keeper provider call fails, the Player step is skipped, DB post-check still runs, and a safe failure artifact is written.

If the Player provider call fails, DB post-check still runs and a safe failure artifact is written.

## Stop Policy

The first real localhost design must preserve these stop reasons:

- `provider_error`
- `timeout`
- `invalid_json`
- `validation_rejected`
- `safety_stop`
- `collector_mismatch`
- `visible_summary_stale`
- `db_mutation_detected`
- `artifact_write_failed`
- `endpoint_unavailable`
- `copied_db_forbidden`
- `real_provider_not_acknowledged`

Every stop is fail-closed. No later actor call occurs after a Keeper failure or safety stop.

## Testing Plan Before Manual Provider Smoke

Future tests must cover:

- mocked transport success with real-ish schema
- mocked non-200
- mocked timeout
- mocked connection refused
- mocked invalid JSON
- mocked raw provider envelope leakage
- mocked raw model output marker
- mocked unsafe secret marker
- collector accepts sanitized real-ish output
- collector rejects malformed real-ish output
- no raw provider body in result metadata/artifact
- DB pre/post still wraps provider call
- Keeper provider failure skips Player and still post-checks
- Player provider failure still post-checks
- no retry call count
- copied DB path only
- no process manager imports
- no shim/model startup imports

## Manual Smoke Prerequisites Later

For a later phase only:

- operator already has copied DB
- operator manually starts shim/model
- operator verifies `/v1/models` or shim health separately
- operator provides localhost `base_url` explicitly
- no process manager
- no retries
- `max_rounds=1`
- one Keeper + one Player
- output under `build-artifacts`
- DB pre/post mandatory

## Risk Assessment

| Risk | Why it matters | Mitigation |
| ---- | -------------- | ---------- |
| provider response shape mismatch | The collector may not understand actual localhost output. | Add mocked real-ish response contract tests before any manual provider call. |
| raw provider body leakage | Provider responses can contain raw model text or secret-adjacent content. | Keep raw provider body inside transport only and scan sanitized JSON before collector. |
| timeout/hang | A hung localhost call can block the dev smoke. | Require timeout hard cap and no retry. |
| endpoint unavailable | Missing shim/model should fail closed, not continue actor flow. | Map connection failure to `endpoint_unavailable` or `provider_error`. |
| retry storm | Repeated local calls can overload shim/model. | Assert transport call count and keep no retry. |
| unsafe model output | Model output may request direct mutation or leak forbidden markers. | Scan response JSON and stop with `safety_stop`. |
| collector mismatch | Sanitized real-ish output may not map to collected proposal metadata. | Add collector compatibility tests before manual smoke. |
| DB mutation while provider call runs | A shadow smoke must detect any canonical change. | Keep DB pre/post mandatory and stop with `db_mutation_detected`. |
| fake visible summary too unrealistic | Provider behavior may not match real context later. | Use fake visible summary first to isolate provider shape, then add real visible summary later. |
| operator confusion: copied DB but real provider | A real provider path can sound like production AI. | Require copied DB acknowledgement and strong artifact-only wording. |
| artifact mistaken for canonical progression | Reports can look like campaign advancement. | Keep not-authoritative, requires-human-review, no approve, no table-loop, and no canonical mutation wording prominent. |

## Recommended Implementation Sequence

1. Phase 16S: mocked real-localhost response contract tests for dry-run client + collector.
2. Phase 16T: one-round service test with real dry-run client adapter using mocked transport, copied DB fixture, fake visible summary.
3. Phase 16U: dev-only CLI design/checkpoint before manual provider.
4. Phase 16V: manual real localhost smoke runbook, no implementation.
5. Phase 16W: optional manual smoke with shim already running.
6. Phase 16X: readiness checkpoint before real visible summary integration.

## Recommended Next Step

Next should be **Phase 16S: mocked real-localhost response contract tests**.

Still no real provider call. Still no shim/model startup. Still use copied DB or `tmp_path` fixtures. The purpose is to prove response schema, sanitizer behavior, collector compatibility, and raw body non-persistence.
