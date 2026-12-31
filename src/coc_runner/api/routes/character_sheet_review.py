from __future__ import annotations

from html import escape
import json
from typing import Mapping
from urllib.parse import parse_qsl, quote

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from coc_runner.api.dependencies import get_knowledge_service
from coc_runner.api.character_form import complete_weapon_lines
from coc_runner.api.web_app_layout import local_time, render_web_app_shell
from coc_runner.api.web_character_editor import render_weapon_fields
from coc_runner.api.web_navigation import render_keeper_sidebar
from coc_runner.api.web_problems import explain, field_message
from coc_runner.application.imported_character_review import (
    ImportedCharacterReviewDraft,
    ImportedCharacterReviewPreview,
    imported_character_fingerprint,
    preview_imported_character_review,
    require_imported_character,
    require_imported_character_version,
)
from coc_runner.application.investigator_creation import (
    format_manual_melee_weapon_lines,
    format_manual_weapon_lines,
    parse_manual_melee_weapon_lines,
    parse_manual_weapon_lines,
)
from coc_runner.application.knowledge_service import KnowledgeService
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import CharacterAttributes
from knowledge.schemas import KnowledgeSourceState


router = APIRouter()
ATTRIBUTE_LABELS = {
    "strength": "力量 STR", "constitution": "体质 CON", "size": "体型 SIZ",
    "dexterity": "敏捷 DEX", "appearance": "外貌 APP", "intelligence": "智力 INT",
    "power": "意志 POW", "education": "教育 EDU",
}
IDENTITY_LABELS = {
    "investigator_name": "名字", "occupation": "职业", "player_name": "谁来扮演",
    "era": "年代", "age": "年龄", "sex": "性别或称呼", "residence": "住在哪里",
    "hometown": "老家",
}
STAT_LABELS = {
    "hp": "生命", "hp_max": "生命上限", "mp": "魔法", "san": "理智",
    "luck": "幸运", "armor": "护甲",
}
TEXT_LABELS = {
    "skills_text": "技能和成功率",
    "inventory_text": "物品，一行一件",
    "background_traits": "背景（本人和主持人看得到）",
    "campaign_notes": "自己的笔记（本人和主持人看得到）",
    "secrets": "只有主持人看得到的秘密",
}
CHANGE_LABELS = {
    **IDENTITY_LABELS, **TEXT_LABELS, "core_stats": "属性", "derived_stats": "现在的数值",
    "skills": "技能", "starting_inventory": "物品", "weapons": "枪", "melee_weapons": "近战武器",
}
WEAPON_FIELDS = ("weapons_text", "melee_weapons_text")
FORM_FIELDS = {
    *IDENTITY_LABELS, *ATTRIBUTE_LABELS, *STAT_LABELS, *TEXT_LABELS, *WEAPON_FIELDS,
    "expected_fingerprint", "reviewer_name", "review_note", "keeper_review_confirmed", "intent",
}


