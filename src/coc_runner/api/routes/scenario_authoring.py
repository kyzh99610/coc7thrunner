from __future__ import annotations

from collections.abc import Callable
import json
import re
from html import escape
from importlib.resources import files
from typing import Any
from urllib.parse import parse_qsl, quote
from uuid import uuid4

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from pydantic import ValidationError

from coc_runner.api.dependencies import get_knowledge_service, get_session_service
from coc_runner.api.multipart_file_upload import read_single_multipart_file
from coc_runner.api.local_web_trust import set_session_role_cookie
from coc_runner.api.session_role_start import prepare_session_role_start
from coc_runner.api.scenario_writer_access import ensure_writer_cookie
from coc_runner.api.web_campaign_roster import render_follow_up_roster, render_follow_up_time_notice
from coc_runner.api.routes.playtest_setup import (
    _build_playtest_setup_request, _normalize_playtest_setup_form_values,
    _playtest_investigator_profiles, _list_playtest_imported_character_options,
    _default_playtest_investigator_profile_ids,
    _render_starting_inventory_confirmation, _render_starting_inventory_input,
    _render_starting_weapon_input,
)
from coc_runner.api.web_campaign_settings import (
    CAMPAIGN_FORM_FIELDS, WIDE_LABEL, investigation_rule_label, render_campaign_settings_form,
)
from coc_runner.domain.dice import InvestigationRule
from coc_runner.api.web_companion_care import REST_LABELS, rest_rule_options
from coc_runner.api.web_app_layout import render_web_app_shell
from coc_runner.api.web_clue_handouts import insert_fields, parse_insert, render_clue_handout, render_insert_preview
from coc_runner.api.web_case_ties import render_case_tie_options
from coc_runner.api.web_scenario_npc_profile import (
    PROFILE_LABELS, npc_profile_form_values, parse_npc_profile_fields,
    render_npc_profile_editor, render_npc_profile_summary,
)
from coc_runner.api.web_authored_npc_schedule import render_schedule_fields, render_schedule_run_sheet
from coc_runner.api.web_timed_plot import render_timed_plot_fields, render_timed_plot_run_sheet
from coc_runner.api.web_authored_npc_investigation import render_npc_investigation_fields, render_npc_investigation_run_sheet
from coc_runner.application.knowledge_service import KnowledgeService
from coc_runner.application.session_service import SessionService
from coc_runner.domain.campaign_settings import CAMPAIGN_ERA_LABELS, CampaignEra
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import ParticipantKind, ScenarioScaffold, ScenarioScene, SessionState
from coc_runner.domain.scenario_authoring import (
    AuthoredClueSource, SCENE_ENTRY_LABELS, ScenarioAuthoringDraft, SceneMoment, export_authored_draft,
)
from coc_runner.domain.scenario_authoring_limits import (
    MAX_MOMENT_LINES, MAX_MOMENT_TEXT, MAX_SCENE_MOMENTS,
    EXTRA_EDITIONS, INSERT_FIELDS, OBSERVATION_FIELDS,
    MAX_ADDITIONAL_CLUE_SOURCES, MAX_ADDITIONAL_CLUE_SOURCES_TEXT, MAX_CLUE_HANDOUT_LENGTH,
    MAX_AFTERWORD_LENGTH, MAX_AFTERWORDS_TEXT, MAX_CONTENT_BYTES, MAX_ENDING_AFTERWORDS, MAX_ENDING_OUTCOME_ROUTES_TEXT,
    MAX_OUTCOME_REFERENCES_TEXT, MAX_PERSONAL_ENDING_GROUP,
    MAX_SCENE_CLUE_ROUTES_TEXT, MAX_TIMED_EVENT_REFERENCES_TEXT,
)
from coc_runner.domain.scenario_handouts import authored_clue_handouts, authored_inserts
from coc_runner.domain.scenario_workcopy import (
    NPC_COMBAT_FIELDS, ROW_FIELDS, ROW_LIMITS, TIMED_BRANCH_FIELDS, TIMED_SHARED_FIELDS, ScenarioWorkCopy,
)
from coc_runner.domain.scenario_investigator_tracks import MAX_INVESTIGATOR_TRACK_VALUE
from coc_runner.domain.scenario_resolution import unconditional_first_choice
from coc_runner.domain.travel_timing import MAX_TRAVEL_ESTIMATES, MAX_TRAVEL_ESTIMATES_TEXT


router = APIRouter()
MAX_FORM_BYTES = 1024 * 1024
MAX_FORM_FIELDS = 128 + sum(len(fields) * ROW_LIMITS[kind] for kind, fields in ROW_FIELDS.items())
# Same-origin forms need an Origin/Referer proof; never send a referrer externally.
NO_STORE = {"Cache-Control": "no-store", "Referrer-Policy": "same-origin"}
LABELS = {
    "motivation": "为何而来", "prior_knowledge": "本人事先知道的事",
    "track_branch": "个人计量分支", "shared_branch": "全桌计量分支", "track_key": "计量编号", "threshold": "分支阈值",
    "public": "全桌公开",
    "below_note": "未达提示", "reached_note": "达到提示",
    **PROFILE_LABELS,
    "title": "标题", "summary": "初次到达时可读给玩家的描述", "objective": "该场景的调查目标",
    "keeper_notes": "仅 Keeper 的主持提示", "text": "发现后可交给玩家的线索内容",
    "primary_scene": "主要获取场景", "alternate_scene": "备用获取场景",
    "primary_method": "主要方法（具体行动或信息来源）", "alternate_method": "备用方法（不同来源）",
    "additional_sources": "补充取证来源（可选）", "method": "取证方法",
    "player_handout": "随线索交付的玩家资料（可选）",
    "revisit_scene": "现场复核地点（场景编号）",
    "revisit_prompt": "给调查员的复核问题",
    "insert_title": "附页标题", "insert_text": "附页原文",
    "insert_requires_clue": "收件人还须完整掌握的另一条线索编号（可选）",
    "insert_day": "换版 · 本案第几日", "insert_time": "换版 · 时刻（HH:MM）",
    "insert_revised_text": "换版后交付的附页全文",
    "insert_observation_scene": "固定观察地点（场景编号）",
    **{f"insert_v{n}_{part}": f"第 {n} 版 · {label}" for n in EXTRA_EDITIONS
       for part, label in (("day", "本案第几日"), ("time", "时刻（HH:MM）"), ("text", "该版全文"))},
    "insert_language": "原件语种（如英语，与角色卡一致）",
    "insert_minimum": "本案自行读懂的最低技能值（1–100）",
    "insert_interpreters": "可协助翻译的 NPC 编号（最多 8 人，以逗号分隔）",
    "insert_study_scene": "可查字典或对照资料的场景编号",
    "insert_study_minutes": "需要累计查阅几分钟（1–1440）",
    "insert_study_difficulty": "查阅后的图书馆使用检定",
    "insert_study_extra_minutes": "未达标后可补查几分钟（1–1440，补足即可，不重掷）",
    "fail_forward": "检定失败时仍能获得的方向与代价", "name": "姓名", "role": "对外身份",
    "motive": "仅 Keeper：动机与所知真相", "boundary": "仅 Keeper：底线与不会轻易承认的事",
    "outcome": "结局类型", "epilogue": "确认结局后公开的尾声", "follow_up": "后续钩子（可空）",
    "recommendation_priority": "结局推荐顺位（可选）",
    "personal_afterwords": "个人后日谈草稿（可选，每行一条）",
    "required_clues": "必要线索序号（逗号分隔；无前提则留空）",
    "alternative_clue_routes": "备选取证路线（可选，完成任意一条即可）",
    "required_timed_events": "必须已发布的固定事件序号（逗号分隔；无前提则留空）",
    "deadline_timed_event": "必须早于固定事件（选填编号）",
    "required_outcomes": "必须已确认的重大结果序号（逗号分隔；无前提则留空）",
    "alternative_outcome_routes": "替代结果路径（可选，任意一条做完即可）",
    "excluded_outcomes": "排除此结局的重大结果序号（逗号分隔；无则留空）",
    "simultaneous_outcomes": "分队须同次揭晓的结果编号（可选）",
    "joint_outcome": "多线结局 · 现场小组决定编号（可选）",
    "joint_successes": "异地须达标的查访编号",
    "joint_failures": "异地须未达标的查访编号",
    "scene": "实际结果发生的场景",
    "entry_policy": "何时可安排前往（不会自动移动或公开地点）",
    "initial_scene": "初始驻留地点（仅安排位置，不介绍给调查员）",
    "initial_attitude": "初始可见态度（可空，请勿填写隐藏动机）",
    "core_clue_flag": "线索类型",
    "npc": "涉及的 NPC", "expected_origin_scene": "届时应在的出发地", "target_scene": "目的地",
    "game_day": "本案第几日", "hour": "小时", "minute": "分钟", "keeper_note": "仅 Keeper：日程原因",
    "earliest_start": "最早出发", "latest_start": "最晚出发", "day": "本案日数", "time": "时刻",
    "reply_delay_minutes": "回信等待分钟数",
    "midway_message": "中途报信草稿",
    "maximum": "上限", "initial": "每人初始值",
}
ROW_ATTRIBUTES = {"scene": "scenes", "clue": "clues", "npc": "npcs", "ending": "endings",
                  "schedule": "npc_schedule", "timed": "timed_plot", "search": "npc_investigation_plans",
                  "result": "keeper_outcomes", "track": "investigator_tracks", "shared": "shared_tracks",
                  "tie": "case_ties"}


def parse_number_routes(value: str, *, label: str, limit: int) -> list[list[int]]:
    routes = value.replace("；", ";").replace("，", ",").replace("、", ",")
    if len(routes) > limit:
        raise ValueError(f"{label}过长。")
    try:
        return [[int(part.strip()) for part in route.split(",")] for route in routes.split(";")] if routes.strip() else []
    except ValueError as exc:
        raise ValueError(f"{label}请填数字，如 2,3；4。") from exc


def parse_additional_clue_sources(value: str, *, clue_number: int) -> list[dict[str, int | str]]:
    label = f"线索 {clue_number} 的补充取证来源"
    if len(value) > MAX_ADDITIONAL_CLUE_SOURCES_TEXT:
        raise ValueError(f"{label}过长。")
    lines = [line.strip() for line in value.split("\n") if line.strip()]
    if len(lines) > MAX_ADDITIONAL_CLUE_SOURCES:
        raise ValueError(f"{label}最多填写 {MAX_ADDITIONAL_CLUE_SOURCES} 条。")
    entries: list[dict[str, int | str]] = []
    for line in lines:
        match = re.fullmatch(r"([0-9]{1,2})[ \t]*[|｜][ \t]*(.+)", line)
        if match is None:
            raise ValueError(f"{label}请每行填写「场景编号｜方法」，例如「3｜询问夜班管理员」。")
        scene, method = match.groups()
        entries.append({"scene": int(scene), "method": method})
    return entries


def parse_afterwords(value: str, number: int) -> list[dict[str, int | str]]:
    if len(value) > MAX_AFTERWORDS_TEXT:
        raise ValueError(f"结局 {number} 的个人后日谈过长。")
    rows = []
    for line in value.split("\n"):
        if not line.strip():
            continue
        match = re.fullmatch(r"([0-9]{1,2})[ \t]*[|｜](.+)", line.strip())
        if not match:
            raise ValueError(f"结局 {number} 的个人后日谈请每行填写「重大结果编号｜给本人的文字」。")
        rows.append({"outcome": int(match[1]), "text": match[2].strip()})
    return rows


def parse_travel_estimates(value: str) -> list[dict[str, int]]:
    lines = [line for line in value.splitlines() if line.strip()]
    if len(value.replace("\r\n", "\n")) > MAX_TRAVEL_ESTIMATES_TEXT or len(lines) > MAX_TRAVEL_ESTIMATES:
        raise ValueError(f"路程参考最多填写 {MAX_TRAVEL_ESTIMATES} 条。")
    rows = []
    for number, line in enumerate(lines, 1):
        match = re.fullmatch(r"[ \t]*([0-9]{1,2})[ \t]*[,，][ \t]*([0-9]{1,2})[ \t]*[,，][ \t]*([0-9]{1,4})[ \t]*", line)
        if match is None:
            raise ValueError(f"路程参考第 {number} 行请填写「出发地编号,目的地编号,分钟数」，例如 1,2,25。")
        origin, destination, minutes = map(int, match.groups())
        rows.append({"origin_scene": origin, "destination_scene": destination, "estimated_minutes": minutes})
    return rows


