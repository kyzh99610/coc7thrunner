"""The scenario editor's form: what it may contain, how it becomes a draft, and what to say when it cannot."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
import json
import re
from typing import Any
from urllib.parse import parse_qsl

from fastapi import Request
from pydantic import ValidationError

from coc_runner.api.web_clue_handouts import insert_fields, parse_insert
from coc_runner.api.web_problems import explain, field_message
from coc_runner.api.web_scenario_npc_profile import PROFILE_LABELS, npc_profile_form_values, parse_npc_profile_fields
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import ParticipantKind, SessionState
from coc_runner.domain.scenario_authoring import AuthoredClueSource, ScenarioAuthoringDraft, SceneMoment
from coc_runner.domain.scenario_authoring_limits import (
    EXTRA_EDITIONS, INSERT_FIELDS, MAX_ADDITIONAL_CLUE_SOURCES, MAX_ADDITIONAL_CLUE_SOURCES_TEXT, MAX_AFTERWORDS_TEXT,
    MAX_ENDING_OUTCOME_ROUTES_TEXT, MAX_MOMENT_TEXT, MAX_OUTCOME_REFERENCES_TEXT, MAX_SCENE_CLUE_ROUTES_TEXT,
    MAX_SCENE_MOMENTS, MAX_TIMED_EVENT_REFERENCES_TEXT,
)
from coc_runner.domain.scenario_workcopy import (
    NPC_COMBAT_FIELDS, ROW_FIELDS, ROW_LIMITS, TIMED_BRANCH_FIELDS, TIMED_SHARED_FIELDS,
)
from coc_runner.domain.travel_timing import MAX_TRAVEL_ESTIMATES, MAX_TRAVEL_ESTIMATES_TEXT


MAX_FORM_BYTES = 1024 * 1024
MAX_FORM_FIELDS = 128 + sum(len(fields) * ROW_LIMITS[kind] for kind, fields in ROW_FIELDS.items())
LABELS = {
    **PROFILE_LABELS,
    "title": "名字", "name": "名字", "role": "对外身份", "summary": "走进来时念给玩家听的描述", "objective": "玩家来这里要弄清什么",
    "keeper_notes": "只给主持人的提示", "keeper_note": "只给主持人的说明", "entry_policy": "什么时候能去",
    "text": "发现后告诉玩家的内容", "primary_scene": "在哪里能找到", "alternate_scene": "另一个能找到的地方",
    "primary_method": "怎么找到", "alternate_method": "在那里怎么找到", "additional_sources": "更多找到它的办法",
    "fail_forward": "掷骰失败时怎么办", "player_handout": "玩家能反复翻看的内容", "handout_insert": "另外发现的一页",
    "revisit_scene": "回哪里", "revisit_prompt": "提醒玩家的问题",
    "motive": "想要什么、知道什么", "boundary": "不会轻易承认的事", "tells": "有人问就肯说的话", "initial_scene": "一开始在哪里", "initial_attitude": "表面上的态度",
    "outcome": "算什么结果", "epilogue": "尾声", "follow_up": "下一场的引子", "recommendation_priority": "排第几",
    "personal_afterwords": "个人后日谈", "required_clues": "要拿到哪些线索", "required_outcomes": "要发生哪些重大结果",
    "required_timed_events": "要发生过的定时事件",
    "npc": "谁", "partner": "谁陪着", "scene": "在哪里", "target_scene": "去哪里", "expected_origin_scene": "从哪里出发",
    "game_day": "第几天", "hour": "几点", "minute": "几分", "assignment": "去做什么", "skill": "掷什么技能", "skill_value": "技能值",
    "duration_minutes": "要多少分钟", "reply_delay_minutes": "多久有回信", "midway_message": "路上捎回来的一句话",
    "earliest_start": "最早出发", "latest_start": "最晚出发", "approach": "他会主动来找玩家",
    "maximum": "最多到多少", "initial": "一开始是多少", "motivation": "为什么来", "prior_knowledge": "本人早就知道的事",
    "track_branch": "按个人计数的提示", "shared_branch": "按全桌计数的提示",
}
KIND_LABELS = {"scene": "场景", "clue": "线索", "npc": "人物", "ending": "结局", "schedule": "人物行程", "timed": "定时事件",
               "search": "托人查访", "result": "重大结果", "track": "个人计数", "shared": "全桌计数", "tie": "开场关系"}
# Which entries a field points at, and how: one number, a list, alternative lists, or lines that start with a number.
REFERENCES: dict[tuple[str, str], tuple[str, str]] = {
    ("scene", "required_clues"): ("clue", "list"), ("scene", "alternative_clue_routes"): ("clue", "routes"),
    ("clue", "primary_scene"): ("scene", "one"), ("clue", "alternate_scene"): ("scene", "one"),
    ("clue", "revisit_scene"): ("scene", "one"), ("clue", "additional_sources"): ("scene", "lines"),
    ("clue", "insert_requires_clue"): ("clue", "one"), ("clue", "insert_observation_scene"): ("scene", "one"),
    ("clue", "insert_study_scene"): ("scene", "one"), ("clue", "insert_interpreters"): ("npc", "list"),
    ("npc", "initial_scene"): ("scene", "one"),
    ("schedule", "npc"): ("npc", "one"), ("schedule", "expected_origin_scene"): ("scene", "one"),
    ("schedule", "target_scene"): ("scene", "one"),
    ("timed", "scene"): ("scene", "one"), ("timed", "additional_decision_scenes"): ("scene", "list"),
    ("timed", "track_key"): ("track", "one"), ("timed", "shared_track_key"): ("shared", "one"),
    ("search", "npc"): ("npc", "one"), ("search", "partner"): ("npc", "one"), ("search", "scene"): ("scene", "one"),
    ("search", "clue"): ("clue", "one"), ("search", "briefing_clue"): ("clue", "one"),
    ("search", "briefing_routes"): ("clue", "routes"), ("search", "previous_search"): ("search", "one"),
    ("result", "scene"): ("scene", "one"), ("result", "reporter_npc"): ("npc", "one"),
    ("result", "deadline_timed_event"): ("timed", "one"), ("result", "required_clues"): ("clue", "list"), ("result", "ruled_out_by"): ("result", "list"),
    ("ending", "required_clues"): ("clue", "list"), ("ending", "required_timed_events"): ("timed", "list"),
    ("ending", "required_outcomes"): ("result", "list"), ("ending", "alternative_outcome_routes"): ("result", "routes"),
    ("ending", "excluded_outcomes"): ("result", "list"), ("ending", "simultaneous_outcomes"): ("result", "list"),
    ("ending", "joint_outcome"): ("result", "one"), ("ending", "joint_successes"): ("search", "list"),
    ("ending", "joint_failures"): ("search", "list"), ("ending", "personal_afterwords"): ("result", "lines"),
    ("tie", "track_key"): ("track", "one"),
}
ROW_ATTRIBUTES = {"scene": "scenes", "clue": "clues", "npc": "npcs", "ending": "endings",
                  "schedule": "npc_schedule", "timed": "timed_plot", "search": "npc_investigation_plans",
                  "result": "keeper_outcomes", "track": "investigator_tracks", "shared": "shared_tracks",
                  "tie": "case_ties"}


def row_title(values: Mapping[str, str], kind: str, number: int) -> str:
    return values.get(f"{kind}_{number}_{'name' if kind == 'npc' else 'title'}", "").strip()


def parse_number_routes(value: str, *, label: str, limit: int) -> list[list[int]]:
    routes = value.replace("；", ";").replace("，", ",").replace("、", ",")
    if len(routes) > limit:
        raise ValueError(f"{label}太长了。")
    try:
        return [[int(part.strip()) for part in route.split(",")] for route in routes.split(";")] if routes.strip() else []
    except ValueError as exc:
        raise ValueError(f"{label}要写编号，例如 2,3；4。") from exc


def parse_additional_clue_sources(value: str, *, clue_number: int) -> list[dict[str, int | str]]:
    label = f"线索 {clue_number} 的“更多找到它的办法”"
    if len(value) > MAX_ADDITIONAL_CLUE_SOURCES_TEXT:
        raise ValueError(f"{label}太长了。")
    lines = [line.strip() for line in value.split("\n") if line.strip()]
    if len(lines) > MAX_ADDITIONAL_CLUE_SOURCES:
        raise ValueError(f"{label}最多 {MAX_ADDITIONAL_CLUE_SOURCES} 条。")
    entries: list[dict[str, int | str]] = []
    for line in lines:
        match = re.fullmatch(r"([0-9]{1,2})[ \t]*[|｜][ \t]*(.+)", line)
        if match is None:
            raise ValueError(f"{label}每行都要选地点、写办法。")
        scene, method = match.groups()
        entries.append({"scene": int(scene), "method": method})
    return entries


def parse_afterwords(value: str, number: int) -> list[dict[str, int | str]]:
    if len(value) > MAX_AFTERWORDS_TEXT:
        raise ValueError(f"结局 {number} 的个人后日谈太长了。")
    rows = []
    for line in value.split("\n"):
        if not line.strip():
            continue
        match = re.fullmatch(r"([0-9]{1,2})[ \t]*[|｜](.+)", line.strip())
        if not match:
            raise ValueError(f"结局 {number} 的个人后日谈，每行都要选一个决定、写一段话。")
        rows.append({"outcome": int(match[1]), "text": match[2].strip()})
    return rows


def parse_travel_estimates(value: str) -> list[dict[str, int]]:
    lines = [line for line in value.splitlines() if line.strip()]
    if len(value.replace("\r\n", "\n")) > MAX_TRAVEL_ESTIMATES_TEXT or len(lines) > MAX_TRAVEL_ESTIMATES:
        raise ValueError(f"路上要多久最多写 {MAX_TRAVEL_ESTIMATES} 段。")
    rows = []
    for number, line in enumerate(lines, 1):
        match = re.fullmatch(r"[ \t]*([0-9]{1,2})[ \t]*[,，][ \t]*([0-9]{1,2})[ \t]*[,，][ \t]*([0-9]{1,4})[ \t]*", line)
        if match is None:
            raise ValueError(f"路上要多久：第 {number} 行要选好出发地、目的地，写上分钟数。")
        origin, destination, minutes = map(int, match.groups())
        rows.append({"origin_scene": origin, "destination_scene": destination, "estimated_minutes": minutes})
    return rows


async def read_authoring_form(
    request: Request, *, follow_up_source: SessionState | None = None, editing: bool = False,
) -> dict[str, str]:
    if request.headers.get("content-type", "").split(";", 1)[0] != "application/x-www-form-urlencoded":
        raise ValueError("请在编写页面里提交。")
    chunks = bytearray()
    async for chunk in request.stream():
        chunks.extend(chunk)
        if len(chunks) > MAX_FORM_BYTES:
            raise ValueError("剧本太长了，请缩短一些再试。")
    try:
        pairs = parse_qsl(chunks.decode("utf-8"), keep_blank_values=True, max_num_fields=MAX_FORM_FIELDS, errors="strict")
    except (UnicodeError, ValueError) as exc:
        raise ValueError("剧本内容读不出来，请重新打开编写页面。") from exc
    if len({key for key, _ in pairs}) != len(pairs):
        raise ValueError("剧本内容有重复，请重新打开编写页面。")
    allowed = {"title", "hook", "keeper_truth", "suggested_campaign_era", "suggested_opening_time", "suggested_opening_date",
               "travel_estimates_text", "suggested_investigation_rule", "suggested_companion_rest",
               "workcopy_id", "workcopy_revision"}
    if editing:
        allowed.add("add_row")
    if follow_up_source is None:
        allowed.add("start_request_id")
    else:
        allowed.update({"expected_state_version", "carryover_confirmed", "roster_change_confirmed",
                        "replacement_inventory_confirmed", "replacement_count", "previous_browser_join_allowed"})
        allowed.update(f"{prefix}_{participant.actor_id}" for participant in follow_up_source.participants
                       if participant.kind == ParticipantKind.HUMAN for prefix in ("roster", "retirement_reason"))
        allowed.update(f"replacement_{index}_{field}" for index in range(1, 5)
                       for field in ("name", "profile", "source_id", "luck", "inventory", "weapon_profile"))
    allowed.update(f"{kind}_order" for kind in ROW_FIELDS)
    allowed.update(f"{kind}_{index}_{field}" for kind, fields in ROW_FIELDS.items()
                   for index in range(1, ROW_LIMITS[kind] + 1) for field in fields)
    if any(key not in allowed for key, _ in pairs):
        raise ValueError("剧本里有认不出的内容，请重新打开编写页面。")
    # Browsers submit textarea line breaks as CRLF, but count each as one character.
    return {key: value.replace("\r\n", "\n") for key, value in pairs}


def ordered_row_keys(kind: str, form: dict[str, str]) -> list[int]:
    try:
        keys = [int(part.strip()) for part in form.get(f"{kind}_order", "").split(",") if part.strip()]
    except ValueError as exc:
        raise ValueError("剧本条目的顺序读不出来，请重新打开草稿。") from exc
    if len(keys) > ROW_LIMITS[kind] or len(set(keys)) != len(keys) or any(not 1 <= key <= ROW_LIMITS[kind] for key in keys):
        raise ValueError("剧本条目的顺序读不出来，请重新打开草稿。")
    return keys


def editor_row_keys(kind: str, values: dict[str, str]) -> list[int]:
    """Keep stable row keys, including incomplete and explicitly added empty rows."""
    order = ordered_row_keys(kind, values)
    present = [key for key in range(1, ROW_LIMITS[kind] + 1)
               if any(f"{kind}_{key}_{field}" in values for field in ROW_FIELDS[kind])]
    numbers = [*order, *(key for key in present if key not in order)]
    minimum = {"scene": 2, "clue": 1, "npc": 1, "ending": 1}.get(kind, 0)
    for key in range(1, minimum + 1):
        if len(numbers) < minimum and key not in numbers:
            numbers.append(key)
    return numbers


def last_edition(values: Mapping[str, str], clue: int) -> int:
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
            raise ValueError(f"场景 {number} 随时间的变化第 {i} 行，要写第几天、几点和内容（最多 {MAX_MOMENT_TEXT} 字）。") from exc
    if len(moments) > MAX_SCENE_MOMENTS:
        raise ValueError(f"场景 {number} 随时间的变化最多 {MAX_SCENE_MOMENTS} 段。")
    return moments


def _without(value: str, number: int, shape: str) -> str:
    """The same reference text once entry ``number`` is gone."""
    gone = str(number)
    if shape == "one":
        return "" if value.strip() == gone else value
    if shape == "lines":
        return "\n".join(line for line in value.split("\n") if re.split(r"[|｜]", line, maxsplit=1)[0].strip() != gone)
    routes = [
        ",".join(part for part in re.split(r"[,，、]", route) if part.strip() and part.strip() != gone)
        for route in re.split(r"[;；]", value)
    ]
    return "；".join(route for route in routes if route)


def _drop_row(values: dict[str, str], kind: str, number: int) -> None:
    keep = [key for key in editor_row_keys(kind, values) if key != number]
    for field in ROW_FIELDS[kind]:
        values.pop(f"{kind}_{number}_{field}", None)
    values[f"{kind}_order"] = ",".join(map(str, keep))
    for (owner, field), (target, shape) in REFERENCES.items():
        if target != kind:
            continue
        for row in range(1, ROW_LIMITS[owner] + 1):
            name = f"{owner}_{row}_{field}"
            if values.get(name):
                values[name] = _without(values[name], number, shape)
    if kind == "scene":
        values["travel_estimates_text"] = "\n".join(
            line for line in values.get("travel_estimates_text", "").split("\n")
            if str(number) not in [part.strip() for part in re.split(r"[,，]", line)[:2]])


def edit_rows(values: dict[str, str]) -> tuple[tuple[str, int] | None, str]:
    """Add, drop or move one entry. Returns the entry to show and what to say."""
    step = values.pop("add_row", "")
    match = re.fullmatch(r"(?:(drop|first|edition)-)?([a-z]+)?-?([0-9]{1,3})?", step)
    change, kind, number = match.groups() if match else (None, None, None)
    if change == "edition" and number:
        new = last_edition(values, int(number)) + 1
        if int(number) not in editor_row_keys("clue", values) or new not in EXTRA_EDITIONS:
            raise ValueError("这条线索不能再加新版了。")
        values[f"clue_{number}_insert_v{new}_day"] = ""
        return ("clue", int(number)), ""
    if kind not in ROW_FIELDS:
        raise ValueError("不知道要加哪一项。请刷新页面再试。")
    numbers = editor_row_keys(kind, values)
    if change and number:
        if int(number) not in numbers:
            raise ValueError("这一条已经不在了。")
        if change == "drop":
            _drop_row(values, kind, int(number))
            return None, f"{KIND_LABELS[kind]} {number} 删掉了，提到它的地方也一起去掉了。"
        values[f"{kind}_order"] = ",".join(map(str, [int(number), *(key for key in numbers if key != int(number))]))
        return (kind, int(number)), "开场地点换好了。"
    spare = next((key for key in range(1, ROW_LIMITS[kind] + 1) if key not in numbers), None)
    if spare is None:
        raise ValueError(f"{KIND_LABELS[kind]}最多 {ROW_LIMITS[kind]} 个，已经加满了。")
    values[f"{kind}_order"] = ",".join(map(str, [*numbers, spare]))
    return (kind, spare), ""


def _one_route_is_required(row: dict[str, Any], required: str, routes: str) -> None:
    """"Any one of these" with a single choice is simply required."""
    if len(row[routes]) == 1:
        row[required] += [key for key in row[routes][0] if key not in row[required]]
        row[routes] = []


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
                    raise ValueError(f"开场关系 {number} 的选项读不出来，请重新勾。")
                row["repeatable"] = row["repeatable"] == "true"
                for field in ("track_key", "initial"):
                    if row[field] and not row[field].isdecimal():
                        raise ValueError(f"开场关系 {number} 从多少开始，要写数字。")
                    row[field] = int(row[field]) if row[field] else None
            if kind in {"track", "shared"}:
                if kind == "shared":
                    if row["public"] not in {"", "true"}:
                        raise ValueError(f"全桌计数 {number} 的选项读不出来，请重新勾。")
                    row["public"] = row["public"] == "true"
                try:
                    row["maximum"] = int(row["maximum"])
                    row["initial"] = int(row["initial"] or 0)
                except ValueError as exc:
                    label = "全桌计数" if kind == "shared" else "个人计数"
                    raise ValueError(f"{label} {number} 还没写最多到多少。") from exc
            if kind == "schedule":
                try:
                    for field in ("npc", "target_scene", "game_day", "hour", "minute"):
                        row[field] = int(row[field])
                    row["expected_origin_scene"] = int(row["expected_origin_scene"]) if row["expected_origin_scene"] else None
                except ValueError as exc:
                    raise ValueError(f"人物行程 {number} 还没选好人物、去的地方或时间。") from exc
            if kind == "timed":
                places = row["additional_decision_scenes"]
                parts = places.replace("，", ",").replace("、", ",").split(",") if places else []
                if len(places) > 160 or not all(part.strip().isdecimal() for part in parts):
                    raise ValueError(f"定时事件 {number} 的分头地点读不出来，请重新选。")
                row["additional_decision_scenes"] = [int(part) for part in parts]
                for attr, prefix, label in (("track_branch", "", "个人计数"), ("shared_branch", "shared_", "全桌计数")):
                    branch = {key: row.pop(prefix + key) for key in TIMED_BRANCH_FIELDS}
                    if not any(branch.values()):
                        continue
                    try:
                        for field in ("track_key", "threshold"):
                            branch[field] = int(branch[field])
                    except ValueError as exc:
                        raise ValueError(f"定时事件 {number} 要选好{label}，并写上达到多少。") from exc
                    row[attr] = branch
                for field in ("clock_checkpoint", "individual_narration"):
                    if row[field] not in {"", "true"}:
                        raise ValueError(f"定时事件 {number} 的选项读不出来，请重新勾。")
                    row[field] = row[field] == "true"
                try:
                    for field in ("game_day", "hour", "minute"):
                        row[field] = int(row[field])
                    row["scene"] = None if row["scene"] == "table" else int(row["scene"])
                except ValueError as exc:
                    raise ValueError(f"定时事件 {number} 还没选在哪里发生，或没写时间。") from exc
            if kind == "search":
                if row["partner"] and not row["partner"].isdecimal():
                    raise ValueError(f"托人查访 {number} 的“陪着去的人”读不出来，请重新选。")
                row["partner"] = int(row["partner"]) if row["partner"] else None
                if row["requires_witnessed_promise"] not in {"", "true"}:
                    raise ValueError(f"托人查访 {number} 的选项读不出来，请重新勾。")
                row["requires_witnessed_promise"] = row["requires_witnessed_promise"] == "true"
                row["midway_message"] = row["midway_message"] or None
                if row["briefing_clue"] and not row["briefing_clue"].isdecimal():
                    raise ValueError(f"托人查访 {number} 的“要给他看的线索”读不出来，请重新选。")
                row["briefing_clue"] = int(row["briefing_clue"]) if row["briefing_clue"] else None
                row["briefing_routes"] = parse_number_routes(
                    row["briefing_routes"], label=f"查访方案 {number} 的出示组合", limit=MAX_SCENE_CLUE_ROUTES_TEXT,
                )
                line = row.pop("approach_line")
                wait = row.pop("approach_wait_minutes")
                stance = row.pop("approach_personal_stance")
                kept = row.pop("approach_requires_kept_pledge")
                if kept not in {"", "true"}:
                    raise ValueError(f"托人查访 {number} 的选项读不出来，请重新勾。")
                if line or wait or stance or kept:
                    if not line or not wait.isdecimal() or len(wait) > 5 or int(wait) > 10080:
                        raise ValueError(f"托人查访 {number}：他要主动来找玩家，开口第一句和等多少分钟都要写。")
                    row["approach"] = {"line": line, "wait_minutes": int(wait), "personal_stance": stance or None,
                                       "requires_kept_pledge": kept == "true"}
                if row["previous_search"] and not row["previous_search"].isdecimal():
                    raise ValueError(f"托人查访 {number} 的“接在哪次后面”读不出来，请重新选。")
                row["previous_search"] = int(row["previous_search"]) if row["previous_search"] else None
                row["after_result"] = row["after_result"] or None
                for bound, label in (("earliest", "最早"), ("latest", "最晚")):
                    day, time = row.pop(f"{bound}_day"), row.pop(f"{bound}_time")
                    if day or time:
                        if not day.isdecimal() or len(day) > 4 or not time:
                            raise ValueError(f"托人查访 {number} 的{label}出发时间，第几天和几点要一起填。")
                        row[f"{bound}_start"] = {"day": int(day), "time": time}
                if row["reply_delay_minutes"] and not row["reply_delay_minutes"].isdecimal():
                    raise ValueError(f"托人查访 {number} 多少分钟才有回信，要写数字。")
                try:
                    row["reply_delay_minutes"] = int(row["reply_delay_minutes"] or 0)
                    for field in ("npc", "scene", "skill_value", "duration_minutes"):
                        row[field] = int(row[field])
                    row["clue"] = int(row["clue"]) if row["clue"] else None
                    row["dice_modifier"] = int(row["dice_modifier"] or 0)
                    row["difficulty"] = row["difficulty"] or "regular"
                except ValueError as exc:
                    raise ValueError(f"托人查访 {number} 还没选好谁去、去哪里，或没写技能值和要多少分钟。") from exc
            if kind == "result":
                for flag in ("anywhere", "requires_player_declaration", "requires_all_player_declarations", "requires_scene_player_declarations"):
                    if row[flag] not in {"", "true"}:
                        raise ValueError(f"重大结果 {number} 的选项读不出来，请重新勾。")
                    row[flag] = row[flag] == "true"
                try:
                    row["scene"] = int(row["scene"])
                    row["reporter_npc"] = int(row["reporter_npc"]) if row["reporter_npc"] else None
                except ValueError as exc:
                    raise ValueError(f"重大结果 {number} 还没选在哪里发生。") from exc
                deadline = row["deadline_timed_event"]
                if deadline and (not deadline.isascii() or not deadline.isdecimal()
                                 or len(deadline) > len(str(ROW_LIMITS["timed"]))):
                    raise ValueError(f"重大结果 {number} 的“赶在哪件事之前”读不出来，请重新选。")
                row["deadline_timed_event"] = int(deadline) if deadline else None
                others = row["ruled_out_by"].replace("，", ",").replace("、", ",")
                if len(others) > MAX_OUTCOME_REFERENCES_TEXT:
                    raise ValueError(f"重大结果 {number} 的“这些做成了就办不成”选得太多了。")
                try:
                    row["ruled_out_by"] = [int(part.strip()) for part in others.split(",") if part.strip()]
                except ValueError as exc:
                    raise ValueError(f"重大结果 {number} 的“这些做成了就办不成”读不出来，请重新选。") from exc
            if kind == "clue":
                row["handout_insert"] = parse_insert(row, number)
                site = row["revisit_scene"]
                if site and (not site.isascii() or not site.isdecimal() or len(site) > 2):
                    raise ValueError(f"线索 {number} 的“回哪里再查”读不出来，请重新选。")
                row["revisit_scene"] = int(site) if site else None
                if row["core_clue_flag"] not in {"", "true", "false"}:
                    raise ValueError(f"线索 {number} 的“有多重要”读不出来，请重新选。")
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
                            raise ValueError("选的线索太多了。")
                    row["required_clues"] = [int(part.strip()) for part in refs.split(",") if part.strip()]
                except ValueError as exc:
                    label = {"scene": "场景", "ending": "结局", "result": "重大结果"}[kind]
                    raise ValueError(f"{label} {number} 的“要拿到的线索”读不出来，请重新选。") from exc
            if kind == "scene":
                row["entry_policy"] = row["entry_policy"] or "keeper"
                row["alternative_clue_routes"] = parse_number_routes(
                    row["alternative_clue_routes"], label=f"场景 {number} 的“任意一组”线索",
                    limit=MAX_SCENE_CLUE_ROUTES_TEXT,
                )
                _one_route_is_required(row, "required_clues", "alternative_clue_routes")
                if row["known_at_start"] not in {"", "true"}:
                    raise ValueError(f"场景 {number} 的选项读不出来，请重新勾。")
                row["known_at_start"] = row["known_at_start"] == "true"
                row["moments"] = _parse_moments(row["moments"], number)
            if kind == "ending":
                row["outcome"] = row["outcome"] or "resolved"
                priority = row["recommendation_priority"]
                if priority and not re.fullmatch(r"[0-9]{1,2}", priority):
                    raise ValueError(f"结局 {number} 排第几，写 1 到 {ROW_LIMITS['ending']}，或者不写。")
                row["recommendation_priority"] = int(priority) if priority else None
                row["personal_afterwords"] = parse_afterwords(row["personal_afterwords"], number)
                if row["joint_outcome"] and not row["joint_outcome"].isdecimal():
                    raise ValueError(f"结局 {number} 的现场决定读不出来，请重新选。")
                row["joint_outcome"] = int(row["joint_outcome"]) if row["joint_outcome"] else None
                for item, label, limit in (
                    ("simultaneous_outcomes", "要同时揭晓的结果", MAX_OUTCOME_REFERENCES_TEXT),
                    ("joint_successes", "要查到的查访", MAX_OUTCOME_REFERENCES_TEXT),
                    ("joint_failures", "要没查到的查访", MAX_OUTCOME_REFERENCES_TEXT),
                    ("required_timed_events", "要发生过的定时事件", MAX_TIMED_EVENT_REFERENCES_TEXT),
                    ("required_outcomes", "要发生的重大结果", MAX_OUTCOME_REFERENCES_TEXT),
                    ("excluded_outcomes", "不能发生的结果", MAX_OUTCOME_REFERENCES_TEXT),
                ):
                    references = row[item]
                    if item == "simultaneous_outcomes" and references and not all(
                        part.strip().isdecimal() for part in references.replace("，", ",").replace("、", ",").split(",")
                    ):
                        raise ValueError(f"结局 {number} 的“同时揭晓的结果”读不出来，请重新选。")
                    if len(references) > limit:
                        raise ValueError(f"结局 {number} 的{label}太多了。")
                    try:
                        row[item] = [int(part.strip()) for part in
                            references.replace("，", ",").replace("、", ",").split(",") if part.strip()]
                    except ValueError as exc:
                        raise ValueError(f"结局 {number} 的{label}读不出来，请重新选。") from exc
                row["alternative_outcome_routes"] = parse_number_routes(
                    row["alternative_outcome_routes"], label=f"结局 {number} 的“任意一组”结果",
                    limit=MAX_ENDING_OUTCOME_ROUTES_TEXT,
                )
                _one_route_is_required(row, "required_outcomes", "alternative_outcome_routes")
            if kind == "npc":
                row = {field: value for field, value in row.items() if field not in NPC_COMBAT_FIELDS}
                row["combat_profile"] = profile
                try:
                    row["initial_scene"] = int(row["initial_scene"]) if row["initial_scene"] else None
                except ValueError as exc:
                    raise ValueError(f"人物 {number} 的“一开始在哪里”读不出来，请重新选。") from exc
            rows.append({"key": number, **row})
        order = ordered_row_keys(kind, form)
        rank = {key: index for index, key in enumerate(order)}
        rows.sort(key=lambda row: rank.get(row["key"], ROW_LIMITS[kind] + row["key"]))
        payload[ROW_ATTRIBUTES[kind]] = rows
    try:
        return ScenarioAuthoringDraft.model_validate(payload)
    except ValidationError as exc:
        # Pydantic counts filled entries from zero; remember which entry each one is.
        exc.add_note(json.dumps({attribute: [kind, *(row["key"] for row in payload[attribute])]
                                 for kind, attribute in ROW_ATTRIBUTES.items()}))
        raise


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
                    "anywhere", "requires_player_declaration", "requires_all_player_declarations", "requires_scene_player_declarations", "known_at_start",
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


@dataclass(frozen=True, slots=True)
class Problem:
    text: str
    anchor: str = ""


_STORY = {"title": "剧本名字", "hook": "开场委托", "keeper_truth": "真相", "suggested_campaign_era": "故事时代",
          "suggested_opening_time": "几点开场", "suggested_opening_date": "第 1 天是哪天",
          "suggested_investigation_rule": "大成功和大失败", "suggested_companion_rest": "同伴轻伤后休息",
          "travel_estimates": "路上要多久"}
_NAMED = re.compile("(" + "|".join([*KIND_LABELS.values(), "NPC", "查访"]) + r") ([0-9]{1,3})(?![0-9])")
_KIND_OF = {label: kind for kind, label in KIND_LABELS.items()} | {"NPC": "npc", "查访": "search"}


def _named_anchor(text: str) -> str:
    match = _NAMED.search(text)
    return f"authoring-{_KIND_OF[match[1]]}-{match[2]}" if match else ""


def _said(error: Mapping[str, Any]) -> str:
    place = error["loc"]
    if place == ("suggested_opening_time",) or (place[:1] == ("npc_investigation_plans",) and place[-1] == "time"):
        return "时间写成 20:30 这样。"
    if place == ("suggested_opening_date",):
        return "日期写成 1983-08-26 这样，而且要真有这一天。"
    return {
        "NPC firearm loaded ammo cannot exceed magazine capacity": "装填的子弹不能超过弹匣容量。",
        "NPC full-auto skill name and value must be reviewed together": "全自动的技能名称和技能值要一起填。",
    }.get(str(error["msg"]).removeprefix("Value error, ")) or field_message(error)


def problems(exc: Exception) -> list[Problem]:
    """Everything that stops this draft from being played, each with a link to where it is fixed."""
    if not isinstance(exc, ValidationError):
        if isinstance(exc, ConflictError):
            return [Problem("这个剧本已经开过团了，请重新打开编写页面。")]
        detail = explain(exc)
        text = str(detail.get("message") or "") if isinstance(detail, dict) else detail
        return [Problem(text, _named_anchor(text))]
    kinds: dict[str, list[Any]] = json.loads((getattr(exc, "__notes__", None) or ["{}"])[-1])
    found: list[Problem] = []
    for error in exc.errors(include_input=False):
        place, text = error["loc"], _said(error)
        attribute = str(place[0]) if place else ""
        if attribute in kinds:
            kind, *keys = kinds[attribute]
            if len(place) > 1 and isinstance(place[1], int) and place[1] < len(keys):
                field = LABELS.get(str(place[2]), "") if len(place) > 2 else ""
                name = f"{KIND_LABELS[kind]} {keys[place[1]]}"
                found.append(Problem(text if text.startswith(name) else f"{name}{f'的「{field}」' if field else ''}：{text}",
                                     f"authoring-{kind}-{keys[place[1]]}"))
            else:
                found.append(Problem(f"{KIND_LABELS[kind]}：{text}", f"authoring-{kind}"))
        elif attribute in _STORY:
            found.append(Problem(f"{_STORY[attribute]}：{text}", "authoring-details"))
        else:
            found.append(Problem(text, _named_anchor(text)))
    return list(dict.fromkeys(found))[:12]
