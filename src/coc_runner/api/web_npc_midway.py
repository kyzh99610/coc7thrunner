from __future__ import annotations

from collections.abc import Mapping
from html import escape
from typing import Any

from coc_runner.domain.canonical_state import WorldTimeState
from coc_runner.domain.document_pairing import pairing_allowed
from coc_runner.domain.investigator_activity import active_action_block_reason
from coc_runner.domain.models import ParticipantKind, SessionState, SessionStatus
from coc_runner.domain.npc_investigation import NpcInvestigation
from coc_runner.domain.npc_midway import DECISIONS, MIDWAY_KIND, contact_blocker, midway_recipients
from coc_runner.domain.world_time import format_elapsed_minutes, format_world_time


def midway_choices(session: SessionState) -> dict[str, list[str]]:
    clock = session.canonical_state.world_time_state if session.canonical_state else None
    choices = {}
    for task in session.npc_investigations:
        if task.can_send_midway(clock):
            try:
                choices[task.task_id] = midway_recipients(session, task)
            except (ValueError, LookupError):
                continue
    return choices


def reply_blockers(session: SessionState) -> dict[str, str]:
    return {reply.revision: contact_blocker(session, task, actor)
            for task in session.npc_investigations if task.midway_receipt
            for actor, reply in task.midway_receipt.replies.items() if reply.decision == "pending"}


def _review_forms(
    task: NpcInvestigation, snapshot: Mapping[str, Any], names: Mapping[str, str], action: str, hidden: str,
    current: Mapping[str, str],
) -> str:
    letter = task.midway_receipt
    if not letter or not letter.replies:
        return ""
    parts = []
    for actor, reply in letter.replies.items():
        name = escape(names[actor])
        status = DECISIONS.get(reply.decision, "等你裁定")
        parts.append(f'<h4>{name}私下回信 · {status}</h4>'
                     f'<blockquote style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(reply.words)}</blockquote>')
        if reply.event_id:
            text = next(e["text"] for e in snapshot["timeline"] if e["event_id"] == reply.event_id)
            parts.append(f'<p style="overflow-wrap:anywhere">{escape(text)}</p>')
            continue
        if snapshot.get("status") == "completed":
            parts.append('<p>本案结束，未确认送达。</p>')
            continue
        reason = snapshot.get("midway_reply_blockers", {}).get(reply.revision, "请核对身份和最新进度。")
        options = '<option value="missed">没能送到</option>'
        if not reason:
            options += '<option value="delivered">送达，不改变检定</option>'
            if task.can_reward_reply:
                options += (f'<option value="helped">确有帮助 · 奖励一骰'
                            f'（净奖惩 {task.dice_modifier:+} → {task.dice_modifier + 1:+}）</option>')
            else:
                reason = "已有回信加骰或已达上限，其他回信仍可送到。"
        draft = current.get("feedback", "") if current.get("revision") == reply.revision else ""
        parts.append(
            f'<form method="post" class="form-stack" action="{action}/reply" data-review-midway>{hidden}'
            f'<input type="hidden" name="revision" value="{reply.revision}">'
            f'<p>{escape(reason or "仅查访结束前可送达。确实改善条件时，整次查访最多采纳一份帮助。")}</p>'
            f'<label>回信是否赶上？<select name="decision" required><option value="">请核对联络</option>{options}</select></label>'
            f'<label>私下告诉{name}发生了什么<textarea name="feedback" maxlength="400" required rows="2" '
            f'placeholder="若加骰，说明这句话如何帮上了忙。不要提前透露结果。">{escape(draft)}</textarea></label>'
            f'<label class="checkbox-line"><input type="checkbox" name="confirmed" value="true" required>'
            f'已核对联络、时机和奖惩，只告知{name}</label>'
            f'<button class="button-button secondary" type="submit">裁定{name}的回信</button></form>'
        )
    return "".join(parts)


def midway_field(field: str, value: str) -> str:
    return (f'<label>中途报信草稿（可空，仅主持人）<textarea name="{escape(field)}" '
            f'maxlength="400" rows="2">{escape(value)}</textarea></label>'
            '<p class="helper">留一句路上的见闻或问题。查访过半后、到点前可以改写并发送一次；'
            '不填则跳过。填写后按计划推进会在过半和到点时停下；报信不掷骰，也不发放线索。</p>')