async def read_authoring_form(
    request: Request, *, follow_up_source: SessionState | None = None, editing: bool = False,
) -> dict[str, str]:
    if request.headers.get("content-type", "").split(";", 1)[0] != "application/x-www-form-urlencoded":
        raise ValueError("请使用页面上的编写表单；导入文件请使用独立导入入口。")
    chunks = bytearray()
    async for chunk in request.stream():
        chunks.extend(chunk)
        if len(chunks) > MAX_FORM_BYTES:
            raise ValueError("剧本表单过大，请缩短内容后重试。")
    try:
        pairs = parse_qsl(chunks.decode("utf-8"), keep_blank_values=True, max_num_fields=MAX_FORM_FIELDS, errors="strict")
    except (UnicodeError, ValueError) as exc:
        raise ValueError("剧本表单编码或字段数量无效。") from exc
    if len({key for key, _ in pairs}) != len(pairs):
        raise ValueError("表单含重复字段，未创建任何游戏。")
    allowed = {"title", "hook", "keeper_truth", "suggested_campaign_era", "suggested_opening_time", "suggested_opening_date",
               "travel_estimates_text", "suggested_investigation_rule", "suggested_companion_rest",
               "authoring_confirmed", "workcopy_id", "workcopy_revision"}
    if editing:
        allowed.add("add_row")
    if follow_up_source is None:
        allowed.update({"start_request_id", "keeper_name", "playtest_group", "starting_inventory_confirmed",
                        *CAMPAIGN_FORM_FIELDS})
        allowed.update(f"investigator_{index}_{field}" for index in range(1, 5) for field in ("name", "profile", "source_id", "luck", "inventory", "weapon_profile"))
    else:
        allowed.update({"expected_state_version", "carryover_confirmed", "roster_change_confirmed",
                        "replacement_inventory_confirmed", "previous_browser_join_allowed"})
        allowed.update(f"{prefix}_{participant.actor_id}" for participant in follow_up_source.participants
                       if participant.kind == ParticipantKind.HUMAN for prefix in ("roster", "retirement_reason"))
        allowed.update(f"replacement_{index}_{field}" for index in range(1, 5) for field in ("name", "profile", "source_id", "luck", "inventory", "weapon_profile"))
    allowed.update(f"{kind}_order" for kind in ROW_FIELDS)
    allowed.update(f"{kind}_{index}_{field}" for kind, fields in ROW_FIELDS.items()
                   for index in range(1, ROW_LIMITS[kind] + 1) for field in fields)
    if any(key not in allowed for key, _ in pairs):
        raise ValueError("表单含不支持的字段或超出允许的场景 / 人数范围，未创建任何游戏。")
    # Browsers submit textarea line breaks as CRLF, but count each as one character.
    return {key: value.replace("\r\n", "\n") for key, value in pairs}


def ordered_row_keys(kind: str, form: dict[str, str]) -> list[int]:
    try:
        keys = [int(part.strip()) for part in form.get(f"{kind}_order", "").split(",") if part.strip()]
    except ValueError as exc:
        raise ValueError("剧本条目顺序无效，请重新核对导入文件。") from exc
    if len(keys) > ROW_LIMITS[kind] or len(set(keys)) != len(keys) or any(not 1 <= key <= ROW_LIMITS[kind] for key in keys):
        raise ValueError("剧本条目顺序无效或重复，请重新核对导入文件。")
    return keys


def editor_row_keys(kind: str, values: dict[str, str]) -> list[int]:
    """Keep stable row keys, including incomplete and explicitly added empty rows."""
    order = ordered_row_keys(kind, values)
    present = [key for key in range(1, ROW_LIMITS[kind] + 1)
               if any(f"{kind}_{key}_{field}" in values for field in ROW_FIELDS[kind])]
    numbers = [*order, *(key for key in present if key not in order)]
    minimum = 2 if kind == "scene" else 0 if kind in {"search", "result", "track", "shared", "tie"} else 1
    for key in range(1, minimum + 1):
        if len(numbers) < minimum and key not in numbers:
            numbers.append(key)
    return numbers


def _last_edition(values: dict[str, str], clue: int) -> int:
    return max((n for n in EXTRA_EDITIONS
                if any(f"clue_{clue}_insert_v{n}_{part}" in values for part in ("day", "time", "text"))), default=2)


def _parse_moments(raw: str, number: int) -> list[SceneMoment]:
    moments = []
    for i, line in enumerate(raw.splitlines(), start=1):
        if not line.strip():
            continue
        parts = re.split("[|｜]", line, maxsplit=2)
        try:
            if len(parts) != 3 or not re.fullmatch(r"[1-9][0-9]{0,3}", parts[0].strip()):
                raise ValueError
            moments.append(SceneMoment.model_validate({
                "starts": {"day": int(parts[0]), "time": parts[1].strip()}, "description": parts[2],
            }))
        except ValueError as exc:
            raise ValueError(f"场景 {number} 现场变化第 {i} 行请按「1｜17:20｜描述」填写，描述不超过 {MAX_MOMENT_TEXT} 字。") from exc
    if len(moments) > MAX_SCENE_MOMENTS:
        raise ValueError(f"场景 {number} 最多可写 {MAX_SCENE_MOMENTS} 段现场变化。")
    return moments


def append_editor_row(values: dict[str, str]) -> tuple[str, int]:
    kind = values.pop("add_row", "")
    if kind.startswith("moments-"):
        for scene in editor_row_keys("scene", values):
            if kind == f"moments-{scene}":
                values.setdefault(f"scene_{scene}_moments", "")
                return "scene", scene
        raise ValueError("请先添加要设置现场变化的场景。")
    if kind.startswith("revisit-"):
        for clue in editor_row_keys("clue", values):
            if kind == f"revisit-{clue}":
                values.setdefault(f"clue_{clue}_revisit_scene", "")
                return "clue", clue
        raise ValueError("请先添加要复核的线索。")
    if kind.startswith("edition-"):
        for clue in editor_row_keys("clue", values):
            if kind == f"edition-{clue}":
                new = _last_edition(values, clue) + 1
                if new not in EXTRA_EDITIONS:
                    break
                values[f"clue_{clue}_insert_v{new}_day"] = ""
                return "clue", clue
        raise ValueError("未找到对应线索或已达到现场记录的版本上限。")
    if kind not in ROW_FIELDS:
        raise ValueError("请选择要增加的场景、线索、NPC、结局、日程、固定事件、查访方案、重大结果、开场关系或计量。")
    numbers = editor_row_keys(kind, values)
    number = next((key for key in range(1, ROW_LIMITS[kind] + 1) if key not in numbers), None)
    if number is None:
        raise ValueError("此类条目已达到数量上限；请另写连续团下一场，不会覆盖已有条目。")
    values[f"{kind}_order"] = ",".join(map(str, [*numbers, number]))
    return kind, number


def parse_draft(form: dict[str, str]) -> ScenarioAuthoringDraft:
    payload: dict[str, Any] = {key: form.get(key, "") for key in ("title", "hook", "keeper_truth")}
    payload["suggested_campaign_era"] = form.get("suggested_campaign_era") or None
    payload["suggested_investigation_rule"] = form.get("suggested_investigation_rule") or None
    payload["suggested_companion_rest"] = form.get("suggested_companion_rest") or None
    payload["suggested_opening_time"] = form.get("suggested_opening_time", "").strip() or None
    payload["suggested_opening_date"] = form.get("suggested_opening_date", "").strip() or None
    payload["travel_estimates"] = parse_travel_estimates(form.get("travel_estimates_text", ""))
    for kind, fields in ROW_FIELDS.items():
        rows = []
        for number in range(1, ROW_LIMITS[kind] + 1):
            row: dict[str, Any] = {field: form.get(f"{kind}_{number}_{field}", "").strip() for field in fields}
            # Select defaults alone do not activate an otherwise empty optional row.
            profile = parse_npc_profile_fields(row, number) if kind == "npc" else None
            defaults = {"outcome", "primary_scene", "alternate_scene", "core_clue_flag", "entry_policy", "initial_scene", *NPC_COMBAT_FIELDS}
            if kind in {"schedule", "timed"}:
                defaults |= {"game_day", "hour", "minute"}
            if kind == "search":
                defaults |= {"difficulty", "dice_modifier", "duration_minutes"}
            if not profile and not any(value for field, value in row.items() if field not in defaults):
                continue
            if kind == "tie":
                if row["repeatable"] not in {"", "true"}:
                    raise ValueError(f"开场关系 {number} 的多人选项无效。")
                row["repeatable"] = row["repeatable"] == "true"
                for field in ("track_key", "initial"):
                    if row[field] and not row[field].isdecimal():
                        raise ValueError(f"开场关系 {number} 的个人计量编号和起始值请填写非负整数。")
                    row[field] = int(row[field]) if row[field] else None
            if kind in {"track", "shared"}:
                if kind == "shared":
                    if row["public"] not in {"", "true"}:
                        raise ValueError(f"全桌计量 {number} 的公开选项无效。")
                    row["public"] = row["public"] == "true"
                try:
                    row["maximum"] = int(row["maximum"])
                    row["initial"] = int(row["initial"] or 0)
                except ValueError as exc:
                    label = "全桌计量" if kind == "shared" else "个人计量"
                    raise ValueError(f"{label} {number} 请填写整数上限与初值。") from exc
            if kind == "schedule":
                try:
                    for field in ("npc", "target_scene", "game_day", "hour", "minute"):
                        row[field] = int(row[field])
                    row["expected_origin_scene"] = int(row["expected_origin_scene"]) if row["expected_origin_scene"] else None
                except ValueError as exc:
                    raise ValueError(f"日程 {number} 请填写完整的人物、地点与整数时间。") from exc
            if kind == "timed":
                places = row["additional_decision_scenes"]
                parts = places.replace("，", ",").replace("、", ",").split(",") if places else []
                if len(places) > 160 or not all(part.strip().isdecimal() for part in parts):
                    raise ValueError(f"固定事件 {number} 的分队地点请用逗号分隔场景编号。")
                row["additional_decision_scenes"] = [int(part) for part in parts]
                for attr, prefix, label in (("track_branch", "", "个人计量"), ("shared_branch", "shared_", "全桌计量")):
                    branch = {key: row.pop(prefix + key) for key in TIMED_BRANCH_FIELDS}
                    if not any(branch.values()):
                        continue
                    try:
                        for field in ("track_key", "threshold"):
                            branch[field] = int(branch[field])
                    except ValueError as exc:
                        raise ValueError(f"固定事件 {number} 请选定{label}并填写整数阈值。") from exc
                    row[attr] = branch
                for field, label in (("clock_checkpoint", "到点停留"), ("individual_narration", "个人发布")):
                    if row[field] not in {"", "true"}:
                        raise ValueError(f"固定事件 {number} 的{label}选项无效。")
                    row[field] = row[field] == "true"
                try:
                    for field in ("game_day", "hour", "minute"):
                        row[field] = int(row[field])
                    row["scene"] = None if row["scene"] == "table" else int(row["scene"])
                except ValueError as exc:
                    raise ValueError(f"固定事件 {number} 请明确选择场景或全桌消息，并填写整数时间。") from exc
            if kind == "search":
                if row["partner"] and not row["partner"].isdecimal():
                    raise ValueError(f"查访方案 {number} 请核对协作人编号。")
                row["partner"] = int(row["partner"]) if row["partner"] else None
                if row["requires_witnessed_promise"] not in {"", "true"}:
                    raise ValueError(f"查访方案 {number} 的当面约定选项无效。")
                row["requires_witnessed_promise"] = row["requires_witnessed_promise"] == "true"
                row["midway_message"] = row["midway_message"] or None
                if row["briefing_clue"] and not row["briefing_clue"].isdecimal():
                    raise ValueError(f"查访方案 {number} 请核对当面出示的线索编号。")
                row["briefing_clue"] = int(row["briefing_clue"]) if row["briefing_clue"] else None
                row["briefing_routes"] = parse_number_routes(
                    row["briefing_routes"], label=f"查访方案 {number} 的出示组合", limit=MAX_SCENE_CLUE_ROUTES_TEXT,
                )
                line = row.pop("approach_line")
                wait = row.pop("approach_wait_minutes")
                stance = row.pop("approach_personal_stance")
                kept = row.pop("approach_requires_kept_pledge")
                if kept not in {"", "true"}:
                    raise ValueError(f"查访方案 {number} 的主动搭话守约条件无效。")
                if line or wait or stance or kept:
                    if not line or not wait.isdecimal() or len(wait) > 5 or int(wait) > 10080:
                        raise ValueError(f"查访方案 {number} 的主动搭话请填写台词和等待分钟数（0 至 10080）。")
                    row["approach"] = {"line": line, "wait_minutes": int(wait), "personal_stance": stance or None,
                                       "requires_kept_pledge": kept == "true"}
                if row["previous_search"] and not row["previous_search"].isdecimal():
                    raise ValueError(f"查访方案 {number} 请核对上一项查访编号。")
                row["previous_search"] = int(row["previous_search"]) if row["previous_search"] else None
                row["after_result"] = row["after_result"] or None
                for bound, label in (("earliest", "最早"), ("latest", "最晚")):
                    day, time = row.pop(f"{bound}_day"), row.pop(f"{bound}_time")
                    if day or time:
                        if not day.isdecimal() or len(day) > 4 or not time:
                            raise ValueError(f"查访方案 {number} 的{label}出发时间请同时填写本案日数和时刻。")
                        row[f"{bound}_start"] = {"day": int(day), "time": time}
                if row["reply_delay_minutes"] and not row["reply_delay_minutes"].isdecimal():
                    raise ValueError(f"查访方案 {number} 的回信等待时间请填写非负整数分钟。")
                try:
                    row["reply_delay_minutes"] = int(row["reply_delay_minutes"] or 0)
                    for field in ("npc", "scene", "skill_value", "duration_minutes"):
                        row[field] = int(row[field])
                    row["clue"] = int(row["clue"]) if row["clue"] else None
                    row["dice_modifier"] = int(row["dice_modifier"] or 0)
                    row["difficulty"] = row["difficulty"] or "regular"
                except ValueError as exc:
                    raise ValueError(f"查访方案 {number} 请填写完整的人物、场景、技能值与耗时。") from exc
            if kind == "result":
                for flag in ("requires_player_declaration", "requires_all_player_declarations", "requires_scene_player_declarations"):
                    if row[flag] not in {"", "true"}:
                        raise ValueError(f"重大结果 {number} 的玩家声明选项无效。")
                    row[flag] = row[flag] == "true"
                try:
                    row["scene"] = int(row["scene"])
                    row["reporter_npc"] = int(row["reporter_npc"]) if row["reporter_npc"] else None
                except ValueError as exc:
                    raise ValueError(f"重大结果 {number} 请选择实际发生的场景和有效的可选回报人。") from exc
                deadline = row["deadline_timed_event"]
                if deadline and (not deadline.isascii() or not deadline.isdecimal()
                                 or len(deadline) > len(str(ROW_LIMITS["timed"]))):
                    raise ValueError(f"重大结果 {number} 的截止时间请填写一个固定事件编号。")
                row["deadline_timed_event"] = int(deadline) if deadline else None
            if kind == "clue":
                row["handout_insert"] = parse_insert(row, number)
                site = row["revisit_scene"]
                if site and (not site.isascii() or not site.isdecimal() or len(site) > 2):
                    raise ValueError(f"线索 {number} 的现场复核地点请填写场景编号。")
                row["revisit_scene"] = int(site) if site else None
                if row["core_clue_flag"] not in {"", "true", "false"}:
                    raise ValueError(f"线索 {number} 的线索类型无效，请选择核心或普通线索。")
                row["core_clue_flag"] = row["core_clue_flag"] != "false"
                if not row["alternate_scene"]:
                    row["alternate_scene"] = None
                row["additional_sources"] = parse_additional_clue_sources(row["additional_sources"], clue_number=number)
            if kind in {"scene", "ending", "result"}:
                try:
                    refs = row["required_clues"]
                    if kind == "result":
                        refs = refs.replace("，", ",").replace("、", ",")
                        if len(refs) > 256:
                            raise ValueError("必要证据编号过长。")
                    row["required_clues"] = [int(part.strip()) for part in refs.split(",") if part.strip()]
                except ValueError as exc:
                    label = {"scene": "场景", "ending": "结局", "result": "重大结果"}[kind]
                    raise ValueError(f"{label} {number} 的必要线索请填写数字序号。") from exc
            if kind == "scene":
                row["entry_policy"] = row["entry_policy"] or "keeper"
                row["alternative_clue_routes"] = parse_number_routes(
                    row["alternative_clue_routes"], label=f"场景 {number} 的备选取证路线",
                    limit=MAX_SCENE_CLUE_ROUTES_TEXT,
                )
                if row["known_at_start"] not in {"", "true"}:
                    raise ValueError(f"场景 {number} 的开场地点公开选项无效。")
                row["known_at_start"] = row["known_at_start"] == "true"
                row["moments"] = _parse_moments(row["moments"], number)
            if kind == "ending":
                row["outcome"] = row["outcome"] or "resolved"
                priority = row["recommendation_priority"]
                if priority and not re.fullmatch(r"[0-9]{1,2}", priority):
                    raise ValueError(f"结局 {number} 的推荐顺位请填 1 至 {ROW_LIMITS['ending']} 的整数或留空。")
                row["recommendation_priority"] = int(priority) if priority else None
                row["personal_afterwords"] = parse_afterwords(row["personal_afterwords"], number)
                if row["joint_outcome"] and not row["joint_outcome"].isdecimal():
                    raise ValueError(f"结局 {number} 的多线现场决定请填写一个重大结果编号。")
                row["joint_outcome"] = int(row["joint_outcome"]) if row["joint_outcome"] else None
                for item, label, limit in (
                    ("simultaneous_outcomes", "同次揭晓", MAX_OUTCOME_REFERENCES_TEXT),
                    ("joint_successes", "达标查访", MAX_OUTCOME_REFERENCES_TEXT),
                    ("joint_failures", "未达标查访", MAX_OUTCOME_REFERENCES_TEXT),
                    ("required_timed_events", "必要固定事件", MAX_TIMED_EVENT_REFERENCES_TEXT),
                    ("required_outcomes", "必要重大结果", MAX_OUTCOME_REFERENCES_TEXT),
                    ("excluded_outcomes", "排除结果", MAX_OUTCOME_REFERENCES_TEXT),
                ):
                    references = row[item]
                    if item == "simultaneous_outcomes" and references and not all(
                        part.strip().isdecimal() for part in references.replace("，", ",").replace("、", ",").split(",")
                    ):
                        raise ValueError(f"结局 {number} 的同次揭晓请用逗号分隔各组的结果编号。")
                    if len(references) > limit:
                        raise ValueError(f"结局 {number} 的{label}序号过长。")
                    try:
                        row[item] = [int(part.strip()) for part in
                            references.replace("，", ",").replace("、", ",").split(",") if part.strip()]
                    except ValueError as exc:
                        raise ValueError(f"结局 {number} 的{label}请填写数字序号。") from exc
                row["alternative_outcome_routes"] = parse_number_routes(
                    row["alternative_outcome_routes"], label=f"结局 {number} 的替代结果路径",
                    limit=MAX_ENDING_OUTCOME_ROUTES_TEXT,
                )
            if kind == "npc":
                row = {field: value for field, value in row.items() if field not in NPC_COMBAT_FIELDS}
                row["combat_profile"] = profile
                try:
                    row["initial_scene"] = int(row["initial_scene"]) if row["initial_scene"] else None
                except ValueError as exc:
                    raise ValueError(f"NPC {number} 的初始地点请从已填写的场景中选择。") from exc
            rows.append({"key": number, **row})
        order = ordered_row_keys(kind, form)
        rank = {key: index for index, key in enumerate(order)}
        rows.sort(key=lambda row: rank.get(row["key"], ROW_LIMITS[kind] + row["key"]))
        payload[ROW_ATTRIBUTES[kind]] = rows
    return ScenarioAuthoringDraft.model_validate(payload)


