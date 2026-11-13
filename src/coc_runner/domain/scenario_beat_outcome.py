from __future__ import annotations

from coc_runner.domain.combat import NpcCombatStatus
from coc_runner.domain.models import (
    ActorType,
    AuthoritativeAction,
    AuthoritativeActionSource,
    KeeperOutcomeSpec,
    ScenarioBeat,
    SessionState,
)


KEEPER_CONFIRMED_BEAT_KEY = "keeper_confirmed_beat_id"
BEAT_OUTCOME_CONFIRMED_KEY = "beat_outcome_confirmed"
KEEPER_OUTCOME_REPORT_KEY = "keeper_outcome_report"
PRIVATE_BEAT_OUTCOME_KEYS = (KEEPER_CONFIRMED_BEAT_KEY, BEAT_OUTCOME_CONFIRMED_KEY, KEEPER_OUTCOME_REPORT_KEY)


def keeper_outcome_reporter_available(session: SessionState, outcome: KeeperOutcomeSpec) -> bool:
    if session.canonical_state is None or outcome.reporter_npc_id is None:
        return False
    npc = session.canonical_state.npc_runtime.get(outcome.reporter_npc_id)
    return (
        npc is not None and npc.active_scene_id == outcome.scene_id
        and npc.combat_status != NpcCombatStatus.DEFEATED and npc.current_hit_points != 0
    )


def requires_keeper_outcome(session: SessionState, beat: ScenarioBeat) -> bool:
    # Older Fog Harbor saves predate the explicit gate. Preserve their history,
    # but never treat the old clue-triggered rescue as a confirmed outcome.
    legacy_rescue = (
        session.scenario.scenario_id == "scenario.fog_harbor_bells"
        and beat.beat_id == "beat.fog_harbor_rescue"
    )
    return beat.keeper_confirmation_required or legacy_rescue


def action_confirms_beat(
    session: SessionState, action: AuthoritativeAction, beat_id: str
) -> bool:
    return (
        action.source_type == AuthoritativeActionSource.MANUAL_OPERATOR
        and action.actor_type == ActorType.KEEPER
        and action.actor_id == session.keeper_id
        and action.invalidated_by_rollback_version is None
        and action.structured_action.get("type") == "keeper_narration"
        and action.structured_action.get(KEEPER_CONFIRMED_BEAT_KEY) == beat_id
        and action.structured_action.get(BEAT_OUTCOME_CONFIRMED_KEY) is True
    )


def keeper_confirmed_beat_ids(session: SessionState) -> set[str]:
    return {
        beat.beat_id
        for beat in session.scenario.beats
        for action in session.authoritative_actions
        if action_confirms_beat(session, action, beat.beat_id)
    }
