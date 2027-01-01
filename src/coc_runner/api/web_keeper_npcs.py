"""One card for each person in the story: who they are, how they feel, where they are, how hurt they are."""
from __future__ import annotations

from collections.abc import Mapping
from html import escape
from typing import Any
from urllib.parse import quote

from pydantic import ValidationError

from coc_runner.api.web_keeper_npc_registration import render_npc_registration
from coc_runner.api.web_keeper_page import render_keeper_entry
from coc_runner.api.web_npc_profile_revision import npc_profile_href
from coc_runner.domain.canonical_state import NpcRuntimeState
from coc_runner.domain.npc_attitude import npc_attitude_text
from coc_runner.domain.npc_health import KIND_LABELS, NPC_HEALTH_RULING, STATUS_LABELS, NpcHealthRulingRecord

AWAY = "__away__"


def _form(snapshot: Mapping[str, Any], npc_id: str, step: str, fields: str, button: str, css: str = "") -> str:
    path = f'/app/sessions/{quote(str(snapshot["session_id"]), safe="")}/keeper/npcs/{quote(npc_id, safe="")}/{step}'
    return (f'<form class="form-stack {css}" method="post" action="{escape(path, quote=True)}">'
            f'<input type="hidden" name="operator_id" value="{escape(str(snapshot.get("keeper_id") or ""), quote=True)}">'
            f'<input type="hidden" name="expected_state_version" value="{int(snapshot.get("state_version") or 0)}">'
            f'{fields}<button class="button-button secondary" type="submit">{button}</button></form>')


def _stance(value: str) -> str:
    return f'<label>对玩家的态度（认识他的人看得到）<input name="stance" value="{escape(value, quote=True)}" maxlength="120" required></label>'


def _introduce(snapshot: Mapping[str, Any], npc_id: str, stance: str) -> str:
    return _form(snapshot, npc_id, "state", f'''<input type="hidden" name="known_to_investigators" value="true">
        <input type="hidden" name="update_confirmed" value="true">
        <div class="field-grid">{_stance(stance)}<label>怎么认识的<select name="present_in_current_scene">
          <option value="true">就在眼前</option><option value="">只是听说过</option></select></label></div>
        <label>玩家看到什么<textarea name="public_note" maxlength="300" rows="2" required
          placeholder="只写看得见的样子和言行。"></textarea></label>''', "介绍给玩家")


def _attitude(snapshot: Mapping[str, Any], npc_id: str, stance: str) -> str:
    return _form(snapshot, npc_id, "attitude", f'''<input type="hidden" name="adjustment_confirmed" value="true">
        <div class="field-grid">{_stance(stance)}
          <label>玩家看到什么（可以不写）<input name="public_note" maxlength="300" placeholder="例如：他把账本往回收了收"></label></div>''',
        "保存态度", "keeper-npc-attitude")


def _whereabouts(snapshot: Mapping[str, Any], npc_id: str, runtime: Mapping[str, Any]) -> str:
    here = runtime.get("active_scene_id") if runtime.get("present_in_scene") else None
    options = "".join(
        f'<option value="{escape(str(scene["scene_id"]), quote=True)}">{escape(str(scene.get("title") or scene["scene_id"]))}'
        f'{"（还没公开）" if not scene.get("revealed") else ""}</option>'
        for scene in (snapshot.get("scenario") or {}).get("scenes") or []
        if scene.get("scene_id") and scene["scene_id"] != here)
    current = (snapshot.get("current_scene") or {}).get("scene_id")
    seen = bool(runtime.get("known_to_investigators")) and snapshot.get("status") != "planned"
    if seen and here == current:
        options += f'<option value="{AWAY}">离开，去向不明</option>'
    notes = ""
    if seen:
        leaving = ('<label>离开时别人看到什么（可以不写）<input name="departure_note" maxlength="300"></label>' if here else "")
        notes = (f'<div class="field-grid">{leaving}<label data-when="target_scene_id!={AWAY}">到的时候别人看到什么（可以不写）'
                 '<input name="arrival_note" maxlength="300"></label></div>')
    warning = str((snapshot.get("departure_warnings") or {}).get(npc_id) or "")
    form = _form(snapshot, npc_id, "location", f'''<input type="hidden" name="relocation_confirmed" value="true">
        <label>去哪里<select name="target_scene_id" required>{options}</select></label>{notes}''', "移动")
    return (f'<details class="keeper-npc-relocation"><summary>{"去别的地方" if here else "放到一个地点"}</summary>'
            f'{f"<p>{escape(warning)}</p>" if warning else ""}{form}</details>')


