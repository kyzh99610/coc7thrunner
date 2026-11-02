from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, ValidationError, model_validator

from coc_runner.domain.models import ClueProgressState, ScenarioClue


CLUE_STATUS_LABELS = {
    ClueProgressState.DISCOVERED: "已发现，内容仍可核对",
    ClueProgressState.PARTIALLY_UNDERSTOOD: "部分理解，仍待核对",
    ClueProgressState.SHARED_WITH_PARTY: "已分享，不等同已核验",
    ClueProgressState.PRIVATE_TO_ACTOR: "个人已知材料",
}


class ClueActionReference(BaseModel):
    clue_id: str = Field(min_length=1, max_length=120, strict=True)
    title: str = Field(min_length=1, max_length=120, strict=True)
    text: str = Field(min_length=1, max_length=8192, strict=True)
    status: ClueProgressState
    last_updated_at: datetime
    text_is_excerpt: bool = Field(default=False, strict=True)

    @model_validator(mode="after")
    def require_known_material(self) -> ClueActionReference:
        if self.status not in CLUE_STATUS_LABELS:
            raise ValueError("不能引用尚未获知的材料。")
        return self


def clue_action_reference(
    clues: list[ScenarioClue], *, clue_id: str, actor_id: str,
    candidate_witness_ids: list[str],
) -> tuple[ClueActionReference, list[str]]:
    # The visibility predicate also uses the safe payload projection from this module.
    from coc_runner.domain.secrets import is_clue_known_to_investigator

    clue = next((item for item in clues if item.clue_id == clue_id), None)
    if clue is None or not is_clue_known_to_investigator(clue, actor_id=actor_id):
        raise ValueError("无法引用未获知的线索；请刷新并选择自己已知的材料。")
    audience = list(dict.fromkeys([
        actor_id, *(witness for witness in candidate_witness_ids
                    if is_clue_known_to_investigator(clue, actor_id=witness)),
    ]))
    return ClueActionReference(
        clue_id=clue.clue_id, title=clue.title, text=clue.text[:8192], status=clue.status,
        last_updated_at=clue.last_updated_at, text_is_excerpt=len(clue.text) > 8192,
    ), audience


def clue_reference_payload(structured_action: Mapping[str, Any]) -> dict[str, Any]:
    reference = structured_action.get("clue_reference")
    if not isinstance(reference, dict):
        return {}
    try:
        # Re-project imported metadata: hidden clue configuration never belongs in a quote.
        safe = ClueActionReference.model_validate(reference)
    except ValidationError:
        return {}
    return {"clue_reference": safe.model_dump(mode="json")}
