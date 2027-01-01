"""Looking up a rule, or asking the model on this computer about it."""
from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from starlette.concurrency import run_in_threadpool

from coc_runner.api.dependencies import get_knowledge_service, get_local_llm_service
from coc_runner.api.web_app_layout import render_web_app_shell
from coc_runner.api.web_forms import read_form_payload
from coc_runner.api.web_library import render_rule_search
from coc_runner.application.knowledge_service import KnowledgeService
from coc_runner.application.local_llm_service import LocalLLMService, LocalTurnDraftUnavailable
from coc_runner.toolbox.asking import Answer
from coc_runner.toolbox.finding import find
from coc_runner.toolbox.tool import Rules

HERE = "/app/rules"
LONGEST = 200
router = APIRouter(prefix=HERE, tags=["web-app"])
Notes = Annotated[KnowledgeService, Depends(get_knowledge_service)]
Model = Annotated[LocalLLMService, Depends(get_local_llm_service)]


def _page(
    notes: KnowledgeService, llm: LocalLLMService, game: Rules, question: str, *, answer: Answer | None = None, problem: str = "", status_code: int = 200,
) -> HTMLResponse:
    from coc_runner.api.routes.web_app import _page_head, _render_sidebar
    matches = [(source.source_id, source.source_title_zh or "未命名资料", paragraph) for source, paragraph in notes.search_notes(question)] if question else None
    model = str(getattr(llm.provider, "model", "")) if llm.enabled and llm.provider is not None else ""
    return render_web_app_shell(
        title="查规则", sidebar_html=_render_sidebar(active_section="knowledge"), status_code=status_code,
        body_html=_page_head(eyebrow="", title="查规则", summary="", actions=[("人物卡与资料", "/app/knowledge", "ghost")])
        + render_rule_search(question, matches, game=game, found=find(question, rules=game) if question else (), model=model, answer=answer, problem=problem))


@router.get("", response_class=HTMLResponse)
def look_up(notes: Notes, llm: Model, q: str = Query(default="", max_length=LONGEST), game: Literal["coc7", "dnd5"] = "coc7") -> HTMLResponse:
    return _page(notes, llm, game, q.strip())


@router.post("/ask", response_class=HTMLResponse)
async def ask_model(request: Request, notes: Notes, llm: Model) -> Response:
    form = await read_form_payload(request)
    question, game = (form.get("q") or "").strip()[:LONGEST], "dnd5" if form.get("game") == "dnd5" else "coc7"
    if not question:
        return RedirectResponse(HERE, status_code=303)
    own = [paragraph for _, paragraph in await run_in_threadpool(notes.search_notes, question, limit=5)]
    try:
        answer = await run_in_threadpool(llm.answer_rules, question, rules=game, notes=own)
    except LocalTurnDraftUnavailable as exc:
        return await run_in_threadpool(_page, notes, llm, game, question, problem=str(exc), status_code=503)
    return await run_in_threadpool(_page, notes, llm, game, question, answer=answer)


@router.get("/ask")
def ask_again() -> RedirectResponse:
    return RedirectResponse(HERE, status_code=303)  # Somebody reloaded the address bar.