def imported_character_review_values(source: KnowledgeSourceState) -> dict[str, str]:
    extraction = require_imported_character(source)
    values = {
        key: str(getattr(extraction, key) if getattr(extraction, key) is not None else "")
        for key in (*IDENTITY_LABELS, "background_traits", "campaign_notes", "secrets")
    }
    values.update({key: str(extraction.core_stats.get(key, "")) for key in ATTRIBUTE_LABELS})
    values.update({key: str(extraction.derived_stats.get(key, "")) for key in STAT_LABELS})
    armor = extraction.derived_stats.get("armor", 0)
    values["armor"] = str(armor if isinstance(armor, int) else 0)
    stats = extraction.core_stats
    rule = max(1, (stats.get("constitution", 0) + stats.get("size", 0)) // 10)
    limit = extraction.derived_stats.get("hp_max")
    values["hp_max"] = str(max(rule, limit) if isinstance(limit, int) else rule)
    values["skills_text"] = "\n".join(f"{key}={value}" for key, value in extraction.skills.items())
    values["inventory_text"] = "\n".join(extraction.starting_inventory)
    values["weapons_text"] = format_manual_weapon_lines(extraction.weapons)
    values["melee_weapons_text"] = format_manual_melee_weapon_lines(extraction.melee_weapons)
    values["expected_fingerprint"] = imported_character_fingerprint(source)
    return values


def review_draft_from_form(values: Mapping[str, str]) -> ImportedCharacterReviewDraft:
    skills: dict[str, int] = {}
    for number, raw_line in enumerate(values.get("skills_text", "").splitlines(), 1):
        if not raw_line.strip():
            continue
        name, separator, score = raw_line.partition("=")
        name = name.strip()
        if not separator or not name or not score.strip().isascii() or not score.strip().isdigit():
            raise ValueError(f"第 {number} 项技能还缺名字，或者成功率不是 0 到 100 的整数。")
        if name in skills:
            raise ValueError(f"“{name}”写了两次，请只留一项。")
        if len(score.strip()) > 3:
            raise ValueError(f"“{name}”要在 0 到 100 之间。")
        skills[name] = int(score.strip())
    attributes = CharacterAttributes.model_validate({key: values.get(key, "") for key in ATTRIBUTE_LABELS})

    def armed(name: str) -> str:
        return complete_weapon_lines(values.get(name, ""), attributes=attributes, skills=skills)

    return ImportedCharacterReviewDraft.model_validate({
        "weapons": parse_manual_weapon_lines(armed("weapons_text")) if "weapons_text" in values else None,
        "melee_weapons": parse_manual_melee_weapon_lines(armed("melee_weapons_text")) if "melee_weapons_text" in values else None,
        **{key: values.get(key, "") for key in IDENTITY_LABELS},
        **{key: values.get(key, "") for key in STAT_LABELS},
        **{key: values.get(key, "") for key in ("background_traits", "campaign_notes", "secrets")},
        "attributes": attributes,
        "skills": skills,
        "starting_inventory": [line.strip() for line in values.get("inventory_text", "").splitlines() if line.strip()],
        "reviewer_name": values.get("reviewer_name", "").strip() or "主持人",
        "review_note": values.get("review_note", ""),
        "keeper_review_confirmed": values.get("keeper_review_confirmed") == "confirmed",
    })


def _review_error(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        labels = {**CHANGE_LABELS, **ATTRIBUTE_LABELS, **STAT_LABELS}
        said = []
        for item in exc.errors():
            where = [str(part) for part in item["loc"]]
            name = labels.get(where[-1] if where else "") or (
                f"技能“{where[-1]}”" if "skills" in where else labels.get(where[0]) if where else "")
            said.append(f"{name or '有一项'}{field_message(item)}")
        return "".join(dict.fromkeys(said))
    told = explain(exc)
    return str(told["message"]) if isinstance(told, dict) else told


def _changes(source: KnowledgeSourceState, preview: ImportedCharacterReviewPreview) -> str:
    previous, approved = require_imported_character(source).model_dump(), preview.extraction.model_dump()
    rows: list[tuple[str, object, object]] = []
    for key in preview.changed_fields:
        before, after = previous.get(key), approved.get(key)
        if isinstance(before, dict) and isinstance(after, dict):
            names = {**ATTRIBUTE_LABELS, **STAT_LABELS}
            rows += [(names.get(name, name), before.get(name), after.get(name))
                     for name in dict.fromkeys([*before, *after]) if before.get(name) != after.get(name)]
        elif key in {"weapons", "melee_weapons"}:
            rows.append((CHANGE_LABELS[key], [one["name"] for one in before or []], [one["name"] for one in after or []]))
        else:
            rows.append((CHANGE_LABELS.get(key, key), before, after))

    def shown(value: object) -> str:
        text = "、".join(str(item) for item in value) if isinstance(value, list) else str("" if value is None else value)
        return escape(text) or "空着"

    listed = "".join(f"<li>{escape(label)}：{shown(before)} → {shown(after)}</li>" for label, before, after in rows)
    return (
        '<section class="notice-panel" id="character-review-preview"><h2>还没保存</h2>'
        + (f"<p>会改这些：</p><ul>{listed}</ul>" if listed else "<p>和卡上读出来的一样，没有改动。</p>")
        + f"<p>生命最多 {preview.character.max_hit_points}，魔法最多 {preview.character.max_magic_points}，"
        f"理智最多 {preview.maximum_sanity}，移动力 {preview.character.movement_rate}。</p></section>"
    )


def render_imported_character_review(
    source: KnowledgeSourceState,
    *,
    values: Mapping[str, str] | None = None,
    preview: ImportedCharacterReviewPreview | None = None,
    error: str | None = None,
    status_code: int = 200,
) -> HTMLResponse:
    extraction = require_imported_character(source)
    form = imported_character_review_values(source) if values is None else values

    def box(key: str, label: str, *, numeric: bool = False) -> str:
        low, high = (15, 99) if key == "age" else (1, 99) if key in ATTRIBUTE_LABELS else (0, 99)
        limits = f'min="{low}" max="{high}" inputmode="numeric"' if numeric else 'maxlength="80"'
        required = " required" if numeric or key in {"investigator_name", "occupation", "era"} else ""
        return (f'<label>{escape(label)}<input name="{key}" type="{"number" if numeric else "text"}" {limits}{required} '
                f'value="{escape(form.get(key, ""), quote=True)}" /></label>')

    def area(key: str, rows: int, more: str = "") -> str:
        return (f'<label>{escape(TEXT_LABELS[key])}<textarea name="{key}" rows="{rows}" maxlength="12000"{more}>'
                f'{escape(form.get(key, ""))}</textarea></label>')

    def group(title: str, content: str, *, grid: str = "") -> str:
        inner = f'<div class="field-grid {grid}">{content}</div>' if grid else content
        return f'<section class="surface form-stack"><h2>{title}</h2>{inner}</section>'

    cells = escape(json.dumps((("技能", "text", ""), ("成功率", "number", "")), ensure_ascii=False), quote=True)
    warnings = "".join(f"<li>{escape(item)}</li>" for item in source.character_sheet_review.warnings)
    history = "".join(
        f"<li>{local_time(item.reviewed_at.isoformat())} {escape(item.reviewer_name)}"
        + (f"：{escape(item.review_note)}" if item.review_note else "") + "</li>"
        for item in source.character_sheet_revisions)
    original = source.character_sheet_revisions[0].previous_extraction if history else extraction
    body = f"""
    <header class="page-head"><h1>检查导入的人物卡</h1><p>对着原来的卡看一遍，读错的地方改过来。</p></header>
    {f'<section class="detail-error" role="alert"><h2>没有保存</h2><p>{escape(error)}</p></section>' if error else ""}
    {_changes(source, preview) if preview is not None else ""}
    <form method="post" action="/app/knowledge/{quote(source.source_id)}/review-character-sheet" class="character-layout" data-no-draft>
      <input type="hidden" name="expected_fingerprint" value="{escape(form.get('expected_fingerprint', ''), quote=True)}" />
      <input type="hidden" name="keeper_review_confirmed" value="confirmed" />
      <div class="card-list">
        {group("这个人是谁", "".join(box(key, label, numeric=key == "age") for key, label in IDENTITY_LABELS.items()), grid="attribute-grid")}
        {group("属性", "".join(box(key, label, numeric=True) for key, label in ATTRIBUTE_LABELS.items()), grid="attribute-grid")}
        {group("现在的数值", "".join(box(key, label, numeric=True) for key, label in STAT_LABELS.items())
               + '<p class="helper">空着的请补上。理智最多 99 减去克苏鲁神话。主持人奖励过生命的，把上限写高一点。</p>', grid="attribute-grid")}
        {group("技能", area("skills_text", 12, f' data-cells="{cells}" data-mark="=" data-most="120" data-add="＋ 加一项技能"'))}
        {group("武器", render_weapon_fields(form.get("weapons_text", ""), form.get("melee_weapons_text", "")))}
        {group("带着什么", area("inventory_text", 5))}
        {group("背景和秘密", area("background_traits", 6) + area("campaign_notes", 4) + area("secrets", 4))}
      </div>
      <aside class="surface card-now form-stack" aria-label="保存">
        {f'<h2>读卡时有疑问的地方</h2><ul class="todo">{warnings}</ul>' if warnings else '<h2>都读出来了</h2>'}
        <label>谁检查的<input name="reviewer_name" maxlength="80" value="{escape(form.get('reviewer_name') or '主持人', quote=True)}" /></label>
        <label>备注（可以不填）<textarea name="review_note" rows="2" maxlength="1200">{escape(form.get('review_note', ''))}</textarea></label>
        <div class="toolbar"><button type="submit" name="intent" value="save" class="button-button">检查好了，保存</button>
          <button type="submit" name="intent" value="preview" class="button-button secondary">看看改了什么</button>
          <a class="button-link ghost" href="/app/knowledge/{quote(source.source_id)}">不改了</a></div>
        <p class="helper">已经开始的团不受影响。</p>
        {f'<details><summary>检查过 {len(source.character_sheet_revisions)} 次</summary><ol>{history}</ol><p class="helper">最初读到的是 {escape(original.investigator_name)}，{escape(original.occupation or "没写职业")}。</p></details>' if history else ""}
      </aside>
    </form>
    """
    return _shell("检查导入的人物卡", body, status_code)


def _shell(title: str, body: str, status_code: int) -> HTMLResponse:
    response = render_web_app_shell(
        title=title, sidebar_html=render_keeper_sidebar(None, active_section="knowledge"), body_html=body, status_code=status_code)
    response.headers["Cache-Control"] = "no-store"
    return response


def _error_page(error: str, status_code: int) -> HTMLResponse:
    return _shell(
        "这张人物卡打不开",
        f'<header class="page-head"><h1>这张人物卡打不开</h1><p>{escape(error)}</p>'
        '<div class="toolbar"><a class="button-link" href="/app/knowledge">回到人物卡与资料</a></div></header>', status_code)


@router.get("/knowledge/{source_id}/review-character-sheet", response_class=HTMLResponse)
def get_imported_character_review(
    source_id: str, service: KnowledgeService = Depends(get_knowledge_service),
) -> HTMLResponse:
    try:
        return render_imported_character_review(service.get_source(source_id))
    except (LookupError, ValueError) as exc:
        return _error_page(_review_error(exc), 404 if isinstance(exc, LookupError) else 400)


async def _read_review_form(request: Request) -> dict[str, str]:
    if request.headers.get("content-type", "").split(";")[0] != "application/x-www-form-urlencoded":
        raise ValueError("这次没有保存。请刷新页面再试。")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 256 * 1024:
            raise ValueError("文字太长了，没有保存。请缩短一些再试。")
    pairs = parse_qsl(body.decode("utf-8"), keep_blank_values=True, max_num_fields=60)
    if len(pairs) != len({key for key, _ in pairs}) or any(key not in FORM_FIELDS for key, _ in pairs):
        raise ValueError("这次没有保存。请刷新页面再试。")
    return dict(pairs)


@router.post("/knowledge/{source_id}/review-character-sheet", response_class=HTMLResponse, response_model=None)
async def post_imported_character_review(
    source_id: str, request: Request, service: KnowledgeService = Depends(get_knowledge_service),
) -> HTMLResponse | RedirectResponse:
    source: KnowledgeSourceState | None = None
    values: dict[str, str] | None = None
    try:
        source = service.get_source(source_id)
        require_imported_character(source)
        values = await _read_review_form(request)
        require_imported_character_version(source, values.get("expected_fingerprint", ""))
        draft = review_draft_from_form(values)
        intent = values.get("intent", "preview")
        if intent == "preview":
            return render_imported_character_review(source, values=values, preview=preview_imported_character_review(source, draft))
        if intent != "save":
            raise ValueError("这次没有保存。请刷新页面再试。")
        await run_in_threadpool(
            service.review_imported_character, source_id, draft,
            expected_fingerprint=values.get("expected_fingerprint", ""),
        )
        return RedirectResponse(f"/app/knowledge/{quote(source_id)}?review_result=confirmed", status_code=303)
    except (LookupError, ValueError, ConflictError) as exc:
        code = 404 if isinstance(exc, LookupError) else 409 if isinstance(exc, ConflictError) else 400
        if source is not None and values is not None:
            return render_imported_character_review(source, values=values, error=_review_error(exc), status_code=code)
        return _error_page(_review_error(exc), code)
