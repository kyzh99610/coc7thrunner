from __future__ import annotations

from html import escape
from math import ceil
import re
from typing import Any, Literal, Mapping
from urllib.parse import quote, urlencode

from pydantic import BaseModel, ConfigDict, Field
from coc_runner.api.web_app_layout import local_time
from coc_runner.api.web_wound_consciousness import render_wound_consciousness
from coc_runner.api.keeper_collaboration_queue import (
    COLLABORATION_LABELS, collaboration_queue_items, render_collaboration_detail,
)


PAGE_SIZE = 10
STATUS_LABELS = {'active': '还没处理完的', 'pending': '还没看', 'acknowledged': '处理中',
                 'completed': '处理好了', 'dismissed': '不管了', 'all': '全部'}
PRIORITY_LABELS = {'high': '急', 'medium': '普通', 'low': '不急'}
CATEGORY_LABELS = {'npc_reaction': '人物回应', 'evidence_follow_up': '证据跟进',
    'scene_follow_up': '场景跟进', 'san_aftermath': '理智后续', 'combat_follow_up': '伤势后续',
    'campaign_continuity': '跨场延续', 'assignment_check': '你来跟进',
    'pushed_check_consequence': '孤注一掷的后果', 'hazard_review': '危险', 'sanity_review': '理智', 'npc_pressure': '人物施压'}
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


def _why(prompt: Mapping[str, Any]) -> str:
    """The reason written for people; rules that raised a prompt by themselves leave a code."""
    reason = str(prompt.get('trigger_reason') or '')
    return reason if re.search('[\u4e00-\u9fff]', reason) else ''


def _badges(prompt: Mapping[str, Any], scenes: Mapping[str, str]) -> str:
    """What sets this one apart; the usual state and an ordinary priority go without saying."""
    status, priority = prompt.get('status'), prompt.get('priority')
    tags = [
        (str(prompt.get('decision_label') or '') if status != 'pending' else '', ''),
        (STATUS_LABELS.get(str(status), '') if status != 'pending' and not prompt.get('decision_label') else '', ''),
        ('急' if priority == 'high' and status in ACTIVE_STATUSES else '', 'warn'),
        ('不急' if priority == 'low' and status in ACTIVE_STATUSES else '', ''),
        (CATEGORY_LABELS.get(prompt.get('category'), '其他'), ''), (scenes.get(prompt.get('scene_id'), ''), ''),
    ]
    return '<p class="pill-row">' + ''.join(
        f'<span class="tag {tone}">{escape(label)}</span>' for label, tone in tags if label) + '</p>'


