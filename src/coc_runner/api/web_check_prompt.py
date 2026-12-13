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
        fallback = '<p class="helper">若模组允许失败后补位，请先在团内时钟确认日期。</p>'
    elif not reserves:
        fallback = f'<p class="helper">第 {int(day)} 天：在场候补均已补位。</p>'
    else:
        fallback = f'''<details><summary>失败后允许另一名同伴补位（第 {int(day)} 天）</summary>
          <p>仅在模组允许时指定。候补不能同时参加首掷；每天一次，实际掷骰时才消耗。大失败、跨日或已选其他补救时不可用。</p>
          <label>候补 NPC<select name="relief_npc_id"><option value="">不开放补位</option>{reserves}</select></label>
          <label>候补的同项技能值<input type="number" name="relief_value" min="1" max="99"></label>
          <label>候补奖惩骰（奖励为正，惩罚为负）<input type="number" name="relief_modifier" min="-2" max="2" placeholder="0"></label>
          <label class="checkbox-row"><input type="checkbox" name="relief_confirmed" value="true">
            确认规则允许、候补愿意帮忙，补位结果与技能值沿用本次行动的可见范围。</label>
        </details>'''
    return f'''<details><summary>允许同伴协助调查（可选）</summary>
      <p>仅限普通技能。必须亲自完成的事请留空。这里只列出在场、空闲且所有能看到这次行动的人都认识的同伴。</p>
      <label>同行 NPC<select name="companion_npc_id"><option value="">独自检定</option>{options}</select></label>
      <label>同伴的同项技能值<input type="number" name="companion_value" min="1" max="99"></label>
      <label>同伴的奖惩骰<select name="companion_modifier"><option value="">无调整</option>
        <option value="1">1 颗奖励骰</option><option value="2">2 颗奖励骰</option>
        <option value="-1">1 颗惩罚骰</option><option value="-2">2 颗惩罚骰</option></select></label>
      <label class="checkbox-row"><input type="checkbox" name="allow_delegation" value="true">也允许同伴代掷（必须本人开口时不选）</label>
      <label class="checkbox-row"><input type="checkbox" name="companion_confirmed" value="true">确认同伴愿意帮忙，允许一起掷。掷骰结果和技能值随本次行动一同展示。</label>
    </details>{fallback}'''


