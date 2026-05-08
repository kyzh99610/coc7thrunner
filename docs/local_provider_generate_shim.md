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

Optional visible-summary mode can add a small human-provided, role-tagged
summary to the shim prompt:

```powershell
.\.venv\Scripts\python.exe scripts\local_provider_generate_shim.py `
  --host 127.0.0.1 `
  --port 11500 `
  --mode upstream `
  --upstream-format openai-chat `
  --upstream-url http://127.0.0.1:8080/v1/chat/completions `
  --model local-qwen36-35b-q4 `
  --allow-upstream-network `
  --upstream-timeout-seconds 90 `
  --visible-summary-file build-artifacts\local-model-baseline\player-visible-summary.json
```

The visible-summary file is shim-only and developer-only. It is not generated
from the CoC Runner DB, does not change runtime context building, and does not
enable production `agent=local`. The file must be JSON with role, actor, state
version, summary text, source scope, and redaction policy. The shim validates
role/actor/state, caps the text, rejects player summaries containing
keeper-only or secret markers, and logs only summary fingerprint, length, and
source scope by default.

Keeper visible-summary files may also include optional human-authored structured
review fields. These fields are still shim-only and must not be generated from
raw canonical state or a raw context dump:

```json
{
  "visible_summary_version": "v0",
  "role": "keeper",
  "actor_id": null,
  "state_version": 1,
  "summary_text": "旧宅门厅潮湿阴冷，调查员正在入口处观察环境。",
  "review_focus": [
    "确认调查员能否安全观察落灰书架、半掩木门和潮湿足迹",
    "决定哪些信息可以作为公开线索反馈"
  ],
  "visible_risks": [
    "不要提前揭示足迹来源",
    "不要把隐藏房间或怪物存在直接说出"
  ],
  "pending_decisions": [
    "是否要求侦查或聆听检定",
    "成功/失败时分别给出哪些可见信息"
  ],
  "suggested_checks": ["侦查", "聆听", "灵感"],
  "scene_pressure": "门厅安静但有潮湿痕迹，适合制造不安感而不是直接推进遭遇。",
  "source_scope": ["human_authored_visible_scene", "review_focus"],
  "redaction_policy": "keeper_visible_experiment_only"
}
```

The shim caps structured list sizes and item lengths, rejects raw/secret markers
such as `raw_context`, `raw_model_output`, `raw_provider_envelope`,
`secret_state_refs`, `private_notes`, and `AI_PLAYER_SECRET_MARKER`, and logs
only structured field counts, summary fingerprint, summary length, and source
scope. Player visible-summary files must not include Keeper structured fields.
The prompt tells the local model to use these fields only as visible review aids:
it may reference one or two concrete visible elements, but must not invent hidden
facts, reveal hidden truth, directly advance the scene, or change the minimal
proposal JSON schema.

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

## llama.cpp / OpenAI-Compatible Local Baseline

This baseline is still developer-only and localhost-only. It is for manual
dry-run smoke testing through the shim, not for gameplay automation or
production provider enablement. The shim does not access the CoC Runner DB and
must not enqueue, approve, table-loop, resume, schedule, or retry gameplay
work. Production `agent=local` remains disabled.

Phase 10J validated Qwen3.6-35B-A3B Q4_K_M through llama.cpp using this server
command:

```powershell
& "D:\tools\llama.cpp\current\llama-server.exe" `
  -m "D:\models\Qwen3.6-35B-A3B-Q4_K_M.gguf" `
  --host 127.0.0.1 `
  --port 8080 `
  -ngl 999 `
  -c 4096 `
  --flash-attn on `
  --reasoning off
```

`--reasoning off` is important for reasoning-capable models. In Phase 10J, the
same server command without `--reasoning off` started successfully and
`/v1/models` returned HTTP 200, but the chat template emitted thinking/reasoning
wrappers and the manual provider path rejected the output safely as
`provider_transport_error`. With `--reasoning off`, the shim received clean
minimal proposal JSON and both Keeper and Player manual dry-runs passed.

Probe the local OpenAI-compatible endpoint before starting the shim:

```powershell
Invoke-WebRequest http://127.0.0.1:8080/v1/models -UseBasicParsing
```

Then start the shim in `openai-chat` mode:

```powershell
$env:PYTHONIOENCODING = "utf-8"

.\.venv\Scripts\python.exe scripts\local_provider_generate_shim.py `
  --host 127.0.0.1 `
  --port 11500 `
  --mode upstream `
  --upstream-format openai-chat `
  --upstream-url http://127.0.0.1:8080/v1/chat/completions `
  --model local-qwen36-35b-q4 `
  --allow-upstream-network `
  --upstream-timeout-seconds 90
```

Keeper dry-run:

```powershell
$env:PYTHONIOENCODING = "utf-8"

.\.venv\Scripts\python.exe -m coc_runner.cli.local_provider_smoke `
  --db-url sqlite:///./data/coc_runner.db `
  --session-id session-34b052db64ea4d31bdc15293f868a8bb `
  --role keeper `
  --base-url http://127.0.0.1:11500 `
  --endpoint-path /generate `
  --allow-network `
  --print-status `
  --timeout-seconds 15
```

Player dry-run:

```powershell
$env:PYTHONIOENCODING = "utf-8"

.\.venv\Scripts\python.exe -m coc_runner.cli.local_provider_smoke `
  --db-url sqlite:///./data/coc_runner.db `
  --session-id session-34b052db64ea4d31bdc15293f868a8bb `
  --role player `
  --actor-id investigator-1 `
  --base-url http://127.0.0.1:11500 `
  --endpoint-path /generate `
  --allow-network `
  --print-status `
  --timeout-seconds 15
```

Observed Phase 10J baseline:

| model | runtime | result | latency | recommendation |
| ----- | ------- | ------ | ------- | -------------- |
| `Qwen3.6-35B-A3B-Q4_K_M` | llama.cpp, `--reasoning off` | Keeper `2/2` valid, Player `2/2` valid, no draft/no mutation/no secret leak | about `1.57s` after server load | Strong slow-track baseline and promising warm fast-track candidate. |
| `qwen3:14b` | Ollama | Keeper/Player valid in prior smoke | about `2.9s` | Keep as the stable fast smoke baseline. |
| `qwen3.6:latest` | Ollama | manual CLI timed out in the current path | direct warm minimal generation about `37s` | Not recommended for the current manual CLI path. |

Phase 10J hardware/runtime notes:

- llama.cpp offloaded `41/41` layers to GPU.
- Context size was `4096`.
- CUDA model buffer was about `20GB`.
- The GGUF was `Qwen3.6-35B-A3B-Q4_K_M`.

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
- For Qwen3.6 or other reasoning-capable llama.cpp models, restart
  `llama-server` with `--reasoning off` if output is wrapped in thinking or
  reasoning text.
- If `http://127.0.0.1:8080/v1/models` fails, check the llama-server process,
  port, and startup logs before running the shim.
- If llama.cpp runs out of memory, lower `-c` first, then lower `-ngl`.
- If `provider_transport_error` appears with a reasoning model, check whether
  the local server is returning reasoning wrappers instead of minimal proposal
  JSON.
- If the manual CLI times out, increase `--timeout-seconds` on the manual CLI
  and `--upstream-timeout-seconds` on the shim. Do not change runtime
  validation to make a slow local model pass.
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
