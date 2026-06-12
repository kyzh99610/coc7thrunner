from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from coc_runner.application.ai_sandbox_gui_progress_summary import (
    GuiProgressSummary,
    is_safe_local_progress_path,
)


JsonObject = dict[str, Any]

FORBIDDEN_PLAYBACK_MARKERS = (
    "raw_context",
    "raw_provider_body",
    "raw_provider_envelope",
    "raw_model_output",
    "session_json",
    "private_notes",
    "secret_state_refs",
    "authoritative_apply",
    "enqueue_review",
    "approve_action",
    "production_ai_enabled",
    "autonomous_canonical",
    "canonical_progression",
)

FALLBACK_DETAIL = (
    "Run completed, but playback details are not available yet. / "
    "跑团已完成，但观战回放细节暂不可用。"
)


@dataclass(frozen=True)
class ObserverPlaybackSummary:
    run_state: str
    current_milestone: str
    timeline_items: tuple[str, ...] = field(default_factory=tuple)
    selected_timeline_index: int = 0
    selected_timeline_detail: str = ""
    observer_narration_summary: str = ""
    observer_narration_summary_zh: str = ""
    round_beats: tuple[str, ...] = field(default_factory=tuple)
    investigator_action_highlights: tuple[str, ...] = field(default_factory=tuple)
    npc_claim_highlights: tuple[str, ...] = field(default_factory=tuple)
    clue_graph_highlights: tuple[str, ...] = field(default_factory=tuple)
    safe_artifact_links: Mapping[str, str] = field(default_factory=dict)
    spectator_readability_label: str = ""
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def as_payload(self) -> JsonObject:
        return asdict(self)


def build_observer_playback_summary(
    progress_summary: GuiProgressSummary,
    *,
    selected_timeline_index: int = 0,
    project_root: Path | None = None,
) -> ObserverPlaybackSummary:
    root = Path(project_root) if project_root is not None else Path.cwd()
    safe_links = _safe_artifact_links(progress_summary.safe_to_open_paths, root=root)
    run_payload = _read_run_payload(safe_links.get("variant_run_json"))
    observer = _mapping(run_payload.get("observer_narration"))
    quality = _mapping(progress_summary.quality_summary)
    timeline = tuple(
        item for item in (_safe_text(item) for item in progress_summary.timeline_items) if item
    )
    selected_index = _selected_index(selected_timeline_index, timeline)
    round_beats = _round_beats(observer)
    investigator_highlights = _highlight_lines(
        observer.get("highlighted_investigator_actions")
        or run_payload.get("highlighted_investigator_actions")
        or run_payload.get("operator_replay_highlights")
    )
    npc_highlights = _highlight_lines(
        observer.get("highlighted_npc_claim_moments")
        or run_payload.get("highlighted_npc_claim_moments")
        or run_payload.get("npc_claim_threads")
    )
    clue_highlights = _highlight_lines(
        observer.get("highlighted_clue_graph_moments")
        or run_payload.get("highlighted_clue_graph_moments")
        or run_payload.get("clue_nodes")
    )
    detail = _selected_detail(
        timeline=timeline,
        selected_index=selected_index,
        round_beats=round_beats,
    )
    return ObserverPlaybackSummary(
        run_state=_safe_text(progress_summary.run_state),
        current_milestone=_safe_text(progress_summary.current_milestone),
        timeline_items=timeline,
        selected_timeline_index=selected_index,
        selected_timeline_detail=detail,
        observer_narration_summary=_safe_text(
            observer.get("observer_narration_summary")
            or quality.get("observer_narration_summary")
        ),
        observer_narration_summary_zh=_safe_text(
            observer.get("observer_narration_summary_zh")
            or quality.get("observer_narration_summary_zh")
        ),
        round_beats=round_beats,
        investigator_action_highlights=investigator_highlights,
        npc_claim_highlights=npc_highlights,
        clue_graph_highlights=clue_highlights,
        safe_artifact_links=safe_links,
        spectator_readability_label=_safe_text(
            observer.get("spectator_readability_label")
            or quality.get("spectator_readability_label")
        ),
    )


