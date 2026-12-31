"""Turn whatever went wrong into one sentence a person at the table can act on."""
from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from pydantic import ValidationError

from coc_runner.application.session_messages import ZH_MESSAGES


STALE = "桌面刚刚变了，这次没有提交。看一眼最新情况，再交一次。"
UNFINISHED = "没有成功，也没有保存任何改动。请看一眼现在的情况再试。"
CHECK_FIELDS = "有内容没填、太长或格式不对，请检查。"

# Codes raised below the service, which has its own words for the rest.
_COPY = {
    "check_prompt_active_version_required": STALE,
    "check_prompt_already_pending": "这位调查员已经有一次检定在等着掷。",
    "check_prompt_pending": "这位调查员已经有一次检定在等着掷。",
    "check_prompt_competing_request": "这位调查员已经有别的检定在等着掷，先掷完或取消。",
    "check_prompt_draft_pending": "这条行动有一份草稿还没处理，先采用或退回。",
    "check_prompt_missing_or_closed": "这次检定已经掷过或取消了。",
    "check_prompt_parameters_locked": "要掷什么由主持人指定，这里不能改。",
    "check_prompt_score_changed": "这项技能的数值变了，请重新要求检定。",
    "check_prompt_session_not_active": "本局进行中才能要求检定。",
    "check_prompt_source_already_in_use": "这条行动已经要求过检定了。",
    "check_prompt_source_not_pending": "这条行动已经处理过了，请重新选。",
    "check_prompt_unknown_or_zero_score": "这位调查员没有这项技能，请换一项。",
    "clue_discovery_audience_expansion_unconfirmed": "这样会让原本不知情的人也看到结果。确定的话请勾选确认。",
    "clue_discovery_original_group_required": "这条行动没有同组的队友，请换一种公开方式。",
    "clue_discovery_recipients_invalid": "收到线索的人选得不对，请重新选。",
    "clue_share_scene_introduction_already_known": "对方已经知道这个地点了。",
    "clue_share_scene_introduction_confirmation_required": "要一起介绍地点，就选好地点并勾选确认；只分享线索就都不选。",
    "clue_share_scene_introduction_duplicate": "同一个地点选了两次。",
    "clue_share_scene_introduction_invalid": "这个地点不能一起介绍，请重新选。",
    "clue_share_scene_introduction_not_known": "分享的人自己也不知道这个地点，请重新选。",
    "clue_share_scene_introduction_request_requires_current_version": STALE,
    "clue_share_scene_introduction_requires_current_approval": STALE,
    "companion_choice_required": "请先选好由谁帮忙。",
    "companion_confirmation_required": "请选好由谁帮忙，填上技能值并勾选确认。",
    "companion_not_offered": "主持人没有提供这个选择。",
    "companion_relief_unavailable": "现在不能换同伴接手。",
    "companion_skill_only": "同伴只能帮技能检定。",
    "companion_unavailable": "这位同伴现在帮不上忙。",
    "condition_exists": "已经有这个状态了。",
    "condition_missing": "没有这个状态。",
    "status_exists": "已经有这个状态了。",
    "status_missing": "没有这个状态。",
    "destination_inventory_full": "对方带的东西太多，放不下了。",
    "destination_item_exists": "对方已经有同名的物品了，换个名字。",
    "destination_missing": "没有找到要给的人。",
    "destination_not_allowed": "这种操作不用选给谁。",
    "destination_required": "请选择给谁。",
    "draft_audience_expansion_required": "这样会让原本不知情的人看到结果。确定的话请勾选同意，否则退回重写。",
    "draft_audience_incompatible_sources": "这几条行动原本给不同的人看。请分开处理，或把「谁能看到」改成全桌。",
    "draft_audience_requires_sources": "请先勾选要处理的玩家行动。",
    "duplicate_form_field": CHECK_FIELDS,
    "session_delete_has_follow_up": "这一场后面还接着下一场，要先删掉后面那场。",
    "follow_up_session_already_exists": "这一场已经开过下一场了。",
    "follow_up_session_carryover_unconfirmed": "请先确认哪些内容带到下一场。",
    "follow_up_session_relation_is_ambiguous": "分不清这一场接着哪一场，没有创建。",
    "hp_above_max": "生命值不能高于上限。",
    "mp_above_max": "魔法值不能高于上限。",
    "san_above_max": "理智不能高于上限。",
    "inventory_full": "带的东西太多，放不下了。",
    "investigator_scene_already_there": "他已经在那里了。",
    "investigator_scene_gate_locked": "那个地点还没开放，请换一个或勾选破例。",
    "investigator_scene_invalid_selection": "请选择要移动的人和地点。",
    "investigator_scene_private_framing_required": "这是隐藏地点。请写下他看得到的地名和环境。",
    "investigator_scene_unknown_actor": "没有找到这位调查员。",
    "investigator_scene_unknown_scene": "没有这个地点，请重新选。",
    "item_ambiguous": "有几件同名的物品，分不清是哪一件。",
    "item_blank": "请写下物品名称。",
    "item_exists": "已经有同名的物品了。",
    "item_missing": "没有找到这件物品。",
    "item_too_long": "物品名称太长了。",
    "luck_spend_receipt_already_resolved": "这次检定已经花过幸运或孤注一掷了。",
    "pending_damage": "还有一次命中没有算伤害，先处理它。",
    "pending_san": "还有一次理智检定没掷，先掷完或取消。",
    "player_turn_actor_already_submitted": "你的行动已经交了，不用再交一次。",
    "player_turn_actor_not_human_investigator": "只能由这名调查员的玩家行动。",
    "player_turn_requires_active_session": "本局不在进行中。",
    "player_turn_rule_check_already_recorded": "这次行动已经掷过了。",
    "player_turn_rule_check_ambiguous_action": "有好几条行动在等结果，请先处理旧的。",
    "player_turn_rule_check_requires_action": "先写下这次的行动，再掷骰。",
    "player_turn_rule_check_waiting_for_keeper": "主持人正在写结果，不用再掷了。",
    "player_turn_stale_state": STALE,
    "player_turn_state_version_required": STALE,
    "relief_already_used": "这位同伴今天已经接手过一次了，请换人。",
    "relief_clock_required": "请先设好剧情时间。",
    "relief_confirmation_required": "请选好由谁接替，填上技能值并勾选确认。",
    "relief_distinct_required": "接手的人不能是刚才掷骰的同伴，请换一位。",
    "reserved_label": "这个状态由伤势或理智流程管理，不能在这里增删。",
    "rule_check_receipt_already_recorded": "这次行动已经掷过了。",
    "same_actor_transfer": "不能转交给同一个人。",
    "same_condition_operation": "不能同时加上又去掉同一个状态。",
    "same_status_operation": "不能同时加上又去掉同一个状态。",
    "san_aftermath_resolution_already_cleared": "这个状态已经结束了。",
    "scenario_resolution_missing": "本局还没有结局。",
    "wound_workflow_active": "他正处于重伤、昏迷或濒死，请到“伤势与理智”里处理。",
    "zero_hp_requires_wound_workflow": "生命降到 0 会触发重伤，请用“伤势与理智”里的受伤。",
}
# A saved table that contradicts itself. The exact clash helps a developer, not the people playing.
_INCONSISTENT = re.compile(
    r"(记录|来源|凭据|顺序|状态|经过|原话|副本|资料).{0,24}(不一致|不符|缺少|不完整|矛盾|一一对应|不能重复)"
    r"|缺少.{0,16}(记录|来源|裁定|声明|凭据)"
)
DAMAGED = "存档里有一处记录对不上，没有保存。请到启动器里检查或恢复存档。"
_CODE = re.compile(r"[a-z0-9]+(?:_[a-z0-9]+)+")


