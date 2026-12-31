from __future__ import annotations

from html import escape
from typing import Any

from coc_runner.domain.character_creation import effective_investigator_skill_scores
from coc_runner.domain.check_difficulty import difficulty_label, difficulty_target, investigation_roll_note
from coc_runner.domain.models import CharacterAttributes, CompanionCheckSpec

ATTRIBUTE_LABELS = {
    "strength": "力量", "constitution": "体质", "size": "体型",
    "dexterity": "敏捷", "appearance": "外貌", "intelligence": "智力",
    "power": "意志", "education": "教育",
}

COMPANION_FIELDS = ("companion_npc_id", "companion_value", "companion_modifier",
                    "allow_delegation", "companion_confirmed", "relief_npc_id", "relief_value",
                    "relief_modifier", "relief_confirmed")


def parse_companion_spec(form: dict[str, str], *, relief: bool = False) -> CompanionCheckSpec | None:
    prefix = "relief_" if relief else "companion_"
    delegation = "false" if relief else form.get("allow_delegation", "false")
    if not any(form.get(key) for key in COMPANION_FIELDS if key.startswith(prefix)) and delegation == "false":
        return None
    error = "relief_confirmation_required" if relief else "companion_confirmation_required"
    if form.get(prefix + "confirmed") != "true" or delegation not in {"true", "false"}:
        raise ValueError(error)
    try:
        return CompanionCheckSpec(
            npc_id=form.get(prefix + "npc_id", ""), skill_value=int(form.get(prefix + "value", "")),
            dice_modifier=int(form.get(prefix + "modifier") or 0),
            allow_delegation=delegation == "true", confirmed=True,
        )
    except ValueError:
        raise ValueError(error) from None


def _companion_options(candidates: dict[str, str], turn: dict[str, Any]) -> str:
    if not candidates:
        return ""
    options = "".join(f'<option value="{escape(key, quote=True)}">{escape(name)}</option>'
                      for key, name in candidates.items())
    spent = set(turn.get("relief_spent") or [])
    day = turn.get("relief_day")
    reserves = "".join(f'<option value="{escape(key, quote=True)}">{escape(name)}</option>'
                       for key, name in candidates.items() if key not in spent)
    if not day:
        fallback = '<p class="helper">要用补位的话，先设好剧情日期。</p>'
    elif not reserves:
        fallback = f'<p class="helper">第 {int(day)} 天：能补位的同伴都用过了。</p>'
    else:
        fallback = f'''<details><summary>失败后允许另一名同伴补位（第 {int(day)} 天）</summary>
          <p>剧本允许时才用。候补每天一次，掷骰时才算用掉。大失败不能补救。</p>
          <label>候补人物<select name="relief_npc_id"><option value="">不开放补位</option>{reserves}</select></label>
          <label>接替的人这项技能的数值<input type="number" name="relief_value" min="1" max="99"></label>
          <label>候补奖惩骰（奖励为正，惩罚为负）<input type="number" name="relief_modifier" min="-2" max="2" placeholder="0"></label>
          <label class="checkbox-row"><input type="checkbox" name="relief_confirmed" value="true">
            规则允许，候补也愿意帮忙</label>
        </details>'''
    return f'''<details><summary>允许同伴协助调查（可选）</summary>
      <p>只能用普通技能。要亲自做的事就别选同伴。</p>
      <label>同行人物<select name="companion_npc_id"><option value="">独自检定</option>{options}</select></label>
      <label>同伴这项技能的数值<input type="number" name="companion_value" min="1" max="99"></label>
      <label>同伴的奖惩骰<select name="companion_modifier"><option value="">无调整</option>
        <option value="1">1 颗奖励骰</option><option value="2">2 颗奖励骰</option>
        <option value="-1">1 颗惩罚骰</option><option value="-2">2 颗惩罚骰</option></select></label>
      <label class="checkbox-row"><input type="checkbox" name="allow_delegation" value="true">也允许同伴代掷（要本人开口就别选）</label>
      <label class="checkbox-row"><input type="checkbox" name="companion_confirmed" value="true">同伴愿意帮忙，一起掷</label>
    </details>{fallback}'''