def render_midway(
    task: NpcInvestigation, snapshot: Mapping[str, Any], clock: WorldTimeState | None, *,
    action: str, hidden: str, current: Mapping[str, str], enabled: bool,
) -> str:
    if not task.midway_message:
        return ""
    draft = current.get("message") if current.get("step") == "midway" else None
    saved = (f'<p>这次没有发送，请核对未发出的文字：</p><blockquote>{escape(draft)}</blockquote>'
             if draft else "")
    names = {p["actor_id"]: p["display_name"] for p in snapshot["participants"]}
    if receipt := task.midway_receipt:
        people = "、".join(names[key] for key in receipt.recipients)
        return (saved + f'<p>中途来信已送给 {escape(people)}，不代表查访结果。</p>'
                f'<blockquote>{escape(receipt.text)}</blockquote>'
                + _review_forms(task, snapshot, names, action, hidden, current))
    if not clock or not enabled:
        return saved
    wait = task.halfway_minutes - task.worked_minutes(clock.elapsed_minutes_total)
    if wait > 0:
        return saved + f'<p>再过 {format_elapsed_minutes(wait)} 可中途报信。</p>'
    if not task.can_send_midway(clock):
        return saved
    audience = snapshot.get("midway_choices", {}).get(task.task_id)
    if audience is None:
        return saved + '<p>暂时无法报信，请核对同伴的所在地点和行动状态。</p>'
    if not audience:
        return saved + '<p>暂时没有已认识该同伴、能接收来信的调查员。</p>'
    choices = "".join(
        f'<label class="checkbox-line"><input type="checkbox" name="recipient__{escape(key)}" value="true" />'
        f'{escape(names[key])}</label>' for key in audience
    )
    return (
        f'<form method="post" action="{action}/midway" class="form-stack" data-midway-message>{hidden}'
        '<fieldset><legend>途中报信 · 收件人</legend>' + choices + '</fieldset>'
        '<label>同伴捎来的话<textarea name="message" rows="3" required maxlength="400">'
        + escape(draft if draft is not None else task.midway_message) + '</textarea></label>'
        '<p class="helper">还没有检定结果。可以不发，照常推进到查访结束。</p>'
        '<label class="checkbox-line"><input type="checkbox" name="contact_confirmed" value="true" required />'
        '已核对联络途径，消息能送达</label>'
        '<label class="checkbox-line"><input type="checkbox" name="confirmed" value="true" required />'
        '内容与收件人已核对，没有提前交付调查结果</label>'
        '<button class="button-button secondary" type="submit">只向选中的人报信</button></form>'
    )


def personal_reply_controls(session: SessionState, actor: str, url: str) -> dict[str, str]:
    """Use only the player's correspondence. Never expose job identifiers, timing or other recipients."""
    if not any(p.actor_id == actor and p.kind == ParticipantKind.HUMAN for p in session.participants):
        return {}
    controls = {}
    can_write = pairing_allowed(session) and not active_action_block_reason(session, actor)
    for task in session.npc_investigations:
        letter = task.midway_receipt
        if not letter or actor not in letter.recipients:
            continue
        reply = letter.replies.get(actor)
        content = ""
        if reply:
            content = (f'<p class="eyebrow">我的回信</p><p style="white-space:pre-wrap;overflow-wrap:anywhere">'
                       f'{escape(reply.words)}</p>')
        if reply and reply.event_id:
            event = next(e for e in session.timeline if e.event_id == reply.event_id)
            controls[letter.event_id] = content + f'<p style="overflow-wrap:anywhere">{escape(event.text)}</p>'
            continue
        if session.status == SessionStatus.COMPLETED:
            controls[letter.event_id] = content + ("<p>本案结束，未确认送达。</p>" if reply else "")
            continue
        hidden = (f'<input type="hidden" name="letter_id" value="{escape(letter.event_id)}">'
                  f'<input type="hidden" name="revision" value="{reply.revision if reply else ""}">'
                  f'<input type="hidden" name="expected_state_version" value="{session.state_version}">')
        form = f'<form action="{escape(url)}/midway-reply" method="post" autocomplete="off" class="form-stack">{hidden}'
        if reply:
            label = "改写或撤回" if can_write else "撤回回信"
            content += (f'<p>等待守秘人裁定 · 尚未确认送达</p>'
                        f'<details class="list-card"><summary>{label}</summary>')
        if can_write:
            content += (
                form + '<input type="hidden" name="choice" value="write">'
                f'<label>给同伴捎一句话<textarea name="words" rows="2" required maxlength="240" '
                f'placeholder="说说怎样联络、你想提醒什么。">{escape(reply.words if reply else "")}</textarea></label>'
                '<label class="checkbox-line"><input type="checkbox" name="confirmed" value="true" required>'
                '仅交给守秘人判断能否赶上，不代替行动，不发给其他人。</label>'
                f'<button class="button-button secondary" type="submit">{"改写回信" if reply else "私下回信"}</button></form>')
        if reply:
            content += (form + '<input type="hidden" name="choice" value="withdraw">'
                        '<label class="checkbox-line"><input type="checkbox" name="confirmed" value="true" required>'
                        '确认撤回，不再送出</label><button class="button-button ghost" type="submit">撤回回信</button></form></details>')
        controls[letter.event_id] = content
    return controls


def render_midway_letters(view: Mapping[str, Any]) -> str:
    # Only use the viewer's own history. Never derive a player's inbox from pending tasks.
    events = list(reversed(view.get("visible_events") or []))
    letters = []
    recent = False
    for index, event in enumerate(events):
        if (event.get("structured_payload", {}).get("type") != MIDWAY_KIND or event.get("actor_type") != "keeper"
                or not event.get("recorded_world_time")):
            continue
        stamp = event["recorded_world_time"]
        when = format_world_time(game_day=stamp["game_day"], minute_of_day=stamp["minute_of_day"])
        controls = view.get("midway_reply_controls", {}).get(event.get("event_id"), "")
        letters.append(f'<article class="list-card" style="overflow-wrap:anywhere"><p class="meta-line">{when}</p>'
                       f'<blockquote>{escape(event["text"])}</blockquote>{controls}</article>')
        recent |= index < 4
    if not letters:
        return ""
    return (f'<details class="surface" id="midway-letters" data-midway-letters {"open" if recent else ""}>'
            f'<summary>同伴来信 · {len(letters)} 条</summary>'
            '<p>这是途中捎来的话，不是最终结果。你可以据此调整下一步行动。</p>'
            + "".join(letters) + '</details>')