def explain_code(code: str) -> str:
    known = _COPY.get(code) or ZH_MESSAGES.get(code)
    if known and "{" not in known:
        return known
    return STALE if re.search(r"stale|state_conflict|version_required", code) else UNFINISHED


# What the forms call the things that can be left empty, too long or out of range.
_FIELDS = {
    "action_text": "行动", "adjustment": "数值", "alternate_paths": "别的找法", "arrival_note": "到的时候别人看到的",
    "arrival_words": "说的话", "assignment": "去做什么", "automatic_rounds": "打几发", "beat_outcome_override_reason": "怎么补救的",
    "calendar_date": "日期", "chase_action_point_cost": "行动点", "clue_id": "线索", "companion_value": "同伴的数值",
    "damage": "伤害", "damage_expression": "伤害", "deadline_minutes": "还剩多少分钟", "departure_note": "离开时别人看到的",
    "detail": "内容", "distance_feet": "距离", "duration_minutes": "要多久", "duration_rounds": "持续几回合",
    "elapsed_days": "休养了几天", "elapsed_hours": "过了几小时", "elapsed_minutes": "过了几分钟", "end_reason": "为什么结束",
    "escape_threshold": "拉开几格算逃掉", "fail_forward_text": "检定失败也会知道的", "failure_consequence": "失败会怎样",
    "failure_loss": "失败扣多少", "game_day": "第几天", "hit_points": "生命值", "hour": "几点", "injury_age_minutes": "受伤多久了",
    "interval": "隔多久", "interval_label": "这段幕间的名字", "item_name": "物品名称", "justification": "怎么冒险重试",
    "keeper_condition": "真实状况", "keeper_note": "备注", "label": "名称", "manifestation": "发作的样子", "max_rounds": "最多几轮",
    "message": "内容", "minute": "几分", "minutes": "多少分钟", "name": "名字", "narration": "描述", "narration_text": "结果",
    "no_check_reason": "为什么不用检定", "note": "备注", "objective_label": "目标", "objective_text": "目标", "obstacle_label": "眼前的障碍",
    "opponent_goal": "对手想做什么", "opponent_label": "对手用什么", "opponent_target_value": "对手的数值",
    "override_reason": "为什么破例", "planned_minutes": "要多久", "positions_to_move": "跑几格", "price_cents": "价格",
    "public_epilogue": "尾声", "public_note": "告诉玩家的话", "public_stage_goal": "现在要做到什么", "public_summary": "玩家看到的样子",
    "public_title": "地名", "quarry_dexterity": "对方的敏捷", "quarry_movement_rate": "对方的移动力", "reason": "原因",
    "reload": "装填", "result_narration": "结果", "risk_node_label": "眼前的障碍", "roll_total": "骰点", "share_note": "怎么分享",
    "skill": "技能", "skill_name": "技能", "skill_value": "技能值", "source_label": "看到了什么", "stance": "态度",
    "starting_lead": "一开始差几格", "success_loss": "成功扣多少", "summary": "第一眼看到的样子", "temporary_hours": "持续几小时",
    "text": "内容", "therapist_skill": "治疗者的精神分析", "title": "标题", "treatment_minutes": "治了多久", "value": "数值",
    "visibility_scope": "谁能看到", "weapon_id": "武器",
}
_PEOPLE = {"actor_ids", "target_actor_ids", "recipient_actor_ids", "pursuer_actor_ids", "witnesses", "listeners"}
_CHOOSE = {
    "actor_id": "请选是哪位调查员。", "target_actor_id": "请选对谁。", "recipient_actor_id": "请选告诉谁。", "npc_id": "请选一个人物。",
    "target_scene_id": "请选一个地点。", "scene_id": "请选一个地点。", "clue_id": "请选一条线索。", "skill_name": "请选一项技能。",
    "skill_names": "请选 2 到 4 项技能。", "destination_actor_id": "请选给谁。", "rounds_to_fire": "请写打几发。",
    "expected_state_version": STALE,
}


