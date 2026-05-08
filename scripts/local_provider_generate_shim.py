from __future__ import annotations

import argparse
import hashlib
import json
import sys
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, TextIO
from urllib import error as urllib_error
from urllib import request as urllib_request
from urllib.parse import urlparse


JsonObject = dict[str, Any]

LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})
MINIMAL_PROPOSAL_FIELDS = frozenset(
    {"kind", "summary", "action", "rationale", "review_required"}
)
DEFAULT_MAX_REQUEST_BYTES = 64 * 1024
DEFAULT_MAX_RESPONSE_BYTES = 4000
DEFAULT_MAX_VISIBLE_SUMMARY_BYTES = 16 * 1024
DEFAULT_MAX_VISIBLE_SUMMARY_TEXT_LENGTH = 700
DEFAULT_MAX_VISIBLE_SUMMARY_LIST_ITEMS = 6
DEFAULT_MAX_VISIBLE_SUMMARY_ITEM_LENGTH = 180
DEFAULT_MAX_VISIBLE_SUMMARY_SCENE_PRESSURE_LENGTH = 260
DEFAULT_UPSTREAM_NUM_PREDICT = 192
KEEPER_STRUCTURED_VISIBLE_SUMMARY_LIST_FIELDS = (
    "review_focus",
    "visible_risks",
    "pending_decisions",
    "suggested_checks",
)
KEEPER_STRUCTURED_VISIBLE_SUMMARY_TEXT_FIELDS = ("scene_pressure",)
KEEPER_STRUCTURED_VISIBLE_SUMMARY_FIELDS = (
    *KEEPER_STRUCTURED_VISIBLE_SUMMARY_LIST_FIELDS,
    *KEEPER_STRUCTURED_VISIBLE_SUMMARY_TEXT_FIELDS,
)
VISIBLE_SUMMARY_RAW_FORBIDDEN_MARKERS = (
    "raw_context",
    "raw_model_output",
    "raw_provider_envelope",
    "secret_state_refs",
    "private_notes",
    "ai_player_secret_marker",
)
PLAYER_VISIBLE_SUMMARY_FORBIDDEN_MARKERS = (
    "keeper_operator_turn_snapshot",
    "source_index",
    "relation",
    "typed_relation_group",
    "coverage",
    "typed_coverage_group",
    "owner_coverage",
    *VISIBLE_SUMMARY_RAW_FORBIDDEN_MARKERS,
)
MODEL_OUTPUT_INSTRUCTION = """Return only valid JSON matching this schema:
{
  "kind": "...",
  "summary": "...",
  "action": {...},
  "rationale": "...",
  "review_required": true
}
Do not include markdown fences, chain-of-thought, tool calls, direct execution
requests, raw context echoes, or approval/mutation requests."""


