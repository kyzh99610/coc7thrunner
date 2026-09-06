from __future__ import annotations

from html import escape
from typing import Mapping
from urllib.parse import parse_qsl, quote

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from coc_runner.api.dependencies import get_knowledge_service
from coc_runner.api.web_app_layout import render_web_app_shell
from coc_runner.application.imported_character_review import (
    ImportedCharacterReviewDraft,
    ImportedCharacterReviewPreview,
    imported_character_fingerprint,
    preview_imported_character_review,
    require_imported_character,
    require_imported_character_version,
)
from coc_runner.application.investigator_creation import (
    MANUAL_INVESTIGATOR_RULE_REFERENCE,
    MANUAL_INVESTIGATOR_TEMPLATE_REFERENCE,
    format_manual_melee_weapon_lines,
    format_manual_weapon_lines,
)
from coc_runner.application.knowledge_service import KnowledgeService
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.character_sheet_review import IMPORTED_CHARACTER_SANITY_RULE_REFERENCE
from knowledge.schemas import KnowledgeSourceState


router = APIRouter()
ATTRIBUTE_LABELS = {
    "strength": "力量 STR", "constitution": "体质 CON", "size": "体型 SIZ",
    "dexterity": "敏捷 DEX", "appearance": "外貌 APP", "intelligence": "智力 INT",
    "power": "意志 POW", "education": "教育 EDU",
}
IDENTITY_LABELS = {
    "investigator_name": "调查员姓名", "occupation": "职业", "player_name": "玩家姓名",
    "era": "时代", "age": "年龄", "sex": "性别 / 称谓", "residence": "居住地",
    "hometown": "故乡",
}
STAT_LABELS = {
    "hp": "当前生命 HP", "mp": "当前魔法 MP", "san": "当前理智 SAN",
    "luck": "幸运 Luck", "armor": "护甲",
}
TEXT_LABELS = {
    "skills_text": "技能（每行：技能名=最终值）",
    "inventory_text": "随身装备（每行一项）",
    "background_traits": "调查员背景（本人和 Keeper 可见）",
    "campaign_notes": "调查员私有备注（本人和 Keeper 可见）",
    "secrets": "Keeper-only 秘密（不公开给调查员）",
}
CHANGE_LABELS = {
    **IDENTITY_LABELS, **TEXT_LABELS, "core_stats": "核心属性", "derived_stats": "当前数值",
    "skills": "技能", "starting_inventory": "随身装备",
}
FORM_FIELDS = {
    *IDENTITY_LABELS, *ATTRIBUTE_LABELS, *STAT_LABELS, *TEXT_LABELS,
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
    values["armor"] = str(extraction.derived_stats.get("armor", 0))
    values["skills_text"] = "\n".join(f"{key}={value}" for key, value in extraction.skills.items())
    values["inventory_text"] = "\n".join(extraction.starting_inventory)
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
            raise ValueError(f"技能第 {number} 行须为“技能名=0到100的整数”。")
        if name in skills:
            raise ValueError(f"技能第 {number} 行重复；请为每个技能只保留一个值。")
        if len(score.strip()) > 3:
            raise ValueError(f"技能第 {number} 行的数值不在 0–100 范围内。")
        skills[name] = int(score.strip())
    return ImportedCharacterReviewDraft.model_validate({
        **{key: values.get(key, "") for key in IDENTITY_LABELS},
        **{key: values.get(key, "") for key in STAT_LABELS},
        **{key: values.get(key, "") for key in ("background_traits", "campaign_notes", "secrets")},
        "attributes": {key: values.get(key, "") for key in ATTRIBUTE_LABELS},
        "skills": skills,
        "starting_inventory": [line.strip() for line in values.get("inventory_text", "").splitlines() if line.strip()],
        "reviewer_name": values.get("reviewer_name", ""),
        "review_note": values.get("review_note", ""),
        "keeper_review_confirmed": values.get("keeper_review_confirmed") == "confirmed",
    })


def _review_error(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        labels = {**CHANGE_LABELS, **ATTRIBUTE_LABELS, **STAT_LABELS}
        fields = list(dict.fromkeys(
            labels.get(str(item["loc"][-1]), "人物卡字段") for item in exc.errors()
        ))
        return "请检查以下必填项、长度或数值范围：" + "、".join(fields) + "。没有保存。"
    return str(exc)


def _change_cards(source: KnowledgeSourceState, preview: ImportedCharacterReviewPreview) -> str:
    previous = require_imported_character(source).model_dump()
    approved = preview.extraction.model_dump()
    rows: list[str] = []

    def row(label: str, before: object, after: object) -> None:
        def display(value: object) -> str:
            if isinstance(value, list):
                value = "、".join(str(item) for item in value)
            return escape(str(value if value is not None else "未填写"))
        rows.append(
            f'<article class="list-card"><h3>{escape(label)}</h3><ul class="meta-list">'
            f'<li>保存前：{display(before)}</li><li>确认后：{display(after)}</li></ul></article>'
        )

    for key in preview.changed_fields:
        before, after = previous.get(key), approved.get(key)
        if isinstance(before, dict) and isinstance(after, dict):
            for field in dict.fromkeys([*before, *after]):
                if before.get(field) != after.get(field):
                    label = {**ATTRIBUTE_LABELS, **STAT_LABELS}.get(field, field)
                    row(label, before.get(field), after.get(field))
        else:
            row(CHANGE_LABELS.get(key, key), before, after)
    if not rows:
        return ""
    return '<div class="card-list">' + "".join(rows) + '</div>'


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

    def input_field(key: str, label: str, *, numeric: bool = False) -> str:
        minimum, maximum = (1, 99) if key in ATTRIBUTE_LABELS else (0, 99)
        if key == "age":
            minimum = 15
        constraint = f'min="{minimum}" max="{maximum}"' if numeric else 'maxlength="120"'
        required = "required" if numeric or key in {"investigator_name", "occupation", "era"} else ""
        return (
            f'<label>{escape(label)}<input name="{key}" type="{"number" if numeric else "text"}" '
            f'{constraint} {required} value="{escape(form.get(key, ""), quote=True)}" /></label>'
        )

    identity = "".join(input_field(key, label, numeric=key == "age") for key, label in IDENTITY_LABELS.items())
    attributes = "".join(input_field(key, label, numeric=True) for key, label in ATTRIBUTE_LABELS.items())
    stats = "".join(input_field(key, label, numeric=True) for key, label in STAT_LABELS.items())
    texts = "".join(
        f'<label>{escape(label)}<textarea name="{key}" rows="{12 if key == "skills_text" else 4}" '
        f'maxlength="12000">{escape(form.get(key, ""))}</textarea></label>'
        for key, label in TEXT_LABELS.items()
    )
    warnings = "".join(f"<li>{escape(item)}</li>" for item in source.character_sheet_review.warnings)
    ambiguities = "".join(f"<li><code>{escape(item)}</code></li>" for item in extraction.ambiguous_fields)
    warnings_html = (
        '<details><summary>提取时的警告与歧义（确认后仍保留）</summary>'
        f'<ul>{warnings}</ul><ul>{ambiguities}</ul></details>'
    )
    history = "".join(
        f'<li>第 {item.revision} 次 · {escape(item.reviewer_name)} · '
        f'{escape(item.reviewed_at.isoformat())}<p>{escape(item.review_note)}</p></li>'
        for item in source.character_sheet_revisions
    )
    original = source.character_sheet_revisions[0].previous_extraction if history else extraction
    original_summary = (
        f'<p>原始姓名：{escape(original.investigator_name)}；职业：{escape(original.occupation or "未填写")}；'
        f'幸运：{escape(str(original.derived_stats.get("luck", "未提取")))}；技能数：{len(original.skills)}。</p>'
    )
    preview_html = ""
    if preview is not None:
        changed = "、".join(CHANGE_LABELS.get(key, key) for key in preview.changed_fields) or "无数值变动（仅记录人工确认）"
        preview_html = (
            '<section class="notice-panel success" id="character-review-preview"><h2>复核预览（尚未保存）</h2>'
            f'<p>将修订：{escape(changed)}。</p><p>规则上限：HP {preview.character.max_hit_points}；'
            f'MP {preview.character.max_magic_points}；SAN {preview.maximum_sanity}；移动力 {preview.character.movement_rate}。</p>'
            '<p>确认后只更新来源；已建会话、当前资源、历史及秘密快照均不改动。</p>'
            + _change_cards(source, preview) + '</section>'
        )
    error_html = f'<section class="detail-error" role="alert"><h2>人物卡未保存</h2><p>{escape(error)}</p></section>' if error else ""
    weapon_text = "\n".join(filter(None, (
        format_manual_weapon_lines(extraction.weapons),
        format_manual_melee_weapon_lines(extraction.melee_weapons),
    ))) or "没有可安全识别的武器记录。"
    body = f"""
    <section class="page-head"><p class="eyebrow">Keeper · Imported Character Review</p>
      <h1>复核导入人物卡</h1>
      <p>对照规则书和空白人物卡检查数值。这是本机 Keeper 操作页，含私有字段；不是玩家公开页面。</p>
      <div class="toolbar"><a class="button-link ghost" href="/app/knowledge/{quote(source.source_id)}">返回人物卡详情</a></div>
    </section>
    {error_html}{preview_html}
    <section class="surface"><h2>逐字段检查与修订</h2>
      <p>技能填写最终值，不猜测职业点与兴趣点。职业资格、年龄调整、装备及未识别字段请人工核对。
      当前资源允许低于上限，不会擅自回满；未提取到的 HP / MP / SAN / Luck 需要补填。</p>
      <p class="helper">规则参考：{escape(MANUAL_INVESTIGATOR_RULE_REFERENCE)}<br />字段模板：{escape(MANUAL_INVESTIGATOR_TEMPLATE_REFERENCE)}</p>
      <p class="helper">{escape(IMPORTED_CHARACTER_SANITY_RULE_REFERENCE)}；SAN 不能超过 99 − 克苏鲁神话。</p>
      {warnings_html}
      <form method="post" action="/app/knowledge/{quote(source.source_id)}/review-character-sheet" class="form-stack">
        <input type="hidden" name="expected_fingerprint" value="{escape(form.get('expected_fingerprint', ''), quote=True)}" />
        <fieldset><legend>身份</legend><div class="field-grid">{identity}</div></fieldset>
        <fieldset><legend>核心属性</legend><div class="field-grid">{attributes}</div></fieldset>
        <fieldset><legend>当前数值</legend><div class="field-grid">{stats}</div></fieldset>
        <fieldset><legend>技能、装备与私有字段</legend>{texts}</fieldset>
        <details><summary>已识别武器（原样保留）</summary><pre>{escape(weapon_text)}</pre>
          <p>此页不改写武器 ID 或伤害语义；若需修订武器，请修改原工作簿并作为新来源上传。</p></details>
        <fieldset><legend>Keeper 确认</legend>
          <label>Keeper 姓名<input name="reviewer_name" maxlength="80" value="{escape(form.get('reviewer_name', ''), quote=True)}" /></label>
          <label>复核说明（例如已核对职业技能，忽略空白占位技能）<textarea name="review_note" rows="3" maxlength="1200">{escape(form.get('review_note', ''))}</textarea></label>
          <label class="checkbox-row"><input type="checkbox" name="keeper_review_confirmed" value="confirmed" />
            我已核对全部字段及提取警告，确认此版本；不会修改已建会话。</label>
        </fieldset>
        <div class="toolbar"><button type="submit" name="intent" value="preview" class="button-button secondary">预览修订（不保存）</button>
          <button type="submit" name="intent" value="save" class="button-button">确认复核并保存</button></div>
      </form>
    </section>
    <section class="surface"><h2>原始提取与复核记录</h2>{original_summary}<ol>{history}</ol>
      <p>保留原始提取和每次修订前后的结构化字段，不保存原始 XLSX。此处的复核说明仅在 Keeper 复核页展示。</p></section>
    """
    return _shell("复核导入人物卡", body, status_code)


def _shell(title: str, body: str, status_code: int) -> HTMLResponse:
    response = render_web_app_shell(
        title=title,
        sidebar_html=(
            '<p class="eyebrow">本地人物卡</p><h1>Keeper 复核</h1>'
            '<nav class="nav-group" aria-label="人物卡导航"><div class="nav-stack">'
            '<a class="nav-link" href="/app/knowledge"><span class="nav-label">资料库</span></a>'
            '<a class="nav-link" href="/app/setup"><span class="nav-label">创建新局</span></a>'
            '<a class="nav-link" href="/app/sessions"><span class="nav-label">会话列表</span></a>'
            '</div></nav>'
        ),
        body_html=body,
        status_code=status_code,
    )
    response.headers["Cache-Control"] = "no-store"
    return response


def _error_page(error: str, status_code: int) -> HTMLResponse:
    return _shell(
        "无法复核人物卡",
        f'<section class="detail-error"><h1>无法复核人物卡</h1><p>{escape(error)}</p><a href="/app/knowledge">返回资料库</a></section>',
        status_code,
    )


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
        raise ValueError("请使用人物卡复核表单提交。")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 256 * 1024:
            raise ValueError("人物卡表单过大；没有保存。")
    pairs = parse_qsl(body.decode("utf-8"), keep_blank_values=True, max_num_fields=60)
    if len(pairs) != len({key for key, _ in pairs}) or any(key not in FORM_FIELDS for key, _ in pairs):
        raise ValueError("人物卡表单含重复或未知字段；没有保存。")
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
            raise ValueError("未知的复核操作；没有保存。")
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
