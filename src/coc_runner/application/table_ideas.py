"""A few ways forward for a Keeper whose table is stuck. Kept in memory until the table moves on, saved nowhere."""
from __future__ import annotations

from typing import Any

from coc_runner.application.local_llm_service import (
    LocalLLMAssistantRequest, LocalLLMService, LocalTurnDraftUnavailable, TableIdea, TableIdeasPayload, require_this_computer,
)
from coc_runner.application.npc_voice import voices_here
from coc_runner.application.session_service import SessionService
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.investigator_location import investigators_at_scene
from coc_runner.domain.loose_ends import last_step, leads, quiet_declarations
from coc_runner.domain.models import AuthoritativeActionSource, SessionState, SessionStatus

_TABLES = 8


def _context(session: SessionState) -> dict[str, Any]:
    here = investigators_at_scene(session)
    recent = [action for action in session.authoritative_actions if action.invalidated_by_rollback_version is None]
    runtimes = session.canonical_state.npc_runtime if session.canonical_state else {}
    return {
        "place": {"name": session.current_scene.title, "looks_like": session.current_scene.summary[:400]},
        # Counted, not named: a model that knows the names starts playing them.
        "investigators_here": len(here),
        "people_here": [{"name": npc.name, "role": npc.role or "", "attitude": runtimes[npc.npc_id].stance,
                         "notes": [note[:300] for note in npc.keeper_notes[:3]]}
                        for npc in (voices_here(session, here[0]) if here else [])][:4],
        "not_found_yet": [{"title": lead.clue.title, "text": lead.clue.text[:300], "core": lead.clue.core_clue_flag, "here": bool(lead.here),
                           "where": [*lead.places, *lead.closed_places], "otherwise": (lead.clue.fail_forward_text or "")[:300],
                           "other_ways": lead.clue.alternate_paths[:3]}
                          for lead in leads(session) if not lead.known_to][:6],
        "tried": [action.text[:300] for action in recent if action.source_type == AuthoritativeActionSource.HUMAN_PLAYER][-6:],
        "recently": [action.text[:400] for action in recent if action.source_type in {
            AuthoritativeActionSource.MANUAL_OPERATOR, AuthoritativeActionSource.REVIEWED_DRAFT}][-5:],
        "turns_without_progress": quiet_declarations(session),
    }


def kept_ideas(session: SessionState, llm: LocalLLMService) -> list[TableIdea]:
    """What the model came up with, until the table takes its next step."""
    moment, ideas = llm.ideas.get(session.session_id, (None, []))
    return ideas if moment == last_step(session) else []


def think_of_ideas(sessions: SessionService, session_id: str, operator_id: str, llm: LocalLLMService) -> None:
    session = sessions.repository.get(session_id)
    if session is None:
        raise LookupError("没有找到这个团。")
    if operator_id != session.keeper_id:
        raise PermissionError("只有本团主持人可以这样做。")
    if session.status != SessionStatus.ACTIVE:
        raise ConflictError("本局进行中才能用。")
    require_this_computer(llm)
    context = _context(session)
    result = llm.generate_assistant(LocalLLMAssistantRequest(
        workspace_key="table_ideas", task_key="ways_forward", task_label="给主持人出主意", context=context,
        language_preference=session.language_preference), TableIdeasPayload)
    if not isinstance(result.assistant, TableIdeasPayload):
        raise LocalTurnDraftUnavailable(f"这次没想出能用的主意，可以再试一次。{result.error_message or ''}")
    while len(llm.ideas) >= _TABLES:
        llm.ideas.pop(next(iter(llm.ideas)), None)
    titles = {one["title"] for one in context["not_found_yet"]}  # a small model sometimes writes the name of the list instead
    llm.ideas[session_id] = last_step(session), [one if one.leads_to in titles else one.model_copy(update={"leads_to": ""}) for one in result.assistant.ideas]
