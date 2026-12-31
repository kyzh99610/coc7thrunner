"""What the last game left behind: loose ends and people the Keeper may bring into this one."""
from __future__ import annotations

from html import escape
from typing import Any
from urllib.parse import quote, urlencode

from coc_runner.api.web_case_memory import render_case_memory_cards
from coc_runner.api.web_keeper_page import render_keeper_tool
from coc_runner.api.web_world_memory import WORLD_HISTORY_PAGE_SIZE, render_world_memory_cards
from coc_runner.domain.models import CampaignNpcMemory, SessionStatus
from coc_runner.domain.npc_attitude import npc_attitude_text, same_attitude
from coc_runner.domain.scenario_runtime import (
    campaign_npc_can_be_recalled,
    campaign_npc_known_actor_ids,
    campaign_npc_recall_physical_state,
)

_OPEN = {SessionStatus.ACTIVE.value, SessionStatus.PAUSED.value}


def render_keeper_campaign_reference(snapshot: dict[str, Any], *, expanded: bool = False) -> str:
    waiting = '<p class="notice">开场之后，才能把这些事和人加进本局。</p>' if snapshot.get("status") == SessionStatus.PLANNED.value else ""
    return render_keeper_tool(
        "上一场和后续",
        waiting + _loose_ends(snapshot) + _people(snapshot) + _world(snapshot) + _personal(snapshot),
        hint="上一场留下的人物、记忆和没做完的事；要用哪些由你决定",
        expanded=expanded, anchor="keeper-tools-campaign-history",
    )


def _dicts(value: Any) -> list[dict[str, Any]]:
    return [item for item in value or [] if isinstance(item, dict)]


def _name_key(value: Any) -> str:
    return " ".join(str(value or "").split()).casefold()


def _case_title(memory: dict[str, Any]) -> str:
    return str(memory.get("scenario_title") or "上一场")


def _section(anchor: str, title: str, hint: str, cards: str, *, folded: bool = False) -> str:
    body = f'<p class="helper">{hint}</p><div class="card-list">{cards}</div>'
    if folded:
        return f'<details id="{anchor}"><summary>{title}</summary>{body}</details>'
    return f'<section id="{anchor}"><h3>{title}</h3>{body}</section>'


def _card(css: str, title: str, tag: str, tone: str, facts: list[str], body: str) -> str:
    return (
        f'<article class="list-card {css}"><div class="list-head"><h4>{escape(title)}</h4>'
        + (f'<span class="tag {tone}">{escape(tag)}</span>' if tag else "")
        + f'</div><p class="meta-line">{escape(" · ".join(facts))}</p>{body}</article>'
    )


def _form(snapshot: dict[str, Any], path: str, button: str, body: str = "", **hidden: Any) -> str:
    fields = {
        "operator_id": snapshot.get("keeper_id") or "",
        "expected_state_version": int(snapshot.get("state_version") or 0),
        **hidden,
    }
    inputs = "".join(f'<input type="hidden" name="{name}" value="{escape(str(value), quote=True)}" />' for name, value in fields.items())
    return (
        f'<form class="form-stack" method="post" action="/app/sessions/{escape(str(snapshot.get("session_id") or ""), quote=True)}/keeper/{path}">'
        f'{inputs}{body}<button class="button-button" type="submit">{button}</button></form>'
    )


def _public_note(example: str) -> str:
    return (
        '<label>告诉玩家什么<textarea name="public_note" maxlength="300" required '
        f'placeholder="{example}"></textarea></label>'
    )


# ---- loose ends ----

def _loose_ends(snapshot: dict[str, Any]) -> str:
    history = _dicts(snapshot.get("campaign_world_memory_history"))
    if not history:
        return ""
    memory = history[-1]
    source = str(memory.get("source_session_id") or "")
    taken = {
        str(item.get("source_objective_id") or ""): str(item.get("prompt_id") or "")
        for item in _dicts(snapshot.get("campaign_thread_continuations"))
        if str(item.get("source_session_id") or "") == source
    }
    prompts = {
        str(prompt.get("prompt_id") or ""): str(prompt.get("status") or "")
        for prompt in _dicts((snapshot.get("progress_state") or {}).get("queued_kp_prompts"))
    }
    cards = []
    for thread in _dicts(memory.get("unresolved_threads")):
        objective = str(thread.get("source_objective_id") or "")
        if not objective:
            continue
        public = bool(thread.get("public_to_investigators"))
        place = str(thread.get("source_scene_title") or thread.get("source_beat_title") or "")
        facts = [f"《{_case_title(memory)}》" + (f" · {place}" if place else ""), "玩家知道" if public else "只有你知道"]
        tag, tone, body = "可以接着查", "success", ""
        if objective in taken:
            tag, tone = {
                "pending": ("正在查", "success"), "acknowledged": ("正在查", "success"),
                "completed": ("查完了", "success"), "dismissed": ("不查了", ""),
            }.get(prompts.get(taken[objective], ""), ("已经加进来了", ""))
        elif snapshot.get("status") not in _OPEN:
            tag = tone = ""
        else:
            note = _public_note("例如：那封信的寄件人还没找到。") if public else ""
            body = _form(
                snapshot, "campaign-threads/continue", "加到本局要查的事", note,
                source_session_id=source, source_objective_id=objective, continuation_confirmed="true")
        cards.append(_card("keeper-campaign-thread-continuation", str(thread.get("text") or "没写名字的事"), tag, tone, facts, body))
    if not cards:
        return ""
    return _section("keeper-campaign-thread-continuation", "没做完的事", "想接着查的，加到本局。", "".join(cards))


