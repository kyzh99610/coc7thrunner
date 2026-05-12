from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping, Sequence
from html import escape as html_escape
from pathlib import Path
from typing import Any, TextIO

from coc_runner.application.ai_sandbox_runner_contract import (
    AiSandboxActorPlan,
    AiSandboxActorRole,
)
from coc_runner.application.ai_sandbox_shadow_preview_contract import (
    AiSandboxShadowMemoryEntry,
    AiSandboxShadowMemoryVisibility,
    AiSandboxShadowPreviewPolicy,
    AiSandboxShadowPreviewRequest,
)
from coc_runner.application.ai_sandbox_shadow_preview_read_model import (
    AiSandboxShadowPreviewReadModelResult,
    build_shadow_preview_read_model,
)


JsonObject = dict[str, Any]
SUPPORTED_SAMPLES = {"fog-hotel-shadow"}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Developer-only AI sandbox shadow preview artifact CLI. This command "
            "uses sample or JSON synthetic memory only. It does not read DB state, "
            "call runtime backends, create canonical actors, approve, or run turn "
            "automation."
        )
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--sample", choices=sorted(SUPPORTED_SAMPLES))
    source.add_argument("--input", help="Optional JSON input for synthetic shadow memory.")
    parser.add_argument("--rounds", type=int, default=2)
    parser.add_argument("--players", type=int, default=2)
    parser.add_argument("--output-md", required=True)
    parser.add_argument("--output-json", required=True)
    return parser


