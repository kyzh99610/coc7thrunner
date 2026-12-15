from __future__ import annotations

from datetime import timezone
import re
from typing import Any

from coc_runner.domain.models import AuthoritativeAction, ClueProgressState, ScenarioClue, SessionState
from coc_runner.domain.npc_conversation import (
    KIND_LABELS, STATUS_LABELS, NpcConversationKind, NpcConversationStatus,
    project_common_npc_conversations,
)
from coc_runner.domain.secrets import is_clue_known_to_investigator
from coc_runner.domain.clue_action_reference import clue_reference_payload, read_clue_reference
from coc_runner.domain.archived_clue_reference import archived_clue_reference_payload


def _search_terms(text: str) -> set[str]:
    terms = set(re.findall(r"[a-z0-9]{2,}", text.casefold()))
    for run in re.findall(r"[\u3400-\u9fff]+", text):
        terms.update(run[index:index + 2] for index in range(len(run) - 1))
    return terms


def _clue_excerpt(text: str, terms: set[str]) -> tuple[str, bool]:
    if len(text) <= 600:
        return text, False
    # Keep the requested identifier in view, rather than always cutting off the clue's end.
    anchor = next((match.start() for term in sorted(terms, key=lambda term: (-len(term), term))
                   if (match := re.search(re.escape(term), text, flags=re.IGNORECASE))), 0)
    start = max(0, min(anchor - 240, len(text) - 598))
    end = min(len(text), start + 598)
    return ("…" if start else "") + text[start:end] + ("…" if end < len(text) else ""), True


def build_turn_clue_memory(
    session: SessionState, source: AuthoritativeAction, audience: list[str],
) -> list[dict[str, Any]]:
    if not audience:
        return []
    visible = [clue for clue in session.scenario.clues
               if all(is_clue_known_to_investigator(clue, actor_id=actor) for actor in audience)]
    query = source.text.casefold()
    terms = _search_terms(source.text)
    reference = read_clue_reference(source.structured_action)
    priority = {quote.clue_id: rank for rank, quote in enumerate(reversed(reference.materials), 1)} if reference else {}

    def relevance(clue: ScenarioClue) -> tuple[int, bool, int, float, str]:
        title_terms = _search_terms(clue.title)
        body_terms = _search_terms(clue.text)
        score = sum(min(6, len(term)) * (3 if term in title_terms else 1)
                    for term in terms & (title_terms | body_terms))
        updated = clue.last_updated_at
        if updated.tzinfo is None:
            updated = updated.replace(tzinfo=timezone.utc)
        return priority.get(clue.clue_id, 0), clue.title.casefold() in query, score, updated.timestamp(), clue.clue_id

    labels = {
        ClueProgressState.DISCOVERED: "已发现",
        ClueProgressState.PARTIALLY_UNDERSTOOD: "部分理解，仍待核对",
        ClueProgressState.SHARED_WITH_PARTY: "已分享",
        ClueProgressState.PRIVATE_TO_ACTOR: "已知材料",
    }
    selected: list[dict[str, Any]] = []
    for clue in sorted(visible, key=relevance, reverse=True)[:6]:
        text, excerpt = _clue_excerpt(clue.text, terms)
        selected.append({"clue_id": clue.clue_id, "title": clue.title, "text": text,
                         "status": clue.status.value, "status_label": labels[clue.status],
                         "text_is_excerpt": excerpt})
    return selected


def build_turn_clue_reference_memory(source: AuthoritativeAction) -> dict[str, Any]:
    payload = clue_reference_payload(source.structured_action)
    if not payload:
        return {}
    reference = payload["clue_reference"]
    terms = _search_terms(source.text)
    for quote in (reference, *reference.get("comparison_clues", ())):
        quote["text"], excerpt = _clue_excerpt(quote["text"], terms)
        quote["text_is_excerpt"] = excerpt or quote["text_is_excerpt"]
    return payload


def build_turn_archived_clue_reference_memory(source: AuthoritativeAction) -> dict[str, Any]:
    payload = archived_clue_reference_payload(source.structured_action)
    if not payload:
        return {}
    reference = payload["archived_clue_reference"]
    text, excerpt = _clue_excerpt(reference["text"], _search_terms(source.text))
    return {"archived_clue_reference": {**reference, "text": text,
                                       "text_is_excerpt": excerpt or reference["text_is_excerpt"]}}


def build_turn_conversation_memory(
    session: SessionState, source: AuthoritativeAction, audience: list[str],
) -> list[dict[str, Any]]:
    records = project_common_npc_conversations(session.npc_conversations, viewer_ids=audience)
    by_id = {record.record_id: record for record in records}
    reference = source.structured_action.get("npc_conversation_reference")
    reference_id = reference.get("record_id") if isinstance(reference, dict) else None
    referenced = by_id.get(reference_id) if isinstance(reference_id, str) else None
    query = source.text.casefold()
    ranked = sorted(enumerate(records), key=lambda pair: (
        pair[1].record_id == reference_id,
        referenced is not None and pair[1].record_id == referenced.reply_to_record_id,
        pair[1].npc_name.casefold() in query,
        pair[1].kind == NpcConversationKind.PROMISE and pair[1].status == NpcConversationStatus.OPEN,
        pair[0],
    ), reverse=True)
    selected: set[str] = set()
    for _, record in ranked:
        if len(selected) == 6:
            break
        selected.add(record.record_id)
        if len(selected) < 6 and record.reply_to_record_id in by_id:
            selected.add(record.reply_to_record_id)
    return [{
        "record_id": record.record_id, "npc_name": record.npc_name,
        "kind": record.kind.value, "kind_label": KIND_LABELS[record.kind],
        "text": record.text,
        "status": record.status.value if record.status is not None else None,
        "status_label": STATUS_LABELS[record.status] if record.status is not None else "尚无共同核验状态，不推断最新结果",
        "follow_up_notes": record.follow_up_notes[-1:],
        "reply_to_record_id": record.reply_to_record_id if record.reply_to_record_id in selected else None,
    } for record in records if record.record_id in selected]