# ---- people ----

def _people(snapshot: dict[str, Any]) -> str:
    latest: dict[str, tuple[dict[str, Any], dict[str, Any]]] = {}
    for case in reversed(_dicts(snapshot.get("campaign_world_memory_history"))):
        for npc in _dicts(case.get("npc_memories")):
            if npc_id := str(npc.get("source_npc_id") or ""):
                latest.setdefault(npc_id, (case, npc))
    here = {str(npc.get("npc_id") or ""): npc for npc in _dicts((snapshot.get("scenario") or {}).get("npcs"))}
    cards = []
    for npc_id, (case, archived) in latest.items():
        memory = CampaignNpcMemory.model_validate(archived)
        if npc_id in here:
            cards.append(_returning(snapshot, case, memory, here[npc_id]))
        elif campaign_npc_can_be_recalled(memory):
            cards.append(_recall(snapshot, case, memory))
    if not cards:
        return ""
    return _section("keeper-campaign-npc-reentry", "见过的人", "带过来之后，什么时候登场由你决定。", "".join(cards))


def _who_knows(snapshot: dict[str, Any], memory: CampaignNpcMemory) -> tuple[list[str], str]:
    people = {str(p["actor_id"]): str(p.get("display_name") or "调查员") for p in _dicts(snapshot.get("participants"))}
    known = campaign_npc_known_actor_ids(memory, list(people))
    if not known:
        return known, "玩家还不认识他"
    if len(known) == len(people):
        return known, "玩家都认识他"
    return known, "认识他的：" + "、".join(people[actor] for actor in known if actor in people)


def _returning(
    snapshot: dict[str, Any], case: dict[str, Any], memory: CampaignNpcMemory, current: dict[str, Any],
) -> str:
    """Someone the new module already contains: carry over how the last game left them."""
    npc_id = memory.source_npc_id
    runtime = ((snapshot.get("canonical_state") or {}).get("npc_runtime") or {}).get(npc_id) or {}
    source = str(case.get("source_session_id") or "")
    stance = str(memory.final_stance or "neutral")
    known, knows = _who_knows(snapshot, memory)
    everyone = {str(p["actor_id"]) for p in _dicts(snapshot.get("participants"))}
    seen_by = set(runtime.get("visible_to") or []) if runtime.get("visibility_scope") == "shared_subset" else everyone
    same_person = _name_key(current.get("name")) == _name_key(memory.name)
    hurt = (
        memory.current_hit_points != memory.max_hit_points
        or str(getattr(memory.combat_status, "value", memory.combat_status) or "ready") != "ready"
    )
    brought_back = any(
        (payload := event.get("structured_payload") or {}).get("control_type") == "recall_campaign_npc"
        and payload.get("npc_id") == npc_id and payload.get("source_session_id") == source
        and event.get("actor_id") == snapshot.get("keeper_id") and event.get("actor_type") == "keeper"
        for event in _dicts(snapshot.get("timeline"))
    )
    aligned = (
        same_attitude(str(runtime.get("stance") or "neutral"), stance)
        and bool(runtime.get("known_to_investigators")) == bool(known)
        and (not known or set(known) <= seen_by)
    )
    body = ""
    if not same_person:
        tag, tone = "名字对不上", "danger"
        body = f"<p>这个剧本里他叫“{escape(str(current.get('name') or ''))}”，请先看看是不是同一个人。</p>"
    elif brought_back:
        tag, tone = "已经带过来了", "success"
        body = _condition(runtime)
    elif hurt:
        tag, tone = "上一场受过伤", "warn"
        body = "<p>请直接在人物状态里写他现在怎样。</p>"
    elif runtime.get("present_in_scene"):
        at_hand = runtime.get("active_scene_id") == (snapshot.get("current_scene") or {}).get("scene_id")
        tag, tone = ("已经在场" if at_hand else "在别的地方"), "warn"
        body = "<p>他已经登场了，请直接在人物状态里改。</p>"
    elif runtime.get("known_to_investigators") and not known:
        tag, tone = "玩家已经认识他", "warn"
        body = "<p>上一场玩家不认识他，本局已经认识了，不能再收回。</p>"
    elif aligned:
        tag, tone = "和上一场一样", "success"
    elif snapshot.get("status") not in _OPEN:
        tag = tone = ""
    else:
        tag, tone = "可以带过来", "success"
        body = _form(
            snapshot, f"npcs/{quote(npc_id, safe='')}/state", "照上一场最后的样子",
            _public_note("例如：他认出了你们，朝这边点了点头。") if known else "",
            stance=stance, known_to_investigators="true" if known else "false", present_in_current_scene="false",
            update_confirmed="true", campaign_memory_source_session_id=source, campaign_reentry_confirmed="true")
    if same_person and (snapshot.get("personal_attitude_controls") or {}).get(npc_id):
        body += f'<p><a href="#keeper-npc-card-{escape(npc_id, quote=True)}">看他对每个人的态度</a></p>'
    return _card(
        "keeper-campaign-npc-reentry", memory.name, tag, tone,
        [f"《{_case_title(case)}》结束时：{npc_attitude_text(stance)}", knows], body)