def draft_form_values(draft: ScenarioAuthoringDraft) -> dict[str, str]:
    values = {key: getattr(draft, key) for key in ("title", "hook", "keeper_truth")}
    if draft.suggested_campaign_era is not None:
        values["suggested_campaign_era"] = draft.suggested_campaign_era.value
    if draft.suggested_investigation_rule is not None:
        values["suggested_investigation_rule"] = draft.suggested_investigation_rule.value
    if draft.suggested_companion_rest is not None:
        values["suggested_companion_rest"] = draft.suggested_companion_rest.value
    if draft.suggested_opening_time is not None:
        values["suggested_opening_time"] = draft.suggested_opening_time
    if draft.suggested_opening_date is not None:
        values["suggested_opening_date"] = draft.suggested_opening_date
    if draft.travel_estimates:
        values["travel_estimates_text"] = "\n".join(f"{row.origin_scene},{row.destination_scene},{row.estimated_minutes}"
                                                   for row in draft.travel_estimates)
    for kind, attribute in ROW_ATTRIBUTES.items():
        values[f"{kind}_order"] = ",".join(str(row.key) for row in getattr(draft, attribute))
        for row in getattr(draft, attribute):
            if kind == "clue":
                values.update({f"clue_{row.key}_{k}": v for k, v in insert_fields(row.handout_insert).items()})
            for field in ROW_FIELDS[kind]:
                if field in NPC_COMBAT_FIELDS or field in INSERT_FIELDS:
                    continue
                if field in {"revisit_scene", "revisit_prompt"} and not row.revisit_scene:
                    continue
                if field == "moments":
                    if row.moments:
                        values[f"scene_{row.key}_moments"] = "\n".join(
                            f"{m.starts.day}｜{m.starts.time}｜{m.description}" for m in row.moments
                        )
                    continue
                if kind == "search" and field.startswith(("earliest_", "latest_")):
                    bound, part = field.split("_")
                    point = getattr(row, f"{bound}_start")
                    if point:
                        values[f"search_{row.key}_{field}"] = str(getattr(point, part))
                    continue
                if kind == "search" and field == "reply_delay_minutes" and not row.reply_delay_minutes:
                    continue
                if kind == "search" and field.startswith("approach_"):
                    if row.approach:
                        value = getattr(row.approach, field.removeprefix("approach_"))
                        if field == "approach_requires_kept_pledge":
                            value = "true" if value else ""
                        values[f"search_{row.key}_{field}"] = "" if value is None else str(value)
                    continue
                if kind == "timed" and (field in TIMED_BRANCH_FIELDS or field in TIMED_SHARED_FIELDS):
                    branch = row.shared_branch if field in TIMED_SHARED_FIELDS else row.track_branch
                    if branch:
                        values[f"timed_{row.key}_{field}"] = str(getattr(branch, field.removeprefix("shared_")))
                    continue
                value = getattr(row, field)
                if field == "personal_afterwords":
                    values[f"ending_{row.key}_{field}"] = "\n".join(f"{item.outcome}｜{item.text}" for item in value)
                    continue
                if field == "additional_sources":
                    sources: list[AuthoredClueSource] = value
                    values[f"clue_{row.key}_{field}"] = "\n".join(f"{source.scene}｜{source.method}" for source in sources)
                    continue
                if field in {
                    "requires_player_declaration", "requires_all_player_declarations", "requires_scene_player_declarations", "known_at_start",
                    "clock_checkpoint", "individual_narration", "requires_witnessed_promise", "public", "repeatable",
                }:
                    values[f"{kind}_{row.key}_{field}"] = "true" if value else ""
                    continue
                if field in {"alternative_clue_routes", "alternative_outcome_routes", "briefing_routes"}:
                    values[f"{kind}_{row.key}_{field}"] = ";".join(",".join(map(str, route)) for route in value)
                    continue
                values[f"{kind}_{row.key}_{field}"] = ("table" if kind == "timed" and field == "scene" and value is None else
                    "" if value is None else
                    str(value).lower() if isinstance(value, bool) else
                    ",".join(map(str, value)) if isinstance(value, list) else str(value))
            if kind == "npc":
                values.update({f"npc_{row.key}_{field}": value for field, value in npc_profile_form_values(row.combat_profile).items()})
    return values


def shell(body: str, *, status: int = 200) -> HTMLResponse:
    page = render_web_app_shell(
        title="原创剧本 · 本地克苏鲁跑团桌面",
        sidebar_html='<section class="brand"><h1>本地克苏鲁</h1><p>原创剧本 · Keeper 编写台</p></section>'
        '<nav class="nav-group" aria-label="主要导航"><div class="nav-stack"><a class="nav-link" href="/app/sessions">我的团</a>'
        '<a class="nav-link" href="/app/setup">选择内置剧本</a><a class="nav-link active" href="/app/scenarios/new">编写原创剧本</a></div></nav>',
        body_html=body, status_code=status,
    )
    page.headers.update(NO_STORE)
    return page


def _run_sheet_scene_entry(scenario: ScenarioScaffold, scene: ScenarioScene) -> str:
    if scene.scene_id == scenario.start_scene_id:
        return "开场地点"
    if scene.revealed:
        return "地点已公开；由 Keeper 在主持台核对并安排前往"
    if scene.entry_policy == "open":
        return SCENE_ENTRY_LABELS["open"]
    paths: list[str] = []
    if scene.entry_clue_routes:
        clue_titles = {clue.clue_id: clue.title for clue in scenario.clues}
        common = "、".join(clue_titles[ref] for ref in scene.entry_clue_ids)
        alternatives = " 或 ".join(
            "（" + "、".join(clue_titles[ref] for ref in branch) + "）" for branch in scene.entry_clue_routes
        )
        common_description = f"核实全部共同线索：{common}；并" if common else ""
        paths.append(f"{common_description}核实任一完整取证路线：{alternatives}")
    elif scene.entry_clue_ids:
        paths.append(SCENE_ENTRY_LABELS["clues"] + "：" + "、".join(
            clue.title for clue in scenario.clues if clue.clue_id in scene.entry_clue_ids
        ))
    for beat in scenario.beats:
        if any((reveal.scene_id or reveal.scene_ref) == scene.scene_id
               for consequence in beat.consequences for reveal in consequence.reveal_scenes):
            paths.append(f"完成剧情节点“{beat.title}”后开放")
    if not paths:
        return SCENE_ENTRY_LABELS["keeper"]
    return "；或 ".join(paths) + "。仍须 Keeper 确认移动；临场绕路需另行明确确认。"


