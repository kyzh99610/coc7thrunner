"""The host and the contributing player use separate, explicitly scoped memory cards."""
from __future__ import annotations

from html import escape
from urllib.parse import quote

from fastapi import Request

from coc_runner.api.keeper_prompt_submission import keeper_prompt_version
from coc_runner.api.web_handout_delivery import read_handout_fields
from coc_runner.domain.models import ParticipantKind, SessionState, SessionStatus
from coc_runner.domain.personal_memory import PersonalMemory, memory_window_open
from coc_runner.domain.timed_plot import TimedPlotPlan
from coc_runner.domain.world_time import format_world_time


LABELS = {"asked": "等待本人答复", "declined": "本次不提供", "offered": "已交给守秘人", "recalled": "已在故事中重现"}


async def read_memory_form(request: Request, viewer: str | None) -> tuple[int, dict[str, str]]:
    fields = await read_handout_fields(request)
    keeper = viewer is None
    actions = ({"ask": {"question"}, "recall": {"revision", "narration"}} if keeper else
               {"offer": {"revision", "subject", "detail"}, "decline": {"revision"}})
    choice = fields.pop("choice", "")
    if fields.pop("confirmed", "") != "true" or choice not in actions:
        raise ValueError("请核对这次操作并勾选确认。")
    if choice == "ask" and "recall_plan_id" in fields:
        actions[choice].add("recall_plan_id")
    actor = fields.pop("operator_id", "") if keeper else viewer
    owner = fields.pop("owner", "") if keeper else viewer
    version = keeper_prompt_version(fields)
    fields.pop("expected_state_version")
    if fields.keys() != actions[choice] or not actor or not owner:
        raise ValueError("请核对对象和内容。")
    if choice == "ask":
        fields["question"] = fields["question"].replace("\r\n", "\n").replace("\r", "\n")
    return version, {"actor": actor, "owner": owner, "choice": choice, **fields}


def _expired(session: SessionState, actor: str, memory: PersonalMemory) -> bool:
    return bool(memory.recall_plan_id and not memory.event_id
                and not memory_window_open(session, actor, memory.recall_plan_id))


def _status(memory: PersonalMemory, expired: bool) -> str:
    if expired:
        return "本次不提供 · 邀请已结束" if memory.status == "declined" else "邀请已结束 · 不再使用"
    return LABELS[memory.status]


def memory_link(session: SessionState, base: str, viewer: str | None = None) -> str:
    if viewer is None:
        ready = sum(m.status == "offered" and not _expired(session, actor, m)
                    for actor, m in session.personal_memories.items())
        label = "私人伏笔 · 分别问一件小事"
        if ready:
            label = f"私人伏笔 · {ready} 人已提供"
        elif session.personal_memories:
            label = "私人伏笔 · 查看答复"
        elif any(p.memory_question for p in session.scenario.timed_plot):
            label = "私人伏笔 · 核对剧本提问"
    elif memory := session.personal_memories.get(viewer):
        expired = _expired(session, viewer, memory)
        status = "守秘人想问你一件事" if memory.status == "asked" and not expired else _status(memory, expired)
        label = "我的私下回忆 · " + status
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


def _reply(url: str, fields: dict[str, str], memory: PersonalMemory, *, expired: bool) -> str:
    offered = memory.status == "offered"
    consent = ("只交给守秘人，仅允许在本案预定的一幕中向我重现一次。" if memory.recall_plan_id
               else "只交给守秘人，允许在本场向我重现一次。")
    form = "" if expired else _form(url, fields | {"choice": "offer"}, (
        f'<label>人、物或地方<input name="subject" required maxlength="60" value="{escape(memory.subject)}" '
        'placeholder="例如：祖母的针线盒"></label>'
        f'<label>只有角色记得的小事<textarea name="detail" required maxlength="240" rows="3" '
        f'placeholder="例如：盒盖上那道刮痕，刚好能卡住一枚扣子。">{escape(memory.detail)}</textarea></label>'
    ), consent, "更新我的回忆" if offered else "私下交给守秘人")
    if offered or (not expired and memory.status == "asked"):
        form += _form(url, fields | {"choice": "decline"}, "", "不使用这段回忆，不影响继续调查。",
                      "撤回，不再使用" if offered else "这次不提供")
    return form


def _keeper_cue(session: SessionState, plan: TimedPlotPlan) -> str:
    live = next((p for p in session.timed_plot if p.plan_id == plan.plan_id), None)
    moment = live or plan
    when = format_world_time(game_day=moment.game_day, minute_of_day=moment.minute_of_day)
    place = "、".join(s.title for s in session.scenario.scenes if s.scene_id in plan.delivery_scenes) or "不限地点"
    return ('<aside class="list-card" style="overflow-wrap:anywhere"><p class="eyebrow">剧本建议 · 仅守秘人可见</p>'
            f'<h2>{escape(plan.title)}</h2><p>{"游戏" if live else "本案"}{when} · {escape(place)}</p>'
            '<p>先为每人改写问题，不透露后面的场景。到点后，在个人事件中勾选是否唤起。'
            '没答也能继续；如果打算另选时机，请在提问前取消限定。</p></aside>')


def memory_cards(session: SessionState, url: str, viewer: str | None) -> str:
    keeper = viewer is None
    closed = session.status == SessionStatus.COMPLETED
    output = []
    plan = next((p for p in session.scenario.timed_plot if p.memory_question), None) if keeper else None
    if plan:
        output.append(_keeper_cue(session, plan))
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
            question = "临别之前，有什么人或物是你舍不得的？说一件只有你记得的小事。"
            binding = ""
            if plan and memory_window_open(session, actor, plan.plan_id):
                question = plan.memory_question
                binding = (f'<label class="checkbox-row"><input type="checkbox" name="recall_plan_id" '
                           f'value="{escape(plan.plan_id)}" checked>仅限在「{escape(plan.title)}」中唤起</label>')
            elif plan:
                binding = '<p class="helper">这名调查员的预定时机已过，仍可自由提问。</p>'
            content = _form(url, fields | {"choice": "ask"}, (
                '<label>只问这个角色一件事<textarea rows="2" name="question" maxlength="240" required>'
                f'{escape(question)}</textarea></label>{binding}'
            ), f"只问{name}，对方可以不答。", f"私下问{name}")
        else:
            expired = _expired(session, actor, memory)
            content = f'<p class="eyebrow">{_status(memory, expired)}</p>' + _prose(memory.question)
            if keeper and plan:
                content += '<p class="helper">' + ("限定在预定事件中" if memory.recall_plan_id else "自由提问 · 不限时机") + '</p>'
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
                content += _reply(url, fields, memory, expired=expired)
            elif not closed and memory.recall_plan_id:
                if not expired and memory.status == "offered":
                    content += (f'<a href="{escape(url.removesuffix("/memories"))}#keeper-timed-plot">'
                                '回到主持台，等指定事件到点后再唤起</a>')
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
