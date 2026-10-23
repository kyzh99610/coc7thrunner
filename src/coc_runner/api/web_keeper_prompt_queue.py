from __future__ import annotations

from html import escape
from math import ceil
from typing import Any, Literal, Mapping
from urllib.parse import quote, urlencode

from pydantic import BaseModel, ConfigDict, Field
from coc_runner.api.web_wound_consciousness import render_wound_consciousness
from coc_runner.api.keeper_collaboration_queue import (
    COLLABORATION_LABELS, collaboration_queue_items, render_collaboration_detail,
)


PAGE_SIZE = 10
STATUS_LABELS = {'active': '待处理与处理中', 'pending': '待处理', 'acknowledged': '处理中',
                 'completed': '已处理', 'dismissed': '已关闭', 'all': '全部记录'}
PRIORITY_LABELS = {'high': '高', 'medium': '中', 'low': '低'}
CATEGORY_LABELS = {'npc_reaction': 'NPC 回应', 'evidence_follow_up': '证据跟进',
    'scene_follow_up': '场景跟进', 'san_aftermath': '理智后续', 'combat_follow_up': '伤势后续',
    'campaign_continuity': '跨场延续', 'assignment_check': '人工跟进'}
CATEGORY_LABELS |= COLLABORATION_LABELS
ACTIVE_STATUSES = {'pending', 'acknowledged'}


class KeeperPromptQueueQuery(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)

    status: Literal['active', 'pending', 'acknowledged', 'completed', 'dismissed', 'all'] = 'active'
    search: str = Field(default='', max_length=120)
    category: str = Field(default='', max_length=120)
    scene: str = Field(default='', max_length=160)
    page: int = Field(default=1, ge=1, le=10000)
    prompt: str = Field(default='', max_length=160)
    source: Literal['all', 'prompt', 'collaboration'] = 'all'


def queue_href(session_id: str, query: KeeperPromptQueueQuery, **changes: object) -> str:
    values = query.model_dump() | changes
    params = {key: value for key, value in values.items() if value not in ('', None)}
    return f'/app/sessions/{quote(session_id, safe="")}/keeper/prompts?' + urlencode(params)


def _option(value: str, label: str, selected: str) -> str:
    return f'<option value="{escape(value, quote=True)}" {"selected" if value == selected else ""}>{escape(label)}</option>'


def _text(prompt: Mapping[str, Any], scenes: Mapping[str, str]) -> str:
    return ' '.join(str(value or '') for value in [prompt.get('prompt_text'), prompt.get('trigger_reason'),
        prompt.get('category'), CATEGORY_LABELS.get(prompt.get('category'), ''), scenes.get(prompt.get('scene_id'), ''),
        prompt.get('san_actor_name'), prompt.get('combat_actor_name'), prompt.get('aftermath_label'),
        *prompt.get('notes', [])]).casefold()


def _matches(prompt: Mapping[str, Any], query: KeeperPromptQueueQuery, scenes: Mapping[str, str]) -> bool:
    return (queue_source_matches(prompt, query)
        and (query.status == 'all' or (prompt.get('status') in ACTIVE_STATUSES if query.status == 'active'
                else prompt.get('status') == query.status))
        and (not query.category or prompt.get('category') == query.category)
        and (not query.scene or prompt.get('scene_id') == query.scene)
        and (not query.search or query.search.casefold() in _text(prompt, scenes)))


def queue_source_matches(item: Mapping[str, Any], query: KeeperPromptQueueQuery) -> bool:
    return query.source == 'all' or bool(item.get('collaboration_kind')) == (query.source == 'collaboration')


def _badges(prompt: Mapping[str, Any], scenes: Mapping[str, str]) -> str:
    labels = [prompt.get('decision_label') or STATUS_LABELS.get(prompt.get('status'), '未知状态'),
        *([] if prompt.get('collaboration_kind') else [PRIORITY_LABELS.get(prompt.get('priority'), '中') + '优先级']),
        CATEGORY_LABELS.get(prompt.get('category'), '其他待办'),
        scenes.get(prompt.get('scene_id'), '未指定地点')]
    return '<div class="toolbar">' + ''.join(f'<span class="tag">{escape(label)}</span>' for label in labels) + '</div>'