def render_run_sheet(scenario: ScenarioScaffold, *, session_id: str | None = None) -> str:
    handouts = authored_clue_handouts(scenario)
    inserts = authored_inserts(scenario)
    draft = scenario.authoring_source
    suggestion = draft.suggested_campaign_era if draft is not None else None
    era_notice = (f'<p>剧本建议时代：{escape(CAMPAIGN_ERA_LABELS[suggestion])}。以开团时确认的时代为准。</p>'
                  if suggestion is not None else '')
    rule_notice = ""
    if draft is not None and draft.suggested_investigation_rule is not None:
        rule_notice = (f'<p>剧本建议的调查检定：{investigation_rule_label(draft.suggested_investigation_rule)}'
                       '以本团实际约定为准。</p>')
    if draft and draft.suggested_companion_rest:
        rule_notice += (f'<p>同伴轻伤：{REST_LABELS[draft.suggested_companion_rest]}。休息两小时。'
                        '设置时钟后，在主持台「NPC 与对话」确认启用。</p>')
    opening_time = draft.suggested_opening_time if draft is not None else None
    opening_notice = (f'<p>剧本建议开场时刻：第 1 日 {escape(opening_time)}。以 Keeper 设置的游戏内时钟为准。</p>'
                      if opening_time is not None else '')
    opening_date = draft.suggested_opening_date if draft is not None else None
    if opening_date is not None:
        opening_notice += f'<p>剧本建议开场日期：{escape(opening_date)}。未确认前不会设定日期。</p>'
    named_clue_sources: dict[str, str] = {}
    revisits: dict[str, list[str]] = {}
    moments: dict[str, str] = {}
    if draft is not None:
        titles = {scene.key: scene.title for scene in draft.scenes}
        for place in draft.scenes:
            if place.moments:
                rows = "".join(f'<li>第 {m.starts.day} 日 {m.starts.time} 起：{escape(m.description)}</li>'
                               for m in place.moments)
                moments[f"{scenario.scenario_id}.scene.{place.key}"] = (
                    '<h4>现场变化 · 守秘人备稿</h4><p>按本案游戏时钟选取当前一段，不补发错过的时段。'
                    '在主持台核对内容和在场者后才会送达。</p>' + f'<ol>{rows}</ol>'
                )
        for item in draft.clues:
            if item.revisit_scene:
                site = f"{scenario.scenario_id}.scene.{item.revisit_scene}"
                revisits.setdefault(site, []).append(
                    f'<p><strong>现场复核 · {escape(item.title)}</strong>：{escape(item.revisit_prompt)}'
                    ' 仅已获知线索的在场者可发起。按本次所见所闻私下答复，不代替首次发现。</p>'
                )
        named_clue_sources = {f"{scenario.scenario_id}.clue.{clue.key}":
                              "；".join(f"{titles[key]}：{method}" for key, method in clue.source_pairs)
                              for clue in draft.clues}
    pieces = [f'<section class="surface"><h2>{escape(scenario.title)} · 主持手册</h2><p>{escape(scenario.hook)}</p>'
              + era_notice + rule_notice + opening_notice
              + '<p>这是 Keeper 私有手册。未发现线索、真相、NPC 动机和结局不得直接发给玩家。'
              '检定由规则引擎结算，场景切换、线索揭示和结局仍需 Keeper 明确确认。'
              '可前往不等于已公开。满足进入条件后，仍由 Keeper 在主持台确认整队或分队移动；'
              '取得私有线索不会把隐藏地点交给其他玩家。临时绕路可使用明确的未开放场景确认。</p></section>']
    if scenario.authoring_source is not None and scenario.authoring_source.case_ties:
        pieces.append('<section class="surface"><h3>开场关系 · 备选交代</h3>'
                      '<p>开始本局时按玩家意愿分配。未分配的内容不发出，个人计量沿用默认值。</p>'
                      + render_case_tie_options(scenario.authoring_source) + '</section>')
    if scenario.authoring_source is not None and scenario.authoring_source.investigator_tracks:
        rows = ''.join(f'<li><strong>{escape(track.title)}</strong> · 每位调查员默认从 {track.initial} / {track.maximum} 开始'
                       + (f'<p>仅 Keeper：{escape(track.keeper_note)}</p>' if track.keeper_note else '')
                       + '</li>' for track in scenario.authoring_source.investigator_tracks)
        pieces.append('<section class="surface"><h3>个人计量</h3><p>逐人记录，只向本人显示数值，不自动执行规则。</p>'
                      f'<ul>{rows}</ul></section>')
    if scenario.authoring_source is not None and scenario.authoring_source.shared_tracks:
        rows = ''.join(f'<li><strong>{escape(track.title)}</strong> · 初值 {track.initial} / {track.maximum} · '
                       + ("全桌公开" if track.public else "仅 Keeper")
                       + (f'<p>主持提示：{escape(track.keeper_note)}</p>' if track.keeper_note else '')
                       + '</li>' for track in scenario.authoring_source.shared_tracks)
        pieces.append('<section class="surface"><h3>全桌计量</h3><p>每项只记一次，整桌共用。提示和登记原因不公开。</p>'
                      f'<ul>{rows}</ul></section>')
    for scene in scenario.scenes:
        clues = [clue for clue in scenario.clues if clue.clue_id in scene.linked_clue_ids]
        resident_npcs = [npc for npc in scenario.npcs if npc.initial_scene_id == scene.scene_id]
        entry = _run_sheet_scene_entry(scenario, scene)
        pieces.append(f'<section class="surface"><h3>{escape(scene.title)}</h3><h4>到达描述</h4><p>{escape(scene.summary)}</p>'
                      + f'<p>进入条件（仅 Keeper）：{escape(entry)}</p>'
                      + moments.get(scene.scene_id, "")
                      + ''.join(revisits.get(scene.scene_id, ()))
                      + ''.join(f'<p>调查目标：{escape(objective.text)}</p>' for objective in scene.scene_objectives)
                      + ''.join(f'<p class="meta-line">仅 Keeper：{escape(note)}</p>' for note in scene.keeper_notes if note)
                      + (f'<p>初始驻留 NPC（仅 Keeper）：{escape("、".join(npc.name for npc in resident_npcs))}。'
                         '到场后仍须 Keeper 单独介绍；不会自动交给其他分组。</p>' if resident_npcs else '')
                      + ''.join(f'<article class="list-card"><h4>{escape(clue.title)}</h4><p>{escape(clue.text)}</p>'
                                + render_clue_handout(handouts.get(clue.clue_id), keeper_preview=True)
                                + render_insert_preview(inserts.get(clue.clue_id))
                                + f'<p>{"核心线索 · 多路径与失败推进" if clue.core_clue_flag else "普通线索 · 可选补充"}</p>'
                                f'<p>可达路径：{escape(named_clue_sources.get(clue.clue_id, "；".join(clue.alternate_paths)))}</p>'
                                f'<p>{"失败推进" if clue.core_clue_flag else "失败处理"}：{escape(clue.fail_forward_text or "由 Keeper 按实际行动裁定；不影响核心调查路径。")}</p></article>' for clue in clues)
                      + '</section>')
    pieces.append('<section class="surface"><h3>NPC 动机与底线</h3>' + ''.join(
        f'<article class="list-card"><h4>{escape(npc.name)}</h4><p>{escape(npc.role or "")}</p>'
        + f'<p>初始驻留地点：{escape(next((scene.title for scene in scenario.scenes if scene.scene_id == npc.initial_scene_id), "由 Keeper 临场安排"))}</p>'
        + f'<p>初始可见态度：{escape(npc.initial_attitude if npc.initial_attitude != "neutral" else "未预设，由 Keeper 按情境裁定")}</p>'
        + ''.join(f'<p>仅 Keeper：{escape(note)}</p>' for note in npc.keeper_notes)
        + render_npc_profile_summary(npc.combat_profile) + '</article>' for npc in scenario.npcs) + '</section>')
    pieces.append(render_schedule_run_sheet(scenario))
    pieces.append(render_timed_plot_run_sheet(scenario))
    if draft is not None and draft.travel_estimates:
        titles = {scene.key: scene.title for scene in draft.scenes}
        routes = "".join(
            f'<li>{escape(titles[row.origin_scene])} → {escape(titles[row.destination_scene])}：预计 {row.estimated_minutes} 分钟</li>'
            for row in draft.travel_estimates
        )
        pieces.append('<section class="surface"><h3>路程参考 · 仅 Keeper</h3>'
                      f'<p>按单方向记录。仅用于安排行程，不开放地点、不推进时间。</p><ul>{routes}</ul></section>')
    pieces.append(render_npc_investigation_run_sheet(scenario, session_id=session_id))
    timed_plans = {plan.plan_id: plan for plan in scenario.timed_plot}
    timed_titles = {plan_id: plan.title for plan_id, plan in timed_plans.items()}
    outcome_titles = {beat.beat_id: beat.title for beat in scenario.beats}
    outcomes = [(beat, beat.keeper_outcome) for beat in scenario.beats if beat.keeper_outcome is not None]
    if outcomes:
        scene_titles = {scene.scene_id: scene.title for scene in scenario.scenes}
        npc_names = {npc.npc_id: npc.name for npc in scenario.npcs}
        clue_titles = {clue.clue_id: clue.title for clue in scenario.clues}
        pieces.append('<section class="surface"><h3>重大结果 · 仅 Keeper</h3>' + ''.join(
            f'<article class="list-card"><h4>{escape(beat.title)}</h4>'
            f'<p>发生地点：{escape(scene_titles[outcome.scene_id])}</p>'
            f'<p>确认依据：{escape(outcome.keeper_note)}</p>'
            + (f'<p>必要证据：{escape("、".join(clue_titles[key] for key in outcome.required_evidence_clue_ids))}'
               '（须由本次现场见证人或异地回报接收者掌握；模糊提示不计。）</p>'
               if outcome.required_evidence_clue_ids else '')
            + (f'<p>截止时间：须在 {escape(timed_titles[deadline.plan_id])}（本案第 {deadline.game_day} 天 '
               f'{deadline.minute_of_day // 60:02d}:{deadline.minute_of_day % 60:02d}）之前确认；到点即关闭。</p>'
               if (deadline := timed_plans.get(outcome.deadline_timed_plot_id or "")) is not None else '')
            + ('<p>须关联一条在场真人调查员亲自提交的声明。</p>' if outcome.requires_player_declaration else '')
            + ('<p>全队共同决定：每名真人调查员须亲自声明，由 Keeper 逐人核对同意后一起裁定。'
               '缺席、未同意或尚未提交都不能当作同意。</p>' if outcome.requires_all_player_declarations else '')
            + ('<p>现场小组结果：本地点在场的每名真人调查员须亲自声明。异地调查员的行动独立处理；'
               '这一段结果只发给现场小组。</p>' if outcome.requires_scene_player_declarations else '')
            + (f'<p>个人结局组：{escape(outcome.personal_ending_group)}。每位调查员独立确认，不改变全队结局。</p>'
               if outcome.personal_ending_group else '')
            + (f'<p>可核实的异地回报人：{escape(npc_names[outcome.reporter_npc_id])}</p>'
               if outcome.reporter_npc_id is not None else '')
            + '</article>'
            for beat, outcome in outcomes) + '</section>')
    searches = {p.plan_id: p.title for p in scenario.npc_investigation_plans}
    shadow = unconditional_first_choice(scenario.conclusions)
    warning = (f'<p class="callout warn">「{escape(shadow.title)}」没有前提，顺位靠后的结局将无法成为首选。'
               '若是兜底结局，建议排到最后或留空顺位。</p>' if shadow else '')
    pieces.append('<section class="surface"><h3>结局与后续</h3>' + warning + ''.join(
        f'<article class="list-card"><h4>{escape(ending.title)}</h4><p>{escape(ending.public_epilogue)}</p>'
        + (f'<p>推荐顺位：{ending.recommendation_priority} · 仅在满足条件时参考</p>'
           if ending.recommendation_priority else '')
        + ''.join(f'<p>个人后日谈草稿 · 仅声明「{escape(outcome_titles[key])}」的本人：{escape(text)}</p>'
                  for key, text in ending.afterword_by_beat_id.items())
        + f'<p>必要线索：{escape("、".join(next(clue.title for clue in scenario.clues if clue.clue_id == ref) for ref in ending.required_discovered_clue_ids) or "无硬性前提")}</p>'
        + (f'<p>必要固定事件（须由 Keeper 发布）：{escape("、".join(timed_titles[ref] for ref in ending.required_narrated_timed_plot_ids))}</p>'
           if ending.required_narrated_timed_plot_ids else '')
        + (f'<p>必要重大结果（须由 Keeper 确认）：{escape("、".join(outcome_titles[ref] for ref in ending.required_completed_beat_ids))}</p>'
           if ending.required_completed_beat_ids else '')
        + (f'<p>分队须同次揭晓：{escape(" ＋ ".join(outcome_titles[ref] for ref in ending.simultaneous_beat_ids))}。'
           f'至少 {len(ending.simultaneous_beat_ids)} 名真人分守不同地点，分别裁定不算同步。</p>'
           if ending.simultaneous_beat_ids else '')
        + (f'<p>多线结局 · 确认「{escape(outcome_titles[ending.joint_fronts.scene_beat_id])}」时，同伴须同时在岗：</p><ul>'
           + ''.join(f'<li>{escape(searches[key])} · {"达标" if result == "met" else "未达标"}</li>'
                     for key, result in ending.joint_fronts.searches.items()) + '</ul>'
           if ending.joint_fronts else '')
        + ('<p>另需完成下列任意一条路径；每条内的结果都须确认：</p><ol>' + ''.join(
            '<li>' + escape(" ＋ ".join(outcome_titles[ref] for ref in route)) + '</li>'
            for route in ending.alternative_keeper_outcome_routes
        ) + '</ol>' if ending.alternative_keeper_outcome_routes else '')
        + (f'<p>以下任一结果经 Keeper 确认后，即排除此结局：{escape("、".join(outcome_titles[ref] for ref in ending.excluded_keeper_outcome_ids))}</p>'
           if ending.excluded_keeper_outcome_ids else '')
        + f'<p>后续：{escape(ending.public_follow_up_hook or "无")}</p>'
        + ''.join(f'<p>仅 Keeper：{escape(note)}</p>' for note in ending.keeper_notes) + '</article>' for ending in scenario.conclusions) + '</section>')
    return '<div class="card-list">' + ''.join(pieces) + '</div>'