def _companion_choice(payload: dict[str, Any]) -> str:
    offer = payload.get("companion_offer")
    if not offer:
        return ""
    delegate = ('<label class="checkbox-row"><input type="radio" name="companion_choice" value="delegate" required>'
                '<span><strong>让对方来掷</strong><br>不能花幸运或孤注一掷，也不会让你的技能成长。</span></label>'
                if offer.get("allow_delegation") else "")
    return f'''<fieldset><legend>这次怎么查？</legend>
      <label class="checkbox-row"><input type="radio" name="companion_choice" value="solo" required><strong>独自掷</strong></label>
      <label class="checkbox-row"><input type="radio" name="companion_choice" value="together" required>
        <span><strong>和{escape(offer["npc_name"])}一起掷</strong><br>各掷一次，有一个人过就行。</span></label>
      {delegate}
    </fieldset>'''


def render_keeper_check_requests(session_id: str, snapshot: dict[str, Any]) -> str:
    turn = snapshot.get("player_turn_status") or {}
    participants = {p["actor_id"]: p for p in snapshot.get("participants") or []}
    prompts = turn.get("ordinary_check_prompts") or []
    occupied = {p["structured_action"]["source_player_action_id"] for p in prompts}
    occupied.update(turn.get("pending_draft_source_ids") or [])
    occupied.update(r["structured_action"].get("source_player_action_id")
                    for r in turn.get("rule_check_receipts") or [])
    url = f"/app/sessions/{escape(session_id, quote=True)}/keeper/check-prompts"
    hidden = (f'<input type="hidden" name="operator_id" value="{escape(str(snapshot.get("keeper_id") or ""), quote=True)}">'
              f'<input type="hidden" name="expected_state_version" value="{int(snapshot.get("state_version") or 0)}">')
    forms: list[str] = []
    combat = snapshot.get("combat_context") or {}
    combat_active = combat.get("status") == "active"
    chase = snapshot.get('chase_context') or {}
    positioned = chase.get('rules_profile') == 'positioned_coc7' and chase.get('status') in {'setup', 'active', 'awaiting_keeper_resolution'}
    for prompt in prompts:
        forms.append(f'<article class="list-card"><p>{escape(prompt["text"])}</p>'
                     f'<form method="post" action="{url}/{escape(prompt["action_id"], quote=True)}/cancel">'
                     f'{hidden}<button class="button-button" type="submit">不用掷了</button></form></article>')
    if snapshot.get("status") == "active":
        for source in turn.get("pending_actions") or []:
            if source["action_id"] in occupied:
                continue
            chase_entry = next((e for e in chase.get('pursuers') or []
                                if e.get('actor_id') == source['actor_id']
                                and source['actor_id'] not in (chase.get('withdrawn_actor_ids') or [])), None)
            quarry_member = (positioned and chase.get('quarry_kind') == 'investigator'
                             and chase.get('quarry_id') == source['actor_id'])
            if quarry_member:
                chase_entry = chase.get('quarry_turn') or {}
            chase_member = positioned and (quarry_member or chase_entry is not None)
            if chase_member and (chase.get('status') != 'active'
                    or chase.get('current_turn_actor_id') != source['actor_id']
                    or (not quarry_member and not chase_entry.get('qualified'))
                    or int(chase_entry.get('movement_actions_remaining') or 0) < 1
                    or turn.get('chase_investigation_pending')):
                continue
            if (combat_active and source["actor_id"] in (combat.get("participant_actor_ids") or [])
                    and (source["actor_id"] != combat.get("current_actor_id")
                         or combat.get("current_turn_action_recorded"))):
                continue
            if chase_member:
                forms.append(_render_no_roll_chase_action(session_id, snapshot, source, chase_entry, hidden))
            elif combat_active and source["actor_id"] in (combat.get("participant_actor_ids") or []):
                forms.append(_render_no_roll_combat_action(session_id, snapshot, source, hidden))
            actor = participants.get(source["actor_id"], {})
            char = actor.get("character") or {}
            state = (snapshot.get("character_states") or {}).get(source["actor_id"], {})
            raw_attributes = char.get("attributes")
            scores = effective_investigator_skill_scores(
                attributes=CharacterAttributes.model_validate(raw_attributes) if raw_attributes else None,
                listed_skills=char.get("skills") or {},
                current_skills=state.get("skill_baseline") or {},
            )
            scores = dict(sorted(scores.items(), key=lambda item: (-item[1], item[0])))
            options = ['<option value="" selected disabled>选一项</option>']
            for kind, values in (("skill", scores), ("attribute", char.get("attributes") or {})):
                for name, value in values.items():
                    if not isinstance(value, int) or value < 1:
                        continue
                    label = ATTRIBUTE_LABELS.get(name, name) if kind == "attribute" else name
                    options.append(f'<option value="{escape(kind + ":" + name, quote=True)}">{escape(label)} · {value}</option>')
            forms.append(f'''<form class="list-card form-stack" method="post" action="{url}">
              <h4>{escape(str(actor.get("display_name") or source["actor_id"]))}</h4>
              <p>{escape(source["text"])}</p>{hidden}
              <input type="hidden" name="target_actor_id" value="{escape(source["actor_id"], quote=True)}">
              <input type="hidden" name="source_player_action_id" value="{escape(source["action_id"], quote=True)}">
              <div class="field-grid"><label>技能或属性<select name="check_selection" required>{''.join(options)}</select></label>
              <label>难度<select name="difficulty"><option value="regular">常规</option>
                <option value="hard">困难（减半）</option><option value="extreme">极难（五分之一）</option></select></label>
              <label>奖惩骰<select name="dice_modifier"><option value="normal">没有</option>
                <option value="bonus_1">1 颗奖励骰</option><option value="bonus_2">2 颗奖励骰</option>
                <option value="penalty_1">1 颗惩罚骰</option><option value="penalty_2">2 颗惩罚骰</option></select></label></div>
              {f'<label>花几个行动点<input name="chase_action_point_cost" type="number" min="1" max="{int(chase_entry["movement_actions_remaining"])}" value="1" required></label>' if chase_member else ''}
              {_companion_options(source.get("companion_candidates") or {}, turn)}
              <button class="button-button" type="submit">让玩家掷骰</button></form>''')
    return ('<article id="keeper-check-requests" class="list-card">'
            '<p class="helper">你选技能和难度，玩家掷一次，结果出来后再由你描述发生了什么。没加点的技能按初始值算。</p>'
            + ('<p class="helper">战斗中只能要求轮到的人掷骰，会用掉他这一轮的行动。先给出结果，再轮到下一位。</p>'
               if combat_active else '')
            + ('<p class="helper">追逐中做别的事要花行动点，花几点由你定。掷骰前可以取消，掷骰后先给出结果再继续追。</p>' if positioned else '')
            + (''.join(forms) or '<p class="empty">现在没有等检定的行动。玩家提交行动后，可以在这里要求他们掷骰。</p>') + '</article>')