def _processing_form(session_id: str, snapshot: Mapping[str, Any], prompt: Mapping[str, Any],
                     query: KeeperPromptQueueQuery) -> str:
    san = prompt.get('category') == 'san_aftermath'
    san_fields = (f'<label>人工确认的理智后续标签<input name="aftermath_label" maxlength="80" '
        f'value="{escape(str(prompt.get("aftermath_label") or ""), quote=True)}" /></label>'
        '<label>持续回合<input name="duration_rounds" type="number" min="1" max="100" '
        f'value="{escape(str(prompt.get("duration_rounds") or ""), quote=True)}" /></label>'
        '<p class="helper">理智后续标为已处理前，必须填写人工裁定的标签和持续回合；不会替调查员决定行动。</p>') if san else ''
    can_complete = not (san and snapshot.get('status') == 'completed')
    endpoint = f'/app/sessions/{quote(session_id, safe="")}/keeper/prompts/{quote(str(prompt["prompt_id"]), safe="")}/resolve'
    action = endpoint + '?' + urlencode(query.model_dump())
    priorities = _option('', '不调整优先级', '') + ''.join(_option(key, label + '优先级', '') for key, label in PRIORITY_LABELS.items())
    return (f'<form class="form-stack" method="post" action="{escape(action, quote=True)}">'
        f'<input type="hidden" name="operator_id" value="{escape(str(snapshot["keeper_id"]), quote=True)}" />'
        f'<input type="hidden" name="expected_state_version" value="{int(snapshot["state_version"])}" />'
        '<h3>人工处理</h3><p class="helper">仅提交此页版本。另一页已更新时会拒绝旧页，不会自动重试。</p>'
        f'<label>调整优先级（可选）<select name="priority">{priorities}</select></label>'
        '<label>Keeper 备注（可选，仅主持人可见）<textarea name="note" maxlength="4000" rows="4"></textarea></label>'
        + san_fields + '<div class="toolbar">'
        '<button class="button-button ghost" type="submit">保存备注 / 优先级</button>'
        '<button class="button-button secondary" name="status" value="acknowledged" type="submit">接手处理</button>'
        + ('<button class="button-button" name="status" value="completed" type="submit">确认已处理</button>' if can_complete else '')
        + '<button class="button-button danger" name="status" value="dismissed" type="submit">关闭此待办</button>'
        '</div><p class="helper">关闭待办表示不再保留此提醒，不等于完成相关调查，也不能在此重新打开。'
        '标为已处理不会自动治疗、修改骰点或公开线索。</p></form>')