def _condition(runtime: dict[str, Any]) -> str:
    if not runtime.get("combat_capable"):
        return "<p>请在人物状态里继续。</p>"
    text = f"生命 {runtime.get('current_hit_points', '—')}/{runtime.get('max_hit_points', '—')}"
    if runtime.get("firearm_loaded_ammo") is not None:
        text += f"；枪里 {runtime['firearm_loaded_ammo']} 发，备用 {runtime.get('firearm_reserve_ammo') or 0} 发"
        text += "，卡壳了" if runtime.get("firearm_malfunctioned") else ""
    return f"<p>{escape(text)}。</p>"


def _recall(snapshot: dict[str, Any], case: dict[str, Any], memory: CampaignNpcMemory) -> str:
    """Someone the new module does not contain: bring the whole person over."""
    _, knows = _who_knows(snapshot, memory)
    condition, refused = "", ""
    try:
        physical = campaign_npc_recall_physical_state(memory)
    except ValueError as exc:
        physical, refused = None, str(exc)
    if physical is not None:
        state = {"ready": "没有大碍", "wounded": "受伤了", "defeated": "打不动了"}[physical.combat_status.value]
        lines = [f"生命 {physical.current_hit_points}/{physical.max_hit_points}，{state}"]
        if physical.firearm_loaded_ammo is not None:
            gun = f"枪里 {physical.firearm_loaded_ammo} 发，备用 {physical.firearm_reserve_ammo} 发"
            if physical.firearm_malfunctioned:
                gun += "，卡壳了"
                if physical.firearm_repair_actions_remaining is not None:
                    gun += f"，还要修 {physical.firearm_repair_actions_remaining} 次"
            lines.append(gun)
        condition = (
            f'<ul class="meta-list">{"".join(f"<li>{line}</li>" for line in lines)}</ul>'
            '<input type="hidden" name="physical_state_review_confirmed" value="true" />'
        )
    tag, tone = "本局还没有他", ""
    if refused:
        body = f'<p class="helper">{escape(refused)}</p>'
    elif any(_name_key(npc.get("name")) == _name_key(memory.name) for npc in _dicts((snapshot.get("scenario") or {}).get("npcs"))):
        body = '<p class="helper">本局已经有同名的人物，不能再带一个过来。</p>'
    elif snapshot.get("status") not in _OPEN:
        body = ""
    else:
        body = _form(
            snapshot, f"npcs/{quote(memory.source_npc_id, safe='')}/recall",
            "照这样带过来" if condition else "带过来", condition,
            source_session_id=str(case["source_session_id"]), recall_confirmed="true")
    return _card(
        "keeper-campaign-npc-recall", memory.name, tag, tone,
        [memory.role or "没写身份", f"《{_case_title(case)}》结束时：{npc_attitude_text(str(memory.final_stance or 'neutral'))}", knows], body)


# ---- records ----

def _world(snapshot: dict[str, Any]) -> str:
    history = _dicts(snapshot.get("campaign_world_memory_history"))
    if not history:
        return ""
    link = f"/app/sessions/{quote(str(snapshot.get('session_id') or ''), safe='')}/keeper/world-history"
    more = f'<p><a class="button-link ghost" href="{link}">查找全部 {len(history)} 场的记录</a></p>'
    return _section(
        "keeper-campaign-world-memory", "上一场的记录", "只有你看得到，里面有玩家不知道的事。",
        render_world_memory_cards(history, limit=WORLD_HISTORY_PAGE_SIZE) + more, folded=True)


def _personal(snapshot: dict[str, Any]) -> str:
    session = quote(str(snapshot.get("session_id") or ""), safe="")
    cards = []
    for person in _dicts(snapshot.get("participants")):
        actor = str(person.get("actor_id") or "")
        history = _dicts(((snapshot.get("character_states") or {}).get(actor) or {}).get("case_memory_history"))
        if person.get("kind") != "human" or actor == snapshot.get("keeper_id") or not history:
            continue
        cards.append(
            f'<details class="list-card keeper-case-memory-actor"><summary><strong>{escape(str(person.get("display_name") or "调查员"))}</strong>'
            f'<span class="tag">{len(history)} 场</span></summary>'
            f'<div class="card-list">{render_case_memory_cards(history, limit=5, include_source_recap_link=True)}</div>'
            f'<a class="button-link ghost" href="/app/sessions/{session}/keeper/case-history?{urlencode({"actor_id": actor})}">看全部 {len(history)} 场</a>'
            "</details>"
        )
    if not cards:
        return ""
    return _section("keeper-campaign-memory", "每位调查员记得的事", "上一场结束时他们各自知道什么，别说给不知道的人听。", "".join(cards), folded=True)
