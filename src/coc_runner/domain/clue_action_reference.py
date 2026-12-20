from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, ValidationError, model_validator

from coc_runner.domain.models import MAX_ACTION_CLUES, ClueProgressState, ScenarioClue


QUOTE_LIMIT = 8192
CLUE_STATUS_LABELS = {
    ClueProgressState.DISCOVERED: "已发现，内容仍可核对",
    ClueProgressState.PARTIALLY_UNDERSTOOD: "部分理解，仍待核对",
    ClueProgressState.SHARED_WITH_PARTY: "已分享，不等同已核验",
    ClueProgressState.PRIVATE_TO_ACTOR: "个人已知材料",
}


class ClueQuote(BaseModel):
    clue_id: str = Field(min_length=1, max_length=120, strict=True)
    title: str = Field(min_length=1, max_length=120, strict=True)
    text: str = Field(min_length=1, max_length=QUOTE_LIMIT, strict=True)
    status: ClueProgressState
    last_updated_at: datetime
    text_is_excerpt: bool = Field(default=False, strict=True)

    @model_validator(mode="after")
    def require_known_material(self) -> ClueQuote:
        if self.status not in CLUE_STATUS_LABELS:
            raise ValueError("不能引用尚未获知的材料。")
        return self


class ClueRecipient(BaseModel):
    npc_id: str = Field(min_length=1, max_length=120, strict=True)
    name: str = Field(min_length=1, max_length=80, strict=True)
    scene_id: str = Field(min_length=1, max_length=160, strict=True)


class ClueActionReference(ClueQuote):
    show_to: ClueRecipient | None = Field(default=None, exclude_if=lambda value: value is None)
    # Preserve the original single-quote wire format for existing saves and exports.
    comparison_clues: list[ClueQuote] = Field(
        default_factory=list, max_length=MAX_ACTION_CLUES - 1, exclude_if=lambda value: not value,
    )

    @property
    def materials(self) -> tuple[ClueQuote, ...]:
        return (self, *self.comparison_clues)

    @model_validator(mode="after")
    def distinct_materials(self) -> ClueActionReference:
        if self.show_to and any(quote.text_is_excerpt for quote in self.materials):
            raise ValueError("当面出示的每份本案材料都必须完整。")
        if len({quote.clue_id for quote in self.materials}) != len(self.materials):
            raise ValueError("一条声明中不能重复引用同一份材料。")
        return self


def clue_action_reference(
    clues: list[ScenarioClue], *, clue_id: str, actor_id: str,
    candidate_witness_ids: list[str], comparison_clue_ids: Sequence[str] = (),
) -> tuple[ClueActionReference, list[str]]:
    # The visibility predicate also uses the safe payload projection from this module.
    from coc_runner.domain.secrets import is_clue_known_to_investigator

    audience = list(dict.fromkeys([actor_id, *candidate_witness_ids]))
    quotes = []
    for key in (clue_id, *comparison_clue_ids):
        matches = [item for item in clues if item.clue_id == key]
        if len(matches) != 1 or not is_clue_known_to_investigator(matches[0], actor_id=actor_id):
            raise ValueError("无法引用未获知的线索；请刷新并选择自己已知的材料。")
        clue = matches[0]
        audience = [viewer for viewer in audience if is_clue_known_to_investigator(clue, actor_id=viewer)]
        quotes.append(ClueQuote(
            clue_id=clue.clue_id, title=clue.title, text=clue.text[:QUOTE_LIMIT], status=clue.status,
            last_updated_at=clue.last_updated_at, text_is_excerpt=len(clue.text) > QUOTE_LIMIT,
        ))
    return ClueActionReference(**quotes[0].model_dump(), comparison_clues=quotes[1:]), audience


def read_clue_reference(structured_action: Mapping[str, Any]) -> ClueActionReference | None:
    reference = structured_action.get("clue_reference")
    if not isinstance(reference, dict):
        return None
    try:
        # Re-project imported metadata: hidden clue configuration never belongs in a quote.
        return ClueActionReference.model_validate(reference)
    except ValidationError:
        return None


def clue_reference_payload(structured_action: Mapping[str, Any]) -> dict[str, Any]:
    safe = read_clue_reference(structured_action)
    return {"clue_reference": safe.model_dump(mode="json")} if safe else {}
