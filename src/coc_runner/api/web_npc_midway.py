from __future__ import annotations

from collections.abc import Mapping
from html import escape
from typing import Any

from coc_runner.domain.canonical_state import WorldTimeState
from coc_runner.domain.models import SessionState
from coc_runner.domain.npc_investigation import NpcInvestigation
from coc_runner.domain.npc_midway import MIDWAY_KIND, midway_recipients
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
                f'<blockquote>{escape(receipt.text)}</blockquote>')
    if not clock or not enabled:
        return saved
    wait = task.start_elapsed + task.halfway_minutes - clock.elapsed_minutes_total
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
        letters.append(f'<p class="meta-line">{when}</p><blockquote>{escape(event["text"])}</blockquote>')
        recent |= index < 4
    if not letters:
        return ""
    return (f'<details class="surface" data-midway-letters {"open" if recent else ""}>'
            f'<summary>同伴来信 · {len(letters)} 条</summary>'
            '<p>这是途中捎来的话，不是最终结果。你可以据此调整下一步行动。</p>'
            + "".join(letters) + '</details>')
