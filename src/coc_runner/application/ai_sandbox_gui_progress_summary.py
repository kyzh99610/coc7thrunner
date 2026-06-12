from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from coc_runner.application.ai_sandbox_observer_narration import (
    build_observer_narration,
)


JsonObject = dict[str, Any]

LAUNCHER_STATUS_JSON_NAME = "ai-sandbox-real-provider-cyber-cricket-launcher-status.json"
LAUNCHER_STATUS_MD_NAME = "ai-sandbox-real-provider-cyber-cricket-launcher-status.md"
GAMEPLAY_EVAL_JSON_NAME = "ai-sandbox-real-provider-gameplay-depth-eval.json"
GAMEPLAY_EVAL_MD_NAME = "ai-sandbox-real-provider-gameplay-depth-eval.md"
RUN_JSON_NAME = "generated-provider-full-auto-real-provider-manual-smoke-run.json"
PREVIEW_MD_NAME = "generated-provider-full-auto-real-provider-manual-smoke-preview.md"
REPLAY_VIEWER_HTML_NAME = (
    "generated-provider-full-auto-real-provider-manual-smoke-replay-viewer.html"
)
HTML_REPORT_NAME = "generated-provider-full-auto-real-provider-manual-smoke-report.html"

KNOWN_VARIANT_LABELS: Mapping[str, str] = {
    "fog-hotel": "Fog Hotel completed",
    "locked-museum": "Locked Museum completed",
    "midnight-train": "Midnight Train completed",
}