def render_editor(
    values: dict[str, str], cards: list[dict[str, Any]], *, preview: ScenarioScaffold | None = None,
    error: str = "", status: int = 200, follow_up_source: SessionState | None = None, notice: str = "",
    expanded_row: tuple[str, int] | None = None, show_sample: bool = False,
) -> HTMLResponse:
    prefix = (f'/app/sessions/{quote(follow_up_source.session_id, safe="")}/keeper/follow-up/scenario'
              if follow_up_source is not None else "/app/scenarios")
    era_value = values.get("suggested_campaign_era", "")
    suggested_rule = values.get("suggested_investigation_rule", "")
    rule_hint = (f'<p class="helper">剧本建议的调查检定：{investigation_rule_label(InvestigationRule(suggested_rule))}'
                 '建议不会替主持人更改本团约定。</p>' if suggested_rule in InvestigationRule else '')
    suggested_era = CampaignEra(era_value) if era_value in CampaignEra else None
    suggested_label = CAMPAIGN_ERA_LABELS[suggested_era] if suggested_era is not None else None
    def field(name: str, label: str, *, large: bool = False, limit: int = 1200) -> str:
        value = escape(values.get(name, ""), quote=True)
        if name.endswith("_insert_study_difficulty"):
            choices = (("", "无需检定"), ("regular", "常规"), ("hard", "困难"), ("extreme", "极难"))
            options = "".join(f'<option value="{key}"{" selected" if key == value else ""}>{text}</option>'
                              for key, text in choices)
            return f'<label>{label}<select name="{name}">{options}</select></label>'
        control = (f'<textarea name="{name}" rows="3" maxlength="{limit}">{value}</textarea>' if large
                   else f'<input name="{name}" value="{value}" maxlength="{limit}" />')
        return f'<label>{label}{control}</label>'

    groups = []
    order_fields = []
    def safe_row_keys(kind: str) -> list[int]:
        try:
            return editor_row_keys(kind, values)
        except ValueError:
            return editor_row_keys(kind, {**values, f"{kind}_order": ""})

    for kind, fields in ROW_FIELDS.items():
        label = {"scene": "场景", "clue": "线索", "npc": "NPC", "ending": "结局", "schedule": "NPC 日程",
                 "timed": "固定事件", "search": "NPC 查访方案", "result": "重大结果", "track": "个人计量",
                 "shared": "全桌计量", "tie": "开场关系"}[kind]
        rows = []
        numbers = safe_row_keys(kind)
        order_fields.append(f'<input type="hidden" name="{kind}_order" value="{",".join(map(str, numbers))}" />')
        for number in numbers:
            controls = ([render_schedule_fields(values, number, scene_keys=safe_row_keys("scene"), npc_keys=safe_row_keys("npc"))]
                        if kind == "schedule" else [])
            if kind == "timed":
                controls.append(render_timed_plot_fields(values, number, scene_keys=safe_row_keys("scene"),
                                                         track_keys=safe_row_keys("track"), shared_keys=safe_row_keys("shared")))
            if kind == "search":
                controls.append(render_npc_investigation_fields(values, number, npc_keys=safe_row_keys("npc"),
                    scene_keys=safe_row_keys("scene"), clue_keys=safe_row_keys("clue"), search_keys=numbers))
            for item in (() if kind in {"schedule", "timed", "search"} else fields):
                if item in NPC_COMBAT_FIELDS or item in INSERT_FIELDS:
                    continue
                name = f"{kind}_{number}_{item}"
                if kind == "tie":
                    if item == "repeatable":
                        checked = " checked" if values.get(name) == "true" else ""
                        controls.append(f'<label class="checkbox-row"><input type="checkbox" name="{name}" value="true"{checked} />'
                                        '可多人选择 · 每人都会收到相同的来意和已知情况，个人计量分别记录</label>')
                    elif item in {"track_key", "initial"}:
                        title = "个人计量编号（可空）" if item == "track_key" else "本人的起始值（可空）"
                        controls.append(field(name, title, limit=1 if item == "track_key" else 3))
                    else:
                        copy, limit = {
                            "title": ("关系名称，如「失约的旧友」", 80),
                            "motivation": ("为何而来（交给本人）", 400),
                            "prior_knowledge": ("本人事先知道的事（可空）", 600),
                            "keeper_note": ("仅主持人：后续如何回应（可空）", 600),
                        }[item]
                        controls.append(field(name, copy, large=item != "title", limit=limit))
                    continue
                if kind in {"track", "shared"}:
                    if item == "public":
                        checked = " checked" if values.get(name) == "true" else ""
                        controls.append(f'<label class="checkbox-row"><input type="checkbox" name="{name}" value="true"{checked} />'
                                        '从开局起向全桌公开名称与数值（默认仅 Keeper 可见）</label>')
                    elif item in {"maximum", "initial"}:
                        value_label = "全桌共用初始值" if kind == "shared" and item == "initial" else LABELS[item]
                        controls.append(f'<label>{value_label}<input type="number" name="{name}" '
                                        f'min="{int(item == "maximum")}" max="{MAX_INVESTIGATOR_TRACK_VALUE}" '
                                        f'value="{escape(values.get(name, ""), quote=True)}" /></label>')
                    else:
                        notes = item == "keeper_note"
                        title_label = "全桌计量名称" if kind == "shared" else "调查员可见名称"
                        controls.append(field(name, "仅 Keeper：计量提示" if notes else title_label,
                                              large=notes, limit=600 if notes else 60))
                elif kind == "result" and item == "scene":
                    options = {"": "选择已填写的场景", **{
                        str(key): values[f"scene_{key}_title"] for key in safe_row_keys("scene")
                        if values.get(f"scene_{key}_title", "").strip()
                    }}
                    selected = values.get(name, "")
                    if selected not in options:
                        options[selected] = "该场景尚未填写"
                    controls.append(f'<label>{LABELS[item]}<select name="{name}">' + ''.join(
                        f'<option value="{escape(key, quote=True)}" {"selected" if selected == key else ""}>{escape(title)}</option>'
                        for key, title in options.items()) + '</select></label>')
                elif kind == "result" and item == "keeper_note":
                    controls.append(field(name, "仅 Keeper：看到什么实际结果才可以确认", large=True, limit=600))
                elif kind == "result" and item == "reporter_npc":
                    reporters = {"": "仅现场见证（默认）", **{
                        str(key): values[f"npc_{key}_name"] for key in safe_row_keys("npc")
                        if values.get(f"npc_{key}_name", "").strip()
                    }}
                    selected = values.get(name, "")
                    if selected not in reporters:
                        reporters[selected] = "该 NPC 尚未填写"
                    controls.append(f'<label>可从现场回报的 NPC（可选）<select name="{name}">' + ''.join(
                        f'<option value="{escape(key, quote=True)}" {"selected" if selected == key else ""}>{escape(title)}</option>'
                        for key, title in reporters.items()) + '</select></label>'
                        + '<p class="helper">只允许指定 NPC 在结果发生地时回报。Keeper 必须另行核对实际回报及接收者。</p>')
                elif kind == "result" and item == "deadline_timed_event":
                    controls.append(field(name, LABELS[item], limit=len(str(ROW_LIMITS["timed"])))
                                    + '<p class="helper"><a href="#authoring-timed">查看固定事件编号</a>。'
                                    '按本局游戏时钟，到该时刻即不能确认；事件未发布或被跳过也不会延长。'
                                    '若错过这条路，请准备一个不同结果或结局。</p>')
                elif kind == "result" and item == "required_clues":
                    controls.append(field(name, "确认前的必要证据（选填核心线索编号）", limit=256)
                                    + '<p class="helper"><a href="#authoring-clue">查看线索编号</a>。例如 1,2。'
                                    '每条证据都须已核实，并由这次参与确认的调查员掌握；单人声明或异地回报由本人核对。'
                                    '另一组只私下知道、Keeper 未揭示，或只有模糊方向时，均不计。</p>')
                elif kind == "scene" and item == "moments":
                    if name not in values:
                        controls.append(f'<button class="button-button secondary" type="submit" name="add_row" '
                                        f'value="moments-{number}" formaction="{prefix}/expand#moments-{number}" '
                                        'formnovalidate>添加随时间变化的现场描写</button>')
                    else:
                        controls.append(f'<details id="moments-{number}" open><summary>现场变化（可选）</summary>'
                                        + field(name, "本案第几日｜起始时刻｜现场描写", large=True, limit=MAX_MOMENT_LINES)
                                        + f'<p class="helper">按时间顺序每行一段，最多 {MAX_SCENE_MOMENTS} 段，每段 {MAX_MOMENT_TEXT} 字以内。'
                                        '例如：1｜17:20｜退潮后，桥墩露出一道白线。<br>'
                                        '到点后由守秘人确认，仅发给选中的在场者。不自动触发事件；切勿把必要线索只写在这里。'
                                        '留空取消。</p></details>')
                elif kind == "scene" and item == "known_at_start":
                    checked = " checked" if values.get(name) == "true" else ""
                    controls.append(f'<label class="checkbox-row"><input type="checkbox" name="{name}" value="true"{checked} />'
                                    '开场就让全桌知道这个地点</label>'
                                    '<p class="helper">仅适用于「起初可前往」的场景。全桌可从「已知地点」看到标题和描述，'
                                    '请勿写未公开的真相。不会移动角色、公开线索或介绍 NPC；默认仅开场地点已知。</p>')
                elif kind == "result" and item == "requires_player_declaration":
                    checked = " checked" if values.get(name) == "true" else ""
                    controls.append(f'<label class="checkbox-row"><input type="checkbox" name="{name}" value="true"{checked} />'
                                    '这个结果须由真人玩家亲自声明</label>'
                                    '<p class="helper">用于告别、离队等个人决定。确认时须关联一条在场玩家的待裁定声明；不能用 NPC 回报替代。</p>')
                elif kind == "result" and item == "requires_all_player_declarations":
                    checked = " checked" if values.get(name) == "true" else ""
                    controls.append(f'<label class="checkbox-row"><input type="checkbox" name="{name}" value="true"{checked} />'
                                    '这个结果须全队真人玩家一致决定</label>'
                                    '<p class="helper">例如全队乘船撤离。每名真人调查员都须到场并亲自声明；请逐人核对实际同意。'
                                    '与单人声明、个人结局或 NPC 回报互斥。缺席不视为同意。</p>')
                elif kind == "result" and item == "requires_scene_player_declarations":
                    checked = " checked" if values.get(name) == "true" else ""
                    controls.append(f'<label class="checkbox-row"><input type="checkbox" name="{name}" value="true"{checked} />'
                                    '这个结果须现场小组逐人声明</label>'
                                    '<p class="helper">用于分头行动。只核对这个地点在场的真人调查员，须至少一名，'
                                    '不替未到场的人决定，也不要求另一组赶来。结果只发给现场小组；不能与上面的选项或 NPC 回报并用。</p>')
                elif kind == "result" and item == "personal_ending_group":
                    controls.append(field(name, "个人结局组（可选）", limit=MAX_PERSONAL_ENDING_GROUP)
                                    + '<p class="helper">例如把「告别」和「同行」都填为「潮边抉择」，并勾选玩家亲自声明。'
                                    '每位调查员在同组选一个分支，叙事只发给本人。留空则仍是全桌结果。</p>')
                elif item in {"primary_scene", "alternate_scene", "outcome", "entry_policy", "initial_scene", "core_clue_flag"}:
                    options = (SCENE_ENTRY_LABELS | {"clues": "按线索条件开放"} if item == "entry_policy" else
                               {"resolved": "解决", "partial": "部分解决", "failed": "失败", "abandoned": "主动放弃"}
                               if item == "outcome" else {str(index): f"场景 {index}" +
                                   (f" · {values[f'scene_{index}_title']}" if values.get(f'scene_{index}_title') else "")
                                   for index in range(1, ROW_LIMITS["scene"] + 1)})
                    if item == "core_clue_flag":
                        options = {"true": "核心线索 · 推进调查所必需", "false": "普通线索 · 可选补充"}
                    elif item == "alternate_scene":
                        options = {"": "无备用路径（仅普通线索可选）", **options}
                    if item == "initial_scene":
                        options = {"": "开团后由 Keeper 安排", **{
                            str(index): f"场景 {index}" + (f" · {values[f'scene_{index}_title']}" if values.get(f'scene_{index}_title') else "")
                            for index in range(1, ROW_LIMITS["scene"] + 1)}}
                    default = "true" if item == "core_clue_flag" else "" if item == "initial_scene" else "keeper" if item == "entry_policy" else "resolved" if item == "outcome" else ("1" if item == "primary_scene" else "2")
                    controls.append(f'<label>{LABELS[item]}<select name="{name}">' + ''.join(
                        f'<option value="{option}" {"selected" if values.get(name, default) == option else ""}>{escape(text)}</option>' for option, text in options.items()) + '</select></label>')
                elif item == "recommendation_priority":
                    controls.append(field(name, LABELS[item], limit=len(str(ROW_LIMITS["ending"])))
                                    + f'<p class="helper">1 至 {ROW_LIMITS["ending"]}，数字越小越优先，不能重复。'
                                    '只推荐已满足条件的结局；留空仍可手选。不会自动结案。</p>')
                elif item == "personal_afterwords":
                    controls.append(field(name, LABELS[item], large=True, limit=MAX_AFTERWORDS_TEXT)
                                    + '<p class="helper">例：2｜次日，你收到那封迟来的回信。'
                                    '编号指向<a href="#authoring-result">单人或现场小组声明结果</a>。'
                                    '只给本次结局中亲自声明且已获裁定的人提供草稿，不作为结案条件。'
                                    f'每条最多 {MAX_AFTERWORD_LENGTH} 字，共 {MAX_ENDING_AFTERWORDS} 条。守秘人选用后才发送。</p>')
                elif item == "simultaneous_outcomes":
                    controls.append(field(name, LABELS[item], limit=MAX_OUTCOME_REFERENCES_TEXT)
                                    + '<p class="helper">如 1,3：选 2–4 个不同地点的<a href="#authoring-result">现场小组结果</a>。'
                                    '各组逐人声明后，守秘人须一次揭晓。自动计入必要结果，无需重复填写。'
                                    '请给单人或错过同步的队伍另写结局。</p>')
                elif item == "joint_outcome":
                    controls.append(field(name, LABELS[item], limit=len(str(ROW_LIMITS["result"])))
                                    + '<p class="helper">填一项<a href="#authoring-result">现场小组逐人声明的重大结果</a>。'
                                    '确认它时，下列同伴须在异地同时查访，不能事后补派。留空则不启用。</p>')
                elif item in {"joint_successes", "joint_failures"}:
                    controls.append(field(name, LABELS[item], limit=MAX_OUTCOME_REFERENCES_TEXT)
                                    + ('<p class="helper">填写<a href="#authoring-search">查访编号</a>，多个用逗号分隔。'
                                       '每线一人一地。未达标须实际检定，未出发或取消不算；请另备退路。</p>'
                                       if item == "joint_failures" else ''))
                elif item == "required_timed_events":
                    controls.append(field(name, LABELS[item], limit=MAX_TIMED_EVENT_REFERENCES_TEXT)
                                    + '<p class="helper"><a href="#authoring-timed">查看固定事件编号</a>。'
                                    '全部列出的事件须经 Keeper 发布；仅到点或跳过均不计。'
                                    '如事件可能不发生，可另写不要求它的结局。</p>')
                elif item == "additional_sources":
                    controls.append(field(name, LABELS[item], large=True, limit=MAX_ADDITIONAL_CLUE_SOURCES_TEXT)
                                    + f'<p class="helper">最多 {MAX_ADDITIONAL_CLUE_SOURCES} 条，每行写「场景编号｜方法」，例如「3｜询问夜班管理员」。'
                                    '可以在同一地点用不同办法。各来源取得的是同一条线索，不会自动交给其他调查员。</p>')
                elif item == "revisit_scene":
                    prefix_key = f"clue_{number}_"
                    if name not in values and prefix_key + "revisit_prompt" not in values:
                        controls.append(f'<button class="button-button secondary" type="submit" name="add_row" '
                                        f'value="revisit-{number}" formaction="{prefix}/expand#revisit-{number}" '
                                        'formnovalidate>添加现场复核点</button>')
                        continue
                    controls.append(f'<details id="revisit-{number}" open><summary>允许回现场核实（可选）</summary>'
                                    + field(name, LABELS[item], limit=2)
                                    + field(prefix_key + "revisit_prompt", LABELS["revisit_prompt"], limit=240)
                                    + '<p class="helper">例如：风停时，玻璃背面还会起雾吗？只写玩家可读的问题。'
                                    '完整获知线索且知道该地点后才能看到，允许反复核实。无需纸质资料，不算新的获取途径。两项清空即可取消。</p></details>')
                elif item == "revisit_prompt":
                    continue
                elif item == "player_handout":
                    controls.append(field(name, LABELS[item], large=True, limit=MAX_CLUE_HANDOUT_LENGTH)
                                    + '<p class="helper">可写信件、证物抄本或目前可告诉玩家的真相。'
                                    '只填适合完整获知这条线索的人阅读的内容，不写主持秘密。部分提示不会交付。</p>')
                    clue_prefix = f"clue_{number}_"
                    last = _last_edition(values, number)
                    watching = " open" if last > 2 or values.get(clue_prefix + "insert_observation_scene") else ""
                    opened = watching or (" open" if any(values.get(clue_prefix + k) for k in INSERT_FIELDS) else "")
                    extra = "".join(
                        field(clue_prefix + k, LABELS[k], large=k.endswith("_text"), limit=limit)
                        for k, limit in OBSERVATION_FIELDS.items()
                        if k == "insert_observation_scene" or any(k.startswith(f"insert_v{n}_") for n in range(3, last + 1))
                    )
                    if last + 1 in EXTRA_EDITIONS:
                        extra += (f'<button class="button-button secondary" type="submit" name="add_row" '
                                  f'value="edition-{number}" formaction="{prefix}/expand#observe-{number}" '
                                  f'formnovalidate>增加第 {last + 1} 版</button>')
                    controls.append(f'<details class="list-card"{opened}><summary>另加一张需单独交付的附页</summary>'
                                    '<p>例如日记夹层。先发正文，之后由守秘人核实行动并逐人交付。'
                                    '不要把附页秘密提前写入线索描述或正文。</p>'
                                    '<p>需要翻译时，把玩家能看见的原件写在上方，译文写在附页。'
                                    '填写语种和自读门槛后，另给译者或查阅地点与耗时。语种可见，译者和地点不会自动公开。</p>'
                                    + "".join(field(clue_prefix + k, LABELS[k], large=k.endswith("_text"), limit=limit)
                                              for k, limit in INSERT_FIELDS.items() if k not in OBSERVATION_FIELDS)
                                    + '<p class="helper">如需本人掷骰，请同时选择难度并填写补查时间。未达标也可换途径。</p>'
                                    '<p class="helper">不换版则换版日期、时刻与新版内容都留空。换版按交付时的游戏时间，'
                                    '到点起只发新版；已经收到的人仍保留原件。</p>'
                                    f'<details id="observe-{number}" class="list-card"{watching}><summary>允许回到现场复查</summary>'
                                    '<p>适合值班表、公告牌等会变化的资料。填写地点后，原文与换版内容分别是第一、第二版。'
                                    '每到新版，守秘人可再给实际看过的人一份记录，旧版仍可对照。错过的不补发。</p>'
                                    '<p>仅限非译文附页。只需两版时只填地点；后续各版按先后连续填写。地点留空则仍为每人一次。</p>'
                                    + extra + '</details></details>')
                elif item == "required_outcomes":
                    controls.append(field(name, LABELS[item], limit=MAX_OUTCOME_REFERENCES_TEXT)
                                    + '<p class="helper"><a href="#authoring-result">查看重大结果编号</a>。'
                                    '知道做法、骰出成功或时间到了，都不能代替 Keeper 确认实际结果。</p>')
                elif item == "alternative_clue_routes":
                    controls.append(field(name, LABELS[item], limit=MAX_SCENE_CLUE_ROUTES_TEXT)
                                    + '<p class="helper">仅用于按线索开放。2,3；4 表示核实 2 与 3，或只核实 4。'
                                    '可写 2–4 条路线，每条均须满足上面的共同必要线索。只获得下一步方向不算核实。</p>')
                elif item == "alternative_outcome_routes":
                    controls.append(field(name, LABELS[item], limit=MAX_ENDING_OUTCOME_ROUTES_TEXT)
                                    + '<p class="helper">例如 2,3；4 表示确认 2 和 3，或者单独确认 4。'
                                    '可写 2–4 条路径。每条都需另满足上面的共同线索、固定事件和重大结果。</p>')
                elif item == "excluded_outcomes":
                    controls.append(field(name, LABELS[item], limit=MAX_OUTCOME_REFERENCES_TEXT)
                                    + '<p class="helper"><a href="#authoring-result">查看重大结果编号</a>。'
                                    '任一项实际发生并由 Keeper 确认，就不能按常规采用此结局，即使其他条件齐全。'
                                    '可为该选择另写一个结局；系统不会替玩家选择。</p>')
                else:
                    limit = {"name": 80, "title": 120, "role": 200, "objective": 400,
                             "primary_method": 400, "alternate_method": 400, "motive": 600, "boundary": 600,
                             "fail_forward": 600, "follow_up": 600, "keeper_notes": 1200, "required_clues": 256, "initial_attitude": 120}.get(item, 1200)
                    if kind == "scene" and item == "keeper_notes":
                        limit = 2000
                    controls.append(field(name, LABELS[item], large=item not in {"name", "title", "role", "required_clues"}, limit=limit))
            opened = number in numbers[:(2 if kind == "scene" else 1)] or expanded_row == (kind, number)
            title = values.get(f'{kind}_{number}_{"name" if kind == "npc" else "title"}', "").strip()
            caption = f"{label} {number}" + (f" · {title}" if title else "（未使用可留空）")
            profile_html = render_npc_profile_editor(values, number) if kind == "npc" else ""
            rows.append(f'<details class="list-card" id="authoring-{kind}-{number}" {"open" if opened else ""}><summary>{escape(caption)}</summary><div class="form-grid">{"".join(controls)}</div>{profile_html}</details>')
        next_key = next((key for key in range(1, ROW_LIMITS[kind] + 1) if key not in numbers), None)
        add = (f'<button class="button-button secondary" type="submit" name="add_row" value="{kind}" '
               f'formaction="{prefix}/expand#authoring-{kind}-{next_key}" formnovalidate>增加{label}</button>'
               if next_key is not None else '<p>已达到此类条目上限，可另写连续团下一场。</p>')
        outline = ''.join(f'<a href="#authoring-{kind}-{number}">{label} {number} · '
                          + escape(values.get(f'{kind}_{number}_{"name" if kind == "npc" else "title"}', "").strip() or "待填写")
                          + '</a> ' for number in numbers)
        groups.append(f'<section class="form-stack" id="authoring-{kind}"><h2>{label}</h2>'
                      f'<p>已展开 {len(numbers)} 项，最多 {ROW_LIMITS[kind]} 项。编号保持不变，可折叠已写内容。</p>'
                      f'<nav class="pill-row" aria-label="{label}条目目录">{outline}</nav>{"".join(rows)}{add}</section>')
    profiles = _playtest_investigator_profiles()
    default_profiles = _default_playtest_investigator_profile_ids()
    setup_values = _normalize_playtest_setup_form_values(values)
    party = []
    for index in range(1, 5):
        profile_name = f"investigator_{index}_profile"
        card_name = f"investigator_{index}_source_id"
        party.append(f'<article class="list-card"><h3>调查员 {index}</h3>'
                     + field(f"investigator_{index}_name", "姓名（使用导入卡可空）", limit=80)
                     + f'<label>快速人物定位<select name="{profile_name}">' + ''.join(
                         f'<option value="{profile["profile_id"]}" {"selected" if values.get(profile_name, default_profiles[index - 1]) == profile["profile_id"] else ""}>{escape(profile["label"])}</option>' for profile in profiles) + '</select></label>'
                     + f'<label>已创建或导入的人物卡<select name="{card_name}"><option value="">使用快速人物卡</option>' + ''.join(
                         f'<option value="{escape(card["source_id"], quote=True)}" {"selected" if values.get(card_name) == card["source_id"] else ""}>{escape(card["investigator_name"])}</option>' for card in cards) + '</select></label>'
                     + f'<label>初始幸运<input type="number" name="investigator_{index}_luck" min="0" max="99" value="{escape(values.get(f"investigator_{index}_luck", "50"), quote=True)}" /></label>'
                     + _render_starting_inventory_input(index, setup_values)
                     + _render_starting_weapon_input(index, setup_values) + '</article>')
    campaign_values = ({"campaign_era": suggested_era.value, **values} if suggested_era is not None else values)
    era_hint = (f'<p class="helper">剧本建议时代：{escape(suggested_label)}。'
                '请核对下方实际开团时代；剧本没有替你选择财务参考表，也没有替你确认。</p>'
                if suggested_label else '')
    party_html = ('<h2 id="authoring-party" tabindex="-1">主持人与队伍</h2>' + field("keeper_name", "主持人姓名", limit=80)
                  + field("playtest_group", "团名 / 分组（可空）", limit=80)
                  + era_hint + rule_hint + render_campaign_settings_form(campaign_values) + ''.join(party)
                  + _render_starting_inventory_confirmation(setup_values))
    request_identity = f'<input type="hidden" name="start_request_id" value="{escape(values.get("start_request_id", ""), quote=True)}" />'
    confirmation = '我已审阅本剧本的公开内容、隐藏真相、NPC 动机、私有日程和预备查访、核心线索备用路径，确认用此剧本创建独立的新团。'
    submit_label = "确认剧本并创建新团"
    context = ""
    if follow_up_source is not None:
        prefix = f'/app/sessions/{quote(follow_up_source.session_id, safe="")}/keeper/follow-up/scenario'
        request_identity = f'<input type="hidden" name="expected_state_version" value="{escape(values.get("expected_state_version", str(follow_up_source.state_version)), quote=True)}" />'
        settings = follow_up_source.campaign_settings
        inherited_label = CAMPAIGN_ERA_LABELS[settings.era] if settings is not None else "前案未记录"
        era_hint = (
            f'<p class="helper">沿用前案时代：{escape(inherited_label)}。剧本建议时代：{escape(suggested_label)}。'
            + ('两者不一致或前案未记录时代。请先核对场景、职业、装备和知识背景；导入不会改变前案的时代或财务。'
               if settings is None or settings.era != suggested_era else '续场不会改变前案的时代或财务。')
            + '</p>' if suggested_label else ''
        )
        party_html = ('<h2 id="authoring-party" tabindex="-1">沿用队伍与人物卡</h2>'
                      '<p>人物当前资源、成长后技能、物品与各自私密案件记忆沿用原团；不会重建人物卡或替玩家行动。</p>'
                      + f'<p>沿用前案的调查检定约定：{investigation_rule_label(follow_up_source.investigation_rule)}</p>'
                      + era_hint + rule_hint
                      + render_follow_up_roster(follow_up_source, imported_cards=cards, form_values=values)
                      + render_follow_up_time_notice(follow_up_source)
                      + '<label class="checkbox-line"><input type="checkbox" name="carryover_confirmed" value="true" '
                      + ('checked' if values.get("carryover_confirmed") == "true" else '')
                      + ' />我已核对人物当前状态、成长、队伍名单及已确认的游戏时间与恢复进度，确认携带至下一场。</label>'
                      + '<p>前案已设置时钟时，沿用已确认的时刻与未结算休养进度；不会自动经过时间或恢复资源，新角色不享有入团前的休养时间。</p>')
        confirmation = '我已审阅此原创后续案件的公开内容、隐藏真相、NPC 动机、私有日程和预备查访、核心线索备用路径，确认创建连续团下一场。'
        submit_label = "确认原创剧本并创建下一场"
        context = (f'<section class="surface"><h2>为《{escape(follow_up_source.scenario.title)}》编写后续案件</h2>'
                   '<p>预览和导入都不保存、不创建场次。最终确认后才创建计划中的下一场，仍须 Keeper 明确开始。原场次保持不变，调查员须使用新场次加入码。</p>'
                   f'<a class="button-link ghost" href="/app/sessions/{quote(follow_up_source.session_id, safe="")}/keeper#keeper-follow-up-session">返回原场主持台</a></section>')
    party_instruction = ('先预览主持手册，再核对沿用人物与队伍并确认下一场；无需写代码或调用本地模型。'
                         if follow_up_source is not None else
                         '先预览主持手册，再填写 1–4 名调查员并确认开团；无需写代码或调用本地模型。')
    preview_intro = ''
    if preview is not None:
        next_step = '核对沿用队伍与下一场' if follow_up_source is not None else '前往填写主持人与队伍'
        preview_intro = ('<section class="surface" aria-labelledby="authoring-preview-title">'
                         '<h2 id="authoring-preview-title">主持手册预览已生成</h2>'
                         '<p>尚未创建场次。请先核对下方手册；如需修改，返回剧本内容。核对完毕后，再补齐队伍资料并确认开团。</p>'
                         '<nav class="pill-row" aria-label="预览后的操作">'
                         '<a class="button-link secondary" href="#authoring-details">返回剧本内容</a>'
                         f'<a class="button-link secondary" href="#authoring-party">{next_step}</a></nav></section>')
    sample_html = (
        '<section class="surface" aria-labelledby="authored-example-title">'
        '<h2 id="authored-example-title">从完整样例开始</h2>'
        '<p>《最后一班空车》：1987 年，一座城市即将停掉最后一条电车线路。适合 1–4 名调查员分头查证。</p>'
        '<a class="button-link secondary" href="/app/scenarios/examples/last-empty-car">打开《最后一班空车》主持预览</a>'
        '<p>《缺席的雨量》：1926 年，山上的天气电报提前写完一场还没下的雨。可以分头查记录和接应，也可一路同行。</p>'
        '<a class="button-link secondary" href="/app/scenarios/examples/missing-rainfall">打开《缺席的雨量》主持预览</a>'
        '<a class="button-link secondary" href="/app/scenarios/examples/three-minute-tide">打开《逆流三分钟》多线协同短案</a>'
        '<p>《同一声晚安》：停机半年的绸厂织出一条求助的围巾。分守两门，约好打铃；也可独自查清代签的秘密。</p>'
        '<a class="button-link secondary" href="/app/scenarios/examples/last-goodnight">打开《同一声晚安》分队短案</a>'
        '<p class="helper">仅 Keeper。打开后可修改并另存，也可核对队伍后开团；打开不会保存草稿或创建游戏。</p></section>'
        if show_sample else ""
    )
    body = ('<header class="page-head"><h1>编写自己的原创剧本</h1><p>填写公开开场、至少两个场景、核心与普通线索、NPC 与结局。'
            + party_instruction + '</p></header>'
            + context
            + (f'<section class="surface" role="status"><p>{escape(notice)}</p></section>' if notice else '')
            + (f'<section class="detail-error" role="alert"><h2>尚未创建游戏</h2><p>{escape(error)}</p></section>' if error else '')
            + sample_html
            + '<section class="surface" aria-labelledby="authoring-import-title">'
            + '<h2 id="authoring-import-title">从本地文件导入剧本</h2>'
            + '<p>选择已导出的剧本（.json）或私有剧本草稿（.cocdraft）。只载入剧本内容，不会导入队伍、角色秘密或旧团进度；导入后仍需审阅并确认开团。</p>'
            + f'<form class="form-stack" method="post" action="{prefix}/import" enctype="multipart/form-data">'
            + '<label>本地剧本文件<input type="file" name="scenario_file" accept=".json,.cocdraft,application/json" required /></label>'
            + '<p class="helper">正在编辑其他剧本？请先保存草稿。成功导入后，表单会显示新导入的内容。</p>'
            + '<button class="button-button secondary" type="submit">导入并预览</button></form></section>'
            + preview_intro
            + (render_run_sheet(preview) if preview else '')
            + '<section class="surface"><h2 id="authoring-details" tabindex="-1">剧本内容</h2><nav class="pill-row" aria-label="编写分区">'
            + ''.join(f'<a class="button-link secondary" href="#authoring-{kind}">{label}</a>' for kind, label in
                      (("scene", "场景"), ("clue", "线索"), ("npc", "NPC"), ("schedule", "NPC 日程"), ("timed", "固定事件"),
                       ("search", "NPC 查访方案"), ("result", "重大结果"), ("track", "个人计量"),
                       ("shared", "全桌计量"), ("tie", "开场关系"), ("ending", "结局"), ("party", "队伍与开团")))
            + f'</nav><form class="form-stack" action="{prefix}/preview" method="post">'
            + request_identity
            + f'<input type="hidden" name="workcopy_id" value="{escape(values.get("workcopy_id", uuid4().hex), quote=True)}" />'
            + f'<input type="hidden" name="workcopy_revision" value="{escape(values.get("workcopy_revision", "0"), quote=True)}" />'
            + '<section class="list-card"><h3>随时保存，稍后继续写</h3>'
            + '<p>不必先填完整。草稿只保存在本机当前浏览器的私有草稿库，不会创建游戏、调用 AI 或改变团务状态；队伍、角色加入码与开团确认不保存。</p>'
            + f'<button type="submit" class="button-button secondary" formaction="{prefix}/workcopies/save" formnovalidate>保存未完成剧本</button> '
            + f'<button type="submit" class="button-button secondary" formaction="{prefix}/workcopies/copy" formnovalidate>另存为新草稿</button> '
            + f'<a class="button-link ghost" href="/app/scenarios/workcopies{("?session_id=" + quote(follow_up_source.session_id, safe="")) if follow_up_source is not None else ""}">我的私有剧本草稿</a>'
            + '<p class="helper">隐藏真相也会保存在草稿中。请勿把草稿备份发给玩家；更换浏览器或电脑前，可在草稿库下载备份，再从编写台导入。</p></section>'
            + ''.join(order_fields)
            + field("title", "剧本标题", limit=120) + field("hook", "可公开的开场委托", large=True)
            + '<label>剧本建议时代（可选）<select name="suggested_campaign_era"><option value="">不指定</option>'
            + ''.join(f'<option value="{era.value}"{" selected" if era == suggested_era else ""}>{escape(label)}</option>'
                      for era, label in CAMPAIGN_ERA_LABELS.items())
            + '</select></label><p class="helper">建议随剧本和私有草稿保存。导入或重新打开时可预填新团时代；实际时代须在开团时核对。</p>'
            + '<label>剧本建议的调查检定（可选）<select name="suggested_investigation_rule"><option value="">不指定</option>'
            + ''.join(f'<option value="{rule.value}"{" selected" if rule == suggested_rule else ""}>{label}</option>'
                      for rule, label in ((InvestigationRule.STANDARD, "标准"), (InvestigationRule.WIDE, WIDE_LABEL)))
            + '</select></label><p class="helper">只保存建议。新团若要改变标准判定，请在「主持人与队伍」中另行确认；续场沿用前案。</p>'
            + '<label>同伴轻伤后休息两小时（可选）<select name="suggested_companion_rest"><option value="">不指定</option>'
            + rest_rule_options(values.get("suggested_companion_rest", ""))
            + '</select></label><p class="helper">只保存模组建议。开始后在主持台「NPC 与对话」确认，调查中的同伴大失败才会提示裁定。</p>'
            + '<label>第 1 日开场时刻（可选）<input type="time" name="suggested_opening_time" step="60" value="'
            + escape(values.get("suggested_opening_time", ""), quote=True) + '" /></label>'
            + '<label>第 1 日开场日期（可选）<input type="date" name="suggested_opening_date" value="'
            + escape(values.get("suggested_opening_date", ""), quote=True) + '" /></label>'
            + '<p class="helper">只预填新团的时钟表单。Keeper 仍须核对并确认；续案不会覆盖前案时间。</p>'
            + field("keeper_truth", "仅 Keeper：隐藏真相与主持方向", large=True, limit=4000)
            + field("travel_estimates_text", "路程参考（可选，仅 Keeper）", large=True, limit=MAX_TRAVEL_ESTIMATES_TEXT)
            + '<p class="helper">每行填写「出发地编号,目的地编号,分钟数」，例如 1,2,25。反方向要另填。未填写时不猜测；预计耗时不代表可以前往。</p>'
            + '<p>按需点击“增加场景 / 线索 / NPC / 结局”，不必填写所有空位。增加条目只保留当前表单，不会自动保存；离开前请保存未完成剧本。剧本内容与草稿备份最多 256 KiB。</p>'
            + '<p>核心线索至少要有两条位于不同场景的获取路径，可另外填写补充来源。线索不会自动交给玩家；失败时按手册提供替代方向和代价，由 Keeper 审阅后揭示。</p>'
            + '<p>普通线索是可选补充，可只填写主要获取场景与方法，并把备用场景和方法同时留空。普通线索不能作为场景或结局的必要条件；发现它不会自动推进核心调查节点。</p>'
            + '<p>场景的必要线索填写下方线索序号，例如 1,2（全部取得）。仅模糊方向不满足此条件；请给关键线索保留已可达的备用取证地点，避免互相锁死。</p>'
            + '<p>NPC 日程可选。第 1 日以本案首次确认或继承的游戏日为起点；同一人物须从初始驻留地点依次前往下一站，不能同一时刻分身。设置时钟只载入计划，到点仍需 Keeper 单独执行，不会自动移动或介绍人物。</p>'
            + '<p>固定事件可选，使用相同的本案起始日。到点只提醒；场景事件只发给在场调查员，全桌消息需在此明确选定。若条件改变，Keeper 可提前跳过；不要把核心线索唯一的获取方式放在限时事件上。</p>'
            + '<p>NPC 查访方案可选。每条只预备一次可选查访，不能代替核心线索的备用路径。开团后仍需实际到场和 Keeper 确认登记。</p>'
            + '<p>个人计量可选，例如「潮引」。每位调查员独立计数，只能看见自己的数值；由 Keeper 核对后调整，不自动掷骰、扣除资源或决定结局。</p>'
            + '<p>开场关系可选，默认每份限一人。若几位玩家可以有相同的背景（例如同校旧友），可勾选「可多人选择」。有不同秘密时请分开写。开局时商定人选；可指定个人计量起始值，不会发放正式线索。</p>'
            + ''.join(groups)
            + '<button class="button-button secondary" type="submit" formnovalidate>预览 / 更新主持手册（不保存、不调用 AI）</button>'
            + f'<button class="button-button secondary" type="submit" formaction="{prefix}/export" formnovalidate>下载可开团剧本</button>'
            + '<p class="helper">下载会核对当前剧本，不必先创建会话。文件含 Keeper 隐藏真相，只可私下交给主持人；不包含队伍、角色码或团务进度。未写完请保存私有草稿。</p>'
            + party_html
            + '<label class="checkbox-line"><input type="checkbox" name="authoring_confirmed" value="true" />'
            + confirmation + '</label>'
            + f'<button class="button-button" type="submit" formaction="{prefix}/create">{submit_label}</button></form></section>')
    return shell(body, status=status)


