from __future__ import annotations

from collections.abc import Collection, Sequence

from coc_runner.domain.models import (
    ActionEffects, AuthoritativeAction, ClueProgressState, ClueStateEffect, ScenarioClue, VisibilityScope,
)


def source_action_recipients(source: AuthoritativeAction, investigator_ids: Collection[str]) -> set[str]:
    if source.visibility_scope == VisibilityScope.PUBLIC:
        return set(investigator_ids)
    if source.visibility_scope in {VisibilityScope.INVESTIGATOR_PRIVATE, VisibilityScope.SHARED_SUBSET}:
        return {source.actor_id, *source.visible_to}
    return set(source.visible_to)


def expands_source_action_audience(
    sources: Sequence[AuthoritativeAction], *, result_scope: VisibilityScope,
    result_visible_to: Collection[str], investigator_ids: Collection[str],
) -> bool:
    recipients = set(investigator_ids) if result_scope == VisibilityScope.PUBLIC else set(result_visible_to)
    return any(not recipients.issubset(source_action_recipients(source, investigator_ids)) for source in sources)


def default_draft_audience(
    sources: Sequence[AuthoritativeAction], investigator_ids: Sequence[str],
) -> tuple[VisibilityScope, list[str]]:
    if not sources:
        raise ValueError("draft_audience_requires_sources")
    if all(source.visibility_scope == VisibilityScope.PUBLIC for source in sources):
        return VisibilityScope.PUBLIC, []
    common = set(investigator_ids)
    for source in sources:
        common.intersection_update(source_action_recipients(source, investigator_ids))
    if not {source.actor_id for source in sources}.issubset(common):
        raise ValueError("draft_audience_incompatible_sources")
    recipients = [actor for actor in investigator_ids if actor in common]
    scope = VisibilityScope.INVESTIGATOR_PRIVATE if len(recipients) == 1 else VisibilityScope.SHARED_SUBSET
    return scope, recipients


def _changed_ids(
    current: Collection[str], replacement: Collection[str], additions: Collection[str], removals: Collection[str],
) -> set[str]:
    return (set(replacement or current) | set(additions)) - set(removals)


def _clue_result_recipients(
    effect: ClueStateEffect, clue: ScenarioClue, investigator_ids: Collection[str],
) -> set[str]:
    """Project implicit clue recipients for consent without applying state changes."""
    visible = _changed_ids(clue.visible_to, effect.visible_to, effect.add_visible_to, effect.remove_visible_to)
    owners = _changed_ids(clue.owner_actor_ids, effect.owner_actor_ids,
                          effect.add_owner_actor_ids, effect.remove_owner_actor_ids)
    discoverers = _changed_ids(clue.discovered_by, effect.discovered_by,
                               effect.add_discovered_by, effect.remove_discovered_by)
    status = effect.status or clue.status
    scope = effect.visibility_scope or clue.visibility_scope
    if effect.activate_fail_forward and effect.status is None:
        status = ClueProgressState.PARTIALLY_UNDERSTOOD
    if effect.share_with_party or status == ClueProgressState.SHARED_WITH_PARTY:
        return set(investigator_ids)
    if effect.private_to_actor_ids:
        return set(effect.private_to_actor_ids)
    if discoverers and status == ClueProgressState.UNDISCOVERED:
        status = ClueProgressState.DISCOVERED
    if status == ClueProgressState.PRIVATE_TO_ACTOR and not visible:
        visible = owners or discoverers
        if visible:
            scope = VisibilityScope.SHARED_SUBSET
    if status == ClueProgressState.UNDISCOVERED or scope in {VisibilityScope.KP_ONLY, VisibilityScope.SYSTEM_INTERNAL}:
        return set()
    return set(investigator_ids) if scope == VisibilityScope.PUBLIC else visible


def draft_result_audience_expands(
    sources: Sequence[AuthoritativeAction], *, result_scope: VisibilityScope,
    result_visible_to: Collection[str], effects: ActionEffects, investigator_ids: Collection[str],
    clues: Sequence[ScenarioClue] = (),
) -> bool:
    """Check both delivered narration and explicitly requested disclosure effects."""
    recipients = set(investigator_ids) if result_scope == VisibilityScope.PUBLIC else set(result_visible_to)
    if effects.scene_transitions:
        recipients.update(investigator_ids)
    for effect in effects.clue_state_effects:
        if (effect.share_with_party or effect.status == ClueProgressState.SHARED_WITH_PARTY
                or effect.visibility_scope == VisibilityScope.PUBLIC):
            recipients.update(investigator_ids)
        # Assignment may reveal a private clue when a later effect infers its recipients.
        recipients.update([*effect.visible_to, *effect.add_visible_to, *effect.private_to_actor_ids,
                           *effect.owner_actor_ids, *effect.add_owner_actor_ids,
                           *effect.discovered_by, *effect.add_discovered_by])
        clue = next((item for item in clues if (effect.clue_id is not None and item.clue_id == effect.clue_id)
                     or (effect.clue_title is not None and item.title == effect.clue_title)), None)
        if clue is not None:
            recipients.update(_clue_result_recipients(effect, clue, investigator_ids))
    for visibility in effects.visibility_effects:
        if visibility.visibility_scope == VisibilityScope.PUBLIC:
            recipients.update(investigator_ids)
        recipients.update([*visibility.visible_to, *visibility.add_visible_to])
    for npc in effects.npc_state_effects:
        if npc.known_to_investigators:
            recipients.update(investigator_ids if npc.known_to_actor_ids is None else npc.known_to_actor_ids)
    return expands_source_action_audience(
        sources, result_scope=VisibilityScope.SHARED_SUBSET,
        result_visible_to=recipients, investigator_ids=investigator_ids,
    )
