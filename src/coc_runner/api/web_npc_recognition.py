"""Controls for a Keeper and a single witness. Never infer recognition from free text."""
from __future__ import annotations

from html import escape
from typing import Any
from urllib.parse import quote

from coc_runner.domain.models import SessionState, SessionStatus
from coc_runner.domain.npc_dialogue import private_listeners
from coc_runner.domain.npc_investigation import available_npc_for_investigation
from coc_runner.domain.npc_recognition import firsthand, recognition_gaps


LABELS = {"forgot_you": "对方没认出你", "unfamiliar": "你一时认不出对方", "recognized": "已重新相认"}


def keeper_recognition(session: SessionState) -> str:
    if session.status not in {SessionStatus.ACTIVE, SessionStatus.PAUSED} or not session.npc_conversations:
        return ""
    names = {p.actor_id: p.display_name for p in session.participants}
    gaps = recognition_gaps(session)
    url = f'/app/sessions/{quote(session.session_id, safe="")}/keeper/npc-conversations'
    forms = []
    for npc in session.scenario.npcs:
        try:
            available_npc_for_investigation(session, npc.npc_id)
        except (ValueError, LookupError):
            continue
        for actor in private_listeners(session, npc.npc_id):
            gap = gaps.get((npc.npc_id, actor))
            lines = [r for r in reversed(session.npc_conversations) if r.npc_id == npc.npc_id
                     and r.npc_name == npc.name and firsthand(r, actor)]
            if not lines:
                continue
            pair = f'{escape(npc.name)} 与 {escape(names[actor])}'
            if gap and gap.recognition:
                label = "人物没认出调查员" if gap.recognition.kind == "forgot_you" else "调查员一时没认出人物"
                pair += f' · {label}'
                memory = next(r for r in lines if r.record_id == gap.recognition.memory_id)
                fields = (
                    f'<blockquote>{escape(gap.text)}</blockquote><p>当时的旧话：{escape(memory.text)}</p>'
                    '<p>可等本人引用旧话再回答。若已通过别的方式认出，可在这里亲自裁定。</p>'
                    f'<input type="hidden" name="memory_record_id" value="{escape(memory.record_id)}">'
                    '<input type="hidden" name="recognition_change" value="recognized">'
                )
                submit = "确认两人重新相认"
            else:
                options = "".join(f'<option value="{escape(r.record_id)}">{escape(r.text[:80])}</option>' for r in lines)
                fields = (
                    '<label>当事人亲耳听过的旧话<select name="memory_record_id" required>'
                    '<option value="">请选择原话</option>' + options + '</select></label>'
                    '<label>这次见面<select name="recognition_change" required><option value="">谁没有认出对方？</option>'
                    '<option value="forgot_you">人物没认出调查员</option>'
                    '<option value="unfamiliar">调查员一时没认出人物（先与玩家确认）</option></select></label>'
                )
                submit = "只告诉当事人"
            forms.append(
                f'<details class="list-card" data-recognition-pair><summary>{pair}</summary>'
                f'<form action="{url}" method="post" class="form-stack" autocomplete="off">'
                f'<input type="hidden" name="operator_id" value="{escape(session.keeper_id)}">'
                f'<input type="hidden" name="expected_state_version" value="{session.state_version}">'
                f'<input type="hidden" name="npc_id" value="{escape(npc.npc_id)}">'
                f'<input type="hidden" name="private_listener_id" value="{escape(actor)}">'
                f'<input type="hidden" name="kind" value="statement">{fields}'
                '<label>人物当面说了什么？<textarea name="text" rows="2" required maxlength="600"></textarea></label>'
                '<label class="checkbox-row"><input type="checkbox" name="recognition_confirmed" value="true" required>'
                '已核对剧情依据和当事人意愿，不代替玩家作决定。</label>'
                '<label class="checkbox-row"><input type="checkbox" name="record_confirmed" value="true" required>'
                '原话只留给这名调查员，不含主持人秘密。</label>'
                f'<button type="submit" class="button-button secondary">{submit}</button></form></details>'
            )
    if not forms and not gaps:
        return ""
    pending = "".join(
        f'<li>{escape(r.npc_name)} 与 {escape(names.get(actor, "原听众"))} · '
        + ("人物没认出调查员，暂停凭旧交情发出的邀约" if r.recognition.kind == "forgot_you" else "调查员一时没认出人物")
        + '</li>' for (_, actor), r in gaps.items() if r.recognition
    )
    return (
        f'<details data-recognition {"open" if pending else ""} style="overflow-wrap:anywhere">'
        '<summary>故人相见 · 谁还认得谁？</summary>'
        '<p>当面记录，不删除旧证词或改变好感。需要两人在当前主持地点会合。</p>'
        + (f'<ul>{pending}</ul>' if pending else "") + "".join(forms) + '</details>'
    )


def personal_gaps(records: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Reduce only the recipient's already scoped conversation list."""
    gaps = {}
    for record in records:
        if change := record.get("recognition"):
            if change["kind"] == "recognized":
                gaps.pop(record["npc_id"], None)
            else:
                gaps[record["npc_id"]] = record
    return gaps


def reminder_cards(records: list[dict[str, Any]], present: set[str]) -> str:
    known = {r["record_id"]: r for r in records}
    cards = []
    for npc_id, gap in personal_gaps(records).items():
        change = gap["recognition"]
        original = known.get(change["memory_id"])
        if not original:
            continue
        button = (
            f'<button type="button" class="button-button secondary" data-address-reference="{escape(original["record_id"])}">'
            '引用这句旧话，私下试探</button>'
        ) if npc_id in present else '<p>等见面时，可以试着提起这段往事。</p>'
        cards.append(
            f'<article class="list-card" data-recognition-reminder style="overflow-wrap:anywhere">'
            f'<strong>{escape(gap["npc_name"])} · {LABELS[change["kind"]]}</strong>'
            f'<blockquote>{escape(gap["text"])}</blockquote>'
            f'<p>你留下的旧记录：{escape(original["text"])}</p>'
            '<p class="helper">不必解释，也可以用自己的办法确认。提起旧话不会自动恢复记忆或结清约定。</p>'
            f'{button}</article>'
        )
    return "".join(cards)
