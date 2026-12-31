from __future__ import annotations

from html import escape
from typing import Any
from uuid import NAMESPACE_URL, uuid5

from pydantic import ValidationError

from coc_runner.api.campaign_setup import build_setup_request, setup_investigator_profiles
from coc_runner.api.web_seats import options, render_seat
from coc_runner.domain.models import SessionCharacterState, InvestigatorRetirementDecision, ParticipantKind, SessionParticipant, SessionState
from coc_runner.domain.game_calendar import game_calendar_date
from coc_runner.domain.scenario_beat_outcome import personal_endings_by_investigator
from coc_runner.domain.world_time import format_world_time


def roster_validation_copy(error: ValidationError) -> str:
    messages: list[str] = []
    for item in error.errors(include_input=False, include_url=False):
        if item["type"] == "value_error":
            message = item["msg"].removeprefix("Value error, ")
        elif item["type"] == "string_too_long":
            message = "有内容太长，请缩短一些。"
        else:
            message = "请检查名单和人物卡。"
        if message not in messages:
            messages.append(message)
    return "请检查下一场名单：" + "；".join(messages)


def render_follow_up_time_notice(session: SessionState) -> str:
    clock = session.canonical_state.world_time_state if session.canonical_state else None
    if clock is None or not clock.clock_configured:
        return '<p class="helper">这一场没有设剧情时间，下一场需要时再设。</p>'
    label = format_world_time(game_day=clock.game_day, minute_of_day=clock.minute_of_day,
                             calendar_date=game_calendar_date(clock.calendar_day_one, clock.game_day))
    return (f'<p class="helper">下一场从 {escape(label)} 接着算；中间隔了多久，到时再推进。</p>')


def parse_previous_browser_join(form: dict[str, str]) -> bool:
    choice = form.get("previous_browser_join_allowed", "")
    if choice not in {"", "true"}:
        raise ValueError("请刷新后再试。")
    return choice == "true"


def _must_leave(state: SessionCharacterState) -> str:
    """Why this investigator cannot take part again, in the Keeper's words."""
    if state.death_confirmed:
        return "已经死亡"
    if state.current_sanity <= 0:
        return "理智归零"
    if state.sanity_condition and state.sanity_condition.kind == "permanent":
        return "永久疯狂"
    return ""


def render_follow_up_roster(
    session: SessionState, *, imported_cards: list[dict[str, Any]],
    form_values: dict[str, str] | None = None,
) -> str:
    values = form_values or {}
    personal_endings = personal_endings_by_investigator(session)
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
            '<details><summary>看这一场的个人结局</summary>'
            f'<ul class="meta-list">{endings}</ul></details>' if endings else ""
        )
        gone = _must_leave(state)
        choices = {"retire": "退场（以前的记录还在）"} if gone else {"continue": "继续参加", "retire": "退场（以前的记录还在）"}
        chosen = "retire" if gone else values.get(f"roster_{participant.actor_id}", "continue")
        existing.append(f'''<article class="list-card form-stack">
          <h4>{escape(participant.display_name)}</h4><p class="meta-line">生命 {state.current_hit_points} · 理智 {state.current_sanity}{f" · {gone}" if gone else ""}</p>
          {ending_reference}
          <label>下一场<select name="roster_{actor}">{options(choices, chosen)}</select></label>
          <label data-when="roster_{actor}=retire">为什么退场（只有你看得到，可以不写）<input name="retirement_reason_{actor}" maxlength="300" value="{escape(values.get(f'retirement_reason_{participant.actor_id}', gone), quote=True)}" /></label>
        </article>''')
    profiles = setup_investigator_profiles()

    def seat(slot: int) -> str:
        wanted = "|".join(str(count) for count in range(slot, 5))
        card = render_seat("replacement", slot, lambda field: values.get(f"replacement_{slot}_{field}", ""),
                           title=f"新调查员 {slot}", optional=False, profiles=profiles, cards=imported_cards)
        return f'<div data-when="replacement_count={wanted}">{card}</div>'

    filled = [slot for slot in range(1, 5) if any(values.get(f"replacement_{slot}_{field}") for field in ("name", "source_id", "inventory"))]
    count = values.get("replacement_count") or str(max(filled, default=0))
    walk_on = values.get("previous_browser_join_allowed", "true")
    return ('<section id="follow-up-roster" class="form-stack"><h3>谁参加</h3><div class="seat-grid">' + "".join(existing) + "</div>"
            '<label>加入新调查员<select name="replacement_count">'
            + options({"0": "不加"} | {str(number): f"{number} 个" for number in range(1, 5)}, count) + "</select></label>"
            '<p class="helper" data-when="replacement_count!=0">全队最多 4 人。想用自己的卡，先<a href="/app/investigators/new" target="_blank" rel="noopener">做一张人物卡</a>，再刷新这一页。</p>'
            '<div class="seat-grid">' + "".join(map(seat, range(1, 5))) + "</div>"
            '<input type="hidden" name="replacement_inventory_confirmed" value="true" />'
            '<label>原来的玩家怎么进下一场<select name="previous_browser_join_allowed">'
            + options({"true": "用原来的浏览器，点一下就进", "": "都重新发加入码"}, walk_on) + "</select></label>"
            '<p class="helper">新人和换了浏览器的玩家总是要用新的加入码。</p></section>')


def parse_follow_up_roster(
    form: dict[str, str], source: SessionState,
) -> tuple[list[InvestigatorRetirementDecision], list[SessionParticipant]]:
    allowed_replacement_fields = {f"replacement_{slot}_{field}" for slot in range(1, 5)
                                  for field in ("name", "profile", "source_id", "luck", "inventory", "weapon_profile")}
    allowed_replacement_fields |= {"replacement_inventory_confirmed", "replacement_count"}
    if any(key.startswith("replacement_") and key not in allowed_replacement_fields for key in form):
        raise ValueError("一局最多 4 名调查员，请检查名单。")
    retirements: list[InvestigatorRetirementDecision] = []
    for participant in source.participants:
        if participant.kind != ParticipantKind.HUMAN:
            continue
        choice = form.get(f"roster_{participant.actor_id}", "continue")
        if choice not in {"continue", "retire"}:
            raise ValueError("请重新选每个人的去留。")
        if choice == "retire":
            reason = form.get(f"retirement_reason_{participant.actor_id}", "").strip() or "这一场之后离队"
            retirements.append(InvestigatorRetirementDecision(actor_id=participant.actor_id, keeper_reason=reason))
    names = [form.get(f"replacement_{slot}_name", "").strip() for slot in range(1, 5)]
    source_ids = [form.get(f"replacement_{slot}_source_id", "").strip() for slot in range(1, 5)]
    inventories = [form.get(f"replacement_{slot}_inventory", "").strip() for slot in range(1, 5)]
    weapons = [form.get(f"replacement_{slot}_weapon_profile", "").strip() for slot in range(1, 5)]
    if not any(names + source_ids + inventories + weapons):
        return retirements, []
    setup = build_setup_request({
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