class ShimError(ValueError):
    def __init__(self, *, code: str, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


@dataclass(frozen=True)
class ShimConfig:
    host: str
    port: int
    mode: str
    upstream_url: str | None
    upstream_format: str
    model: str | None
    allow_upstream_network: bool
    upstream_timeout_seconds: float
    max_request_bytes: int = DEFAULT_MAX_REQUEST_BYTES
    max_response_bytes: int = DEFAULT_MAX_RESPONSE_BYTES
    visible_summary_file: str | None = None


class GenerateShimServer(ThreadingHTTPServer):
    def __init__(self, server_address: tuple[str, int], config: ShimConfig) -> None:
        super().__init__(server_address, GenerateShimRequestHandler)
        self.config = config


class GenerateShimRequestHandler(BaseHTTPRequestHandler):
    server: GenerateShimServer

    def do_GET(self) -> None:  # noqa: N802 - stdlib handler name
        if self.path == "/healthz":
            self._write_json(200, {"ok": True, "mode": self.server.config.mode})
            return
        self._write_json(
            404,
            {"error": {"code": "not_found", "message": "Only /generate is supported."}},
        )

    def do_POST(self) -> None:  # noqa: N802 - stdlib handler name
        if urlparse(self.path).path != "/generate":
            self._write_json(
                404,
                {
                    "error": {
                        "code": "unsupported_path",
                        "message": "The local provider shim only exposes /generate.",
                    }
                },
            )
            return
        try:
            request_body = self._read_request_json()
            visible_summary = load_visible_summary_for_request(
                request_body,
                self.server.config,
            )
            log_request_metadata(
                request_body,
                stream=sys.stderr,
                visible_summary=visible_summary,
            )
            if self.server.config.mode == "sample":
                proposal = build_sample_proposal(request_body)
            else:
                proposal = fetch_upstream_proposal(
                    request_body,
                    self.server.config,
                    visible_summary=visible_summary,
                )
            self._write_json(200, proposal)
        except ShimError as exc:
            self._write_json(
                exc.status_code,
                {"error": {"code": exc.code, "message": exc.message}},
            )

    def log_message(self, format: str, *args: object) -> None:
        # Keep stdlib request logging from printing request bodies.
        sys.stderr.write(f"local-provider-shim http {self.command} {self.path}\n")

    def _read_request_json(self) -> JsonObject:
        length_header = self.headers.get("content-length")
        try:
            length = int(length_header or "0")
        except ValueError as exc:
            raise ShimError(
                code="invalid_content_length",
                message="Content-Length must be an integer.",
            ) from exc
        if length <= 0:
            raise ShimError(code="empty_request", message="Request body is required.")
        if length > self.server.config.max_request_bytes:
            raise ShimError(
                code="request_too_large",
                message="Request body exceeds the shim safety limit.",
                status_code=413,
            )
        raw_body = self.rfile.read(length)
        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ShimError(
                code="invalid_request_json",
                message="Request body must be valid UTF-8 JSON.",
            ) from exc
        if not isinstance(payload, dict):
            raise ShimError(
                code="invalid_request_json",
                message="Request body must be a JSON object.",
            )
        return payload

    def _write_json(self, status_code: int, payload: JsonObject) -> None:
        body = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
        self.send_response(status_code)
        self.send_header("content-type", "application/json; charset=utf-8")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Dev-only localhost /generate shim for manual local-provider dry-run smoke. "
            "It does not touch the CoC Runner DB or production HTTP routes."
        )
    )
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=11434)
    parser.add_argument("--mode", choices=("sample", "upstream"), default="sample")
    parser.add_argument(
        "--upstream-format",
        choices=("raw-envelope", "ollama-generate", "openai-chat"),
        default="raw-envelope",
    )
    parser.add_argument("--upstream-url")
    parser.add_argument("--model")
    parser.add_argument("--allow-upstream-network", action="store_true")
    parser.add_argument("--upstream-timeout-seconds", type=float, default=10.0)
    parser.add_argument(
        "--visible-summary-file",
        help=(
            "Optional developer-only role-tagged visible-summary JSON file. "
            "The shim validates role/actor/state and only logs fingerprint/length."
        ),
    )
    return parser


def validate_config(config: ShimConfig) -> None:
    validate_bind_host(config.host)
    if config.port <= 0 or config.port > 65535:
        raise ShimError(code="invalid_port", message="--port must be 1..65535.")
    if config.mode == "sample":
        return
    if not config.allow_upstream_network:
        raise ShimError(
            code="upstream_network_opt_in_required",
            message="Upstream mode requires explicit --allow-upstream-network.",
        )
    if not config.upstream_url:
        raise ShimError(
            code="upstream_url_required",
            message="Upstream mode requires --upstream-url.",
        )
    validate_local_http_url(config.upstream_url)
    if config.upstream_format in {"ollama-generate", "openai-chat"} and not config.model:
        raise ShimError(
            code="upstream_model_required",
            message="This upstream format requires --model.",
        )
    if config.upstream_timeout_seconds <= 0:
        raise ShimError(
            code="upstream_timeout_invalid",
            message="--upstream-timeout-seconds must be greater than zero.",
        )
    if config.visible_summary_file:
        validate_visible_summary_file_path(config.visible_summary_file)


def validate_bind_host(host: str) -> None:
    normalized = (host or "").strip().lower()
    if normalized not in LOCAL_HOSTS:
        raise ShimError(
            code="bind_host_not_localhost",
            message="The shim may only bind to localhost, 127.0.0.1, or ::1.",
        )


def validate_local_http_url(url: str) -> None:
    parsed = urlparse((url or "").strip())
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "http" or host not in LOCAL_HOSTS:
        raise ShimError(
            code="upstream_url_not_localhost",
            message="Upstream URL must be an explicit localhost HTTP URL.",
        )


def validate_visible_summary_file_path(path: str) -> None:
    visible_summary_path = Path(path)
    if not visible_summary_path.exists() or not visible_summary_path.is_file():
        raise ShimError(
            code="visible_summary_file_not_found",
            message="--visible-summary-file must point to an existing JSON file.",
        )
    if visible_summary_path.stat().st_size > DEFAULT_MAX_VISIBLE_SUMMARY_BYTES:
        raise ShimError(
            code="visible_summary_file_too_large",
            message="Visible summary file exceeds the shim safety limit.",
        )


