"""The home page: continue a campaign, start one, or join one."""

from __future__ import annotations

from collections.abc import Mapping
from html import escape
from typing import Any

from coc_runner.api.web_app_layout import local_time
from coc_runner.api.web_navigation import session_path, status_pill

_RESUME_LABELS = {
    "planned": "继续准备", "active": "继续主持", "paused": "回到主持台", "completed": "查看本局记录",
}


def render_home_actions(*, can_host: bool, first_visit: bool) -> str:
    host = """
      <a class="home-action primary" href="/app/setup"><strong>开新团</strong>
        <span>《克苏鲁的呼唤》第七版，或者《龙与地下城》5e。写上玩家的名字，两分钟就能坐下来玩。</span></a>""" if can_host else ""
    sample = """
      <a class="home-action" href="/app/setup?sample=1"><strong>先试玩看看</strong>
        <span>人物和剧本都替你填好，一个人就能走一遍主持和玩家两边。</span></a>""" if can_host and first_visit else ""
    join = """
      <a class="home-action" href="/app/join"><strong>用加入码入团</strong>
        <span>主持人发给你的码，或者换了浏览器后用保存的码找回自己的团。</span></a>"""
    return f'<section class="home-actions" aria-label="开始">{host}{sample}{join}</section>'


def render_keeper_case_card(session: Mapping[str, Any]) -> str:
    session_id = str(session.get("session_id") or "")
    status = str(session.get("status") or "")
    scenario = session.get("scenario") or {}
    scene = session.get("current_scene") or {}
    keeper_id = session.get("keeper_id")
    players = "、".join(
        str(person.get("display_name") or "调查员") for person in session.get("participants") or []
        if person.get("kind") == "human" and person.get("actor_id") != keeper_id
    )
    prompts = sum(
        prompt.get("status") in {"pending", "acknowledged"}
        for prompt in (session.get("progress_state") or {}).get("queued_kp_prompts") or []
    )
    drafts = sum(
        str(draft.get("review_status") or "pending") == "pending"
        for draft in session.get("draft_actions") or []
    )
    waiting = prompts + drafts
    primary = session_path(session_id) if status == "planned" else session_path(session_id, "keeper")
    facts = [f"调查员：{players or '还没有'}"]
    if status in {"active", "paused"}:
        facts.append(f"现在的场景：{scene.get('title') or '未知'}")
    if any(event.get("event_type") == "import" for event in session.get("timeline") or []):
        facts.append("从存档另开的")
    if session.get("playtest_group"):
        facts.append(f"归在：{session['playtest_group']}")
    rows = "".join(f"<span>{escape(fact)}</span>" for fact in facts)
    todo = f'<span class="tag warn">{waiting} 件事等你处理</span>' if waiting and status != "completed" else ""
    return f"""
      <article class="list-card case-card" data-game="coc">
        <div class="list-head"><h3>{escape(str(scenario.get("title") or "未命名的团"))}</h3>
          <span class="pill-row">{todo}{status_pill(status)}</span></div>
        <p class="case-facts">{rows}<span>上次更新：{local_time(str(session.get("updated_at") or ""))}</span></p>
        <div class="toolbar">
          <a class="button-link" href="{escape(primary, quote=True)}">{_RESUME_LABELS.get(status, "打开")}</a>
          <a class="button-link ghost" href="{escape(session_path(session_id) if status != 'planned' else session_path(session_id, 'keeper'), quote=True)}">{'概况与邀请' if status != 'planned' else '主持台'}</a>
          <a class="button-link ghost" href="{escape(session_path(session_id, 'recap'), quote=True)}">回顾</a>
        </div>
      </article>"""
