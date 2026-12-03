from __future__ import annotations

from html import escape
from typing import Any
from uuid import NAMESPACE_URL, uuid5

from pydantic import ValidationError

from coc_runner.api.routes.playtest_setup import (
    _build_playtest_setup_request, _playtest_investigator_profiles,
    _render_starting_inventory_confirmation, _render_starting_inventory_input,
    _render_starting_weapon_input,
)
from coc_runner.domain.models import InvestigatorRetirementDecision, ParticipantKind, SessionParticipant, SessionState
from coc_runner.domain.game_calendar import game_calendar_date
from coc_runner.domain.scenario_beat_outcome import personal_endings_by_investigator
from coc_runner.domain.world_time import format_world_time


def roster_validation_copy(error: ValidationError) -> str:
    messages: list[str] = []
    for item in error.errors(include_input=False, include_url=False):
        if item["type"] == "value_error":
            message = item["msg"].removeprefix("Value error, ")
        elif item["type"] == "string_too_short":
            message = f'退场依据等必填内容至少需要 {(item.get("ctx") or {}).get("min_length", 1)} 字。'
        elif item["type"] == "string_too_long":
            message = "名单内容过长，请缩短后重新核对。"
        else:
            message = "请核对名单、人物卡、原场次版本与各项人工确认。"
        if message not in messages:
            messages.append(message)
    return "请核对下一场名单：" + "；".join(messages)


def render_follow_up_time_notice(session: SessionState) -> str:
    clock = session.canonical_state.world_time_state if session.canonical_state else None
    if clock is None or not clock.clock_configured:
        return '<p class="helper">前案未设置游戏时钟；不会推断幕间时间，请由 Keeper 在新场明确设置。</p>'
    label = format_world_time(game_day=clock.game_day, minute_of_day=clock.minute_of_day,
                             calendar_date=game_calendar_date(clock.calendar_day_one, clock.game_day))
    return (f'<p class="helper"><strong>接续时刻：{escape(label)}</strong>。'
            '保留未结算的恢复进度，不自动经过时间或恢复资源；场次之间的间隔需由 Keeper 在新场明确推进。</p>')


def parse_previous_browser_join(form: dict[str, str]) -> bool:
    choice = form.get("previous_browser_join_allowed", "")
    if choice not in {"", "true"}:
        raise ValueError("原浏览器接续选项无效，请刷新后重新核对。")
    return choice == "true"


def render_follow_up_roster(
    session: SessionState, *, imported_cards: list[dict[str, Any]],
    form_values: dict[str, str] | None = None,
) -> str:
    values = form_values or {}
    personal_endings = personal_endings_by_investigator(session)
    gear_values = {"replacement_inventory": [values.get(f"replacement_{slot}_inventory", "") for slot in range(1, 5)],
                   "replacement_weapon_profiles": [values.get(f"replacement_{slot}_weapon_profile", "") for slot in range(1, 5)],
                   "replacement_inventory_confirmed": values.get("replacement_inventory_confirmed", "")}
    existing: list[str] = []
    for participant in session.participants:
        if participant.kind != ParticipantKind.HUMAN:
            continue
        actor = escape(participant.actor_id, quote=True)
        state = session.character_states[participant.actor_id]
        endings = "".join(
            f'<li style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(text)}</li>'
            for text in personal_endings.get(participant.actor_id, ())
        )
        ending_reference = (
            '<details><summary>个人结局仅供决定下场安排</summary>'
            '<p class="helper">仅 Keeper 可见，不会自动安排退场或公开内容。</p>'
            f'<ul class="meta-list">{endings}</ul></details>' if endings else ""
        )
        existing.append(f'''<article class="list-card">
          <h4>{escape(participant.display_name)} · HP {state.current_hit_points} · SAN {state.current_sanity}</h4>
          {ending_reference}
          <label>下一场安排<select name="roster_{actor}"><option value="continue">继续携带人物状态</option>
          <option value="retire" {"selected" if values.get(f"roster_{participant.actor_id}") == "retire" else ""}>确认退场，旧档案保留</option></select></label>
          <label>退场依据（仅 Keeper 可见，选择退场时必填）<input name="retirement_reason_{actor}" maxlength="300" value="{escape(values.get(f'retirement_reason_{participant.actor_id}', ''), quote=True)}" /></label>
        </article>''')
    def profiles(slot: int) -> str:
        return ''.join(f'<option value="{escape(profile["profile_id"], quote=True)}" {"selected" if values.get(f"replacement_{slot}_profile") == profile["profile_id"] else ""}>{escape(profile["label"])}</option>'
                       for profile in _playtest_investigator_profiles())

    def cards(slot: int) -> str:
        return ''.join(f'<option value="{escape(card["source_id"], quote=True)}" {"selected" if values.get(f"replacement_{slot}_source_id") == card["source_id"] else ""}>{escape(card["investigator_name"])} · '
                    f'{escape(card["occupation"])}{" · 待人工复核" if card["manual_review_required"] else ""}</option>'
                    for card in imported_cards)
    new_slots = ''.join(f'''<details class="list-card" {"open" if values.get(f"replacement_{slot}_name") or values.get(f"replacement_{slot}_source_id") or values.get(f"replacement_{slot}_inventory") else ""}><summary>新调查员 {slot}（可留空）</summary>
      <label>姓名<input name="replacement_{slot}_name" maxlength="80" value="{escape(values.get(f'replacement_{slot}_name', ''), quote=True)}" /></label>
      <label>快速人物卡<select name="replacement_{slot}_profile">{profiles(slot)}</select></label>
      <label>已导入人物卡（优先；可留空姓名）<select name="replacement_{slot}_source_id"><option value="">不使用导入卡</option>{cards(slot)}</select></label>
      <label>快速人物卡初始幸运<input type="number" name="replacement_{slot}_luck" min="0" max="99" value="{escape(values.get(f'replacement_{slot}_luck', '50'), quote=True)}" /></label>
      {_render_starting_inventory_input(slot, gear_values, prefix="replacement")}
      {_render_starting_weapon_input(slot, gear_values, prefix="replacement")}
    </details>''' for slot in range(1, 5))
    return ('<section id="follow-up-roster"><h4>下一场队伍与替补</h4>'
            '<p>默认保留全部角色。死亡、SAN 归零或永久疯狂的角色不能直接继续，须明确选择退场；'
            '这不会复活、治愈、删除旧记录或公开退场原因。替补使用新身份，不继承旧角色秘密、笔记、线索或资源。</p>'
            + ''.join(existing) + '<h4>加入新调查员</h4>'
            '<p>下一场合计 1–4 人。可使用快速人物卡，或先<a href="/app/investigators/new" target="_blank" rel="noopener">创建独立人物卡</a>，保存后刷新此页选择。</p>'
            + new_slots + _render_starting_inventory_confirmation(gear_values, prefix="replacement")
            + '<p class="helper">这里只登记新角色的入团物品，不改动继续角色的现有物品，也不从退场角色复制装备或秘密。</p>'
            + '<label class="checkbox-row"><input type="checkbox" name="roster_change_confirmed" value="true" '
            + ('checked' if values.get('roster_change_confirmed') == 'true' else '') + ' />'
            '仅在退场或加入新人时勾选：我已核对名单与人物卡，并明确确认本次队伍变更。</label>'
            '<label class="checkbox-row"><input type="checkbox" name="previous_browser_join_allowed" value="true" '
            + ('checked' if values.get('previous_browser_join_allowed') == 'true' else '') + ' />'
            '允许留队调查员在原浏览器确认进入下一场，不必再领一遍加入码。</label>'
            '<p class="helper">仅限仍已加入上一场的同一位调查员。替补或换浏览器仍用新加入码；'
            '更换某席下一场的加入码会关闭该席的原浏览器接续。</p></section>')