def build_sample_proposal(request_body: JsonObject) -> JsonObject:
    role = str(request_body.get("role") or "").strip().lower()
    allowed_kinds = request_body.get("allowed_proposal_kinds")
    allowed = {
        str(kind).strip()
        for kind in allowed_kinds
        if str(kind).strip()
    } if isinstance(allowed_kinds, list) else set()

    if role == "keeper":
        kind = "keeper_supervised_turn_hint"
        if allowed and kind not in allowed:
            raise ShimError(
                code="sample_kind_not_allowed",
                message="Request does not allow the keeper sample proposal kind.",
            )
        return {
            "kind": kind,
            "summary": "建议 KP 先审查当前局面、待审草稿与 coverage 诊断。",
            "action": {
                "type": "ai_keeper_fake_turn_proposal",
                "suggested_action": "inspect_keeper_coverage",
            },
            "rationale": "sample shim 只返回 review-gated 草稿建议；不会执行、审批或改写状态。",
            "review_required": True,
        }
    if role == "player":
        kind = "player_supervised_intent"
        if allowed and kind not in allowed:
            raise ShimError(
                code="sample_kind_not_allowed",
                message="Request does not allow the player sample proposal kind.",
            )
        return {
            "kind": kind,
            "summary": "调查员想观察当前场景中的可见线索。",
            "action": {
                "type": "ai_player_fake_intent",
                "intent": "observe_current_scene",
            },
            "rationale": "sample shim 只基于 player-visible intent；不会访问 KP-only 内容。",
            "review_required": True,
        }
    raise ShimError(
        code="unsupported_role",
        message="Sample shim only supports role=keeper or role=player.",
    )


def fetch_upstream_proposal(
    request_body: JsonObject,
    config: ShimConfig,
    *,
    visible_summary: JsonObject | None = None,
) -> JsonObject:
    if config.upstream_url is None:
        raise ShimError(code="upstream_url_required", message="Upstream URL is required.")
    upstream_request = urllib_request.Request(
        config.upstream_url,
        data=json.dumps(
            build_upstream_payload(
                request_body,
                config,
                visible_summary=visible_summary,
            ),
            ensure_ascii=False,
            sort_keys=True,
        ).encode("utf-8"),
        headers={"content-type": "application/json", "accept": "application/json"},
        method="POST",
    )
    try:
        opened = urllib_request.urlopen(
            upstream_request,
            timeout=config.upstream_timeout_seconds,
        )
        with opened as response:
            raw_body = response.read(config.max_response_bytes + 1)
    except urllib_error.HTTPError as exc:
        raise ShimError(
            code="upstream_non_2xx",
            message="Upstream local model endpoint returned a non-2xx response.",
            status_code=502,
        ) from exc
    except TimeoutError as exc:
        raise ShimError(
            code="upstream_timeout",
            message="Upstream local model endpoint timed out.",
            status_code=504,
        ) from exc
    except OSError as exc:
        raise ShimError(
            code="upstream_transport_error",
            message="Could not reach upstream local model endpoint.",
            status_code=502,
        ) from exc
    if len(raw_body) > config.max_response_bytes:
        raise ShimError(
            code="upstream_response_too_large",
            message="Upstream response exceeds the shim safety limit.",
            status_code=502,
        )
    try:
        upstream_payload = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ShimError(
            code="upstream_invalid_json",
            message="Upstream response must be valid UTF-8 JSON.",
            status_code=502,
        ) from exc
    return extract_minimal_proposal(upstream_payload)


def build_upstream_payload(
    request_body: JsonObject,
    config: ShimConfig,
    *,
    visible_summary: JsonObject | None = None,
) -> JsonObject:
    if config.upstream_format == "raw-envelope":
        payload: JsonObject = {
            "instruction": MODEL_OUTPUT_INSTRUCTION,
            "request": request_body,
        }
        if visible_summary is not None:
            payload["visible_summary"] = visible_summary
        return payload
    prompt = build_model_prompt(request_body, visible_summary=visible_summary)
    if config.upstream_format == "ollama-generate":
        return {
            "model": config.model,
            "prompt": prompt,
            "stream": False,
            "think": False,
            "options": {
                "temperature": 0,
                "num_predict": DEFAULT_UPSTREAM_NUM_PREDICT,
            },
        }
    return {
        "model": config.model,
        "messages": [
            {"role": "system", "content": MODEL_OUTPUT_INSTRUCTION},
            {"role": "user", "content": prompt},
        ],
        "stream": False,
        "temperature": 0,
        "max_tokens": DEFAULT_UPSTREAM_NUM_PREDICT,
    }