def _health(snapshot: Mapping[str, Any], npc_id: str, runtime: Mapping[str, Any]) -> tuple[str, str]:
    """The person's hit points as a tag, and the form that sets them by hand."""
    try:
        state = NpcRuntimeState.model_validate(runtime)
    except ValidationError:
        return "", '<p class="helper">他的生命值读不出来了。</p>'
    hp, maximum = state.current_hit_points, state.max_hit_points
    if hp is None or maximum is None or state.combat_status is None:
        return "", '<p class="helper">他的生命值读不出来了。</p>'
    history: list[str] = []
    for event in snapshot.get("timeline") or []:
        payload = event.get("structured_payload") or {}
        if payload.get("control_type") != NPC_HEALTH_RULING or payload.get("npc_id") != npc_id:
            continue
        try:
            record = NpcHealthRulingRecord.model_validate(payload.get("record"))
        except ValidationError:
            continue
        history.append(f"<li>{escape(KIND_LABELS[record.kind])}：{record.hp_before} → {record.hp_after}（{escape(record.reason)}）</li>")
    busy = ((snapshot.get("combat_context") or {}).get("status") == "active"
            or (snapshot.get("chase_context") or {}).get("status") in {"setup", "active", "awaiting_keeper_resolution"})
    form = ""
    if snapshot.get("status") in {"active", "paused"} and not busy:
        kinds = "".join(f'<option value="{key}">{escape(label)}</option>' for key, label in KIND_LABELS.items())
        back = ('<input type="hidden" name="survival_confirmed" value="true"><p class="helper">填大于 0，就是他还活着、又能行动了。</p>'
                if hp == 0 else "")
        form = _form(snapshot, npc_id, "health", f'''<input type="hidden" name="ruling_confirmed" value="true">
            <div class="field-grid"><label>现在的生命值<input type="number" name="hit_points" min="0" max="{maximum}" value="{hp}" required></label>
              <label>怎么变的<select name="kind">{kinds}</select></label></div>
            <label>备注（可以不写）<input name="reason" maxlength="300"></label>{back}''', "保存生命值")
    status = f" · {STATUS_LABELS[state.combat_status]}" if hp < maximum else ""
    tag = f'<span class="tag{" danger" if hp == 0 else " warn" if hp < maximum else ""}">生命 {hp}/{maximum}{escape(status)}</span>'
    past = f'<ul class="meta-list">{"".join(history[-5:])}</ul>' if history else ""
    if not (form or past):
        return tag, ""
    return tag, f'<details class="keeper-npc-health"><summary>改生命值</summary>{past}{form}</details>'


def _card(snapshot: Mapping[str, Any], npc: Mapping[str, Any]) -> tuple[int, str]:
    npc_id, name = str(npc["npc_id"]), str(npc.get("name") or npc["npc_id"])
    runtime = ((snapshot.get("canonical_state") or {}).get("npc_runtime") or {}).get(npc_id) or {}
    stance = npc_attitude_text(str(runtime.get("stance") or npc.get("initial_attitude") or "neutral"))
    current = (snapshot.get("current_scene") or {}).get("scene_id")
    placed = bool(runtime.get("present_in_scene"))
    present = placed and runtime.get("active_scene_id") in {None, current}
    known = bool(runtime.get("known_to_investigators"))
    tags = '<span class="tag success">在这里</span>' if present else ""
    lines: list[str] = []
    if known and runtime.get("visibility_scope") == "shared_subset":
        people = {str(p.get("actor_id")): str(p.get("display_name")) for p in snapshot.get("participants") or []}
        who = "、".join(people.get(str(actor), str(actor)) for actor in runtime.get("visible_to") or [])
        tags += f'<span class="tag">{escape(who)}认识</span>'
    elif known:
        tags += '<span class="tag">玩家认识</span>'
    if placed and not present:
        scene = next((s for s in (snapshot.get("scenario") or {}).get("scenes") or []
                      if s.get("scene_id") == runtime.get("active_scene_id")), None)
        if scene:
            lines.append(f'<p class="meta-line">人在：{escape(str(scene.get("title") or scene["scene_id"]))}</p>')
    lines.extend(f'<p class="keeper-only">{escape(str(note))}</p>' for note in npc.get("keeper_notes") or [])
    if npc.get("tells"):
        lines.append(f'<p class="keeper-only">有人问就肯说：{escape("".join(f"“{line}”" for line in npc["tells"]))}</p>')
    personal = str((snapshot.get("personal_attitude_controls") or {}).get(npc_id) or "")
    body = "".join(lines)
    if snapshot.get("status") in {"active", "paused"}:
        body += _introduce(snapshot, npc_id, stance) if not known and (present or not placed) else _attitude(snapshot, npc_id, stance)
    body += personal
    if snapshot.get("status") != "completed":
        body += _whereabouts(snapshot, npc_id, runtime)
    profile = "补上战斗资料"
    if npc.get("combat_profile"):
        tag, health = _health(snapshot, npc_id, runtime)
        tags, body, profile = tags + tag, body + health, "改战斗资料"
    if snapshot.get("status") != "completed":
        body += f'<p><a href="{escape(npc_profile_href(str(snapshot["session_id"]), npc_id), quote=True)}">{profile}</a></p>'
    return (0 if present else 1 if known else 2), render_keeper_entry(
        name, body, summary=f'{npc.get("role") or "身份没写"} · {stance}', tags=tags, css="keeper-npc-state-card",
        data={"npc-id": npc_id}, anchor=f"keeper-npc-card-{npc_id}")


def render_keeper_npcs(snapshot: Mapping[str, Any], registration_values: Mapping[str, str] | None = None) -> str:
    """People who are here come first, then those the players know, then everyone else."""
    npcs = [npc for npc in (snapshot.get("scenario") or {}).get("npcs") or [] if npc.get("npc_id")]
    cards = "".join(card for _, card in sorted((_card(snapshot, npc) for npc in npcs), key=lambda item: item[0]))
    return (f'<section id="keeper-npc-state-control"><div class="card-list">{cards or "<p>这个剧本还没有人物。</p>"}</div>'
            + render_npc_registration(str(snapshot["session_id"]), dict(snapshot), registration_values) + "</section>")
