from __future__ import annotations

from html import escape
from typing import Any
from urllib.parse import quote

from coc_runner.api.web_npc_conversation_submission import WITNESS_FIELDS
from coc_runner.domain.models import SessionState, SessionStatus
from coc_runner.domain.npc_conversation import NpcConversationRecord, VisibleNpcConversation
from coc_runner.domain.npc_encounters import available_people, encounter_history


def encounter_label(record: NpcConversationRecord | VisibleNpcConversation) -> str:
    if not (encounter := record.encounter):
        return ""
    verb = "认得" if encounter.manner == "familiar" else "没认出"
    return f"{record.npc_name} {verb} {encounter.peer_name}"


def keeper_encounters(session: SessionState) -> str:
    if session.status not in {SessionStatus.ACTIVE, SessionStatus.PAUSED}:
        return ""
    history = encounter_history(session.npc_conversations)
    last_seen = "".join(
        f'<li><a href="#npc-conversation-{escape(last.record_id)}">{escape(encounter_label(last))}</a>'
        f'：{escape(last.text[:90])}</li>' for _, last in history.values()
    )
    names = {actor.actor_id: actor.display_name for actor in session.participants}
    people = available_people(session, session.current_scene.scene_id)
    npcs = {npc.npc_id: npc.name for npc in session.scenario.npcs if npc.npc_id in people}
    url = f'/app/sessions/{quote(session.session_id, safe="")}/keeper/npc-conversations'
    forms = []
    for speaker, title in npcs.items():
        # Group counterparts with identical audiences so the form needs no client-side filtering.
        groups: dict[tuple[str, ...], list[str]] = {}
        for peer in npcs:
            eligible = tuple(a for a in people[speaker] if a in people[peer])
            if peer != speaker and eligible:
                groups.setdefault(eligible, []).append(peer)
        for audience, peers in groups.items():
            options = "".join(
                f'<option value="{escape(peer)}">{escape(npcs[peer])}</option>' for peer in peers
            )
            listeners = "".join(
                f'<label class="checkbox-row"><input name="{field}" type="checkbox" value="{escape(actor)}">'
                f'{escape(names[actor])}</label>' for field, actor in zip(WITNESS_FIELDS, audience)
            )
            counterpart = "、".join(npcs[peer] for peer in peers)
            forms.append(
                f'<details class="list-card" data-encounter-pair><summary>{escape(title)} 遇见 {escape(counterpart)}</summary>'
                f'<form class="form-stack" method="post" action="{url}" autocomplete="off">'
                f'<input type="hidden" name="operator_id" value="{escape(session.keeper_id)}">'
                f'<input type="hidden" name="expected_state_version" value="{session.state_version}">'
                f'<input type="hidden" name="npc_id" value="{escape(speaker)}">'
                '<input type="hidden" name="kind" value="statement">'
                f'<label>{escape(title)} 遇见了谁？<select name="peer_npc_id" required>'
                f'<option value="">请选择另一人</option>{options}</select></label>'
                f'<label>{escape(title)} 的表现<select name="encounter_manner" required>'
                '<option value="">请按现场表现记录</option><option value="familiar">认得对方</option>'
                '<option value="stranger">没认出对方</option></select></label>'
                f'<label>{escape(title)} 当面说了什么？<textarea name="text" required maxlength="600" rows="2"></textarea></label>'
                f'<fieldset><legend>谁亲眼见到并听见了？至少选一人</legend>{listeners}</fieldset>'
                '<label class="checkbox-row"><input type="checkbox" name="encounter_confirmed" value="true" required>'
                '我已核对谁认得谁。不推断另一人的反应。</label>'
                '<label class="checkbox-row"><input type="checkbox" name="record_confirmed" value="true" required>'
                '仅给勾选的目击者，不含幕后原因。</label>'
                '<button type="submit" class="button-button secondary">记录这次碰面</button></form></details>'
            )
    if not forms and not last_seen:
        return ""
    return (
        '<details data-npc-encounters style="overflow-wrap:anywhere"><summary>人物碰面 · 谁认出了谁？</summary>'
        '<p>只记录一方的表现。目击者再次见到同一个人认不出旧识时，可以引用旧话追问。</p>'
        + (f'<p>各自最近一次表现</p><ul>{last_seen}</ul>' if last_seen else "")
        + ("".join(forms) or '<p>等两人同场，且有人认识双方时再登记。</p>') + '</details>'
    )


def encounter_cards(records: list[dict[str, Any]], present: set[str]) -> str:
    history = encounter_history(VisibleNpcConversation.model_validate(r) for r in records if r.get("encounter"))
    cards = []
    for (speaker, peer), (known, last) in history.items():
        if not known or known.record_id == last.record_id or not last.encounter:
            continue
        action = (
            f'<button type="button" class="button-button secondary" data-address-reference="{escape(known.record_id)}">'
            '引用旧话，私下追问</button>'
        ) if {speaker, peer} <= present else '<p>等两人再次到齐时，可以拿旧话试探。</p>'
        cards.append(
            '<article class="list-card" data-encounter-contrast style="overflow-wrap:anywhere">'
            f'<strong>两次碰面 · {escape(last.npc_name)} 与 {escape(last.encounter.peer_name)}</strong>'
            '<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,13rem),1fr));gap:.75rem">'
            f'<div><p class="meta-line">之前认得</p><q>{escape(known.text)}</q></div>'
            f'<div><p class="meta-line">上次没认出</p><q>{escape(last.text)}</q></div></div>'
            '<p>这是你亲眼见到的变化。是忘了，还是另有原因？</p>'
            + action + '</article>'
        )
    return "".join(cards)