def _processing_form(session_id: str, snapshot: Mapping[str, Any], prompt: Mapping[str, Any],
                     query: KeeperPromptQueueQuery) -> str:
    san = prompt.get('category') == 'san_aftermath'
    san_fields = ('<p>要定成临时疯狂，<a href="' + escape(f'/app/sessions/{quote(session_id, safe="")}/keeper#keeper-san-aftermath', quote=True)
        + '">去主持台的「伤势与理智」</a>。只是一阵失态，就写在这里：</p><div class="field-grid">'
        '<label>他有什么反应<input name="aftermath_label" maxlength="80" placeholder="例如：捂住耳朵，不肯出声" '
        f'value="{escape(str(prompt.get("aftermath_label") or ""), quote=True)}" /></label>'
        '<label>持续几回合<input name="duration_rounds" type="number" min="1" max="100" '
        f'value="{escape(str(prompt.get("duration_rounds") or ""), quote=True)}" /></label></div>') if san else ''
    can_complete = not (san and snapshot.get('status') == 'completed')
    endpoint = f'/app/sessions/{quote(session_id, safe="")}/keeper/prompts/{quote(str(prompt["prompt_id"]), safe="")}/resolve'
    action = endpoint + '?' + urlencode(query.model_dump())
    priorities = _option('', '不改', '') + ''.join(_option(key, label, '') for key, label in PRIORITY_LABELS.items())
    return (f'<form class="form-stack" method="post" action="{escape(action, quote=True)}">'
        f'<input type="hidden" name="operator_id" value="{escape(str(snapshot["keeper_id"]), quote=True)}" />'
        f'<input type="hidden" name="expected_state_version" value="{int(snapshot["state_version"])}" />'
        + san_fields
        + '<label>写一句备注（可以不写，只有你看得到）<textarea name="note" maxlength="4000" rows="2"></textarea></label>'
        '<div class="toolbar">'
        + ('<button class="button-button" name="status" value="completed" type="submit">处理好了</button>' if can_complete else '')
        + '<button class="button-button secondary" name="status" value="dismissed" type="submit">不用管了</button>'
        '<button class="button-button ghost" name="status" value="acknowledged" type="submit">正在处理，先留着</button></div>'
        '<details><summary>改急不急，或者只存备注</summary><div class="form-line">'
        f'<label>有多急<select name="priority">{priorities}</select></label>'
        '<button class="button-button ghost" type="submit">保存</button></div></details></form>')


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
    if not query.prompt and shown:
        first = shown[0]
        query = query.model_copy(update={'prompt': str(first['prompt_id'])})
    status_options = ''.join(_option(key, label, query.status) for key, label in STATUS_LABELS.items())
    category_options = _option('', '所有', query.category) + ''.join(
        _option(key, CATEGORY_LABELS.get(key, '其他'), query.category) for key in categories)
    scene_options = _option('', '所有', query.scene) + ''.join(
        _option(key, scenes.get(key, key), query.scene) for key in scene_ids)
    cards = []
    for prompt in shown:
        pid = str(prompt['prompt_id'])
        href = queue_href(session_id, effective, prompt=pid,
            source='collaboration' if prompt.get('collaboration_kind') else 'prompt') + '#keeper-prompt-detail'
        note = str((prompt.get('notes') or [''])[-1])
        preview = note[:160] + ('...' if len(note) > 160 else '')
        reason = _why(prompt)
        cards.append(f'<article class="list-card" data-keeper-prompt-id="{escape(pid, quote=True)}"'
            + (' aria-current="true">' if pid == query.prompt else '>')
            + f'<h3><a href="{escape(href, quote=True)}">{escape(str(prompt["prompt_text"]))}</a></h3>'
            + _badges(prompt, scenes) + (f'<p>{escape(reason)}</p>' if reason else '')
            + (f'<p class="helper">备注：{escape(preview)}</p>' if note else '') + '</article>')
    matches = [p for p in prompts if p['prompt_id'] == query.prompt and queue_source_matches(p, query)] if query.prompt else []
    selected = matches[0] if len(matches) == 1 else None
    if selected:
        if selected.get('collaboration_kind'):
            detail = (f'<h2>{escape(selected["prompt_text"])}</h2>'
                      + _badges(selected, scenes) + f'<p>{escape(selected["trigger_reason"])}</p>'
                      + render_collaboration_detail(session_id, snapshot, selected, effective.model_dump(), read_only=read_only))
        else:
            detail = _prompt_detail(session_id, snapshot, selected, effective, scenes, beats, shown, read_only)
    else:
        detail = ''
    return _render_queue_page(session_id, query, effective, prompts, filtered, cards, detail, page, pages,
                              status_options, category_options, scene_options, error_html)


