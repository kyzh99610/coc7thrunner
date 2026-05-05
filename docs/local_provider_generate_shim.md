# Local Provider `/generate` Shim Runbook

This is a developer-only compatibility helper for manual local-provider dry-run
smoke tests. It is not a gameplay endpoint and is not wired into production app
routes.

## Boundaries

- Manual dry-run only.
- No enqueue, approve, table-loop, resume, scheduler, or retry loop.
- No CoC Runner DB access from the shim.
- No production `agent=local` enablement.
- No API keys, cloud URLs, OpenAI SDK, or Anthropic SDK.
- The shim binds to localhost only by default.
- Upstream proxy mode requires explicit `--allow-upstream-network` and a
  localhost upstream URL.

## Current Manual CLI Contract

`python -m coc_runner.cli.local_provider_smoke` sends a sanitized provider
request envelope to:

```text
<base-url><endpoint-path>
```

For this shim, use `/generate`. The request body contains sanitized fields such
as:

- `role`
- `actor_id`
- `state_version`
- `context_fingerprint`
- `allowed_proposal_kinds`
- `sanitized_context`
- `safety_rules`

The endpoint must return only the minimal proposal JSON:

```json
{
  "kind": "keeper_supervised_turn_hint",
  "summary": "short summary",
  "action": {
    "type": "ai_keeper_fake_turn_proposal",
    "suggested_action": "inspect_keeper_coverage"
  },
  "rationale": "short rationale",
  "review_required": true
}
```

Player example:

```json
{
  "kind": "player_supervised_intent",
  "summary": "short player-visible intent",
  "action": {
    "type": "ai_player_fake_intent",
    "intent": "observe_current_scene"
  },
  "rationale": "short rationale based only on visible player context",
  "review_required": true
}
```

Do not return markdown fences, chain-of-thought, tool calls, direct execution
requests, raw context echoes, or approval/mutation requests.

## Sample Mode

Sample mode is deterministic and does not call an upstream model:

```powershell
.\.venv\Scripts\python.exe scripts\local_provider_generate_shim.py `
  --host 127.0.0.1 `
  --port 11434 `
  --mode sample
```

Then run the manual keeper smoke:

```powershell
.\.venv\Scripts\python.exe -m coc_runner.cli.local_provider_smoke `
  --db-url sqlite:///./data/coc_runner.db `
  --session-id session-34b052db64ea4d31bdc15293f868a8bb `
  --role keeper `
  --base-url http://127.0.0.1:11434 `
  --endpoint-path /generate `
  --allow-network `
  --print-status
```

Player smoke:

```powershell
.\.venv\Scripts\python.exe -m coc_runner.cli.local_provider_smoke `
  --db-url sqlite:///./data/coc_runner.db `
  --session-id session-34b052db64ea4d31bdc15293f868a8bb `
  --role player `
  --actor-id investigator-1 `
  --base-url http://127.0.0.1:11434 `
  --endpoint-path /generate `
  --allow-network `
  --print-status
```

Expected success properties:

- exit code `0`
- `mode` is `dry_run`
- `validation.is_valid` is `true`
- `canonical_state_mutated` is `false`
- `state_version_before == state_version_after`
- no draft or reviewed action is created

## Upstream Local Model Mode

Use upstream mode only for localhost model servers. The shim sends the sanitized
request to a local model endpoint and extracts a minimal proposal JSON from the
response.

For `ollama-generate` and `openai-chat`, the shim sends a compact prompt built
from role, actor, state version, context fingerprint, allowed proposal kinds, and
context shape metadata. It intentionally does not paste raw context values into
the model prompt. Ollama requests also disable streaming/thinking and bound the
response length to keep the manual CLI dry-run within its localhost timeout.
Because raw scene facts are intentionally withheld, upstream mode should produce
short Chinese-first review/checking proposals rather than scene-specific
narration.

For a custom local endpoint that already accepts a sanitized request:

```powershell
.\.venv\Scripts\python.exe scripts\local_provider_generate_shim.py `
  --host 127.0.0.1 `
  --port 11500 `
  --mode upstream `
  --upstream-format raw-envelope `
  --upstream-url http://127.0.0.1:11434/generate `
  --allow-upstream-network
```

For an Ollama `/api/generate`-style endpoint:

```powershell
.\.venv\Scripts\python.exe scripts\local_provider_generate_shim.py `
  --host 127.0.0.1 `
  --port 11500 `
  --mode upstream `
  --upstream-format ollama-generate `
  --upstream-url http://127.0.0.1:11434/api/generate `
  --model <local-model-name> `
  --allow-upstream-network
```

For an OpenAI-compatible local chat endpoint such as llama.cpp server:

```powershell
.\.venv\Scripts\python.exe scripts\local_provider_generate_shim.py `
  --host 127.0.0.1 `
  --port 11500 `
  --mode upstream `
  --upstream-format openai-chat `
  --upstream-url http://127.0.0.1:8080/v1/chat/completions `
  --model <local-model-name> `
  --allow-upstream-network
```

Then point the manual smoke CLI at the shim port:

```powershell
$env:PYTHONIOENCODING = "utf-8"
.\.venv\Scripts\python.exe -m coc_runner.cli.local_provider_smoke `
  --session-id <session-id> `
  --role keeper `
  --base-url http://127.0.0.1:11500 `
  --endpoint-path /generate `
  --allow-network `
  --print-status
```

## Troubleshooting

- Connection refused or timeout: start the shim, confirm the port, then retry.
- Windows `UnicodeEncodeError` while printing CLI JSON: set
  `$env:PYTHONIOENCODING = "utf-8"` before running the manual smoke command.
- `upstream_network_opt_in_required`: add `--allow-upstream-network`.
- `upstream_url_not_localhost`: use only `http://localhost`, `http://127.0.0.1`,
  or `http://[::1]`.
- `upstream_missing_minimal_proposal`: update the local model prompt so it
  returns only the minimal proposal JSON.
- `upstream_unknown_proposal_field`: remove top-level fields outside
  `kind`, `summary`, `action`, `rationale`, and `review_required`.
- Runtime validation reject: keep the shim unchanged; adjust local model output
  so it does not request direct execution, approval, mutation, or keeper-only
  player content.
