from __future__ import annotations

from html import escape
from typing import Any


def _safe_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _agent_label(value: Any) -> str:
    raw = _safe_text(value)
    return {
        "deterministic_fake_agent": "fake",
        "scripted_model_harness": "scripted",
    }.get(raw, raw)


def _short_fingerprint(value: Any) -> str:
    raw = _safe_text(value)
    if not raw:
        return ""
    return raw[:8]


def _safe_int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    return None


def ai_provenance_version_consistency(
    provenance: dict[str, Any] | None,
    *,
    current_state_version: int | None,
) -> str:
    if not isinstance(provenance, dict):
        return ""
    if provenance.get("source") != "supervised_ai":
        return ""
    if current_state_version is None:
        return "unknown"
    provenance_version = _safe_int(provenance.get("state_version_after"))
    if provenance_version is None:
        return "unknown"
    if provenance_version == current_state_version:
        return "current"
    if provenance_version < current_state_version:
        return "stale"
    return "unknown"


def render_ai_provenance_compact(
    provenance: dict[str, Any] | None,
    *,
    current_state_version: int | None = None,
) -> str:
    """Render sanitized AI review provenance without exposing raw context/output."""
    if not isinstance(provenance, dict):
        return ""
    if provenance.get("source") != "supervised_ai":
        return ""

    agent_source = _agent_label(provenance.get("agent_source"))
    role = _safe_text(provenance.get("role"))
    actor_id = _safe_text(provenance.get("actor_id"))
    validation_status = _safe_text(provenance.get("validation_status")) or "unknown"
    result_status = _safe_text(provenance.get("result_status")) or "unknown"
    context_fingerprint = _short_fingerprint(provenance.get("context_fingerprint"))
    proposal_fingerprint = _short_fingerprint(provenance.get("proposal_fingerprint"))
    requires_human_approval = provenance.get("requires_human_approval") is True
    authoritative_invoked = provenance.get("authoritative_execution_invoked") is True
    version_consistency = ai_provenance_version_consistency(
        provenance,
        current_state_version=current_state_version,
    )

    summary_parts = [
        "AI supervised draft",
        agent_source,
        role,
        f"actor {actor_id}" if actor_id else "",
        validation_status,
        result_status,
        f"version {version_consistency}" if version_consistency else "",
        "requires approval" if requires_human_approval else "review metadata only",
    ]
    if authoritative_invoked:
        summary_parts.append("authoritative invoked")
    summary = " · ".join(escape(part) for part in summary_parts if part)

    detail_items = [
        f"context fingerprint: ctx {context_fingerprint}" if context_fingerprint else "",
        f"proposal fingerprint: proposal {proposal_fingerprint}" if proposal_fingerprint else "",
    ]
    detail_list = "".join(
        f"<li>{escape(item)}</li>"
        for item in detail_items
        if item
    )
    if not detail_list:
        detail_list = "<li>no fingerprint diagnostics</li>"
    return f"""
      <details class="ai-provenance">
        <summary>{summary}</summary>
        <ul class="meta-list debug-meta">{detail_list}</ul>
      </details>
    """
