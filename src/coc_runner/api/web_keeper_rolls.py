"""The Keeper's special requests for dice: Sanity, combined and opposed rolls, and pushed rolls."""
from __future__ import annotations

from collections.abc import Mapping
from html import escape
from typing import Any

from coc_runner.api.web_check_prompt import required_difficulty_copy
from coc_runner.api.web_roll_form import (
    check_options, dice_select, effective_roll, extra_dice, investigator_names, investigator_scores, render_people_choice,
    roll_outcome_label,
)
from coc_runner.domain.combined_skill_check import CombinedSkillCheckResolutionMode
from coc_runner.domain.group_skill_check import GroupSkillCheckResolutionMode

SAN_TARGET_FIELD = "san_target__"
GROUP_SKILL_CHECK_RECEIPT_FIELD_PREFIX = "group_skill_check_receipt__"
_NO_ACTIONS = '<p class="empty">玩家交了行动之后，才能从这里要求掷骰。</p>'
_NOT_PLAYING = '<p class="empty">本局进行中才能要求掷骰。</p>'


def _hidden(snapshot: Mapping[str, Any], **extra: str) -> str:
    values = {"operator_id": str(snapshot.get("keeper_id") or ""),
              "expected_state_version": str(int(snapshot.get("state_version") or 0)), **extra}
    return "".join(f'<input type="hidden" name="{name}" value="{escape(value, quote=True)}">' for name, value in values.items())


def _url(session_id: str, *parts: str) -> str:
    return escape("/".join(("/app/sessions", session_id, "keeper", *parts)), quote=True)


def _waiting(session_id: str, snapshot: Mapping[str, Any], kind: str, prompt: Mapping[str, Any], detail_html: str) -> str:
    """One request the player has not rolled yet."""
    name = investigator_names(snapshot).get(str(prompt.get("target_actor_id") or ""), "调查员")
    return f'''<article class="list-card"><div class="list-head"><h4>{escape(name)}</h4><span class="tag warn">等玩家掷骰</span></div>
      {detail_html}
      <form method="post" action="{_url(session_id, kind, str(prompt.get("action_id") or ""), "cancel")}">{_hidden(snapshot)}
        <button class="button-button secondary" type="submit">不用掷了</button></form></article>'''


def _panel(anchor: str, intro: str, *cards: str) -> str:
    return f'<article id="{anchor}" class="list-card"><p class="helper">{intro}</p><div class="card-list">{"".join(cards)}</div></article>'


def _active(snapshot: Mapping[str, Any]) -> bool:
    return snapshot.get("status") == "active"