def _no_roll_audience_fields(snapshot: dict[str, Any], source: dict[str, Any]) -> str | None:
    scope = source.get("visibility_scope") or "public"
    if scope not in {"public", "investigator_private", "shared_subset"}:
        return None
    recipients = ''
    if scope == "investigator_private":
        recipients = f'<input type="hidden" name="recipient_actor_id" value="{escape(source["actor_id"], quote=True)}">'
    elif scope == "shared_subset":
        recipients = ''.join(f'<input type="hidden" name="narration_recipient__{escape(actor, quote=True)}" value="true">'
                             for actor in source.get("visible_to") or [] if actor != snapshot.get("keeper_id"))
    return recipients + f'<input type="hidden" name="visibility_scope" value="{escape(scope, quote=True)}">'


def _render_no_roll_chase_action(
    session_id: str, snapshot: dict[str, Any], source: dict[str, Any],
    chase_entry: dict[str, Any], hidden: str,
) -> str:
    recipients = _no_roll_audience_fields(snapshot, source)
    if recipients is None:
        return ""
    url = f'/app/sessions/{escape(session_id, quote=True)}/keeper/chase/no-roll-action'
    actor_name = next((p.get("display_name") or source["actor_id"] for p in snapshot.get("participants") or []
                       if p["actor_id"] == source["actor_id"]), source["actor_id"])
    return f'''<details class="list-card"><summary>不用掷骰的动作</summary>
      <p><strong>{escape(actor_name)}</strong></p>
      <p>{escape(source["text"])}</p>
      <p>不用检定、但要花时间的事。</p>
      <form class="form-stack" method="post" action="{url}">{hidden}{recipients}
        <input type="hidden" name="chase_id" value="{escape(snapshot["chase_context"]["chase_id"], quote=True)}">
        <input type="hidden" name="source_player_action_id" value="{escape(source["action_id"], quote=True)}">
        <label>花几个行动点<input name="chase_action_point_cost" type="number" min="1" max="{int(chase_entry["movement_actions_remaining"])}" value="1" required></label>
        <label>结果是什么<textarea name="narration_text" rows="3" maxlength="2000" required></textarea></label>
        <input type="hidden" name="narration_confirmed" value="true" />
        <button class="button-button" type="submit">确认，扣掉行动点</button>
      </form></details>'''