def render_keeper_prompt_queue(
    *, session_id: str, snapshot: Mapping[str, Any], keeper_view: Mapping[str, Any],
    query: KeeperPromptQueueQuery, read_only: bool = False, error_html: str = '',
) -> str:
    prompts = list((keeper_view.get('progress_state') or {}).get('queued_kp_prompts') or [])
    prompts += collaboration_queue_items(snapshot)
    scenes = {scene['scene_id']: str(scene.get('title') or scene['scene_id'])
              for scene in (keeper_view.get('scenario') or {}).get('scenes', [])}
    beats = {beat['beat_id']: str(beat.get('title') or beat['beat_id'])
             for beat in (keeper_view.get('scenario') or {}).get('beats', [])}
    filtered = [prompt for prompt in prompts if _matches(prompt, query, scenes)]
    if query.status in {'active', *ACTIVE_STATUSES}:
        # Prompts from one consequence batch share a timestamp; retain their story order.
        filtered.sort(key=lambda p: ({'high': 0, 'medium': 1, 'low': 2}.get(p.get('priority'), 1),
                                     str(p.get('created_at') or '')))
    else:
        filtered.sort(key=lambda p: (str(p.get('updated_at') or ''), str(p['prompt_id'])), reverse=True)
    pages = max(1, ceil(len(filtered) / PAGE_SIZE))
    page = min(query.page, pages)
    effective = query.model_copy(update={'page': page})
    shown = filtered[(page - 1) * PAGE_SIZE:page * PAGE_SIZE]
    categories = sorted({str(p.get('category') or '') for p in prompts} - {''})
    scene_ids = sorted({str(p.get('scene_id') or '') for p in prompts} - {''})
    if query.category and query.category not in categories:
        categories.append(query.category)
    if query.scene and query.scene not in scene_ids:
        scene_ids.append(query.scene)
    status_options = ''.join(_option(key, label, query.status) for key, label in STATUS_LABELS.items())
    category_options = _option('', '所有类别', query.category) + ''.join(
        _option(key, CATEGORY_LABELS.get(key, '其他 · ' + key), query.category) for key in categories)
    scene_options = _option('', '所有地点', query.scene) + ''.join(
        _option(key, scenes.get(key, key), query.scene) for key in scene_ids)
    cards = []
    for prompt in shown:
        pid = str(prompt['prompt_id'])
        href = queue_href(session_id, effective, prompt=pid,
            source='collaboration' if prompt.get('collaboration_kind') else 'prompt') + '#keeper-prompt-detail'
        note = str((prompt.get('notes') or [''])[-1])
        preview = note[:160] + ('...' if len(note) > 160 else '')
        cards.append(f'<article class="list-card" data-keeper-prompt-id="{escape(pid, quote=True)}">'
            f'<h3><a href="{escape(href, quote=True)}">{escape(str(prompt["prompt_text"]))}</a></h3>'
            + _badges(prompt, scenes) + f'<p>{escape(str(prompt.get("trigger_reason") or "人工跟进"))}</p>'
            + (f'<p class="helper">最近备注：{escape(preview)}</p>' if note else '') + '</article>')
    matches = [p for p in prompts if p['prompt_id'] == query.prompt and queue_source_matches(p, query)] if query.prompt else []
    selected = matches[0] if len(matches) == 1 else None
    if selected:
        if selected.get('collaboration_kind'):
            detail = (f'<p class="eyebrow">当前选中交流申请</p><h2>{escape(selected["prompt_text"])}</h2>'
                      + _badges(selected, scenes) + f'<p>{escape(selected["trigger_reason"])}</p>'
                      + render_collaboration_detail(session_id, snapshot, selected, effective.model_dump(), read_only=read_only))
        else:
            detail = _prompt_detail(session_id, snapshot, selected, effective, scenes, beats, shown, read_only)
    else:
        detail = '<h2>选择一条待办</h2><p>可直接打开任意条目，查看完整备注并进行人工处理，无需先关闭前面的条目。</p>'
    return _render_queue_page(session_id, query, effective, prompts, filtered, cards, detail, page, pages,
                              status_options, category_options, scene_options, error_html)


def _prompt_detail(session_id: str, snapshot: Mapping[str, Any], selected: Mapping[str, Any],
                   effective: KeeperPromptQueueQuery, scenes: Mapping[str, str], beats: Mapping[str, str],
                   shown: list[dict[str, Any]], read_only: bool) -> str:
    terminal = selected.get('status') not in ACTIVE_STATUSES
    notes = ''.join(f'<li class="queue-note">{escape(str(note))}</li>' for note in selected.get('notes', []))
    timestamps = ''.join(f'<p class="helper">{label}：{escape(str(selected[field]))}</p>' for field, label in [
        ('created_at', '建立'), ('acknowledged_at', '接手'), ('completed_at', '处理完成'), ('dismissed_at', '关闭'),
    ] if selected.get(field))
    return ('<p class="eyebrow">当前选中待办</p>'
        f'<h2>{escape(str(selected["prompt_text"]))}</h2>' + _badges(selected, scenes)
        + ('<p class="helper">此条不在当前筛选页中；仍显示所选记录，不会隐去刚处理的结果。</p>'
           if selected not in shown else '')
        + f'<p>{escape(str(selected.get("trigger_reason") or "没有额外触发说明。"))}</p>'
        + (f'<p>剧情节点：{escape(beats.get(selected["beat_id"], selected["beat_id"]))}</p>' if selected.get('beat_id') else '')
        + (f'<p>相关调查员：{escape(str(selected.get("san_actor_name") or selected.get("combat_actor_name")))}</p>'
           if selected.get('san_actor_name') or selected.get('combat_actor_name') else '')
        + timestamps + '<h3>已保存的 Keeper 备注</h3>' + (f'<ol>{notes}</ol>' if notes else '<p class="empty">尚无备注。</p>')
        + (f'<p>理智后续：{escape(str(selected["aftermath_label"]))} · {escape(str(selected.get("duration_rounds")))} 回合</p>'
           if selected.get('aftermath_label') else '')
        + ('<p class="helper">此条已结束，仅供回顾；没有重新执行任何处理。</p>' if terminal else
           '<p class="helper">本场已续接到后续会话，来源记录只读，不能在此补改。</p>' if read_only else
           render_wound_consciousness(session_id, snapshot, selected)
           + _processing_form(session_id, snapshot, selected, effective)))