def parse_follow_up_roster(
    form: dict[str, str], source: SessionState,
) -> tuple[list[InvestigatorRetirementDecision], list[SessionParticipant]]:
    allowed_replacement_fields = {f"replacement_{slot}_{field}" for slot in range(1, 5)
                                  for field in ("name", "profile", "source_id", "luck", "inventory", "weapon_profile")}
    allowed_replacement_fields.add("replacement_inventory_confirmed")
    if any(key.startswith("replacement_") and key not in allowed_replacement_fields for key in form):
        raise ValueError("新调查员字段不受支持或超出 1–4 席范围；未创建下一场。")
    retirements: list[InvestigatorRetirementDecision] = []
    for participant in source.participants:
        if participant.kind != ParticipantKind.HUMAN:
            continue
        choice = form.get(f"roster_{participant.actor_id}", "continue")
        if choice not in {"continue", "retire"}:
            raise ValueError("未知的下一场安排，请刷新并核对队伍。")
        if choice == "retire":
            retirements.append(InvestigatorRetirementDecision(
                actor_id=participant.actor_id, keeper_reason=form.get(f"retirement_reason_{participant.actor_id}", ""),
            ))
    names = [form.get(f"replacement_{slot}_name", "").strip() for slot in range(1, 5)]
    source_ids = [form.get(f"replacement_{slot}_source_id", "").strip() for slot in range(1, 5)]
    inventories = [form.get(f"replacement_{slot}_inventory", "").strip() for slot in range(1, 5)]
    weapons = [form.get(f"replacement_{slot}_weapon_profile", "").strip() for slot in range(1, 5)]
    if not any(names + source_ids + inventories + weapons):
        return retirements, []
    setup = _build_playtest_setup_request({
        "keeper_name": source.keeper_name, "scenario_template": form.get("scenario_template"),
        "investigator_names": names, "investigator_source_ids": source_ids,
        "investigator_profiles": [form.get(f"replacement_{slot}_profile", "field_investigator") for slot in range(1, 5)],
        "investigator_luck": [form.get(f"replacement_{slot}_luck", "50") for slot in range(1, 5)],
        "investigator_inventory": inventories,
        "investigator_weapon_profiles": weapons,
        "starting_inventory_confirmed": form.get("replacement_inventory_confirmed", ""),
    })
    newcomers: list[SessionParticipant] = []
    for slot, participant in enumerate(setup.participants, start=1):
        token = uuid5(NAMESPACE_URL, f"coc7thrunner:new-roster:{source.session_id}:{source.state_version}:{slot}")
        newcomer = participant.model_copy(update={"actor_id": f"investigator-new-{token.hex}"}, deep=True)
        for index, weapon in enumerate(newcomer.character.weapons, start=1):
            weapon.weapon_id = f"quickstart-{token.hex}-{index}"
        newcomers.append(newcomer)
    return retirements, newcomers
