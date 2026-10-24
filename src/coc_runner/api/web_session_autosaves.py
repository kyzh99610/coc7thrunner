from __future__ import annotations

from datetime import datetime, timezone
from html import escape
from urllib.parse import quote, urlencode

from coc_runner.application.session_autosaves import AutosavePage, AutosavePreview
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
        f'<h3>会话记录暂时无法读取</h3><p>存档标识：{escape(session_id)}</p>'
        '<p>原记录没有被修改，也没有被当成空白新局。可检查历史自动存档，并恢复为独立副本。</p>'
        f'<a class="button-link secondary" href="{autosaves_href(session_id)}">查看历史并安全恢复</a></article>'
        for session_id in session_ids
    )
    return f'<section class="surface" id="session-recovery-needed"><h2>需要检查的存档（{len(session_ids)}）</h2><div class="card-list">{cards}</div></section>'


def _saved_at(preview_time: datetime) -> str:
    value = preview_time.replace(tzinfo=timezone.utc) if preview_time.tzinfo is None else preview_time
    return value.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def _reason_label(reason: str) -> str:
    labels = {
        "session_started": "本局建立",
        "keeper_live_control": "会话开始、暂停或继续",
        "keeper_investigator_scene_assignment": "调查员分队或移动",
        "keeper_investigator_scene_focus": "主持地点切换",
        "keeper_clue_discovery_resolved": "线索发现裁定",
        "keeper_check_requested": "Keeper 请求检定",
        "investigator_skill_check_receipt": "调查员检定已记录",
        "keeper_world_time_initialized": "游戏时间已设置",
        "keeper_world_time_advanced": "游戏时间推进",
        "player_declaration_withdrawn": "玩家撤回未裁定声明",
        "keeper_scene_introduction": "地点介绍与接收范围更新",
        "manual_action": "Keeper 正式叙事",
        "keeper_npc_relocated": "NPC 去向安排",
        "keeper_scenario_resolution": "Keeper 确认本局结局",
    }
    if reason in labels:
        return labels[reason]
    if reason.startswith("rollback_to_"):
        return "Keeper 回滚后保存"
    if reason.startswith("imported_from_"):
        return "从存档恢复"
    if "review" in reason:
        return "草稿审查后保存"
    if "player_action" in reason:
        return "调查员行动后保存"
    return "会话更新后保存"


def render_autosaves(
    session_id: str, page: AutosavePage | None = None,
    *, preview: AutosavePreview | None = None, error: str | None = None,
) -> str:
    keeper_href = f"/app/sessions/{quote(session_id, safe='')}/keeper"
    cards = "".join(
        '<article class="list-card">'
        f'<h3>版本 {item.version} · {escape(_reason_label(item.reason))}</h3>'
        f'<p>{escape(_saved_at(item.created_at))}</p>'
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
        status = {"active": "进行中", "paused": "已暂停", "planned": "尚未开始", "completed": "已结束"}.get(state.status.value, "历史状态")
        pending = sum(d.review_status == ReviewStatus.PENDING for d in state.draft_actions)
        people = ""
        for person in state.participants:
            resources = state.character_states.get(person.actor_id)
            values = (
                f"HP {resources.current_hit_points} / SAN {resources.current_sanity} / "
                f"MP {resources.current_magic_points} / 幸运 {resources.current_luck}"
                if resources else "未记录角色资源"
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
            <p>{escape(_saved_at(preview.summary.created_at))} · {escape(state.scenario.title)} · {status}</p>
            <p>历史地点：{escape(state.current_scene.title)}；时间线 {len(state.timeline)} 条；待审草稿 {pending} 条。</p>
            <h3>当时的调查员队伍</h3><ul>{people}</ul>
            {_historical_conflict(preview)}
            <p>恢复的是这个时点的完整状态，包括角色资源、已知信息、分队、审查记录和待办。
              此后原团的新进展不会带入；原团及其全部历史仍保留。不会重新掷骰、重放已批准动作或调用 AI。</p>
            <p>这是另一条独立的历史副本，不是撤销原团，也不是在原团中跳过审查。待审草稿仍须由 Keeper 审查。
              恢复后请在新会话中继续，并为调查员分发新会话的角色加入码。</p>
            <form class="form-stack" method="post" action="{escape(autosaves_href(session_id), quote=True)}/{quote(preview.summary.snapshot_id, safe='')}/restore">
              {render_restore_copy_identity(preview.summary.snapshot_id)}
              <input type="hidden" name="expected_snapshot_version" value="{preview.summary.version}" />
              <label class="checkbox-line"><input type="checkbox" name="restore_as_new_session_confirmed" value="true" required />
                我已核对这个历史时点，确认创建独立恢复副本，不覆盖原团</label>
              <button class="button-button primary" type="submit">从这个时点创建恢复副本</button>
              <p>同一份确认重复发送，只打开已创建的副本，不重置它的后续进度。若要另建一份，请重新查看历史时点后确认。</p>
            </form>
          </section>
        """
    return f"""
      <section class="surface" style="overflow-wrap:anywhere">
        <h1>自动存档历史</h1>
        <p>没有手动命名也可以找回进度。每次成功保存会话都会留下自动存档；查看历史不会改变任何游戏状态。</p>
        <p>这里只供 Keeper 使用。先查看历史时点，确认后才创建独立副本；不会覆盖或删除原团。</p>
        <nav class="toolbar"><a class="button-link ghost" href="{keeper_href}#keeper-checkpoints">返回主持台存档区</a>
          <a class="button-link ghost" href="{autosaves_href(session_id)}">查看最新自动存档</a></nav>
        {'<p role="alert">' + escape(error) + '</p>' if error else ''}
      </section>
      {detail}
      <section class="surface"><h2>选择历史时点</h2>
        <p>按版本倒序，每页最多 20 条。具体内容与可恢复性在预览时检查。</p>
        <div class="card-list">{cards or '<p>当前没有可显示的自动存档。</p>'}</div>{older}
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
        '<div class="feedback-panel" id="autosave-conflict-preview"><h3>历史冲突待办</h3>'
        f'<p>{escape(guidance.phase)} · {escape(guidance.actor_name)} · {escape(guidance.focus_label)}</p>'
        f'<p><strong>{escape(guidance.heading)}</strong></p><p>{escape(guidance.description)}</p>'
        '<p>这里只预览所选历史时点，不是在当前团执行这些待办。暂停状态也会原样恢复，不会自动继续。</p></div>'
    )