def _sentence(error: Mapping[str, Any]) -> str:
    """One problem of a whole form, naming the box it is in."""
    path = [part for part in error.get("loc") or () if isinstance(part, str)]
    name, kind = path[-1] if path else "", str(error["type"])
    empty = kind in {"missing", "string_too_short", "too_short", "literal_error", "enum", "string_type"}
    if name in _PEOPLE and empty:
        return "请先选人。"
    if empty and name in _CHOOSE:
        return _CHOOSE[name]
    said, label = field_message(error), _FIELDS.get(name, "")
    if kind == "value_error" or said == "内容不对。" and not label:
        return said if said != "内容不对。" else ""
    if said == "还没填。" and label:
        return f"请写下{label}。"
    return f"「{label}」{said}" if label else "有一格" + said


def field_message(error: Mapping[str, Any]) -> str:
    """What is wrong with one field, for a person who only sees the form."""
    context = error.get("ctx") or {}
    known = {
        "missing": "还没填。", "string_too_short": "还没填。", "literal_error": "请重新选。", "enum": "请重新选。",
        "string_too_long": f"太长了，最多 {context.get('max_length')} 字。",
        "too_short": f"至少要有 {context.get('min_length')} 个。", "too_long": f"最多 {context.get('max_length')} 个。",
        "int_parsing": "请填整数。", "int_type": "请填整数。",
        "greater_than_equal": f"不能小于 {context.get('ge')}。", "less_than_equal": f"不能大于 {context.get('le')}。",
        "string_pattern_mismatch": "格式不对。",
    }.get(str(error["type"]))
    if known:
        return known
    text = str(context.get("error") or error["msg"]).removeprefix("Value error, ")
    if _CODE.fullmatch(text):
        return explain_code(text)
    return text if re.search(r"[\u4e00-\u9fff]", text) else "内容不对。"


def explain(exc: BaseException) -> str | dict[str, Any]:
    """The service's own structured answer, or plain Chinese for everything raised beneath it."""
    if isinstance(exc, ValidationError):
        said = [sentence for error in exc.errors(include_input=False, include_url=False) if (sentence := _sentence(error))]
        return " ".join(dict.fromkeys(said)) or CHECK_FIELDS
    if exc.args and isinstance(exc.args[0], dict):
        detail = exc.args[0]
        message = str(detail.get("message") or "")
        return {**detail, "message": explain_code(message)} if _CODE.fullmatch(message) else detail
    text = str(exc.args[0]) if exc.args else ""
    if _CODE.fullmatch(text):
        return explain_code(text)
    if _INCONSISTENT.search(text):
        return DAMAGED
    return text if re.search(r"[\u4e00-\u9fff]", text) else UNFINISHED


def explain_in_words(exc: BaseException) -> str:
    """The same, always as one sentence."""
    said = explain(exc)
    return str(said.get("message") or UNFINISHED) if isinstance(said, dict) else said