def _companion_choice(payload: dict[str, Any]) -> str:
    offer = payload.get("companion_offer")
    if not offer:
        return ""
    delegate = ('<label class="checkbox-row"><input type="radio" name="companion_choice" value="delegate" required>'
                '<span><strong>交给同伴代掷</strong><br>只掷同伴的骰。不能花幸运或孤注一掷，不记个人成长。</span></label>'
                if offer.get("allow_delegation") else "")
    return f'''<fieldset><legend>这次怎么查？</legend>
      <label class="checkbox-row"><input type="radio" name="companion_choice" value="solo" required><strong>独自掷</strong></label>
      <label class="checkbox-row"><input type="radio" name="companion_choice" value="together" required>
        <span><strong>和{escape(offer["npc_name"])}一起掷</strong><br>各掷一次，取较好的成功等级，任一人达标即可。</span></label>
      {delegate}
      <p class="helper">一起掷时，双方的大成功与大失败分别裁定。成长、幸运和孤注一掷只看自己的骰，同伴不陪掷第二次。</p>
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
                     f'{hidden}<button type="submit">取消检定请求</button></form></article>')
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
            options = ['<option value="" selected disabled>请选择技能或属性</option>']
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
              <label>指定技能或属性<select name="check_selection" required>{''.join(options)}</select></label>
              <label>要求难度<select name="difficulty"><option value="regular">常规 · 完整值</option>
                <option value="hard">困难 · 二分之一</option><option value="extreme">极难 · 五分之一</option></select></label>
              <label>奖励／惩罚骰<select name="dice_modifier"><option value="normal">无调整</option>
                <option value="bonus_1">1 颗奖励骰</option><option value="bonus_2">2 颗奖励骰</option>
                <option value="penalty_1">1 颗惩罚骰</option><option value="penalty_2">2 颗惩罚骰</option></select></label>
              {f'<label>本次操作预留 AP（由 Keeper 裁定）<input name="chase_action_point_cost" type="number" min="1" max="{int(chase_entry["movement_actions_remaining"])}" value="1" required></label>' if chase_member else ''}
              {_companion_options(source.get("companion_candidates") or {}, turn)}
              <button type="submit">锁定检定并交给调查员</button></form>''')
    return ('<article id="keeper-check-requests" class="list-card"><h3>指定普通检定</h3>'
            '<p>Keeper 决定技能、难度与奖励／惩罚骰。调查员执行一次；叙事后果仍需人工裁定。</p>'
            '<p>未加点的常规技能沿用空白人物卡基础值；已登记的当前值优先。不会补造时代专用技能或未登记专长。</p>'
            + ('<h4>战斗中的其他行动</h4><p>调查、撬锁或临场操作同样需要行动位。仅为当前行动者锁定单项检定，预留本次完整行动；掷骰后先裁定声明的后果，再推进战斗。未掷骰前可取消预留。</p>'
               if combat_active else '')
            + ('<h4>追逐中的其他行动</h4><p>先声明调查、开锁或临场操作，再由 Keeper 在你的行动位核对 AP 消耗。预留后不移动；未掷骰可取消返还，掷骰后须先裁定后果才能继续追逐。行动点不会借自下一轮。</p>' if positioned else '')
            + (''.join(forms) or '<p>当前没有可指定的待处理行动。</p>') + '</article>')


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
    return f'''<details class="list-card"><summary>无骰追逐操作 · Keeper 确认耗时</summary>
      <p><strong>{escape(actor_name)}</strong></p>
      <p>{escape(source["text"])}</p>
      <p>适用于无需检定、但确实需要时间的玩家声明。只扣本人的当前 AP，不移动、不自动开门或公开线索，也不自动结束行动位。结果沿用声明的可见范围。</p>
      <form class="form-stack" method="post" action="{url}">{hidden}{recipients}
        <input type="hidden" name="chase_id" value="{escape(snapshot["chase_context"]["chase_id"], quote=True)}">
        <input type="hidden" name="source_player_action_id" value="{escape(source["action_id"], quote=True)}">
        <label>本次操作消耗 AP<input name="chase_action_point_cost" type="number" min="1" max="{int(chase_entry["movement_actions_remaining"])}" value="1" required></label>
        <label>Keeper 确认的实际结果<textarea name="narration_text" rows="3" maxlength="2000" required></textarea></label>
        <label class="check-label"><input type="checkbox" name="narration_confirmed" value="true" required>我已核对玩家意图，确认无需掷骰；立即扣除以上 AP，并将这段结果写入正式历史。</label>
        <button type="submit">确认无骰操作并扣除 AP</button>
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
    return f'''<details class="list-card"><summary>无骰战斗操作 · Keeper 确认完整行动</summary>
      <p><strong>{escape(actor_name)}</strong></p><p>{escape(source["text"])}</p>
      <p>仅在 Keeper 确认这项玩家声明无需检定、但占用本次完整行动时使用。结果沿用声明可见范围；不自动移动、开门、造成伤害或公开线索。下一行动位仍由 Keeper 推进。</p>
      <form class="form-stack" method="post" action="{url}">{hidden}{recipients}
        <input type="hidden" name="combat_started_at" value="{escape(combat["started_at"], quote=True)}">
        <input type="hidden" name="combat_round_number" value="{int(combat["round_number"])}">
        <input type="hidden" name="source_player_action_id" value="{escape(source["action_id"], quote=True)}">
        <label>Keeper 确认的实际结果<textarea name="narration_text" rows="3" maxlength="2000" required></textarea></label>
        <label class="check-label"><input type="checkbox" name="narration_confirmed" value="true" required>我已核对玩家意图，确认无需掷骰；立即占用本次完整战斗行动，并将结果写入正式历史。</label>
        <button type="submit">确认无骰操作并占用完整行动</button>
      </form></details>'''


def no_roll_action_cost_copy(structured: dict[str, Any]) -> str:
    if structured.get("no_roll_combat_task") is True and structured.get("combat_action_consumed") is True:
        return "无需掷骰，本次完整战斗行动已使用；下一行动位仍由 Keeper 明确推进。"
    slot = structured.get("chase_action_context")
    if not structured.get("no_roll_chase_task") or not isinstance(slot, dict):
        return ""
    if any(type(slot.get(key)) is not int for key in ("action_point_cost", "action_points_before", "action_points_after")):
        return "无骰操作的 AP 记录不完整，请 Keeper 核对存档。"
    return (f'无需掷骰，本次操作消耗 {int(slot["action_point_cost"])} AP'
            f'（{int(slot["action_points_before"])} → {int(slot["action_points_after"])}）；行动位仍由调查员本人结束。')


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
        parts.append(f'''<article class="list-card"><h3>Keeper 指定的检定</h3>
          <p>{escape(prompt["text"])}</p>
          {f'<p>{escape(str(blocked))} 原检定请求仍保留；未执行，可由 Keeper 取消。</p>' if blocked else ''}
          {'<p>预留本次完整行动：掷骰后无论成功或失败，本行动位均已使用。先等待 Keeper 裁定后果，再进入下一行动位；不会自动解锁线索、开门或造成伤害。</p>' if payload.get('combat_action_context') else ''}
          {f'<p>预留 {int(payload["chase_action_context"]["action_point_cost"])} AP：未掷骰可请 Keeper 取消；掷骰后不返还，先等待 Keeper 裁定后果，再继续追逐。不会自动移动、开门或公开线索。</p>' if payload.get('chase_action_context') else ''}
          <p>奖励骰 {int(payload["bonus_dice"])} / 惩罚骰 {int(payload["penalty_dice"])}；不可自行降低难度或换技能。</p>
          <form method="post" action="{url}">
            <input type="hidden" name="expected_state_version" value="{int(view.get("state_version") or 0)}">
            <input type="hidden" name="check_prompt_action_id" value="{escape(prompt["action_id"], quote=True)}">
            {_companion_choice(payload)}
            <button class="button-button" type="submit"{disabled}>执行指定检定</button>
          </form></article>''')
    return '<div id="investigator-requested-checks">' + ''.join(parts) + '</div>'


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
          <h4>{escape(payload["check_label"])}未达标 · {name}可以补位</h4>
          <p>第 {int(offer["game_day"])} 天 · {difficulty_label(payload["difficulty"])}，同伴技能 {int(offer["skill_value"])}，
             通过阈值 {threshold}，奖惩骰 {int(offer["dice_modifier"]):+d}。只掷同伴的骰，不记个人成长。</p>
          <p>无论成败都消耗这名同伴今天唯一一次补位。本次检定不能再花幸运或孤注一掷，后果仍由主持人裁定。</p>
          <input type="hidden" name="expected_state_version" value="{int(view['state_version'])}">
          <input type="hidden" name="rule_check_receipt_action_id" value="{escape(receipt["action_id"], quote=True)}">
          <button class="button-button" name="confirmed" value="true" type="submit">请{name}补位一次</button>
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
    result = "达到要求" if structured.get("success") else "未达到要求"
    if partner:
        level = difficulty_label(structured["difficulty"])
        if structured.get("companion_choice") == "relief":
            return (f'；第 {int(structured["relief_day"])} 天 · {partner["name"]}补位 · {level} ≤ '
                    f'{int(structured["required_target"])}，{result}；今日补位已用' + rule)
        if not together:
            return f'；{partner["name"]}代掷 · {level} ≤ {int(structured["required_target"])}，{result}；本人未掷骰' + rule
        best = {"companion": "同伴较好", "investigator": "本人较好", "tie": "双方同级"}[partner["best"]]
        grade = {"critical_success": "大成功", "extreme_success": "极难成功", "hard_success": "困难成功",
                 "success": "成功", "failure": "失败", "fumble": "大失败"}[other["outcome"]]
        return (f'；一起掷 · {level}，本人阈值 {structured["required_target"]}；'
                f'{partner["name"]} {other["total"]}/{other["target"]}（{grade}，阈值 {partner["required_target"]}）；'
                f'原骰{best}，本次调查{result}。双方特殊后果分别裁定' + rule)
    cost = ((structured.get('chase_action_context') or {}).get('action_point_cost')
            if structured.get('chase_action_consumed') else None)
    return (f'；要求{difficulty_label(structured["difficulty"])} ≤ {int(structured["required_target"])}，{result}' + rule
            + (f'；本次操作消耗 {int(cost)} AP，叙事后果由 Keeper 确认' if cost is not None else ''))
