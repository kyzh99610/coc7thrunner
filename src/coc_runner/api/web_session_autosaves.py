from __future__ import annotations

from datetime import datetime, timezone
from html import escape
from urllib.parse import quote, urlencode

from coc_runner.application.session_autosaves import AutosavePage, AutosavePreview
from coc_runner.api.web_app_layout import local_time
from coc_runner.api.web_keeper_conflict_guidance import keeper_conflict_guidance
from coc_runner.api.web_session_restore_copy import render_restore_copy_identity
from coc_runner.domain.models import ReviewStatus
from coc_runner.domain.investigator_activity import active_defense_block_reason


def autosaves_href(session_id: str, **query: str) -> str:
    base = f"/app/sessions/{quote(session_id, safe='')}/keeper/autosaves"
    return base + ("?" + urlencode(query) if query else "")


def render_unreadable_sessions(session_ids: list[str]) -> str:
    if not session_ids:
        return ""
    cards = "".join(
        '<article class="list-card" style="overflow-wrap:anywhere">'
        f'<h3>这个团现在读不出来</h3>'
        '<p>记录没有丢。可以从自动存档里挑一份，恢复成一个新团。</p>'
        f'<a class="button-link secondary" href="{autosaves_href(session_id)}">看看自动存档</a></article>'
        for session_id in session_ids
    )
    return f'<section class="surface" id="session-recovery-needed"><h2>需要检查的存档（{len(session_ids)}）</h2><div class="card-list">{cards}</div></section>'


def _saved_at(preview_time: datetime) -> str:
    value = preview_time.replace(tzinfo=timezone.utc) if preview_time.tzinfo is None else preview_time
    return local_time(value.astimezone(timezone.utc).isoformat())


def _reason_label(reason: str) -> str:
    labels = {
        "session_started": "本局建立",
        "keeper_live_control": "团开始、暂停或继续",
        "keeper_investigator_scene_assignment": "调查员分队或移动",
        "keeper_investigator_scene_focus": "主持地点切换",
        "keeper_clue_discovery_resolved": "给出线索",
        "keeper_check_requested": "主持人请求检定",
        "investigator_skill_check_receipt": "调查员检定已记录",
        "keeper_world_time_initialized": "游戏时间已设置",
        "keeper_world_time_advanced": "游戏时间推进",
        "player_declaration_withdrawn": "玩家收回了行动",
        "keeper_scene_introduction": "介绍了地点",
        "manual_action": "主持人正式叙事",
        "keeper_npc_relocated": "人物去向安排",
        "keeper_scenario_resolution": "选了结局",
    }
    if reason in labels:
        return labels[reason]
    if reason.startswith("rollback_to_"):
        return "回到存档之后保存"
    if reason.startswith("imported_from_"):
        return "从存档恢复"
    if "review" in reason:
        return "审过草稿"
    if "player_action" in reason:
        return "调查员行动后保存"
    return "有更新"


