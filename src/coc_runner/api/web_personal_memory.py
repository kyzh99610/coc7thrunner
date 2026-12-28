"""The host and the contributing player use separate, explicitly scoped memory cards."""
from __future__ import annotations

from html import escape
from urllib.parse import quote

from fastapi import Request

from coc_runner.api.keeper_prompt_submission import keeper_prompt_version
from coc_runner.api.web_handout_delivery import read_handout_fields
from coc_runner.domain.models import ParticipantKind, SessionState, SessionStatus
from coc_runner.domain.personal_memory import PersonalMemory


LABELS = {"asked": "等待本人答复", "declined": "本次不提供", "offered": "已交给守秘人", "recalled": "已在故事中重现"}


async def read_memory_form(request: Request, viewer: str | None) -> tuple[int, dict[str, str]]:
    fields = await read_handout_fields(request)
    keeper = viewer is None
    actions = ({"ask": {"question"}, "recall": {"revision", "narration"}} if keeper else
               {"offer": {"revision", "subject", "detail"}, "decline": {"revision"}})
    choice = fields.pop("choice", "")
    if fields.pop("confirmed", "") != "true" or choice not in actions:
        raise ValueError("请核对这次操作并勾选确认。")
    actor = fields.pop("operator_id", "") if keeper else viewer
    owner = fields.pop("owner", "") if keeper else viewer
    version = keeper_prompt_version(fields)
    fields.pop("expected_state_version")
    if fields.keys() != actions[choice] or not actor or not owner:
        raise ValueError("请核对对象和内容。")
    return version, {"actor": actor, "owner": owner, "choice": choice, **fields}


def memory_link(session: SessionState, base: str, viewer: str | None = None) -> str:
    if viewer is None:
        ready = sum(m.status == "offered" for m in session.personal_memories.values())
        label = "私人伏笔" + (f" · {ready} 人可唤起" if ready else " · 分别问一件小事")
    elif memory := session.personal_memories.get(viewer):
        label = "我的私下回忆 · " + ("守秘人想问你一件事" if memory.status == "asked" else LABELS[memory.status])
    else:
        return ""
    return f'<a href="{escape(base)}/memories" class="button-link secondary">{label}</a>'


def _prose(text: str) -> str:
    return f'<p style="white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.75">{escape(text)}</p>'


def _original(memory: PersonalMemory) -> str:
    return ('<blockquote style="margin:8px 0;padding:10px 14px;border-left:3px solid var(--accent-2);'
            'background:var(--surface-muted);border-radius:0 10px 10px 0;overflow-wrap:anywhere">'
            f'<strong>{escape(memory.subject)}</strong>{_prose(memory.detail)}</blockquote>')


def memory_for_event(session: SessionState, actor: str, eid: str) -> str:
    memory = session.personal_memories.get(actor)
    if memory and memory.event_id == eid:
        return "<h3>你曾记得</h3>" + _original(memory)
    return ""


def _form(url: str, values: dict[str, str], body: str, confirm: str, button: str) -> str:
    style = "ghost" if values["choice"] == "decline" else "secondary"
    hidden = "".join(f'<input type="hidden" name="{key}" value="{escape(value, quote=True)}">'
                     for key, value in values.items())
    return (f'<form class="form-stack" action="{escape(url)}" method="post" autocomplete="off">'
            f'{hidden}{body}<label class="checkbox-row"><input type="checkbox" name="confirmed" value="true" required>'
            f'{escape(confirm)}</label><button class="button-button {style}" type="submit">{escape(button)}</button></form>')


def _reply(url: str, fields: dict[str, str], memory: PersonalMemory) -> str:
    offered = memory.status == "offered"
    form = _form(url, fields | {"choice": "offer"}, (
        f'<label>人、物或地方<input name="subject" required maxlength="60" value="{escape(memory.subject)}" '
        'placeholder="例如：祖母的针线盒"></label>'
        f'<label>只有角色记得的小事<textarea name="detail" required maxlength="240" rows="3" '
        f'placeholder="例如：盒盖上那道刮痕，刚好能卡住一枚扣子。">{escape(memory.detail)}</textarea></label>'
    ), "只交给守秘人，允许在本场向我重现一次。", "更新我的回忆" if offered else "私下交给守秘人")
    if memory.status != "declined":
        form += _form(url, fields | {"choice": "decline"}, "", "不使用这段回忆，不影响继续调查。",
                      "撤回，不再使用" if offered else "这次不提供")
    return form


def memory_cards(session: SessionState, url: str, viewer: str | None) -> str:
    keeper = viewer is None
    closed = session.status == SessionStatus.COMPLETED
    output = []
    for person in session.participants:
        actor = person.actor_id
        if person.kind != ParticipantKind.HUMAN or (not keeper and actor != viewer):
            continue
        name = person.display_name
        fields = {"expected_state_version": str(session.state_version)}
        if keeper:
            fields.update(owner=actor, operator_id=session.keeper_id)
        memory = session.personal_memories.get(actor)
        if not memory:
            if not keeper or closed:
                continue
            content = _form(url, fields | {"choice": "ask"}, (
                '<label>只问这个角色一件事<textarea rows="2" name="question" maxlength="240" required>'
                '临别之前，有什么人或物是你舍不得的？说一件只有你记得的小事。</textarea></label>'
            ), f"只问{name}，对方可以不答。", f"私下问{name}")
        else:
            content = f'<p class="eyebrow">{LABELS[memory.status]}</p>' + _prose(memory.question)
            fields["revision"] = memory.revision
            if memory.status in {"offered", "recalled"}:
                content += _original(memory)
            if memory.event_id:
                event = next(e for e in session.timeline if e.event_id == memory.event_id)
                content += "<h3>那一刻</h3>" + _prose(event.text)
                if not keeper and any(entry.decision_group and entry.personal_receipts.get(actor) == event.event_id
                                      for entry in session.timed_plot):
                    content += f'<a href="{escape(url.removesuffix("/memories"))}/personal-decisions">查看我的个人抉择</a>'
            elif not closed and not keeper:
                content += _reply(url, fields, memory)
            elif not closed and memory.status == "offered":
                if session.status == SessionStatus.PLANNED:
                    content += "<p>开场后，可以在本人在场时私下唤起。</p>"
                else:
                    content += _form(url, fields | {"choice": "recall"}, (
                        '<label>此刻有什么让人想起这件事？<textarea required name="narration" rows="3" maxlength="240" '
                        'placeholder="只写眼前的情景，原话会一并显示。让玩家自己决定如何回应。"></textarea></label>'
                    ), f"只给{name}看，保留原话，不替对方决定。", f"现在唤起{name}的回忆")
                    if any(p.individual_narration and p.status == "pending" and actor not in p.personal_receipts
                           for p in session.timed_plot):
                        content += (f'<p>也可等到<a href="/app/sessions/{quote(session.session_id, safe="")}/keeper#keeper-timed-plot">'
                                    '个人事件</a>发生时再勾选，不必现在发送。</p>')
        title = escape(name) if keeper else "守秘人问你"
        output.append(f'<article class="surface" style="overflow-wrap:anywhere;margin-top:16px">'
                      f'<h2>{title}</h2><div class="form-stack">{content}</div></article>')
    return "".join(output) or '<p class="empty">本场没有需要你填写的回忆。</p>'