def build_model_prompt(
    request_body: JsonObject,
    *,
    visible_summary: JsonObject | None = None,
) -> str:
    role = str(request_body.get("role") or "").strip().lower()
    proposal = build_prompt_proposal_skeleton(role)
    safe_metadata = {
        "role": request_body.get("role"),
        "actor_id": request_body.get("actor_id"),
        "state_version": request_body.get("state_version"),
        "context_fingerprint": request_body.get("context_fingerprint"),
        "allowed_proposal_kinds": request_body.get("allowed_proposal_kinds"),
        "context_shape": summarize_context_shape(request_body.get("sanitized_context")),
    }
    summary_section = ""
    has_structured_keeper_summary = False
    if visible_summary is not None:
        summary_prompt_payload = {
            "visible_summary_version": visible_summary["visible_summary_version"],
            "role": visible_summary["role"],
            "actor_id": visible_summary["actor_id"],
            "state_version": visible_summary["state_version"],
            "summary_text": visible_summary["summary_text"],
            "summary_fingerprint": visible_summary["summary_fingerprint"],
            "source_scope": visible_summary["source_scope"],
            "redaction_policy": visible_summary["redaction_policy"],
        }
        structured_keeper_summary = visible_summary.get("keeper_structured_summary")
        if isinstance(structured_keeper_summary, dict) and structured_keeper_summary:
            has_structured_keeper_summary = True
            summary_prompt_payload["keeper_review_fields"] = structured_keeper_summary
            summary_section = (
                "Optional Keeper visible-summary review fields are enabled for "
                "this dev-only dry-run. Treat summary_text, review_focus, "
                "visible_risks, pending_decisions, suggested_checks, and "
                "scene_pressure as human-authored visible review aids, not hidden "
                "truth. Use only these fields and the compact metadata below. "
                "Reference one or two concrete visible elements or review-focus "
                "items when helpful. The proposal must remain a KP review/checking "
                "hint: explain what the human KP should inspect, call for, or "
                "withhold, but do not directly advance the scene, reveal hidden "
                "facts, or invent facts absent from the visible summary. Keep the "
                "action kind and payload shape unchanged. Do not reuse the default "
                "placeholder summary when a structured visible summary is provided. "
                "A Keeper response that repeats the generic sentence about only "
                "checking the situation summary, pending drafts, and player-visible "
                "boundaries fails this smoke. The summary must mention at least one "
                "concrete visible element or review-focus item from keeper_review_fields.\n"
                f"Visible summary: {json.dumps(summary_prompt_payload, ensure_ascii=False, sort_keys=True)}\n"
            )
        else:
            summary_section = (
                "Optional role-scoped visible summary is enabled for this dev-only "
                "dry-run. Use it only as visible table context; do not infer hidden "
                "facts or cite hidden sources. When visible summary is present, make "
                "the proposal summary/rationale reflect one or two concrete visible "
                "items from it while keeping the action kind and payload shape "
                "unchanged. Do not reuse the default placeholder summary when a "
                "visible summary is provided.\n"
                f"Visible summary: {json.dumps(summary_prompt_payload, ensure_ascii=False, sort_keys=True)}\n"
            )
    edit_instruction = (
        "The JSON below is a shape-only skeleton. Rewrite summary/rationale with "
        "at least one concrete visible element or review-focus item from the "
        "Keeper visible summary. Do not copy the generic placeholder sentence."
        if has_structured_keeper_summary
        else "If visible summary is enabled, change summary/rationale to reflect it "
        "concretely while keeping kind/action/review_required unchanged. Do not "
        "reuse the default placeholder summary."
        if visible_summary is not None
        else "If no scene facts are provided, change only summary/rationale if needed."
    )
    return (
        "You are helping with a CoC Runner manual localhost dry-run smoke.\n"
        "Use Chinese-first, human-review-friendly wording.\n"
        "Return ONLY one compact JSON object. No markdown, no explanation, "
        "no chain-of-thought, no tool calls.\n"
        "Do not request direct execution, approval, mutation, enqueue, table-loop, "
        "or resume. review_required must be true.\n"
        "Use only the role and allowed kind metadata below. Do not echo context. "
        "If no scene facts are provided, be honest and frame the output as a "
        "safe review/checking step rather than claiming scene-specific knowledge.\n"
        f"Request metadata: {json.dumps(safe_metadata, ensure_ascii=False, sort_keys=True)}\n"
        f"{summary_section}"
        f"Return JSON in exactly this shape. {edit_instruction}\n"
        f"{json.dumps(proposal, ensure_ascii=False, sort_keys=True)}"
    )


