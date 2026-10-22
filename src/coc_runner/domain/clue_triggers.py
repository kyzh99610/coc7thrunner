from __future__ import annotations

from collections.abc import Sequence

from coc_runner.domain.models import (
    ActorType, AuthoritativeAction, AuthoritativeActionSource, ClueProgressState,
    ClueStateEffect, ScenarioClue, VisibilityScope,
)


def trigger_investigator_ids(
    *, actor_id: str, actor_type: ActorType, source_action_ids: Sequence[str],
    actions: Sequence[AuthoritativeAction], investigator_ids: Sequence[str],
) -> list[str]:
    """Keep investigators' own actions theirs; derive Keeper adjudications from declarations."""
    if actor_type == ActorType.INVESTIGATOR:
        if actor_id not in investigator_ids:
            raise ValueError("自动线索的来源调查员不属于当前会话。")
        return [actor_id]
    if source_action_ids:
        by_id = {action.action_id: action for action in actions}
        sources = [by_id.get(action_id) for action_id in source_action_ids]
        if any(source is None or source.actor_id not in investigator_ids
               or source.actor_type != ActorType.INVESTIGATOR
               or source.source_type != AuthoritativeActionSource.HUMAN_PLAYER for source in sources):
            raise ValueError("自动线索的来源调查员无法核对；请绑定当前会话中的原行动声明。")
        actors = {source.actor_id for source in sources if source is not None}
        return [investigator for investigator in investigator_ids if investigator in actors]
    return []


def build_triggered_clue_effect(
    *, clue: ScenarioClue, investigator_ids: Sequence[str], status: ClueProgressState,
    reveal_to_party: bool, assign_to_actor: bool, discovered_via: str, activate_fail_forward: bool = False,
) -> ClueStateEffect:
    if not reveal_to_party and not investigator_ids:
        raise ValueError("自动线索缺少来源调查员；请绑定原行动声明，或由 Keeper 明确选择公开或定向发放线索。")
    previously_known = clue.status != ClueProgressState.UNDISCOVERED
    keep_public = previously_known and clue.visibility_scope == VisibilityScope.PUBLIC
    previous_recipients = (
        clue.visible_to if previously_known and clue.visibility_scope in {
            VisibilityScope.INVESTIGATOR_PRIVATE, VisibilityScope.SHARED_SUBSET,
            VisibilityScope.SHARED_CLUE, VisibilityScope.HIDDEN_CLUE,
        } else []
    )
    share = reveal_to_party or keep_public
    return ClueStateEffect(
        clue_id=clue.clue_id, status=status,
        add_discovered_by=list(investigator_ids),
        add_owner_actor_ids=list(investigator_ids) if assign_to_actor else [],
        discovered_via=discovered_via, share_with_party=share,
        private_to_actor_ids=[] if share else list(dict.fromkeys([*previous_recipients, *investigator_ids])),
        activate_fail_forward=activate_fail_forward,
    )
