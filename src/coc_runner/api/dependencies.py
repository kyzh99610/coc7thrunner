from __future__ import annotations

from fastapi import FastAPI, Request

from coc_runner.application.knowledge_service import KnowledgeService
from coc_runner.application.local_llm_service import LocalLLMService
from coc_runner.application.session_service import SessionService


def get_session_service(request: Request) -> SessionService:
    return request.app.state.session_service


def get_knowledge_service(request: Request) -> KnowledgeService:
    return request.app.state.knowledge_service


def get_local_llm_service(request: Request) -> LocalLLMService:
    request.app.state.local_ai_configuration.synchronize(
        lambda llm: set_local_llm_service(request.app, llm),
    )
    return request.app.state.local_llm_service


def set_local_llm_service(app: FastAPI, service: LocalLLMService) -> None:
    previous = app.state.local_llm_service
    if previous is not service:
        # Existing bounded chains may still hold this object between requests.
        previous.enabled = False
    app.state.local_llm_service = service
