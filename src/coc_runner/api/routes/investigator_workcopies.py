from __future__ import annotations

import re
import secrets
from html import escape
from urllib.parse import parse_qsl
from uuid import uuid4

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from pydantic import ValidationError

from coc_runner.api.routes.web_app import (
    _default_manual_investigator_form_values, _render_manual_investigator_creation_page,
    _render_sidebar,
)
from coc_runner.api.scenario_writer_access import ensure_writer_cookie, writer_token
from coc_runner.api.multipart_file_upload import read_single_multipart_file
from coc_runner.api.web_app_layout import render_web_app_shell
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.investigator_workcopy import (
    CHARACTER_CONFIRMATIONS, CHARACTER_WORKCOPY_LIMITS, MAX_CHARACTER_WORKCOPY_BYTES,
    InvestigatorWorkCopy,
)


router = APIRouter()
PREFIX = "/app/investigators/workcopies"


def _page(body: str, status: int = 200) -> HTMLResponse:
    response = render_web_app_shell(title="我的人物草稿", sidebar_html=_render_sidebar(active_section="sessions"),
        body_html=body, status_code=status)
    response.headers["Cache-Control"] = "no-store"
    return response


async def _read(request: Request) -> dict[str, str]:
    limits = CHARACTER_WORKCOPY_LIMITS | dict.fromkeys(CHARACTER_CONFIRMATIONS, 16) | {
        "character_workcopy_id": 32, "character_workcopy_revision": 12, "intent": 40,
    }
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/x-www-form-urlencoded":
        raise ValueError("请使用人物卡页面的保存草稿按钮。")
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_CHARACTER_WORKCOPY_BYTES * 3:
            raise ValueError("人物草稿表单过大；未保存。")
        body.extend(chunk)
    try:
        text = body.decode("utf-8")
        if re.search(r"%(?![0-9a-fA-F]{2})", text):
            raise ValueError("Invalid encoding")
        pairs = parse_qsl(text, keep_blank_values=True, errors="strict", max_num_fields=len(limits))
    except (UnicodeError, ValueError) as exc:
        raise ValueError("人物草稿表单编码或字段数量无效；未保存。") from exc
    if len({key for key, _ in pairs}) != len(pairs) or any(
        key not in limits or len(value) > limits[key] for key, value in pairs
    ):
        raise ValueError("人物草稿表单有重复、不支持或过长字段；未保存。")
    return dict(pairs)


@router.get(PREFIX)
def library(request: Request) -> Response:
    token = writer_token(request) or secrets.token_hex(32)
    items = request.app.state.investigator_workcopy_service.list(token)
    cards = "".join(f'<article class="list-card"><h2>{escape(item.title)}</h2>'
        f'<p>草稿版本 {item.revision} · {escape(item.updated_at.isoformat())}</p>'
        f'<a class="button-link" href="{PREFIX}/{item.draft_id}">继续填写人物卡</a> '
        f'<a class="button-link secondary" href="{PREFIX}/{item.draft_id}/export" download>下载私有人物草稿备份</a>'
        '</article>' for item in items)
    return ensure_writer_cookie(request, _page('<header class="page-head"><h1>我的人物草稿</h1>'
        '<p>未完成也可保存。只在当前浏览器可见，包含私人背景与 Keeper 秘密，请勿共享浏览器。'
        '重启后可继续；更换浏览器或设备前请下载私有草稿备份。文件包含私密原文，不要发给玩家或公开分享。'
        '草稿不是已复核人物卡，不会自动加入游戏。</p></header>'
        '<p><a class="button-link" href="/app/investigators/new">创建另一张人物卡</a>'
        ' <a class="button-link secondary" href="/app/setup">返回新局设置</a></p>'
        + (cards or '<section class="surface"><h2>尚无人物草稿</h2><p>填写人物卡时，点击“保存未完成人物卡”。</p></section>')
        + f'''<section class="surface"><h2>从私有备份继续</h2>
          <p>选择本机的人物草稿备份（.coccharacter 或 JSON，最多 128 KiB）。只载入独立的新草稿，
            不覆盖已有草稿、正式人物卡或游戏，也不会自动保存或恢复任何定稿确认。
            文件自带骰点只作未验证参考；最终数值仍由 Keeper 复核。</p>
          <form method="post" action="{PREFIX}/import" enctype="multipart/form-data" class="form-stack">
            <label>选择私有人物草稿备份<input type="file" name="character_draft_file" accept=".coccharacter,.json,application/json" required /></label>
            <button class="button-button secondary" type="submit">载入为未复核人物草稿</button>
          </form></section>'''), token)