def load_visible_summary_for_request(
    request_body: JsonObject,
    config: ShimConfig,
) -> JsonObject | None:
    inline_payload = request_body.get("visible_summary")
    if inline_payload is not None:
        if not isinstance(inline_payload, dict):
            raise ShimError(
                code="visible_summary_invalid_json",
                message="Inline visible summary must be a JSON object.",
            )
        return validate_visible_summary_payload(inline_payload, request_body)
    if not config.visible_summary_file:
        return None
    validate_visible_summary_file_path(config.visible_summary_file)
    path = Path(config.visible_summary_file)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ShimError(
            code="visible_summary_invalid_json",
            message="Visible summary file must contain valid JSON.",
        ) from exc
    if not isinstance(payload, dict):
        raise ShimError(
            code="visible_summary_invalid_json",
            message="Visible summary file must contain a JSON object.",
        )
    return validate_visible_summary_payload(payload, request_body)


def validate_visible_summary_payload(
    payload: JsonObject,
    request_body: JsonObject,
) -> JsonObject:
    role = _normalized_role(request_body.get("role"))
    summary_role = _normalized_role(payload.get("role"))
    if role not in {"keeper", "player"}:
        raise ShimError(
            code="visible_summary_request_role_unsupported",
            message="Visible summary requires request role=keeper or role=player.",
        )
    if summary_role != role:
        raise ShimError(
            code="visible_summary_role_mismatch",
            message="Visible summary role must match the request role.",
        )
    request_actor_id = _optional_string(request_body.get("actor_id"))
    summary_actor_id = _optional_string(payload.get("actor_id"))
    if role == "keeper" and summary_actor_id is not None:
        raise ShimError(
            code="visible_summary_keeper_actor_not_allowed",
            message="Keeper visible summary must not be bound to a player actor.",
        )
    if role == "player":
        _reject_player_keeper_structured_fields(payload)
        if request_actor_id is None or summary_actor_id != request_actor_id:
            raise ShimError(
                code="visible_summary_actor_mismatch",
                message="Player visible summary actor_id must match the request actor_id.",
            )
    request_state_version = _optional_int(request_body.get("state_version"))
    summary_state_version = _optional_int(payload.get("state_version"))
    if request_state_version is None or summary_state_version != request_state_version:
        raise ShimError(
            code="visible_summary_state_version_mismatch",
            message="Visible summary state_version must match the request state_version.",
        )
    summary_text = _required_text(payload.get("summary_text"), field="summary_text")
    if len(summary_text) > DEFAULT_MAX_VISIBLE_SUMMARY_TEXT_LENGTH:
        raise ShimError(
            code="visible_summary_text_too_long",
            message="Visible summary text exceeds the shim safety limit.",
        )
    source_scope = payload.get("source_scope")
    if not isinstance(source_scope, list) or not source_scope:
        raise ShimError(
            code="visible_summary_invalid_source_scope",
            message="Visible summary source_scope must be a non-empty string list.",
        )
    normalized_source_scope = [
        _required_text(item, field="source_scope")
        for item in source_scope[:8]
    ]
    redaction_policy = _required_text(
        payload.get("redaction_policy"),
        field="redaction_policy",
    )
    version = _required_text(
        payload.get("visible_summary_version"),
        field="visible_summary_version",
    )
    fingerprint = visible_summary_fingerprint(summary_text)
    request_context_fingerprint = _optional_string(request_body.get("context_fingerprint"))
    summary_context_fingerprint = _optional_string(payload.get("context_fingerprint"))
    if (
        request_context_fingerprint is not None
        and summary_context_fingerprint is not None
        and summary_context_fingerprint != request_context_fingerprint
    ):
        raise ShimError(
            code="visible_summary_context_fingerprint_mismatch",
            message="Visible summary context_fingerprint must match the request context_fingerprint.",
        )
    if role == "player":
        _validate_player_visible_summary_text(summary_text)
    else:
        _validate_visible_summary_no_raw_markers(
            summary_text,
            code="visible_summary_keeper_forbidden_marker",
            message="Keeper visible summary contains a raw or secret marker.",
        )
    structured_summary: JsonObject = {}
    if role == "keeper":
        structured_summary = _validate_keeper_structured_summary(payload)
    contract_fingerprint = visible_summary_contract_fingerprint(
        visible_summary_version=version,
        role=role,
        actor_id=request_actor_id if role == "player" else None,
        state_version=request_state_version,
        context_fingerprint=summary_context_fingerprint or "",
        summary_text=summary_text,
        source_scope=normalized_source_scope,
        redaction_policy=redaction_policy,
        payload=payload,
    )
    provided_fingerprint = _optional_string(payload.get("summary_fingerprint"))
    if provided_fingerprint is not None and provided_fingerprint not in {
        fingerprint,
        contract_fingerprint,
    }:
        raise ShimError(
            code="visible_summary_fingerprint_mismatch",
            message="Visible summary fingerprint does not match summary_text or contract payload.",
        )
    validated: JsonObject = {
        "visible_summary_version": version,
        "role": role,
        "actor_id": request_actor_id if role == "player" else None,
        "state_version": request_state_version,
        "context_fingerprint": summary_context_fingerprint,
        "summary_text": summary_text,
        "summary_fingerprint": provided_fingerprint or fingerprint,
        "source_scope": normalized_source_scope,
        "redaction_policy": redaction_policy,
        "summary_length": len(summary_text),
    }
    if structured_summary:
        validated["keeper_structured_summary"] = structured_summary
        validated["keeper_structured_field_counts"] = _structured_field_counts(
            structured_summary
        )
    return validated