def render_observer_playback_text(summary: ObserverPlaybackSummary) -> str:
    links = ", ".join(sorted(summary.safe_artifact_links)) or "not_available"
    return "\n".join(
        (
            "Observer Playback / 观战回放",
            "Timeline / 时间线:",
            _render_items(summary.timeline_items),
            "Selected Beat / 当前片段:",
            summary.selected_timeline_detail or FALLBACK_DETAIL,
            "Investigator Highlights / 调查员高光:",
            _render_items(summary.investigator_action_highlights),
            "NPC Claim Highlights / NPC 证词高光:",
            _render_items(summary.npc_claim_highlights),
            "Clue Highlights / 线索高光:",
            _render_items(summary.clue_graph_highlights),
            "Narration / 观战叙事:",
            summary.observer_narration_summary_zh
            or summary.observer_narration_summary
            or FALLBACK_DETAIL,
            f"spectator_readability_label={summary.spectator_readability_label or 'not_available'}",
            f"safe_artifact_links={links}",
            "public_safe=true",
            "dev_only=true",
            "not_authoritative=true",
        )
    )


def _safe_artifact_links(paths: Mapping[str, str], *, root: Path) -> dict[str, str]:
    return {
        _safe_text(key): _safe_text(value)
        for key, value in paths.items()
        if _safe_text(key)
        and _safe_text(value)
        and is_safe_local_progress_path(_safe_text(value), project_root=root)
    }


def _read_run_payload(path_text: str | None) -> JsonObject:
    if not path_text:
        return {}
    try:
        payload = json.loads(Path(path_text).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return _strip_forbidden(payload) if isinstance(payload, Mapping) else {}


def _round_beats(observer: Mapping[str, Any]) -> tuple[str, ...]:
    rows = []
    for item in _list(observer.get("round_observer_beats")):
        mapping = _mapping(item)
        rows.append(
            _safe_text(
                mapping.get("beat_summary_zh")
                or mapping.get("beat_summary")
                or mapping.get("summary_zh")
                or mapping.get("summary")
                or item
            )
        )
    return tuple(item for item in rows if item)


def _highlight_lines(value: Any) -> tuple[str, ...]:
    lines = []
    for item in _list(value):
        mapping = _mapping(item)
        if mapping:
            line = _safe_text(
                mapping.get("summary_zh")
                or mapping.get("summary")
                or mapping.get("claim_summary")
                or mapping.get("clue_label")
                or mapping.get("action_summary")
                or mapping.get("npc_display_name")
            )
        else:
            line = _safe_text(item)
        if line:
            lines.append(line)
    return tuple(lines[:8])


def _selected_detail(
    *,
    timeline: Sequence[str],
    selected_index: int,
    round_beats: Sequence[str],
) -> str:
    if round_beats:
        return round_beats[min(selected_index, len(round_beats) - 1)]
    if timeline:
        return timeline[selected_index]
    return FALLBACK_DETAIL


def _selected_index(value: int, timeline: Sequence[str]) -> int:
    if not timeline:
        return 0
    return max(0, min(int(value), len(timeline) - 1))


def _render_items(items: Sequence[str]) -> str:
    if not items:
        return f"- {FALLBACK_DETAIL}"
    return "\n".join(f"- {item}" for item in items)


def _strip_forbidden(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {
            str(key): _strip_forbidden(item)
            for key, item in value.items()
            if not _contains_forbidden_marker(str(key))
        }
    if isinstance(value, list):
        return [_strip_forbidden(item) for item in value]
    if isinstance(value, str):
        return "" if _contains_forbidden_marker(value) else value
    return value


def _contains_forbidden_marker(value: str) -> bool:
    lowered = value.casefold()
    return any(marker in lowered for marker in FORBIDDEN_PLAYBACK_MARKERS)


def _safe_text(value: Any) -> str:
    text = str(value or "").strip().replace("\r", " ").replace("\n", " ")
    text = " ".join(text.split())
    if _contains_forbidden_marker(text):
        return ""
    return text[:500]


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _list(value: Any) -> list[Any]:
    return list(value) if isinstance(value, list | tuple) else []
