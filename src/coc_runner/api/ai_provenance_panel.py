from __future__ import annotations

from typing import Any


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