def visible_summary_fingerprint(summary_text: str) -> str:
    return hashlib.sha256(summary_text.encode("utf-8")).hexdigest()[:16]


def visible_summary_contract_fingerprint(
    *,
    visible_summary_version: str,
    role: str,
    actor_id: str | None,
    state_version: int,
    context_fingerprint: str,
    summary_text: str,
    source_scope: list[str],
    redaction_policy: str,
    payload: JsonObject,
) -> str:
    fingerprint_payload = {
        "visible_summary_version": visible_summary_version,
        "role": role,
        "actor_id": actor_id,
        "state_version": state_version,
        "context_fingerprint": context_fingerprint,
        "summary_text": summary_text,
        "source_scope": tuple(sorted(set(source_scope))),
        "redaction_policy": redaction_policy,
        "review_focus": tuple(_optional_text_list(payload.get("review_focus"))),
        "visible_risks": tuple(_optional_text_list(payload.get("visible_risks"))),
        "pending_decisions": tuple(_optional_text_list(payload.get("pending_decisions"))),
        "suggested_checks": tuple(_optional_text_list(payload.get("suggested_checks"))),
        "scene_pressure": _optional_string(payload.get("scene_pressure")),
        "available_safe_intents": tuple(_optional_text_list(payload.get("available_safe_intents"))),
        "visible_clues": tuple(_optional_text_list(payload.get("visible_clues"))),
        "own_status": _optional_string(payload.get("own_status")),
        "recent_visible_events": tuple(_optional_text_list(payload.get("recent_visible_events"))),
    }
    return hashlib.sha256(
        json.dumps(
            fingerprint_payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            default=str,
        ).encode("utf-8")
    ).hexdigest()[:16]


def _normalized_role(value: Any) -> str:
    return str(value or "").strip().lower()