def _render_no_roll_combat_action(
    session_id: str, snapshot: dict[str, Any], source: dict[str, Any], hidden: str,
) -> str:
    recipients = _no_roll_audience_fields(snapshot, source)
    if recipients is None:
        return ""
    combat = snapshot["combat_context"]
    actor_name = next((p.get("display_name") or source["actor_id"] for p in snapshot.get("participants") or []
                       if p["actor_id"] == source["actor_id"]), source["actor_id"])
    url = f'/app/sessions/{escape(session_id, quote=True)}/keeper/combat/no-roll-action'
    return f'''<details class="list-card"><summary>不用掷骰的动作</summary>
      <p><strong>{escape(actor_name)}</strong></p><p>{escape(source["text"])}</p>
      <p>不用检定，但会用掉这一轮的行动。</p>
      <form class="form-stack" method="post" action="{url}">{hidden}{recipients}
        <input type="hidden" name="combat_started_at" value="{escape(combat["started_at"], quote=True)}">
        <input type="hidden" name="combat_round_number" value="{int(combat["round_number"])}">
        <input type="hidden" name="source_player_action_id" value="{escape(source["action_id"], quote=True)}">
        <label>结果是什么<textarea name="narration_text" rows="3" maxlength="2000" required></textarea></label>
        <input type="hidden" name="narration_confirmed" value="true" />
        <button class="button-button" type="submit">确认，用掉这一轮的行动</button>
      </form></details>'''


def no_roll_action_cost_copy(structured: dict[str, Any]) -> str:
    if structured.get("no_roll_combat_task") is True and structured.get("combat_action_consumed") is True:
        return "不用掷骰，这一轮的行动用掉了。"
    slot = structured.get("chase_action_context")
    if not structured.get("no_roll_chase_task") or not isinstance(slot, dict):
        return ""
    if any(type(slot.get(key)) is not int for key in ("action_point_cost", "action_points_before", "action_points_after")):
        return "行动点记录不完整，请检查存档。"
    return (f'不用掷骰，用掉 {int(slot["action_point_cost"])} 个行动点'
            f'（{int(slot["action_points_before"])} → {int(slot["action_points_after"])}）。')


def _dice_line(payload: dict[str, Any]) -> str:
    dice = [f"{count} 个{label}" for count, label in (
        (int(payload["bonus_dice"]), "奖励骰"), (int(payload["penalty_dice"]), "惩罚骰")) if count]
    return f'<p>{"、".join(dice)}</p>' if dice else ""


def render_investigator_check_requests(session_id: str, viewer_id: str, view: dict[str, Any]) -> str:
    prompts = (view.get("player_turn_status") or {}).get("ordinary_check_prompts") or []
    parts: list[str] = []
    for prompt in prompts:
        payload = prompt["structured_action"]
        if payload["target_actor_id"] != viewer_id:
            continue
        url = f'/app/sessions/{escape(session_id, quote=True)}/investigator/{escape(viewer_id, quote=True)}/requested-check'
        blocked = view.get('active_check_block_reason')
        disabled = '' if not blocked and (view.get("session_status") or view.get("status")) == "active" else ' disabled'
        parts.append(f'''<article class="list-card"><h3>主持人要你掷骰</h3>
          <p>{escape(prompt["text"])}</p>
          {f'<p>{escape(str(blocked))} </p>' if blocked else ''}
          {'<p>掷了就用掉这一轮的行动。</p>' if payload.get('combat_action_context') else ''}
          {f'<p>掷了会花掉 {int(payload["chase_action_context"]["action_point_cost"])} 个行动点。</p>' if payload.get('chase_action_context') else ''}
          {_dice_line(payload)}
          <form method="post" action="{url}">
            <input type="hidden" name="expected_state_version" value="{int(view.get("state_version") or 0)}">
            <input type="hidden" name="check_prompt_action_id" value="{escape(prompt["action_id"], quote=True)}">
            {_companion_choice(payload)}
            <button class="button-button" type="submit"{disabled}>掷骰</button>
          </form></article>''')
    return '<div id="investigator-requested-checks" class="card-list">' + ''.join(parts) + '</div>' if parts else ''