def _open_actions(snapshot: Mapping[str, Any], prompts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Declarations nobody has rolled for, drafted a result for, or been asked about."""
    turn = snapshot.get("player_turn_status") or {}
    taken = set(turn.get("pending_draft_source_ids") or []) | set(turn.get("pending_check_source_ids") or [])
    taken |= {(receipt.get("structured_action") or {}).get("source_player_action_id") for receipt in turn.get("rule_check_receipts") or []}
    taken |= {prompt.get("source_player_action_id") for prompt in prompts}
    asked = {prompt.get("target_actor_id") for prompt in prompts}
    return [action for action in turn.get("pending_actions") or []
            if action.get("action_id") not in taken and action.get("actor_id") not in asked]


def san_request_reasons(snapshot: Mapping[str, Any], pending: list[dict[str, Any]]) -> dict[str, str | None]:
    """Everyone who might have seen it, and why some cannot be asked now."""
    asked = {prompt.get("target_actor_id") for prompt in pending}
    attendance = snapshot.get("participant_attendance") or {}
    reasons: dict[str, str | None] = {}
    for actor_id in investigator_names(snapshot):
        state = (snapshot.get("character_states") or {}).get(actor_id)
        if state is None:
            continue
        reasons[actor_id] = (
            "还没掷上一次" if actor_id in asked
            else "已经死亡" if state.get("death_confirmed")
            else "昏迷中" if state.get("is_unconscious") or state.get("is_dying")
            else "疯狂发作中" if (state.get("sanity_condition") or {}).get("phase") == "bout"
            else "理智已经归零" if int(state.get("current_sanity") or 0) <= 0
            else "暂时缺席" if (attendance.get(actor_id) or {}).get("status") == "absent"
            else None
        )
    return reasons


def render_keeper_san_requests(session_id: str, snapshot: Mapping[str, Any], pending: list[dict[str, Any]]) -> str:
    waiting = [_waiting(session_id, snapshot, "san-check-prompts", prompt,
                        f'<p>{escape(str(prompt.get("source_label") or ""))}</p><p>成功扣 {escape(str(prompt.get("success_loss") or "0"))}，'
                        f'失败扣 {escape(str(prompt.get("failure_loss") or "0"))}</p>') for prompt in pending]
    reasons = san_request_reasons(snapshot, pending)
    if not _active(snapshot):
        form = _NOT_PLAYING
    elif not any(reason is None for reason in reasons.values()):
        form = "" if waiting else '<p class="empty">现在没有人可以掷理智。</p>'
    else:
        form = f'''<form class="form-stack" method="post" action="{_url(session_id, "san-check-prompts")}">{_hidden(snapshot)}
          {render_people_choice(snapshot, reasons, SAN_TARGET_FIELD, "谁看到了")}
          <label>看到了什么<input name="source_label" maxlength="120" placeholder="例如：雾里有人在喊失踪者的名字" required></label>
          <div class="field-grid">
            <label>成功扣多少<input name="success_loss" value="0" maxlength="20" required></label>
            <label>失败扣多少<input name="failure_loss" value="1d3" maxlength="20" required></label></div>
          <p class="helper">可以写 0、1、1d6、1d6+1 这样的数或骰子。掷出大失败会直接扣最大值。</p>
          <button class="button-button" type="submit">让他们掷理智</button></form>'''
    return _panel("keeper-san-check-control", "可以一次选几个人，各掷各的。", *waiting, form)


def render_keeper_combined_requests(
    session_id: str, snapshot: Mapping[str, Any], pending: list[dict[str, Any]], competing: list[dict[str, Any]],
) -> str:
    def waiting(prompt: dict[str, Any]) -> str:
        skills = "、".join(f'{item.get("skill_name")} {item.get("skill_value")}' for item in prompt.get("skill_results") or [])
        return _waiting(session_id, snapshot, "combined-skill-check-prompts", prompt,
                        f'<p>{escape(str(prompt.get("source_action_text") or ""))}</p><p>{escape(skills)}，'
                        f'{escape(_mode_label(prompt.get("resolution_mode")))}{escape(extra_dice(prompt))}</p>')

    def form(action: dict[str, Any]) -> str:
        actor_id = str(action["actor_id"])
        scores = {key: value for key, value in investigator_scores(snapshot, actor_id).items() if key.startswith("skill:")}
        # This form names skills only, so the kind in front of each value is dropped.
        skills = check_options([("", scores)], first="选一项技能", names_only=True, declaration=str(action.get("text") or ""))
        optional = check_options([("", scores)], first="不用", names_only=True, required=False)
        return f'''<form class="list-card form-stack keeper-combined-skill-prompt-form" method="post" action="{_url(session_id, "combined-skill-check-prompts")}">
          {_hidden(snapshot, target_actor_id=actor_id, source_player_action_id=str(action["action_id"]))}
          <h4>{escape(investigator_names(snapshot).get(actor_id, actor_id))}</h4><p>{escape(str(action.get("text") or ""))}</p>
          <div class="field-grid"><label>第一项<select name="skill_name_1" required>{skills}</select></label>
            <label>第二项<select name="skill_name_2" required>{skills}</select></label>
            <label>第三项（可以不选）<select name="skill_name_3">{optional}</select></label>
            <label>第四项（可以不选）<select name="skill_name_4">{optional}</select></label></div>
          <div class="field-grid"><label>怎样算过<select name="resolution_mode" required>{"".join(
              f'<option value="{mode.value}">{_mode_label(mode.value)}</option>'
              for mode in (CombinedSkillCheckResolutionMode.ANY_SUCCESS, CombinedSkillCheckResolutionMode.ALL_SUCCEED))}</select></label>
            {dice_select("dice_modifier")}</div>
          <button class="button-button" type="submit">让玩家掷骰</button></form>'''

    forms = [form(action) for action in _open_actions(snapshot, [*pending, *competing])] if _active(snapshot) else [_NOT_PLAYING]
    return _panel("keeper-combined-skill-check-control", "只掷一次骰，同时去比 2 到 4 项技能。",
                  *map(waiting, pending), *(forms or ([] if pending else [_NO_ACTIONS])))


def render_keeper_opposed_requests(
    session_id: str, snapshot: Mapping[str, Any], pending: list[dict[str, Any]], competing: list[dict[str, Any]],
) -> str:
    def waiting(prompt: dict[str, Any]) -> str:
        return _waiting(session_id, snapshot, "opposed-check-prompts", prompt,
                        f'<p>{escape(str(prompt.get("actor_goal") or ""))}</p>'
                        f'<p>{escape(str(prompt.get("actor_check_label") or ""))} {escape(str(prompt.get("actor_target_value") or ""))}'
                        f'{escape(extra_dice(prompt, "actor_"))} 对 {escape(str(prompt.get("opponent_label") or ""))} '
                        f'{escape(str(prompt.get("opponent_target_value") or ""))}{escape(extra_dice(prompt, "opponent_"))}</p>'
                        f'<p class="helper">对手想：{escape(str(prompt.get("opponent_goal") or ""))}</p>')

    def form(action: dict[str, Any]) -> str:
        actor_id = str(action["actor_id"])
        scores = {key: value for key, value in investigator_scores(snapshot, actor_id).items() if key != "attribute:luck"}
        return f'''<form class="list-card form-stack keeper-opposed-check-prompt-form" method="post" action="{_url(session_id, "opposed-check-prompts")}">
          {_hidden(snapshot, target_actor_id=actor_id, source_player_action_id=str(action["action_id"]))}
          <h4>{escape(investigator_names(snapshot).get(actor_id, actor_id))}</h4><p>{escape(str(action.get("text") or ""))}</p>
          <div class="field-grid"><label>调查员用什么<select name="actor_check_ref" required>{check_options([("", scores)], declaration=str(action.get("text") or ""))}</select></label>
            {dice_select("actor_dice_modifier", "调查员的奖惩骰")}</div>
          <div class="field-grid"><label>对手用什么<input name="opponent_label" maxlength="80" required placeholder="例如：守卫的意志"></label>
            <label>对手的数值<input type="number" name="opponent_target_value" min="1" max="999" required value="50"></label>
            {dice_select("opponent_dice_modifier", "对手的奖惩骰")}</div>
          <label>对手想做什么<input name="opponent_goal" maxlength="300" required placeholder="例如：不让他进档案室"></label>
          <button class="button-button" type="submit">让玩家掷骰</button></form>'''

    forms = [form(action) for action in _open_actions(snapshot, [*pending, *competing])] if _active(snapshot) else [_NOT_PLAYING]
    return _panel("keeper-opposed-check-control", "双方各掷一次，先比成功等级，再比数值，都一样就是僵持。不能孤注一掷。",
                  *map(waiting, pending), *(forms or ([] if pending else [_NO_ACTIONS])))


def render_keeper_push_requests(session_id: str, snapshot: Mapping[str, Any], workflow: Mapping[str, list[dict[str, Any]]]) -> str:
    def failed(item: dict[str, Any]) -> str:
        receipt = item.get("receipt") or {}
        return f'{receipt.get("check_label") or "检定"} {receipt.get("roll_total") or "—"}/{receipt.get("target_value") or "—"}'

    def head(item: dict[str, Any], tag: str) -> str:
        name = investigator_names(snapshot).get(str(item.get("actor_id") or ""), "调查员")
        return f'<div class="list-head"><h4>{escape(name)}</h4><span class="tag warn">{tag}</span></div>'

    asked = [f'''<article class="list-card">{head(item, "等你决定")}
          <p>{escape(failed(item))}，没过。想这样再试：{escape(str(item.get("justification") or ""))}</p>
          <form class="form-stack" method="post" action="{_url(session_id, "push-check-requests", str(item.get("action_id") or ""), "decision")}">{_hidden(snapshot)}
            <label>再失败会怎样<input name="failure_consequence" maxlength="300" placeholder="同意之前先说清楚，例如：惊动守卫，这条路也走不通了"></label>
            <div class="toolbar"><button class="button-button" type="submit" name="decision" value="approve">同意</button>
              <button class="button-button ghost" type="submit" name="decision" value="reject">不同意</button></div></form></article>'''
             for item in workflow.get("pending_requests") or []]
    agreed = [f'''<article class="list-card">{head(item, "等玩家掷骰")}
          <p>{escape(failed(item))}，可以再掷一次。再失败：{escape(str(item.get("failure_consequence") or ""))}</p>
          <form method="post" action="{_url(session_id, "push-check-authorizations", str(item.get("authorization_action_id") or ""), "cancel")}">{_hidden(snapshot)}
            <button class="button-button secondary" type="submit">收回同意</button></form></article>'''
              for item in workflow.get("pending_authorizations") or []]
    return _panel("keeper-push-check-control", "玩家没过的检定，可以说好代价再掷一次。",
                  *asked, *agreed, "" if asked or agreed else '<p class="empty">现在没有人想孤注一掷。</p>')


def render_keeper_group_results(session_id: str, snapshot: Mapping[str, Any], workflow: Mapping[str, list[dict[str, Any]]]) -> str:
    """Rolls already made by people in one place, ready to be told as one result."""
    turn = snapshot.get("player_turn_status") or {}
    declared = {str(action.get("action_id") or ""): action for action in turn.get("pending_actions") or []}
    drafted = set(turn.get("pending_draft_source_ids") or [])
    pushing = {str((item.get("receipt") or {}).get("action_id") or "")
               for key in ("pending_requests", "pending_authorizations") for item in workflow.get(key) or []}
    here = snapshot.get("current_scene") or {}
    names, boxes, ready, whispered = investigator_names(snapshot), [], 0, False
    for receipt in turn.get("rule_check_receipts") or []:
        result = receipt.get("structured_action") or {}
        source_id = str(result.get("source_player_action_id") or "")
        source = declared.get(source_id)
        if (result.get("check_kind") != "skill" or result.get("companion_result") or source is None
                or source.get("visibility_scope") not in {"public", "shared_subset"}):
            continue
        actor_id, receipt_id = str(source.get("actor_id") or ""), str(receipt.get("action_id") or "")
        place = (snapshot.get("investigator_scenes") or {}).get(actor_id) or here
        reason = (
            "先处理那份 AI 草稿。" if source_id in drafted
            else "先处理完孤注一掷。" if str(result.get("rule_check_receipt_action_id") or receipt_id) in pushing
            else f"人在“{place.get('title') or '别处'}”，要先切到那一组。" if place.get("scene_id") != here.get("scene_id")
            else ""
        )
        if not reason:
            ready += 1
            whispered |= source.get("visibility_scope") == "shared_subset"
        total, outcome = effective_roll(result)
        boxes.append(
            f'<label class="checkbox-row"><input type="checkbox" name="{escape(GROUP_SKILL_CHECK_RECEIPT_FIELD_PREFIX + receipt_id, quote=True)}"'
            f' value="true"{" disabled" if reason else " checked"}><span><strong>{escape(names.get(actor_id, actor_id))}</strong> '
            f'{escape(str(result.get("check_label") or "技能"))} {escape(str(total))}/{escape(str(result.get("target_value") or "—"))} · '
            f'{escape(roll_outcome_label(outcome))}{escape(required_difficulty_copy(result))}'
            f'<span class="helper">{escape(reason or str(source.get("text") or ""))}</span></span></label>')
    intro = "几个人合力做一件事时，先让他们各自掷完，再在这里合成一个结果。不会重掷。"
    if not _active(snapshot) and snapshot.get("status") != "paused":
        return _panel("keeper-group-skill-check-resolution", intro, _NOT_PLAYING)
    if ready < 2:
        return _panel("keeper-group-skill-check-resolution", intro, '<p class="empty">要有两个人在同一个地方，各自掷过一次技能。</p>')
    modes = "".join(f'<option value="{mode.value}">{label}</option>' for mode, label in (
        (GroupSkillCheckResolutionMode.ANY_SUCCESS, "有一人成功就行（查资料、搜房间）"),
        (GroupSkillCheckResolutionMode.ALL_SUCCEED, "每个人都要成功（一起潜行）")))
    return _panel("keeper-group-skill-check-resolution", intro, f'''<form class="form-stack" method="post"
          action="{_url(session_id, "group-skill-check-resolution")}">{_hidden(snapshot, resolution_confirmed="true")}
          <fieldset><legend>合并哪几个人的结果（2–4 人）</legend>{"".join(boxes)}</fieldset>
          <div class="field-grid"><label>他们想做成什么<input name="objective_label" maxlength="120" placeholder="例如：找到失踪船员的名册" required></label>
            <label>怎样算成<select name="resolution_mode" required>{modes}</select></label></div>
          <label>结果是什么<textarea name="result_narration" maxlength="600" rows="3"
            placeholder="没成也写清楚付出了什么、还能怎么做。" required></textarea></label>
          <label class="checkbox-row"><input type="checkbox" name="participants_only" value="true"{" checked" if whispered else ""}>只给参加的人看</label>
          <button class="button-button" type="submit">合成一个结果</button></form>''')


def _mode_label(mode: object) -> str:
    return "有一项成功就行" if mode == CombinedSkillCheckResolutionMode.ANY_SUCCESS.value else "每项都要成功"

