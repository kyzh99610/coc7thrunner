"""Layout of a player's page: the scene and what to do now on top, everything else in tabs."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from html import escape
from typing import Any

from coc_runner.api.web_clue_handouts import render_clue_handout
from coc_runner.api.web_keeper_page import render_keeper_entry
from coc_runner.api.web_navigation import status_pill
from coc_runner.domain.clue_action_reference import CLUE_STATUS_LABELS
from coc_runner.domain.dice import d100_success_thresholds


def render_investigator_head(
    *, name: str, occupation: str, scenario_title: str, scene_title: str, time_label: str, session_status: str,
) -> str:
    facts = "".join(
        f'<span>{label} <b>{escape(value)}</b></span>'
        for label, value in (("职业", occupation), ("地点", scene_title), ("时间", time_label)) if value
    )
    return (
        '<header class="page-head keeper-head"><div>'
        f'<p class="eyebrow">{escape(scenario_title or "我的团")}</p>'
        f'<h1>{escape(name)} {status_pill(session_status)}</h1>'
        f'<p class="case-facts">{facts}</p></div></header>'
    )


_CONDITIONS = (
    ("death_confirmed", "已死亡", "danger"), ("is_dying", "濒死", "danger"), ("is_unconscious", "昏迷", "danger"),
    ("rescue_window_open", "短时可救", "warn"), ("heavy_wound_active", "重伤", "warn"),
    ("pending_damage_context", "有伤害还没算", "warn"), ("is_stable", "已稳定", "success"),
)


def render_vitals(participant: Mapping[str, Any], state: Mapping[str, Any], *, extra_html: str = "") -> str:
    """HP, SAN, MP and Luck. Never hidden behind a tab."""
    character = participant.get("character") or {}
    attributes = character.get("attributes") or {}
    maximum = character.get("max_hit_points")
    if maximum is None:
        maximum = max(1, (int(attributes.get("constitution") or 0) + int(attributes.get("size") or 0)) // 10)
    magic_maximum = character.get("max_magic_points")
    if magic_maximum is None and attributes.get("power"):
        magic_maximum = int(attributes["power"]) // 5
    tags = [(label, tone) for key, label, tone in _CONDITIONS if state.get(key)]
    phase = (state.get("sanity_condition") or {}).get("phase")
    if phase in {"bout", "underlying"}:
        tags.append(("疯狂发作" if phase == "bout" else "潜伏疯狂", "danger" if phase == "bout" else "warn"))
    tags.extend((str(item), "warn") for key in ("status_effects", "temporary_conditions")
                for item in list(state.get(key) or [])[:4])
    stats = "".join(
        f'<div><dt>{label}</dt><dd>{escape(str(value if value is not None else "—"))}'
        + (f'<small>/{escape(str(top))}</small>' if top else "") + "</dd></div>"
        for label, value, top in (
            ("生命", state.get("current_hit_points"), maximum),
            ("理智", state.get("current_sanity"), None),
            ("魔法", state.get("current_magic_points"), magic_maximum),
            ("幸运", state.get("current_luck"), None),
        )
    )
    return (
        '<section id="investigator-vitals" class="surface vitals" aria-label="我的状态"><dl>' + stats + "</dl>"
        + ('<p class="pill-row">' + "".join(
            f'<span class="tag {tone}">{escape(label)}</span>' for label, tone in tags) + "</p>" if tags else "")
        + extra_html + "</section>"
    )


def render_skill_table(
    attributes: Sequence[tuple[str, str, int]], skills: Sequence[tuple[str, int]],
) -> str:
    """Every score with its regular, hard and extreme thresholds."""
    def row(name: str, value: int) -> str:
        if not value:
            return f'<li><span>{escape(name)}</span><b>0</b><small>不能掷</small></li>'
        regular, hard, extreme = d100_success_thresholds(value)
        return (f'<li><span>{escape(name)}</span><b>{regular}</b>'
                f'<small aria-label="困难 {hard}，极难 {extreme}">{hard} / {extreme}</small></li>')

    return (
        '<p class="helper">掷出的数不高于大字就成功，小字是困难和极难要求的数。</p>'
        '<ul class="score-list">' + "".join(row(label, value) for _, label, value in attributes) + "</ul>"
        '<ul class="score-list">' + "".join(row(name, value) for name, value in skills) + "</ul>"
    )


def render_scene_card(scene: Mapping[str, Any]) -> str:
    title = str(scene.get("title") or "").strip()
    summary = str(scene.get("summary") or "").strip()
    if not title and not summary:
        return ('<section id="investigator-visible-scene" class="surface"><h2>还没有场景</h2>'
                "<p>主持人开场后，这里会写你看到的地方。</p></section>")
    return (
        '<section id="investigator-visible-scene" class="surface">'
        f'<h2>{escape(title or "现在的场景")}</h2><p class="preserve-lines scene-prose">{escape(summary)}</p></section>'
    )


def render_inbox(items: Sequence[str]) -> str:
    """Letters, invitations and material that reached this investigator."""
    shown = [item for item in items if item and item.strip()]
    if not shown:
        return ""
    return f'<section id="investigator-inbox" class="surface"><h2>交到你手上的</h2><div class="card-list">{"".join(shown)}</div></section>'


def render_known_clues(
    clues: Sequence[Mapping[str, Any]], *, recap_href: str, handouts: Mapping[str, str] | None = None,
) -> str:
    """Every clue this investigator holds, in full."""
    handouts = handouts or {}
    entries = "".join(
        render_keeper_entry(
            str(clue.get("title") or "一条线索"),
            f'<p class="preserve-lines">{escape(str(clue.get("text") or ""))}</p>'
            + render_clue_handout(handouts.get(str(clue.get("clue_id")))),
            tags=f'<span class="tag">{escape(CLUE_STATUS_LABELS.get(clue.get("status"), "已知"))}</span>',
            expanded=len(clues) <= 3,
        )
        for clue in clues
    )
    search = (f'<a class="button-link ghost" href="{escape(recap_href, quote=True)}#investigator-recap-clues">搜索线索</a>'
              if len(clues) > 6 else "")
    return (
        '<section id="investigator-known-information" class="surface">'
        f'<div class="surface-header"><h2>我知道的线索</h2>{search}</div>'
        + (f'<div class="card-list">{entries}</div>' if entries else '<p class="empty">还没有线索。</p>')
        + "</section>"
    )


def render_requested(items: Sequence[str]) -> str:
    """Rolls and choices that are waiting for this player. Nothing here rolls by itself."""
    shown = [item for item in items if item and item.strip()]
    if not shown:
        return ""
    return ('<section id="investigator-requested" class="surface keeper-next-step">'
            f'<h2>轮到你掷骰或决定</h2><div class="card-list">{"".join(shown)}</div></section>')


def render_player_note(anchor: str, title: str, detail: str = "", extra_html: str = "", *, tone: str = "") -> str:
    return (
        f'<article id="{escape(anchor, quote=True)}" class="notice-panel {tone}"><h2>{escape(title)}</h2>'
        + (f'<p class="preserve-lines">{escape(detail)}</p>' if detail else "") + extra_html + "</article>"
    )


def render_action_extras(items: Sequence[str], *, expanded: bool = False) -> str:
    """Optional parts of an action. The drawer opens by itself once something in it is chosen."""
    shown = "".join(item for item in items if item and item.strip())
    if not shown:
        return ""
    return (f'<details class="action-extras" data-action-extras{" open" if expanded else ""}>'
            f'<summary>要去别的地方、追问某人，或拿出线索？</summary><div class="form-stack">{shown}</div></details>')