@router.get(PREFIX + "/{draft_id}/export")
def export_workcopy(draft_id: str, request: Request) -> Response:
    try:
        item = request.app.state.investigator_workcopy_service.get(writer_token(request), draft_id)
    except (LookupError, PermissionError):
        return _page("<p>人物草稿不存在或不属于当前浏览器。</p>", 404)
    return JSONResponse(item.content.model_dump(mode="json"), headers={
        "Cache-Control": "no-store", "Referrer-Policy": "same-origin",
        "Content-Disposition": 'attachment; filename="investigator-draft.coccharacter"',
        "X-Content-Type-Options": "nosniff",
    })


@router.post(PREFIX + "/import")
async def import_workcopy(request: Request) -> Response:
    try:
        upload = await read_single_multipart_file(request, field_name="character_draft_file",
            max_file_bytes=MAX_CHARACTER_WORKCOPY_BYTES,
            allowed_content_types=frozenset({"application/json", "application/octet-stream", "text/plain"}),
            error_code_prefix="character_workcopy_import", error_scope="character_workcopy_import",
            file_label="人物草稿备份", file_only=True)
        content = InvestigatorWorkCopy.import_archive(upload.content, creation_request_id=uuid4().hex)
        values = _default_manual_investigator_form_values() | content.fields | {
            "character_workcopy_id": uuid4().hex, "character_workcopy_revision": "0",
            **dict.fromkeys(CHARACTER_CONFIRMATIONS, ""),
        }
        return ensure_writer_cookie(request, _render_manual_investigator_creation_page(form_values=values,
            notice="私有人物草稿备份已载入为独立新草稿，尚未保存。所有内容需重新复核；"
            "文件自带骰点只作未验证参考，不是本机掷骰凭据。请先保存未完成人物卡，稍后再人工定稿。"))
    except (ValueError, ValidationError):
        return _page('<h1>未载入人物草稿</h1><p>请选择一个有效的 UTF-8 人物草稿备份（最多 128 KiB）。'
            '不支持未知版本、重复或额外字段、无效骰点及额外上传项；未保存或覆盖任何内容。</p>'
            f'<p><a class="button-link" href="{PREFIX}">返回我的人物草稿</a></p>', 400)


@router.get(PREFIX + "/{draft_id}")
def open_workcopy(draft_id: str, request: Request) -> Response:
    try:
        item = request.app.state.investigator_workcopy_service.get(writer_token(request), draft_id)
    except (LookupError, PermissionError):
        return _page("<p>人物草稿不存在或不属于当前浏览器。</p>", 404)
    values = _default_manual_investigator_form_values() | item.content.fields | {
        "character_workcopy_id": item.draft_id, "character_workcopy_revision": str(item.revision),
        **dict.fromkeys(CHARACTER_CONFIRMATIONS, ""),
    }
    return _render_manual_investigator_creation_page(form_values=values,
        notice=f"已打开未完成人物卡（草稿版本 {item.revision}）。原始骰点、年龄补正进度与未填完内容已保留；"
        "最终确认与规则覆盖需要重新复核。保存与打开草稿本身不会定稿或创建游戏。")


@router.post(PREFIX + "/save")
async def save_workcopy(request: Request) -> Response:
    values: dict[str, str] = {}
    try:
        values = await _read(request)
        # Check structural safety before handing arbitrary incomplete text to the editor.
        InvestigatorWorkCopy(fields={key: value for key, value in values.items()
                                    if key in CHARACTER_WORKCOPY_LIMITS})
        item = request.app.state.investigator_workcopy_service.save(writer_token(request),
            values.get("character_workcopy_id", ""), int(values.get("character_workcopy_revision", "-1")), values)
        return RedirectResponse(f"{PREFIX}/{item.draft_id}", status_code=303, headers={"Cache-Control": "no-store"})
    except (ValueError, ValidationError, LookupError, PermissionError, ConflictError) as exc:
        if isinstance(exc, ValidationError):
            message = "人物草稿字段或结构无效；未保存。请检查字段长度与技能行数。"
        else:
            message = str(exc)
        if values.get("skill_grid_row_count") and not re.fullmatch(r"[0-9]{1,2}", values["skill_grid_row_count"]):
            values["skill_grid_row_count"] = "0"
        values.update(dict.fromkeys(CHARACTER_CONFIRMATIONS, ""))
        return _render_manual_investigator_creation_page(form_values=values or None,
            detail=message, status_code=409 if isinstance(exc, ConflictError) else 403 if isinstance(exc, PermissionError) else 400)