def render_autosaves(
    session_id: str, page: AutosavePage | None = None,
    *, preview: AutosavePreview | None = None, error: str | None = None,
) -> str:
    keeper_href = f"/app/sessions/{quote(session_id, safe='')}/keeper"
    cards = "".join(
        '<article class="list-card">'
        f'<h3>版本 {item.version} · {escape(_reason_label(item.reason))}</h3>'
        f'<p>{_saved_at(item.created_at)}</p>'
        f'<a class="button-link secondary" href="{escape(autosaves_href(session_id, selected=item.snapshot_id), quote=True)}">查看这个时点</a>'
        '</article>' for item in page.items
    ) if page else ""
    older = (
        f'<a class="button-link secondary" href="{escape(autosaves_href(session_id, before=page.next_before), quote=True)}">更早的自动存档</a>'
        if page and page.next_before else ""
    )
    detail = ""
    if preview is not None:
        state = preview.session
        status = {"active": "进行中", "paused": "已暂停", "planned": "还没开始", "completed": "已结束"}.get(state.status.value, "历史状态")
        pending = sum(d.review_status == ReviewStatus.PENDING for d in state.draft_actions)
        people = ""
        for person in state.participants:
            resources = state.character_states.get(person.actor_id)
            values = (
                f"生命 {resources.current_hit_points} / 理智 {resources.current_sanity} / "
                f"魔法 {resources.current_magic_points} / 幸运 {resources.current_luck}"
                if resources else "没有人物数值"
            )
            if resources is not None:
                conditions = [label for enabled, label in (
                    (resources.death_confirmed, '已确认死亡'), (resources.is_unconscious, '昏迷'),
                    (resources.heavy_wound_active, '重伤'), (resources.is_dying, '濒死'),
                    (resources.rescue_window_open, '抢救待办'),
                ) if enabled]
                if conditions:
                    values += ' · ' + '、'.join(conditions)
            place = state.investigator_scenes.get(person.actor_id, state.current_scene)
            people += f'<li>{escape(person.display_name)} · {escape(place.title)} · {values}</li>'
        detail = f"""
          <section class="surface" id="autosave-preview" style="overflow-wrap:anywhere">
            <h2>恢复前预览：版本 {preview.summary.version}</h2>
            <p>{_saved_at(preview.summary.created_at)} · {escape(state.scenario.title)} · {status}</p>
            <p>历史地点：{escape(state.current_scene.title)}；时间线 {len(state.timeline)} 条；待审草稿 {pending} 条。</p>
            <h3>当时的调查员队伍</h3><ul>{people}</ul>
            {_historical_conflict(preview)}
            <p>会恢复那时的一切：人物、线索、位置和待办。
              这之后发生的事不会带过来。原来的团不受影响。</p>
            <p>会多出一个新团，原来的团不变。
              恢复后请在新团中继续，并为调查员分发新团的角色加入码。</p>
            <form class="form-stack" method="post" action="{escape(autosaves_href(session_id), quote=True)}/{quote(preview.summary.snapshot_id, safe='')}/restore">
              {render_restore_copy_identity(preview.summary.snapshot_id)}
              <input type="hidden" name="expected_snapshot_version" value="{preview.summary.version}" />
              <input type="hidden" name="restore_as_new_session_confirmed" value="true" />
              <button class="button-button primary" type="submit">从这个时点恢复成一个新团</button>
              <p>要再恢复一份，请重新查看存档再确认。</p>
            </form>
          </section>
        """
    return f"""
      <section class="surface" style="overflow-wrap:anywhere">
        <h1>自动存档历史</h1>
        <p>每次有变化都会自动存一份。查看不会改动什么。</p>
        <p>先看，再决定要不要恢复成一个新团。</p>
        <nav class="toolbar"><a class="button-link ghost" href="{keeper_href}#keeper-checkpoints">返回主持台存档区</a>
          <a class="button-link ghost" href="{autosaves_href(session_id)}">查看最新自动存档</a></nav>
        {'<p role="alert">' + escape(error) + '</p>' if error else ''}
      </section>
      {detail}
      <section class="surface"><h2>选一个时间点</h2>
        <p>按版本倒序，每页最多 20 条。具体内容与可恢复性在预览时检查。</p>
        <div class="card-list">{cards or '<p>还没有自动存档。</p>'}</div>{older}
      </section>
    """


def _historical_conflict(preview: AutosavePreview) -> str:
    snapshot = preview.session.model_dump(mode="json")
    snapshot['defense_blocked_actor_ids'] = [person.actor_id for person in preview.session.participants
        if active_defense_block_reason(preview.session, person.actor_id)]
    guidance = keeper_conflict_guidance(snapshot, include_paused=True)
    if guidance is None:
        return ""
    return (
        '<div class="feedback-panel" id="autosave-conflict-preview"><h3>那时没处理完的</h3>'
        f'<p>{escape(guidance.phase)} · {escape(guidance.actor_name)} · {escape(guidance.focus_label)}</p>'
        f'<p><strong>{escape(guidance.heading)}</strong></p><p>{escape(guidance.description)}</p>'
        '<p>这里只是预览那个时候的情况。</p></div>'
    )