def error_copy(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        names = {"title": "剧本标题", "hook": "公开开场", "keeper_truth": "隐藏真相", "scenes": "场景", "clues": "线索",
                 "suggested_campaign_era": "剧本建议时代", "suggested_opening_time": "剧本建议开场时刻",
                 "suggested_investigation_rule": "剧本建议的调查检定",
                 "suggested_companion_rest": "同伴轻伤后休息",
                 "suggested_opening_date": "剧本建议开场日期",
                 "travel_estimates": "路程参考",
                 "investigator_tracks": "个人计量", "shared_tracks": "全桌计量", "case_ties": "开场关系",
                 "npcs": "NPC", "endings": "结局", "npc_schedule": "NPC 日程", "timed_plot": "固定事件", "npc_investigation_plans": "NPC 查访方案"}
        lines = []
        for error in exc.errors(include_input=False)[:6]:
            location = " / ".join(str(part + 1) if isinstance(part, int) else
                                  (names.get(part, part) if index == 0 else LABELS.get(part, part))
                                  for index, part in enumerate(error["loc"]))
            kind = error["type"]
            context = error.get("ctx") or {}
            message = {
                "missing": "请补填此项。", "string_too_short": "内容不能为空。",
                "string_too_long": f'内容过长，最多 {context.get("max_length", "规定")} 字。',
                "too_short": f'至少填写 {context.get("min_length", "规定数量")} 项。',
                "too_long": f'最多填写 {context.get("max_length", "规定数量")} 项。',
                "int_parsing": "请填写有效的整数。", "literal_error": "请选择支持的类型或使用受支持的剧本版本。",
                "enum": "请选择受支持的值。",
                "greater_than_equal": f'数值不得小于 {context.get("ge", "规定下限")}。',
                "less_than_equal": f'数值不得大于 {context.get("le", "规定上限")}。',
                "string_pattern_mismatch": "格式不受支持，请核对伤害表达式或标识。",
            }.get(kind, error["msg"].removeprefix("Value error, "))
            if error["loc"] == ("suggested_opening_time",):
                message = "请填写 24 小时时刻，如 20:30，或留空。"
            if error["loc"][:1] == ("npc_investigation_plans",) and error["loc"][-1] == "time":
                message = "请填写 24 小时时刻，如 20:30。跨午夜时请同时调整本案日数。"
            if error["loc"] == ("suggested_opening_date",):
                message = "请填写实际存在的公历日期，如 1983-08-26，或留空。"
            message = {
                "NPC firearm loaded ammo cannot exceed magazine capacity": "初始装填弹药不能超过容量。",
                "NPC full-auto skill name and value must be reviewed together": "全自动技能名称与数值必须一起核对。",
            }.get(message, message)
            lines.append(f"{location}：{message}")
        return "请核对填写内容：" + "；".join(lines)
    if isinstance(exc, ConflictError):
        return "此开团请求已经创建了不同内容的游戏，请重新打开编写页面后再创建。"
    if isinstance(exc, ValueError) and exc.args and isinstance(exc.args[0], dict):
        return str(exc.args[0].get("message", "请核对表单。"))
    return str(exc)


@router.get("/app/scenarios/new", response_class=HTMLResponse)
def new_scenario(request: Request, knowledge: KnowledgeService = Depends(get_knowledge_service)) -> Response:
    return ensure_writer_cookie(request, render_editor({"start_request_id": uuid4().hex},
                                _list_playtest_imported_character_options(knowledge), show_sample=True))


def read_last_empty_car() -> ScenarioAuthoringDraft:
    resource = files("coc_runner").joinpath("scenarios", "last-empty-car.json")
    return ScenarioAuthoringDraft.model_validate_json(resource.read_bytes())


def read_missing_rainfall() -> ScenarioAuthoringDraft:
    resource = files("coc_runner").joinpath("scenarios", "missing-rainfall.json")
    return ScenarioAuthoringDraft.model_validate_json(resource.read_bytes())


def read_three_minute_tide() -> ScenarioAuthoringDraft:
    resource = files("coc_runner").joinpath("scenarios", "three-minute-tide.json")
    return ScenarioAuthoringDraft.model_validate_json(resource.read_bytes())


def read_last_goodnight() -> ScenarioAuthoringDraft:
    resource = files("coc_runner").joinpath("scenarios", "last-goodnight.json")
    return ScenarioAuthoringDraft.model_validate_json(resource.read_bytes())


def _preview_bundled_example(
    request: Request, knowledge: KnowledgeService, read_draft: Callable[[], ScenarioAuthoringDraft],
) -> Response:
    start_request_id = uuid4().hex
    try:
        draft = read_draft()
        preview = draft.compile(start_request_id)
    except (OSError, ValueError):
        return shell('<section class="surface"><h1>暂时无法打开样例</h1>'
                     '<p>当前安装的剧本样例缺失或无法读取，尚未创建游戏。</p>'
                     '<a href="/app/scenarios/new">返回原创剧本编写台</a></section>', status=503)
    return ensure_writer_cookie(request, render_editor(
        {"start_request_id": start_request_id, **draft_form_values(draft)},
        _list_playtest_imported_character_options(knowledge), preview=preview,
        notice="已打开可编辑的样例。尚未保存或开团；请先阅读主持手册，再确认实际队伍和时代。",
    ))


@router.get("/app/scenarios/examples/last-empty-car", response_class=HTMLResponse)
def preview_last_empty_car(request: Request, knowledge: KnowledgeService = Depends(get_knowledge_service)) -> Response:
    return _preview_bundled_example(request, knowledge, read_last_empty_car)


@router.get("/app/scenarios/examples/missing-rainfall", response_class=HTMLResponse)
def preview_missing_rainfall(request: Request, knowledge: KnowledgeService = Depends(get_knowledge_service)) -> Response:
    return _preview_bundled_example(request, knowledge, read_missing_rainfall)


@router.get("/app/scenarios/examples/three-minute-tide", response_class=HTMLResponse)
def preview_three_minute_tide(request: Request, knowledge: KnowledgeService = Depends(get_knowledge_service)) -> Response:
    return _preview_bundled_example(request, knowledge, read_three_minute_tide)


@router.get("/app/scenarios/examples/last-goodnight", response_class=HTMLResponse)
def preview_last_goodnight(request: Request, knowledge: KnowledgeService = Depends(get_knowledge_service)) -> Response:
    return _preview_bundled_example(request, knowledge, read_last_goodnight)


@router.post("/app/scenarios/preview", response_class=HTMLResponse)
async def preview_scenario(request: Request, knowledge: KnowledgeService = Depends(get_knowledge_service)) -> HTMLResponse:
    values: dict[str, str] = {}
    cards = _list_playtest_imported_character_options(knowledge)
    try:
        values = await read_authoring_form(request)
        scenario = parse_draft(values).compile(values.get("start_request_id", ""))
        return render_editor(values, cards, preview=scenario)
    except (ValidationError, ValueError) as exc:
        return render_editor(values, cards, error=error_copy(exc), status=400)


@router.post("/app/scenarios/expand", response_class=HTMLResponse)
async def expand_scenario(request: Request, knowledge: KnowledgeService = Depends(get_knowledge_service)) -> HTMLResponse:
    values: dict[str, str] = {}
    cards = _list_playtest_imported_character_options(knowledge)
    try:
        values = await read_authoring_form(request, editing=True)
        expanded = append_editor_row(values)
        return render_editor(values, cards, expanded_row=expanded,
                             notice="已增加空白条目，已有内容与编号保持不变。尚未保存；离开前请保存未完成剧本。")
    except ValueError as exc:
        return render_editor(values, cards, error=error_copy(exc), status=400)


@router.post("/app/scenarios/create")
async def create_scenario_session(
    request: Request, service: SessionService = Depends(get_session_service),
    knowledge: KnowledgeService = Depends(get_knowledge_service),
) -> Response:
    values: dict[str, str] = {}
    try:
        values = await read_authoring_form(request)
        if values.get("authoring_confirmed") != "true":
            raise ValueError("请先核对剧本并明确勾选人工审阅确认，再创建新团。")
        draft = parse_draft(values)
        scenario = draft.compile(values.get("start_request_id", ""))
        if draft.suggested_campaign_era is not None and "campaign_settings_version" not in values:
            raise ValueError("剧本的时代仅供参考；请在开团表单选择实际时代与财务参考表，并由 Keeper 确认。")
        start = _build_playtest_setup_request(_normalize_playtest_setup_form_values(values), scenario=scenario)
        start, protected = prepare_session_role_start(request=request, service=service, start_request=start)
        result = service.start_session(start)
        page = RedirectResponse(f"/app/sessions/{result.session_id}/keeper", status_code=303, headers=NO_STORE)
        return set_session_role_cookie(page, access=request.app.state.session_role_access, session_id=result.session_id,
                                       request=request, role="keeper", secure=request.url.scheme == "https") if protected else page
    except (ValidationError, ValueError, ConflictError, LookupError) as exc:
        return render_editor(values, _list_playtest_imported_character_options(knowledge), error=error_copy(exc),
                             status=409 if isinstance(exc, ConflictError) else 400)


async def read_imported_scenario(request: Request) -> ScenarioAuthoringDraft | ScenarioWorkCopy:
    upload = await read_single_multipart_file(
        request, field_name="scenario_file", max_file_bytes=MAX_CONTENT_BYTES,
        allowed_content_types=frozenset({"application/json", "application/octet-stream", "text/plain"}),
        error_code_prefix="scenario_import", error_scope="scenario_import", file_label="原创剧本文件（最多 256 KiB）",
    )

    def unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        if len({key for key, _ in pairs}) != len(pairs):
            raise ValueError("原创剧本文件含重复字段，未导入任何游戏。")
        return dict(pairs)

    try:
        payload = json.loads(upload.content.decode("utf-8-sig"), object_pairs_hook=unique_object)
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ValueError("请选择有效的 UTF-8 原创剧本 JSON 文件。") from exc
    if isinstance(payload, dict) and payload.get("format") == "coc-scenario-workcopy/v1":
        return ScenarioWorkCopy.model_validate(payload)
    if not isinstance(payload, dict) or payload.get("format") != "coc-original-scenario/v1":
        raise ValueError("此文件不是支持的原创剧本版本，未导入任何游戏。")
    return ScenarioAuthoringDraft.model_validate(payload)


@router.post("/app/scenarios/import", response_class=HTMLResponse)
async def import_scenario(request: Request, knowledge: KnowledgeService = Depends(get_knowledge_service)) -> HTMLResponse:
    values = {"start_request_id": uuid4().hex}
    try:
        draft = await read_imported_scenario(request)
        if isinstance(draft, ScenarioWorkCopy):
            values.update(draft.fields)
            return ensure_writer_cookie(request, render_editor(values, _list_playtest_imported_character_options(knowledge),
                notice="未完成草稿已载入，尚未保存到本机草稿库。可继续补写、保存，再预览并审阅开团。"))
        values.update(draft_form_values(draft))
        return ensure_writer_cookie(request, render_editor(values, _list_playtest_imported_character_options(knowledge), preview=draft.compile(values["start_request_id"])))
    except (ValidationError, ValueError) as exc:
        return render_editor(values, [], error=error_copy(exc), status=400)


def download_authored_scenario(draft: ScenarioAuthoringDraft) -> Response:
    # Validate the same scaffold the destination editor will preview, without allocating a session.
    draft.compile("0" * 32)
    return Response(content=draft.portable_json(), media_type="application/json", headers={
        **NO_STORE, "Content-Disposition": 'attachment; filename="original-scenario.json"',
        "X-Content-Type-Options": "nosniff",
    })


@router.post("/app/scenarios/export")
async def export_scenario_editor(request: Request, knowledge: KnowledgeService = Depends(get_knowledge_service)) -> Response:
    values = {"start_request_id": uuid4().hex}
    try:
        values.update(await read_authoring_form(request))
        return download_authored_scenario(parse_draft(values))
    except (ValidationError, ValueError) as exc:
        return render_editor(values, _list_playtest_imported_character_options(knowledge), error=error_copy(exc), status=400)


def load_scenario(service: SessionService, session_id: str) -> ScenarioScaffold:
    session = service.repository.get(session_id)
    if session is None:
        raise LookupError("找不到该团。")
    return session.scenario


@router.get("/app/sessions/{session_id}/keeper/module", response_class=HTMLResponse)
def module_run_sheet(session_id: str, service: SessionService = Depends(get_session_service)) -> HTMLResponse:
    try:
        scenario = load_scenario(service, session_id)
        prefix = f'/app/sessions/{quote(session_id, safe="")}'
        actions = f'<p><a href="{prefix}/keeper">返回主持台</a></p>'
        if scenario.authoring_source is not None:
            actions += f'<p><a href="{prefix}/keeper/module/export">导出私有原创剧本</a> · <a href="{prefix}/keeper/module/copy">以此为底稿编写新团</a></p>'
        return shell(actions + render_run_sheet(scenario, session_id=session_id))
    except LookupError as exc:
        return shell(f'<p>{escape(str(exc))}</p>', status=404)


@router.get("/app/sessions/{session_id}/keeper/module/export")
def export_scenario(session_id: str, service: SessionService = Depends(get_session_service)) -> Response:
    try:
        draft = export_authored_draft(load_scenario(service, session_id))
        return download_authored_scenario(draft)
    except LookupError as exc:
        return shell(f'<p>{escape(str(exc))}</p>', status=404)
    except (ValidationError, ValueError) as exc:
        return shell(f'<p>{escape(error_copy(exc))}</p><p>如需完整保留本局，请在启动器中使用团备份。</p>', status=400)


@router.get("/app/sessions/{session_id}/keeper/module/copy", response_class=HTMLResponse)
def copy_scenario(
    session_id: str, request: Request, service: SessionService = Depends(get_session_service),
    knowledge: KnowledgeService = Depends(get_knowledge_service),
) -> HTMLResponse:
    try:
        draft = export_authored_draft(load_scenario(service, session_id))
        return ensure_writer_cookie(request, render_editor({**draft_form_values(draft), "start_request_id": uuid4().hex},
                             _list_playtest_imported_character_options(knowledge)))
    except (LookupError, ValueError) as exc:
        return shell(f'<p>{escape(str(exc))}</p>', status=404 if isinstance(exc, LookupError) else 400)