def _prompt_detail(session_id: str, snapshot: Mapping[str, Any], selected: Mapping[str, Any],
                   effective: KeeperPromptQueueQuery, scenes: Mapping[str, str], beats: Mapping[str, str],
                   shown: list[dict[str, Any]], read_only: bool) -> str:
    terminal = selected.get('status') not in ACTIVE_STATUSES
    notes = ''.join(f'<li class="queue-note">{escape(str(note))}</li>' for note in selected.get('notes', []))
    times = ' · '.join(f'{label} {local_time(str(selected[field]))}' for field, label in [
        ('created_at', '出现'), ('acknowledged_at', '接手'), ('completed_at', '处理好'), ('dismissed_at', '放下'),
    ] if selected.get(field))
    return (f'<h2>{escape(str(selected["prompt_text"]))}</h2>' + _badges(selected, scenes)
        + ('<p class="helper">这一条不在筛选结果里，先留在这里给你看。</p>'
           if selected not in shown else '')
        + (f'<p>{escape(_why(selected))}</p>' if _why(selected) else '')
        + (f'<p>剧情：{escape(beats.get(selected["beat_id"], selected["beat_id"]))}</p>' if selected.get('beat_id') else '')
        + (f'<p>相关调查员：{escape(str(selected.get("san_actor_name") or selected.get("combat_actor_name")))}</p>'
           if selected.get('san_actor_name') or selected.get('combat_actor_name') else '')
        + f'<p class="helper">{times}</p>' + (f'<h3>备注</h3><ol>{notes}</ol>' if notes else '')
        + (f'<p>理智后续：{escape(str(selected["aftermath_label"]))} · {escape(str(selected.get("duration_rounds")))} 回合</p>'
           if selected.get('aftermath_label') else '')
        + ('<p class="helper">这条已经处理完了。</p>' if terminal else
           '<p class="helper">已经开了下一场，这里不能再改。</p>' if read_only else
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
    base = f'/app/sessions/{quote(session_id, safe="")}/keeper/prompts'
    narrowed = bool(query.search or query.category or query.scene or query.source != 'all')
    # The only thing in the list is already open beside it.
    alone = bool(detail) and [str(prompt['prompt_id']) for prompt in filtered] == [query.prompt]
    filtering = narrowed or query.status != 'active'
    empty = '没有找到。换个条件，或者看全部。' if filtering else '都处理完了。'
    return (
        '<section class="page-head"><h1>待办</h1>'
        '<p>剧本提醒、受惊之后的事，还有玩家想互相转告的话，都在这里。先处理哪条都行。</p>'
        f'<div class="toolbar"><a class="button-link ghost" href="/app/sessions/{quote(session_id, safe="")}/keeper">← 回到主持台</a></div></section>'
        + error_html + f'<section class="surface"><form method="get" action="{base}" role="search" aria-label="查找待办">'
        '<div class="form-line">'
        f'<label>看哪些<select name="status">{status_options}</select></label>'
        f'<label>找什么<input name="search" type="search" maxlength="120" value="{escape(query.search, quote=True)}" placeholder="内容或备注里的词" /></label>'
        '<button class="button-button secondary" type="submit">查找</button>'
        + (f'<a class="button-link ghost" href="{base}">还原</a>' if filtering else '') + '</div>'
        f'<details{" open" if narrowed and not query.search else ""}><summary>更多条件</summary><div class="field-grid">'
        '<label>从哪来<select name="source">' + ''.join(_option(key, label, query.source) for key, label in
            [('all', '全部'), ('prompt', '剧本和规则的提醒'), ('collaboration', '玩家想转告的')]) + '</select></label>'
        f'<label>哪一类<select name="category">{category_options}</select></label>'
        f'<label>哪个地点<select name="scene">{scene_options}</select></label></div></details></form></section>'
        + ('<div>' if alone else '<div class="prompt-queue-layout">')
        + ('' if alone else '<section id="keeper-prompt-list" class="surface"><div class="surface-header">'
           f'<h2>{len(filtered)} 条</h2>'
           + (f'<span class="helper">第 {page} / {pages} 页</span>' if pages > 1 else '') + '</div>'
           + ('<div class="card-list">' + ''.join(cards) + '</div>' if cards else f'<p class="empty">{empty}</p>')
           + (f'<nav aria-label="待办分页" class="toolbar">{"".join(paging)}</nav>' if paging else '') + '</section>')
        + (f'<section class="surface prompt-queue-detail" id="keeper-prompt-detail" tabindex="-1"'
           + (f' data-keeper-prompt-id="{escape(query.prompt, quote=True)}"' if alone else '') + f'>{detail}</section>' if detail else '')
        + '</div>')
