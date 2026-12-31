from __future__ import annotations

import re
import secrets
from html import escape
from urllib.parse import parse_qsl
from uuid import uuid4

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from pydantic import ValidationError

from coc_runner.api.character_form import values_from_draft
from coc_runner.api.routes.investigator_creation import editor
from coc_runner.api.routes.web_app import _render_sidebar
from coc_runner.api.scenario_writer_access import ensure_writer_cookie, where_drafts_are, writer_token
from coc_runner.api.multipart_file_upload import read_single_multipart_file
from coc_runner.api.web_app_layout import local_time, render_web_app_shell
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.investigator_workcopy import (
    CHARACTER_CONFIRMATIONS, CHARACTER_WORKCOPY_LIMITS, MAX_CHARACTER_WORKCOPY_BYTES,
    InvestigatorWorkCopy,
)


router = APIRouter()
PREFIX = "/app/investigators/workcopies"


def _page(body: str, status: int = 200) -> HTMLResponse:
    response = render_web_app_shell(title="人物卡草稿", sidebar_html=_render_sidebar(active_section="knowledge"),
        body_html=body, status_code=status)
    response.headers["Cache-Control"] = "no-store"
    return response


def _not_here() -> HTMLResponse:
    return _page('<header class="page-head"><h1>找不到这份草稿</h1><p>它可能已经存成了人物卡。</p>'
                 f'<div class="toolbar"><a class="button-link" href="{PREFIX}">看我的草稿</a></div></header>', 404)


async def _read(request: Request) -> dict[str, str]:
    limits = CHARACTER_WORKCOPY_LIMITS | dict.fromkeys(CHARACTER_CONFIRMATIONS, 16) | {
        "character_workcopy_id": 32, "character_workcopy_revision": 12, "intent": 40,
    }
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/x-www-form-urlencoded":
        raise ValueError("请在人物卡页面里保存。")
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_CHARACTER_WORKCOPY_BYTES * 3:
            raise ValueError("文字太长了，没有保存。请缩短一些再试。")
        body.extend(chunk)
    try:
        text = body.decode("utf-8")
        if re.search(r"%(?![0-9a-fA-F]{2})", text):
            raise ValueError("Invalid encoding")
        pairs = parse_qsl(text, keep_blank_values=True, errors="strict", max_num_fields=len(limits))
    except (UnicodeError, ValueError) as exc:
        raise ValueError("这次没有保存。请刷新页面再试。") from exc
    if len({key for key, _ in pairs}) != len(pairs) or any(
        key not in limits or len(value) > limits[key] for key, value in pairs
    ):
        raise ValueError("文字太长了，没有保存。请缩短一些再试。")
    return dict(pairs)


@router.get(PREFIX)
def library(request: Request) -> Response:
    token = writer_token(request) or secrets.token_hex(32)
    drafts = "".join(
        f'<article class="list-card"><div class="list-head"><h3>{escape(item.title)}</h3>'
        f'<span class="list-meta">{local_time(item.updated_at.isoformat())}</span></div>'
        f'<div class="toolbar"><a class="button-link" href="{PREFIX}/{item.draft_id}">继续填</a>'
        f'<a class="button-link ghost" href="{PREFIX}/{item.draft_id}/export" download>下载备份</a>'
        f'<form method="post" action="{PREFIX}/{item.draft_id}/delete">'
        '<button class="button-button ghost" type="submit" data-confirm>删掉</button></form></div></article>'
        for item in request.app.state.investigator_workcopy_service.list(token))
    return ensure_writer_cookie(request, _page(
        '<header class="page-head"><h1>人物卡草稿</h1><p>没填完的都在这里。存成人物卡以后，草稿就不留了。</p>'
        '<div class="toolbar"><a class="button-link" href="/app/investigators/new">做一张新的</a>'
        '<a class="button-link ghost" href="/app/knowledge">看做好的人物卡</a></div></header>'
        '<section class="surface"><h2>没填完的</h2><div class="card-list">'
        + (drafts or '<p class="empty">还没有草稿。开始填之后会自动出现在这里。</p>')
        + f'''</div></section><section class="surface"><h2>从备份继续</h2>
          <form method="post" action="{PREFIX}/import" enctype="multipart/form-data" class="form-stack">
            <label>草稿备份（.coccharacter 或 .json，最大 128 KB）
              <input type="file" name="character_draft_file" accept=".coccharacter,.json,application/json" required /></label>
            <button class="button-button secondary" type="submit">打开</button>
          </form>
          <p class="helper">会另存成一份新草稿。{where_drafts_are(request)}备份里有秘密，别发给别人。</p>
        </section>'''), token)