FORBIDDEN_PROGRESS_MARKERS = (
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


@dataclass(frozen=True)
class GuiProgressSummary:
    run_state: str
    elapsed_seconds: int
    current_milestone: str
    timeline_items: tuple[str, ...] = field(default_factory=tuple)
    quality_summary: Mapping[str, Any] = field(default_factory=dict)
    artifact_availability: Mapping[str, bool] = field(default_factory=dict)
    safe_to_open_paths: Mapping[str, str] = field(default_factory=dict)

    def as_payload(self) -> JsonObject:
        return asdict(self)


def build_gui_progress_summary(
    output_dir: Path,
    *,
    running: bool = False,
    elapsed_seconds: int = 0,
    provider_preset: str = "",
    provider_model: str = "",
    players: int = 0,
    max_rounds: int = 0,
    variant_choice: str = "",
    project_root: Path | None = None,
) -> GuiProgressSummary:
    output_dir = Path(output_dir)
    root = Path(project_root) if project_root is not None else output_dir
    launcher_payload = _read_json(output_dir / LAUNCHER_STATUS_JSON_NAME)
    gameplay_payload = _read_json(output_dir / GAMEPLAY_EVAL_JSON_NAME)
    variant_dirs = _variant_dirs(output_dir, launcher_payload)
    artifact_paths = _artifact_paths(output_dir, launcher_payload, variant_dirs)
    first_run_path = artifact_paths.get("variant_run_json")
    first_run_payload = _read_json(first_run_path) if first_run_path is not None else {}
    availability = {key: path.exists() for key, path in artifact_paths.items()}
    safe_paths = {
        key: str(path)
        for key, path in artifact_paths.items()
        if path.exists() and is_safe_local_progress_path(str(path), project_root=root)
    }
    run_state = _run_state(
        running=running,
        output_dir=output_dir,
        launcher_payload=launcher_payload,
        gameplay_payload=gameplay_payload,
    )
    quality = _quality_summary(
        launcher_payload=launcher_payload,
        gameplay_payload=gameplay_payload,
        output_dir=output_dir,
        provider_preset=provider_preset,
        provider_model=provider_model,
        players=players,
        max_rounds=max_rounds,
        variant_choice=variant_choice,
        variant_run_payload=first_run_payload,
    )
    timeline = _timeline_items(
        output_dir=output_dir,
        launcher_payload=launcher_payload,
        gameplay_payload=gameplay_payload,
        variant_dirs=variant_dirs,
        availability=availability,
        running=running,
    )
    return GuiProgressSummary(
        run_state=run_state,
        elapsed_seconds=max(0, int(elapsed_seconds)),
        current_milestone=_current_milestone(
            run_state=run_state,
            launcher_payload=launcher_payload,
            gameplay_payload=gameplay_payload,
            availability=availability,
        ),
        timeline_items=tuple(_safe_text(item) for item in timeline if _safe_text(item)),
        quality_summary=quality,
        artifact_availability=availability,
        safe_to_open_paths=safe_paths,
    )


def render_progress_text(summary: GuiProgressSummary) -> str:
    quality = _mapping(summary.quality_summary)
    model = _safe_text(quality.get("provider_model")) or "not_available"
    preset = _safe_text(quality.get("provider_preset")) or "not_available"
    output_path = _safe_text(quality.get("output_dir")) or _safe_text(
        summary.safe_to_open_paths.get("output_folder")
    )
    output_path = output_path or "not_ready"
    return "\n".join(
        (
            f"State / 状态: {summary.run_state}",
            f"Elapsed / 已用时: {summary.elapsed_seconds}s",
            f"Model / 模型: {preset} {model}",
            f"Output directory / 输出目录: {output_path}",
            f"Current milestone / 当前里程碑: {summary.current_milestone}",
        )
    )


def render_timeline_text(summary: GuiProgressSummary) -> str:
    items = summary.timeline_items or ("Run not started",)
    return "\n".join(f"- {item}" for item in items)


def render_quality_text(summary: GuiProgressSummary) -> str:
    quality = _mapping(summary.quality_summary)
    stop_reason_counts = _mapping(quality.get("stop_reason_counts"))
    stop_text = ", ".join(
        f"{_safe_text(key)}={_int(value)}"
        for key, value in sorted(stop_reason_counts.items())
    ) or "not_available"
    return "\n".join(
        (
            f"completed_runs={_int(quality.get('completed_runs'))}",
            f"success_rate={_float(quality.get('success_rate'))}",
            f"stop_reason_counts={stop_text}",
            (
                "overall_depth_label="
                f"{_safe_text(quality.get('overall_depth_label')) or 'not_available'}"
            ),
            (
                "continuity_depth_label="
                f"{_safe_text(quality.get('continuity_depth_label')) or 'not_available'}"
            ),
            (
                "npc_memory_depth_label="
                f"{_safe_text(quality.get('npc_memory_depth_label')) or 'not_available'}"
            ),
            (
                "clue_graph_depth_label="
                f"{_safe_text(quality.get('clue_graph_depth_label')) or 'not_available'}"
            ),
            (
                "spectator_readability_label="
                f"{_safe_text(quality.get('spectator_readability_label')) or 'not_available'}"
            ),
            (
                "observer_narration_summary_zh="
                f"{_safe_text(quality.get('observer_narration_summary_zh')) or 'not_available'}"
            ),
        )
    )


def is_safe_local_progress_path(
    path_text: str,
    *,
    project_root: Path,
) -> bool:
    text = _safe_text(path_text)
    if not text:
        return False
    lowered = text.casefold()
    if lowered.startswith(("http://", "https://", "file://")):
        return False
    try:
        resolved = Path(text).resolve()
        root = Path(project_root).resolve()
    except OSError:
        return False
    return resolved == root or root in resolved.parents


def _artifact_paths(
    output_dir: Path,
    launcher_payload: Mapping[str, Any],
    variant_dirs: Sequence[Path],
) -> dict[str, Path]:
    paths = _mapping(launcher_payload.get("artifact_paths"))
    artifacts: dict[str, Path] = {
        "output_folder": output_dir,
        "launcher_status_json": output_dir / LAUNCHER_STATUS_JSON_NAME,
        "launcher_status_md": output_dir / LAUNCHER_STATUS_MD_NAME,
        "gameplay_eval_json": output_dir / GAMEPLAY_EVAL_JSON_NAME,
        "gameplay_eval_md": output_dir / GAMEPLAY_EVAL_MD_NAME,
    }
    for key in ("launcher_status_json", "launcher_status_md", "gameplay_eval_json", "gameplay_eval_md"):
        explicit = _safe_text(paths.get(key))
        if explicit:
            artifacts[key] = Path(explicit)
    first_variant = next(iter(variant_dirs), None)
    if first_variant is not None:
        artifacts["variant_run_json"] = first_variant / RUN_JSON_NAME
        artifacts["preview_md"] = first_variant / PREVIEW_MD_NAME
        artifacts["replay_viewer_html"] = first_variant / REPLAY_VIEWER_HTML_NAME
        artifacts["html_report"] = first_variant / HTML_REPORT_NAME
    return artifacts


def _variant_dirs(output_dir: Path, launcher_payload: Mapping[str, Any]) -> tuple[Path, ...]:
    paths = _mapping(launcher_payload.get("artifact_paths"))
    explicit = [
        Path(text)
        for text in (_safe_text(item) for item in _list(paths.get("variant_outputs")))
        if text and not text.casefold().startswith(("http://", "https://", "file://"))
    ]
    if explicit:
        return tuple(explicit)
    candidates = [output_dir / key for key in KNOWN_VARIANT_LABELS]
    return tuple(path for path in candidates if path.exists())


def _timeline_items(
    *,
    output_dir: Path,
    launcher_payload: Mapping[str, Any],
    gameplay_payload: Mapping[str, Any],
    variant_dirs: Sequence[Path],
    availability: Mapping[str, bool],
    running: bool,
) -> list[str]:
    if not output_dir.exists() and not running:
        return ["Run not started"]
    items = ["Run started"]
    if launcher_payload:
        items.append("Launcher status detected")
    if gameplay_payload:
        items.append("Gameplay eval detected")
    if _bool(launcher_payload.get("gameplay_eval_completed")) or gameplay_payload:
        items.extend(("Scenario generated", "Party generated"))
    completed_variants = _completed_variant_labels(variant_dirs, launcher_payload, gameplay_payload)
    items.extend(completed_variants)
    if availability.get("replay_viewer_html") or availability.get("html_report"):
        items.append("Replay/report ready")
    if running and len(items) == 1:
        items.append("Artifacts are being generated... / 正在生成战报与回放")
    return _dedupe(items)


def _completed_variant_labels(
    variant_dirs: Sequence[Path],
    launcher_payload: Mapping[str, Any],
    gameplay_payload: Mapping[str, Any],
) -> list[str]:
    completed: set[str] = set()
    for variant_dir in variant_dirs:
        variant = variant_dir.name
        if variant in KNOWN_VARIANT_LABELS and (
            (variant_dir / RUN_JSON_NAME).exists()
            or _bool(launcher_payload.get("launcher_completed"))
        ):
            completed.add(variant)
    for row in _list(gameplay_payload.get("variant_results")):
        mapping = _mapping(row)
        variant = _safe_text(mapping.get("variant"))
        if variant in KNOWN_VARIANT_LABELS and (
            _bool(mapping.get("max_rounds_reached"))
            or _safe_text(mapping.get("stop_reason")) == "max_rounds_reached"
        ):
            completed.add(variant)
    return [KNOWN_VARIANT_LABELS[key] for key in KNOWN_VARIANT_LABELS if key in completed]


def _quality_summary(
    *,
    launcher_payload: Mapping[str, Any],
    gameplay_payload: Mapping[str, Any],
    output_dir: Path,
    provider_preset: str,
    provider_model: str,
    players: int,
    max_rounds: int,
    variant_choice: str,
    variant_run_payload: Mapping[str, Any],
) -> JsonObject:
    source = launcher_payload or gameplay_payload
    metrics = _mapping(source.get("metrics_summary"))
    observer_narration = _mapping(variant_run_payload.get("observer_narration"))
    if not observer_narration and variant_run_payload:
        observer_narration = build_observer_narration(variant_run_payload)
    return {
        "provider_preset": _safe_text(source.get("provider_preset")) or _safe_text(provider_preset),
        "provider_model": _safe_text(source.get("provider_model")) or _safe_text(provider_model),
        "output_dir": _safe_text(output_dir),
        "players": _int(source.get("players")) or max(0, int(players)),
        "max_rounds": _int(source.get("max_rounds")) or max(0, int(max_rounds)),
        "variant_choice": _safe_text(variant_choice),
        "completed_runs": _int(source.get("completed_runs")),
        "success_rate": _float(source.get("success_rate")),
        "stop_reason_counts": _safe_stop_reason_counts(
            source.get("stop_reason_counts")
        )
        or _stop_reason_counts_from_variants(gameplay_payload),
        "overall_depth_label": _safe_text(
            source.get("overall_depth_label")
            or source.get("overall_investigation_depth_label")
        ),
        "continuity_depth_label": _safe_text(source.get("continuity_depth_label")),
        "npc_memory_depth_label": _safe_text(source.get("npc_memory_depth_label")),
        "clue_graph_depth_label": _safe_text(source.get("clue_graph_depth_label")),
        "ledger_present_count": _int(source.get("ledger_present_count"))
        or _int(metrics.get("ledger_present_count")),
        "ledger_context_included_count": _int(
            source.get("ledger_context_included_count")
        )
        or _int(metrics.get("ledger_context_included_count")),
        "npc_memory_present_count": _int(source.get("npc_memory_present_count"))
        or _int(metrics.get("npc_memory_present_count")),
        "clue_graph_present_count": _int(source.get("clue_graph_present_count"))
        or _int(metrics.get("clue_graph_present_count")),
        "spectator_readability_label": _safe_text(
            observer_narration.get("spectator_readability_label")
        ),
        "observer_narration_summary": _safe_text(
            observer_narration.get("observer_narration_summary")
        ),
        "observer_narration_summary_zh": _safe_text(
            observer_narration.get("observer_narration_summary_zh")
        ),
        "next_scene_hook": _safe_text(observer_narration.get("next_scene_hook")),
    }


def _safe_stop_reason_counts(value: Any) -> JsonObject:
    return {
        _safe_text(key): _int(count)
        for key, count in _mapping(value).items()
        if _safe_text(key)
    }


def _stop_reason_counts_from_variants(payload: Mapping[str, Any]) -> JsonObject:
    counts: dict[str, int] = {}
    for row in _list(payload.get("variant_results")):
        reason = _safe_text(_mapping(row).get("stop_reason"))
        if reason:
            counts[reason] = counts.get(reason, 0) + 1
    return counts


def _current_milestone(
    *,
    run_state: str,
    launcher_payload: Mapping[str, Any],
    gameplay_payload: Mapping[str, Any],
    availability: Mapping[str, bool],
) -> str:
    if run_state == "idle":
        return "Waiting to start / 等待开始"
    if _bool(launcher_payload.get("launcher_completed")):
        return "Run completed / 跑团完成"
    if availability.get("replay_viewer_html") or availability.get("html_report"):
        return "Replay/report ready / 战报与回放已生成"
    if gameplay_payload:
        return "Gameplay evaluation ready / 跑团质量评估已生成"
    if launcher_payload:
        return "Artifacts are being generated... / 正在生成战报与回放"
    if run_state == "running":
        return "Running local model... / 本地模型跑团中"
    return "Output directory ready / 输出目录已准备"


def _run_state(
    *,
    running: bool,
    output_dir: Path,
    launcher_payload: Mapping[str, Any],
    gameplay_payload: Mapping[str, Any],
) -> str:
    if running:
        return "running"
    if _bool(launcher_payload.get("launcher_completed")):
        return "completed"
    if launcher_payload:
        return "failed_or_incomplete"
    if gameplay_payload:
        return "eval_ready"
    if output_dir.exists():
        return "output_dir_ready"
    return "idle"


def _read_json(path: Path) -> JsonObject:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return _strip_forbidden(payload) if isinstance(payload, Mapping) else {}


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
    return any(marker in lowered for marker in FORBIDDEN_PROGRESS_MARKERS)


def _dedupe(items: Sequence[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _list(value: Any) -> list[Any]:
    return list(value) if isinstance(value, list | tuple) else []


def _safe_text(value: Any) -> str:
    text = str(value or "").strip()
    if _contains_forbidden_marker(text):
        return ""
    return text[:256]


def _bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return bool(value)
    return str(value or "").strip().casefold() == "true"


def _int(value: Any) -> int:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    text = str(value or "").strip()
    try:
        return int(float(text)) if text else 0
    except ValueError:
        return 0


def _float(value: Any) -> float:
    if isinstance(value, bool):
        return float(int(value))
    if isinstance(value, int | float):
        return float(value)
    text = str(value or "").strip()
    try:
        return float(text) if text else 0.0
    except ValueError:
        return 0.0