def _render_queue_page(session_id: str, query: KeeperPromptQueueQuery, effective: KeeperPromptQueueQuery,
                       prompts: list[dict[str, Any]], filtered: list[dict[str, Any]], cards: list[str], detail: str,
                       page: int, pages: int, status_options: str, category_options: str,
                       scene_options: str, error_html: str) -> str:
    paging = []
    for number, label in [(page - 1, '上一页'), (page + 1, '下一页')]:
        if 1 <= number <= pages:
            paging.append(f'<a class="button-link ghost" href="{escape(queue_href(session_id, effective, page=number), quote=True)}#keeper-prompt-list">{label}</a>')
    active = sum(p.get('status') in ACTIVE_STATUSES for p in prompts)
    base = f'/app/sessions/{quote(session_id, safe="")}/keeper/prompts'
    return ('''<style>
      .prompt-queue-layout{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:20px;align-items:start}
      .prompt-queue-detail{position:sticky;top:16px;overflow-wrap:anywhere}
      .queue-filters{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
      .queue-note{white-space:pre-wrap;overflow-wrap:anywhere;margin-bottom:12px}
      .prompt-queue-layout h3,.prompt-queue-layout p{overflow-wrap:anywhere}
      @media(max-width:850px){.prompt-queue-layout,.queue-filters{grid-template-columns:1fr}.prompt-queue-detail{position:static}}
      </style>'''
        f'<section class="page-head"><p class="eyebrow">Keeper 主持工具</p><h1>完整待办</h1>'
        '<p>查找提醒，审阅线索分享、NPC 转述与笔记摘要，并回顾保存的决定。查看或筛选不会修改存档，不调用 AI。</p>'
        f'<div class="toolbar"><a class="button-link ghost" href="/app/sessions/{quote(session_id, safe="")}/keeper">返回主持台</a>'
        f'<span class="tag">待处理与处理中 {active}</span><span class="tag">已结束 {len(prompts) - active}</span></div></section>'
        + error_html + f'<section class="surface"><form class="queue-filters" method="get" action="{base}">'
        f'<label>待办状态<select name="status">{status_options}</select></label>'
        '<label>待办来源<select name="source">' + ''.join(_option(key, label, query.source) for key, label in
            [('all', '提醒与玩家交流'), ('prompt', 'Keeper 提醒'), ('collaboration', '玩家交流申请')]) + '</select></label>'
        f'<label>搜索内容 / 备注<input name="search" maxlength="120" value="{escape(query.search, quote=True)}" /></label>'
        f'<label>类别<select name="category">{category_options}</select></label>'
        f'<label>地点<select name="scene">{scene_options}</select></label>'
        '<div class="toolbar"><button class="button-button secondary" type="submit">筛选待办</button>'
        f'<a class="button-link ghost" href="{base}">清除筛选</a></div></form></section>'
        f'<div class="prompt-queue-layout"><section id="keeper-prompt-list" class="surface"><h2>筛选结果</h2>'
        f'<p>共 {len(filtered)} 条 · 第 {page} / {pages} 页 · 每页最多 {PAGE_SIZE} 条</p>'
        + ('<p class="helper">原页已超出结果范围，已显示最后一页。</p>' if page != query.page else '')
        + '<div class="card-list">' + (''.join(cards) or '<p class="empty">没有符合条件的待办。可清除筛选或查看已处理记录。</p>')
        + '</div><nav aria-label="待办分页" class="toolbar">' + ''.join(paging) + '</nav></section>'
        '<section class="surface prompt-queue-detail" id="keeper-prompt-detail" tabindex="-1">' + detail + '</section></div>')