@router.post(PREFIX + "/{draft_id}/delete")
def delete_workcopy(draft_id: str, request: Request) -> Response:
    try:
        request.app.state.investigator_workcopy_service.delete(writer_token(request), draft_id)
    except (LookupError, PermissionError):
        return _not_here()
    return RedirectResponse(PREFIX, status_code=303, headers={"Cache-Control": "no-store"})


@router.get(PREFIX + "/{draft_id}/export")
def export_workcopy(draft_id: str, request: Request) -> Response:
    try:
        item = request.app.state.investigator_workcopy_service.get(writer_token(request), draft_id)
    except (LookupError, PermissionError):
        return _not_here()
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
        values = values_from_draft(content.fields) | {
            "character_workcopy_id": uuid4().hex, "character_workcopy_revision": "0",
            **dict.fromkeys(CHARACTER_CONFIRMATIONS, ""),
        }
        return ensure_writer_cookie(request, editor(values, notice="备份打开了，改一下就会存成新草稿。里面的骰子只供参考。"))
    except (ValueError, ValidationError):
        return _page('<header class="page-head"><h1>这份备份打不开</h1><p>请选一份人物卡草稿的备份（最大 128 KB）。</p>'
                     f'<div class="toolbar"><a class="button-link" href="{PREFIX}">← 回到人物卡</a></div></header>', 400)


@router.get(PREFIX + "/{draft_id}")
def open_workcopy(draft_id: str, request: Request) -> Response:
    try:
        item = request.app.state.investigator_workcopy_service.get(writer_token(request), draft_id)
    except (LookupError, PermissionError):
        return _not_here()
    values = values_from_draft(item.content.fields) | {
        "character_workcopy_id": item.draft_id, "character_workcopy_revision": str(item.revision),
        **dict.fromkeys(CHARACTER_CONFIRMATIONS, ""),
    }
    return editor(values)


@router.post(PREFIX + "/save")
async def save_workcopy(request: Request) -> Response:
    quietly = request.headers.get("x-coc-autosave") == "1"
    values: dict[str, str] = {}
    try:
        values = await _read(request)
        # Check structural safety before handing arbitrary incomplete text to the editor.
        InvestigatorWorkCopy(fields={key: value for key, value in values.items()
                                    if key in CHARACTER_WORKCOPY_LIMITS})
        item = request.app.state.investigator_workcopy_service.save(writer_token(request),
            values.get("character_workcopy_id", ""), int(values.get("character_workcopy_revision", "-1")), values)
        if quietly:
            return JSONResponse({"id": item.draft_id, "revision": item.revision}, headers={"Cache-Control": "no-store"})
        return RedirectResponse(f"{PREFIX}/{item.draft_id}", status_code=303, headers={"Cache-Control": "no-store"})
    except (ValueError, ValidationError, LookupError, PermissionError, ConflictError) as exc:
        if isinstance(exc, ValidationError):
            message = "草稿读不出来，没有保存。"
        else:
            message = str(exc)
        status = 409 if isinstance(exc, ConflictError) else 403 if isinstance(exc, PermissionError) else 400
        if quietly:
            return JSONResponse({"message": message}, status_code=status, headers={"Cache-Control": "no-store"})
        if values.get("skill_grid_row_count") and not re.fullmatch(r"[0-9]{1,2}", values["skill_grid_row_count"]):
            values["skill_grid_row_count"] = "0"
        values.update(dict.fromkeys(CHARACTER_CONFIRMATIONS, ""))
        return editor(values_from_draft(values) if values else None, problem=message, status_code=status)