def render_relief_choices(session_id: str, viewer_id: str, view: dict[str, Any]) -> str:
    turn = view.get("player_turn_status") or {}
    choices = turn.get("relief_choices") or {}
    if not choices or view.get("active_check_block_reason"):
        return ""
    path = f"/app/sessions/{escape(session_id, quote=True)}/investigator/{escape(viewer_id, quote=True)}/companion-relief"
    forms: list[str] = []
    for receipt in turn.get("rule_check_receipts") or []:
        offer = choices.get(receipt["action_id"])
        if not offer or receipt["actor_id"] != viewer_id:
            continue
        payload = receipt["structured_action"]
        name = escape(offer["npc_name"])
        threshold = difficulty_target(offer["skill_value"], payload["difficulty"])
        forms.append(f'''<form class="list-card form-stack" method="post" action="{path}">
          <h4>{escape(payload["check_label"])}没过，{name}可以帮你再试一次</h4>
          <p>{name}的技能 {int(offer["skill_value"])}，要掷出 {threshold} 以下{f'（奖惩骰 {int(offer["dice_modifier"]):+d}）' if int(offer["dice_modifier"]) else ''}。</p>
          <p class="helper">{name}一天只能帮一次。用了之后，这次就不能再花幸运或孤注一掷。</p>
          <input type="hidden" name="expected_state_version" value="{int(view['state_version'])}">
          <input type="hidden" name="rule_check_receipt_action_id" value="{escape(receipt["action_id"], quote=True)}">
          <button class="button-button" name="confirmed" value="true" type="submit">请{name}帮忙</button>
        </form>''')
    return '<section id="investigator-companion-relief">' + "".join(forms) + '</section>' if forms else ""


def required_difficulty_copy(structured: dict[str, Any]) -> str:
    partner = structured.get("companion_result") or {}
    other = partner.get("roll") or {}
    together = structured.get("companion_choice") == "together"
    note = investigation_roll_note(
        structured.get("investigation_rule"), (structured.get("roll") or {}).get("total"),
        opponent_total=other.get("total") if together else (structured.get("opponent_roll") or {}).get("total"),
    )
    rule = f"；{note}" if note else ""
    if "difficulty" not in structured or "required_target" not in structured:
        return rule
    result = "达到了" if structured.get("success") else "没达到"
    if partner:
        level = difficulty_label(structured["difficulty"])
        if structured.get("companion_choice") == "relief":
            return (f'；{partner["name"]}在第 {int(structured["relief_day"])} 天替你掷，要掷出{level}（不超过 '
                    f'{int(structured["required_target"])}），{result}。今天不能再请人替了' + rule)
        if not together:
            return f'；{partner["name"]}替你掷，要掷出{level}（不超过 {int(structured["required_target"])}），{result}' + rule
        best = {"companion": "同伴掷得更好", "investigator": "你掷得更好", "tie": "两人一样好"}[partner["best"]]
        grade = {"critical_success": "大成功", "extreme_success": "极难成功", "hard_success": "困难成功",
                 "success": "成功", "failure": "失败", "fumble": "大失败"}[other["outcome"]]
        return (f'；两人一起掷，要掷出{level}（你不超过 {structured["required_target"]}，'
                f'{partner["name"]}不超过 {partner["required_target"]}）；'
                f'{partner["name"]} {other["total"]}/{other["target"]} {grade}；{best}，{result}' + rule)
    cost = ((structured.get('chase_action_context') or {}).get('action_point_cost')
            if structured.get('chase_action_consumed') else None)
    # An ordinary roll already says success or failure; only a harder one needs its own line.
    harder = structured["difficulty"] != "regular"
    return ((f'；要掷出{difficulty_label(structured["difficulty"])}（不超过 {int(structured["required_target"])}），{result}'
             if harder else "") + rule + (f'；用掉 {int(cost)} 个行动点' if cost is not None else ''))