def run_ai_sandbox_shadow_preview(
    argv: Sequence[str] | None = None,
    *,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    output = stdout or sys.stdout
    errors = stderr or sys.stderr
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.rounds < 1 or args.rounds > 5:
        _write_json(
            errors,
            _error_payload(
                code="invalid_rounds",
                message="--rounds must be between 1 and 5.",
                field="rounds",
            ),
        )
        return 2
    if args.players < 1 or args.players > 4:
        _write_json(
            errors,
            _error_payload(
                code="invalid_players",
                message="--players must be between 1 and 4.",
                field="players",
            ),
        )
        return 2

    try:
        plan, memory_entries = (
            _build_sample_shadow_bundle(rounds=args.rounds, players=args.players)
            if args.sample
            else _build_input_shadow_bundle(Path(str(args.input)), rounds=args.rounds, players=args.players)
        )
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        _write_json(
            errors,
            _error_payload(
                code="shadow_preview_input_invalid",
                message=str(exc),
                field="input",
            ),
        )
        return 2

    result = build_shadow_preview_read_model(plan=plan, memory_entries=memory_entries)
    payload = _json_payload(result)

    _write_text(Path(args.output_md), _render_markdown(result))
    _write_text(
        Path(args.output_json),
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
    )
    _write_json(
        output,
        {
            "ok": True,
            "mode": "multi_round_shadow_preview",
            "rounds": len(plan.rounds),
            "actors": [actor.actor_id for actor in plan.actors_in_order],
            "stop_reason": result.stop_reason.value,
            "not_authoritative": result.metadata["not_authoritative"],
            "canonical_state_mutated": result.metadata["canonical_state_mutated"],
            "output_md": str(Path(args.output_md)),
            "output_json": str(Path(args.output_json)),
        },
    )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    return run_ai_sandbox_shadow_preview(argv)


def _build_sample_shadow_bundle(
    *,
    rounds: int,
    players: int,
) -> tuple[Any, tuple[AiSandboxShadowMemoryEntry, ...]]:
    plan = _build_plan(
        session_id="session-fog-hotel-shadow",
        scenario_title="雾港旅店的低语",
        scene_label="旅店账房",
        base_state_version=2,
        rounds=rounds,
        players=players,
    )
    entries: list[AiSandboxShadowMemoryEntry] = []
    for round_index in range(1, rounds + 1):
        entries.append(
            AiSandboxShadowMemoryEntry.build(
                entry_id=f"keeper-r{round_index}",
                round_index=round_index,
                actor_id=None,
                role=AiSandboxActorRole.KEEPER,
                summary=(
                    "KP 影子记忆提示：账房旧账册与欠条仍是公开反馈边界的焦点。"
                    if round_index == 1
                    else "KP 影子记忆提示：这是 synthetic memory drift reminder，不代表真实剧情推进。"
                ),
                action_label="shadow_keeper_focus",
                visibility=AiSandboxShadowMemoryVisibility.KEEPER_ONLY,
                source_proposal_fingerprint=f"proposal-keeper-r{round_index}",
                source_visible_summary_fingerprint=f"summary-keeper-r{round_index}",
            )
        )
        for player_index in range(1, players + 1):
            entries.append(
                AiSandboxShadowMemoryEntry.build(
                    entry_id=f"p{player_index}-r{round_index}",
                    round_index=round_index,
                    actor_id=f"ai-investigator-{player_index}",
                    role=AiSandboxActorRole.PLAYER,
                    summary=_sample_player_summary(
                        player_index=player_index,
                        round_index=round_index,
                    ),
                    action_label=f"shadow_player_{player_index}_round_{round_index}",
                    visibility=AiSandboxShadowMemoryVisibility.PUBLIC,
                    source_proposal_fingerprint=f"proposal-p{player_index}-r{round_index}",
                    source_visible_summary_fingerprint=f"summary-p{player_index}-r{round_index}",
                )
            )
    return plan, tuple(entries)


def _build_input_shadow_bundle(
    path: Path,
    *,
    rounds: int,
    players: int,
) -> tuple[Any, tuple[AiSandboxShadowMemoryEntry, ...]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("shadow preview input must be a JSON object")
    plan = _build_plan(
        session_id=str(payload.get("session_id") or "session-shadow-input"),
        scenario_title=str(payload.get("scenario_title") or "雾港旅店的低语"),
        scene_label=str(payload.get("scene_label") or "旅店账房"),
        base_state_version=int(payload.get("base_state_version", 2)),
        rounds=rounds,
        players=players,
    )
    raw_entries = payload.get("memory_entries")
    if not isinstance(raw_entries, list) or not raw_entries:
        raise ValueError("shadow preview input requires a non-empty memory_entries array")
    entries: list[AiSandboxShadowMemoryEntry] = []
    for raw_entry in raw_entries:
        if not isinstance(raw_entry, Mapping):
            raise ValueError("each memory entry must be an object")
        entries.append(
            AiSandboxShadowMemoryEntry.build(
                entry_id=str(raw_entry.get("entry_id") or f"entry-{len(entries) + 1}"),
                round_index=int(raw_entry.get("round_index", 1)),
                actor_id=raw_entry.get("actor_id"),
                role=str(raw_entry.get("role") or "player"),
                summary=str(raw_entry.get("summary") or ""),
                action_label=str(raw_entry.get("action_label") or ""),
                visibility=str(raw_entry.get("visibility") or "public"),
                source_proposal_fingerprint=raw_entry.get("source_proposal_fingerprint"),
                source_visible_summary_fingerprint=raw_entry.get(
                    "source_visible_summary_fingerprint"
                ),
                not_authoritative=bool(raw_entry.get("not_authoritative", True)),
                metadata=raw_entry.get("metadata") if isinstance(raw_entry.get("metadata"), Mapping) else {},
            )
        )
    return plan, tuple(entries)


def _build_plan(
    *,
    session_id: str,
    scenario_title: str,
    scene_label: str,
    base_state_version: int,
    rounds: int,
    players: int,
) -> Any:
    actors = [
        AiSandboxActorPlan.build(
            actor_id="keeper",
            display_name="Keeper",
            role=AiSandboxActorRole.KEEPER,
            order=1,
            model_profile="local-shadow-sample",
        )
    ]
    actors.extend(
        AiSandboxActorPlan.build(
            actor_id=f"ai-investigator-{index}",
            display_name=f"ai-investigator-{index}",
            role=AiSandboxActorRole.PLAYER,
            order=index + 1,
            model_profile="local-shadow-sample",
        )
        for index in range(1, players + 1)
    )
    request = AiSandboxShadowPreviewRequest.build(
        session_id=session_id,
        scenario_title=scenario_title,
        scene_label=scene_label,
        base_state_version=base_state_version,
        actors=tuple(actors),
        max_rounds=rounds,
        drift_warning_acknowledged=True,
        model_profile="local-shadow-sample",
        base_url="http://127.0.0.1:11500",
        output_artifact_dir="build-artifacts/local-model-baseline/phase15i",
        created_by="developer",
    )
    plan = AiSandboxShadowPreviewPolicy().build_plan(request)
    if not plan.can_start:
        raise ValueError(f"shadow preview plan rejected: {plan.validation.to_payload()}")
    return plan


def _sample_player_summary(*, player_index: int, round_index: int) -> str:
    if round_index == 1 and player_index == 1:
        return "调查员继续观察旧账册、欠条和账房柜台的公开线索。"
    if round_index == 1:
        return "调查员检查维修文件和柜台区域，确认哪些内容仍停留在 shadow preview。"
    if player_index == 1:
        return "调查员跟进欠条笔迹，但强调 synthetic memory 不代表 canonical state 已推进。"
    return "调查员询问秦老板与账房文件的关系，等待未来人工审核。"


def _json_payload(result: AiSandboxShadowPreviewReadModelResult) -> JsonObject:
    return {
        "ok": True,
        "mode": "multi_round_shadow_preview",
        "stop_reason": result.stop_reason.value,
        "warnings": list(result.warnings),
        "metadata": result.metadata,
        "read_model": result.read_model.to_log_metadata(),
        "battle_report_lines": [
            line.to_payload() for line in result.read_model.battle_report_lines
        ],
    }


def _render_markdown(result: AiSandboxShadowPreviewReadModelResult) -> str:
    metadata = result.metadata
    lines = [
        "# AI Sandbox Shadow Preview",
        "",
        (
            "> Shadow preview only. Synthetic memory. Not authoritative. "
            "No DB write. No auto approve."
        ),
        "",
        f"- Scenario: {_md(metadata.get('scenario_title'))}",
        f"- Scene: {_md(metadata.get('scene_label'))}",
        f"- Base state version: {_md(metadata.get('base_state_version'))}",
        f"- Rounds: {_md(metadata.get('round_count'))}",
        f"- Stop reason: {_md(result.stop_reason.value)}",
        "- Drift warning: synthetic memory may drift; manual review is required before progression.",
        "",
        "## Shadow Battle Report",
        "",
    ]
    current_round: int | None = None
    for line in result.battle_report_lines:
        if line.round_index != current_round:
            current_round = line.round_index
            lines.extend([f"### Shadow Round {current_round}", ""])
        lines.append(f"- {_md(line.text)}")
    lines.extend(
        [
            "",
            "## Safety",
            "",
            f"- canonical_state_mutated: {_md(metadata.get('canonical_state_mutated'))}",
            f"- requires_human_review: {_md(metadata.get('requires_human_review'))}",
            "- synthetic_memory_may_drift: true",
            "- not_authoritative: true",
            "",
        ]
    )
    return "\n".join(lines)


def _md(value: Any) -> str:
    if value is None:
        return ""
    return html_escape(str(value), quote=True)


def _write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _write_json(stream: TextIO, payload: JsonObject) -> None:
    stream.write(json.dumps(payload, ensure_ascii=False, sort_keys=True) + "\n")


def _error_payload(
    *,
    code: str,
    message: str,
    field: str | None,
) -> JsonObject:
    return {
        "ok": False,
        "code": code,
        "message": message,
        "field": field,
    }


if __name__ == "__main__":
    raise SystemExit(main())