def _optional_string(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _optional_int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    return None


def _optional_text_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [
        item.strip()
        for item in value
        if isinstance(item, str) and item.strip()
    ]


def _required_text(value: Any, *, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ShimError(
            code=f"visible_summary_invalid_{field}",
            message=f"Visible summary {field} must be a non-empty string.",
        )
    return " ".join(value.split())


def _validate_player_visible_summary_text(summary_text: str) -> None:
    _validate_visible_summary_no_raw_markers(
        summary_text,
        code="visible_summary_player_forbidden_marker",
        message="Player visible summary contains a keeper-only or secret marker.",
        markers=PLAYER_VISIBLE_SUMMARY_FORBIDDEN_MARKERS,
    )


def _reject_player_keeper_structured_fields(payload: JsonObject) -> None:
    for field in KEEPER_STRUCTURED_VISIBLE_SUMMARY_FIELDS:
        if field in payload:
            raise ShimError(
                code="visible_summary_player_keeper_structured_field",
                message="Player visible summary may not include Keeper structured fields.",
            )


def _validate_keeper_structured_summary(payload: JsonObject) -> JsonObject:
    structured: JsonObject = {}
    for field in KEEPER_STRUCTURED_VISIBLE_SUMMARY_LIST_FIELDS:
        value = payload.get(field)
        if value is None:
            continue
        structured[field] = _required_text_list(value, field=field)
    scene_pressure = payload.get("scene_pressure")
    if scene_pressure is not None:
        text = _required_text(scene_pressure, field="scene_pressure")
        if len(text) > DEFAULT_MAX_VISIBLE_SUMMARY_SCENE_PRESSURE_LENGTH:
            raise ShimError(
                code="visible_summary_scene_pressure_too_long",
                message="Keeper visible summary scene_pressure exceeds the shim safety limit.",
            )
        _validate_visible_summary_no_raw_markers(
            text,
            code="visible_summary_keeper_forbidden_marker",
            message="Keeper visible summary contains a raw or secret marker.",
        )
        structured["scene_pressure"] = text
    return structured


def _required_text_list(value: Any, *, field: str) -> list[str]:
    if not isinstance(value, list) or not value:
        raise ShimError(
            code=f"visible_summary_invalid_{field}",
            message=f"Keeper visible summary {field} must be a non-empty string list.",
        )
    if len(value) > DEFAULT_MAX_VISIBLE_SUMMARY_LIST_ITEMS:
        raise ShimError(
            code="visible_summary_structured_field_too_many_items",
            message="Keeper visible summary list field exceeds the shim item limit.",
        )
    normalized: list[str] = []
    for item in value:
        text = _required_text(item, field=field)
        if len(text) > DEFAULT_MAX_VISIBLE_SUMMARY_ITEM_LENGTH:
            raise ShimError(
                code="visible_summary_structured_item_too_long",
                message="Keeper visible summary list item exceeds the shim safety limit.",
            )
        _validate_visible_summary_no_raw_markers(
            text,
            code="visible_summary_keeper_forbidden_marker",
            message="Keeper visible summary contains a raw or secret marker.",
        )
        normalized.append(text)
    return normalized


def _validate_visible_summary_no_raw_markers(
    text: str,
    *,
    code: str,
    message: str,
    markers: tuple[str, ...] = VISIBLE_SUMMARY_RAW_FORBIDDEN_MARKERS,
) -> None:
    lowered = text.lower()
    for marker in markers:
        if marker in lowered:
            raise ShimError(code=code, message=message)


def _structured_field_counts(structured_summary: JsonObject) -> JsonObject:
    counts: JsonObject = {}
    for field, value in structured_summary.items():
        if isinstance(value, list):
            counts[field] = len(value)
        elif isinstance(value, str):
            counts[field] = 1
    return counts


def build_prompt_proposal_skeleton(role: str) -> JsonObject:
    if role == "player":
        return {
            "kind": "player_supervised_intent",
            "summary": "调查员提出低风险观察意图，等待 KP 根据可见信息反馈。",
            "action": {
                "type": "ai_player_fake_intent",
                "intent": "observe_current_scene",
            },
            "rationale": "该 dry-run 不假定隐藏真相，只表达可审核的玩家意图，仍需人类 KP 裁定。",
            "review_required": True,
        }
    return {
        "kind": "keeper_supervised_turn_hint",
        "summary": "建议 KP 先核对局面摘要、待审草稿和玩家可见边界，再决定下一步。",
        "action": {
            "type": "ai_keeper_fake_turn_proposal",
            "suggested_action": "inspect_keeper_coverage",
        },
        "rationale": "该 dry-run 只提醒人类 KP 做审核检查，不推进剧情、审批草稿或改写状态。",
        "review_required": True,
    }


def summarize_context_shape(sanitized_context: Any) -> JsonObject:
    if not isinstance(sanitized_context, dict):
        return {"type": type(sanitized_context).__name__}
    return {
        "type": "object",
        "top_level_key_count": len(sanitized_context),
    }


def extract_minimal_proposal(upstream_payload: Any) -> JsonObject:
    if isinstance(upstream_payload, dict) and _looks_like_minimal_proposal(upstream_payload):
        return validate_minimal_proposal(upstream_payload)
    text_candidates: list[str] = []
    if isinstance(upstream_payload, dict):
        if isinstance(upstream_payload.get("response"), str):
            text_candidates.append(upstream_payload["response"])
        if isinstance(upstream_payload.get("content"), str):
            text_candidates.append(upstream_payload["content"])
        message = upstream_payload.get("message")
        if isinstance(message, dict) and isinstance(message.get("content"), str):
            text_candidates.append(message["content"])
        choices = upstream_payload.get("choices")
        if isinstance(choices, list):
            for choice in choices[:1]:
                if not isinstance(choice, dict):
                    continue
                choice_message = choice.get("message")
                if isinstance(choice_message, dict) and isinstance(
                    choice_message.get("content"), str
                ):
                    text_candidates.append(choice_message["content"])
                elif isinstance(choice.get("text"), str):
                    text_candidates.append(choice["text"])
    for text in text_candidates:
        try:
            decoded = json.loads(extract_json_object_text(strip_markdown_fence(text)))
        except json.JSONDecodeError:
            continue
        if isinstance(decoded, dict):
            return validate_minimal_proposal(decoded)
    raise ShimError(
        code="upstream_missing_minimal_proposal",
        message="Upstream response did not contain a valid minimal proposal JSON object.",
        status_code=502,
    )


def validate_minimal_proposal(payload: JsonObject) -> JsonObject:
    unknown_fields = sorted(set(payload) - MINIMAL_PROPOSAL_FIELDS)
    if unknown_fields:
        raise ShimError(
            code="upstream_unknown_proposal_field",
            message="Minimal proposal contains unsupported top-level fields.",
            status_code=502,
        )
    missing = sorted(MINIMAL_PROPOSAL_FIELDS - set(payload))
    if missing:
        raise ShimError(
            code="upstream_missing_proposal_field",
            message="Minimal proposal is missing required fields.",
            status_code=502,
        )
    if not isinstance(payload["kind"], str) or not payload["kind"].strip():
        raise ShimError(code="upstream_invalid_kind", message="Proposal kind is invalid.", status_code=502)
    if not isinstance(payload["summary"], str) or not payload["summary"].strip():
        raise ShimError(code="upstream_invalid_summary", message="Proposal summary is invalid.", status_code=502)
    if not isinstance(payload["action"], dict):
        raise ShimError(code="upstream_invalid_action", message="Proposal action must be an object.", status_code=502)
    if not isinstance(payload["rationale"], str) or not payload["rationale"].strip():
        raise ShimError(code="upstream_invalid_rationale", message="Proposal rationale is invalid.", status_code=502)
    if payload["review_required"] is not True:
        raise ShimError(
            code="upstream_review_required_not_true",
            message="Proposal review_required must be true.",
            status_code=502,
        )
    return {
        "kind": payload["kind"],
        "summary": payload["summary"],
        "action": dict(payload["action"]),
        "rationale": payload["rationale"],
        "review_required": True,
    }


def strip_markdown_fence(text: str) -> str:
    stripped = text.strip()
    if not stripped.startswith("```"):
        return stripped
    lines = stripped.splitlines()
    if len(lines) >= 3 and lines[0].startswith("```") and lines[-1].strip() == "```":
        return "\n".join(lines[1:-1]).strip()
    return stripped


def extract_json_object_text(text: str) -> str:
    stripped = text.strip()
    start = stripped.find("{")
    if start < 0:
        return stripped
    depth = 0
    in_string = False
    escaped = False
    for offset, char in enumerate(stripped[start:], start=start):
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return stripped[start : offset + 1]
    return stripped


def _looks_like_minimal_proposal(payload: JsonObject) -> bool:
    return bool(MINIMAL_PROPOSAL_FIELDS & set(payload))


def log_request_metadata(
    request_body: JsonObject,
    *,
    stream: TextIO,
    visible_summary: JsonObject | None = None,
) -> None:
    metadata = {
        "role": request_body.get("role"),
        "actor_id": request_body.get("actor_id"),
        "context_fingerprint": request_body.get("context_fingerprint"),
        "allowed_proposal_kinds": request_body.get("allowed_proposal_kinds"),
    }
    if visible_summary is not None:
        metadata["visible_summary"] = {
            "role": visible_summary["role"],
            "actor_id": visible_summary["actor_id"],
            "state_version": visible_summary["state_version"],
            "summary_fingerprint": visible_summary["summary_fingerprint"],
            "summary_length": visible_summary["summary_length"],
            "source_scope": visible_summary["source_scope"],
        }
        field_counts = visible_summary.get("keeper_structured_field_counts")
        if isinstance(field_counts, dict) and field_counts:
            metadata["visible_summary"]["keeper_structured_field_counts"] = field_counts
    stream.write(f"local-provider-shim request {json.dumps(metadata, sort_keys=True)}\n")
    stream.flush()


def config_from_args(args: argparse.Namespace) -> ShimConfig:
    return ShimConfig(
        host=args.host,
        port=args.port,
        mode=args.mode,
        upstream_url=args.upstream_url,
        upstream_format=args.upstream_format,
        model=args.model,
        allow_upstream_network=args.allow_upstream_network,
        upstream_timeout_seconds=args.upstream_timeout_seconds,
        visible_summary_file=args.visible_summary_file,
    )


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    config = config_from_args(args)
    try:
        validate_config(config)
    except ShimError as exc:
        print(
            json.dumps(
                {"ok": False, "code": exc.code, "message": exc.message},
                ensure_ascii=False,
                sort_keys=True,
            ),
            file=sys.stderr,
        )
        return 2
    server = GenerateShimServer((config.host, config.port), config)
    print(
        json.dumps(
            {
                "ok": True,
                "mode": config.mode,
                "url": f"http://{config.host}:{config.port}/generate",
            },
            ensure_ascii=False,
            sort_keys=True,
        ),
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        return 0
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
