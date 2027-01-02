from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
import re

from coc_runner.domain.combat import NpcCombatStatus
from coc_runner.domain.investigator_location import investigator_scene, present_investigators_at_scene
from coc_runner.domain.models import (
    ActorType,
    AuthoritativeAction,
    AuthoritativeActionSource,
    ClueProgressState,
    EventType,
    KeeperOutcomeSpec,
    ParticipantKind,
    ScenarioBeat,
    ScenarioBeatStatus,
    SessionCharacterState,
    SessionEvent,
    SessionState,
    VisibilityScope,
)
from coc_runner.domain.personal_decision import matches_decision
from coc_runner.domain.timed_plot import TimedPlotEntry
from coc_runner.domain.world_time import MINUTES_PER_DAY


KEEPER_CONFIRMED_BEAT_KEY = "keeper_confirmed_beat_id"
BEAT_OUTCOME_CONFIRMED_KEY = "beat_outcome_confirmed"
KEEPER_OUTCOME_REPORT_KEY = "keeper_outcome_report"
PLAYER_DECLARATION_ROLE_PROOF = "authenticated_player_declaration"
REMOTE_NARRATION_REBASE_KEY = "remote_narration_rebase"
OUTCOME_DEADLINE_RECEIPT_KEY = "keeper_outcome_deadline_receipt"
OUTCOME_EVIDENCE_RECEIPT_KEY = "keeper_outcome_evidence_receipt"
PRIVATE_BEAT_OUTCOME_KEYS = (
    KEEPER_CONFIRMED_BEAT_KEY, BEAT_OUTCOME_CONFIRMED_KEY, KEEPER_OUTCOME_REPORT_KEY, OUTCOME_DEADLINE_RECEIPT_KEY,
    OUTCOME_EVIDENCE_RECEIPT_KEY,
)


def keeper_outcome_evidence_sources(
    session: SessionState, outcome: KeeperOutcomeSpec, witness_ids: Iterable[str],
) -> dict[str, str]:
    """Use full clues already known to the witnesses, never raw Keeper preparation."""
    if not outcome.required_evidence_clue_ids:
        return {}
    from coc_runner.domain.handout_recovery import missing_copies

    missing = missing_copies(session)
    witnesses = sorted(set(witness_ids))
    required = set(outcome.required_evidence_clue_ids)
    sources: dict[str, str] = {}
    for clue in session.scenario.clues:
        if clue.clue_id not in required or clue.status not in {
            ClueProgressState.DISCOVERED, ClueProgressState.SHARED_WITH_PARTY, ClueProgressState.PRIVATE_TO_ACTOR,
        }:
            continue
        viewers = set(clue.visible_to)
        for actor_id in witnesses:
            if (actor_id, clue.clue_id) in missing:
                continue
            if clue.visibility_scope == VisibilityScope.PUBLIC or (
                clue.visibility_scope in {VisibilityScope.INVESTIGATOR_PRIVATE, VisibilityScope.SHARED_SUBSET}
                and actor_id in viewers
            ):
                sources[clue.clue_id] = actor_id
                break
    return sources


def _has_evidence_receipt(session: SessionState, action: AuthoritativeAction, outcome: KeeperOutcomeSpec) -> bool:
    if not outcome.required_evidence_clue_ids:
        return True
    # Later sharing, travel, or withdrawal of a clue doesn't change what the witnesses knew at the time.
    record = action.structured_action.get(OUTCOME_EVIDENCE_RECEIPT_KEY)
    if (not isinstance(record, dict) or set(record) != set(outcome.required_evidence_clue_ids)
            or not all(isinstance(actor, str) for actor in record.values())):
        return False
    if outcome.requires_player_declaration:
        witnesses = set(_confirmed_declaration_actors(session, action))
    elif outcome.requires_scene_player_declarations:
        witnesses = set(action.visible_to)
    elif isinstance(report := action.structured_action.get(KEEPER_OUTCOME_REPORT_KEY), dict):
        receiver = report.get("receiver_actor_id")
        witnesses = {receiver} if isinstance(receiver, str) else set()
    else:
        witnesses = {person.actor_id for person in session.participants}
    return witnesses.issuperset(record.values())


def keeper_outcome_deadline(session: SessionState, outcome: KeeperOutcomeSpec) -> TimedPlotEntry | None:
    if outcome.deadline_timed_plot_id is None:
        return None
    return next((entry for entry in session.timed_plot if entry.plan_id == outcome.deadline_timed_plot_id), None)


def outcome_place(session: SessionState, outcome: KeeperOutcomeSpec, actor_ids: Iterable[str] = ()) -> str:
    """Where it happens: in its own place, or wherever whoever does it is standing."""
    if not outcome.anywhere:
        return outcome.scene_id
    return next((investigator_scene(session, actor).scene_id for actor in actor_ids), session.current_scene.scene_id)


def is_ruled_out(session: SessionState, beat: ScenarioBeat) -> bool:
    """Something that has happened shut the door on this. The record of blocked beats only catches up with the next action."""
    shut = beat.block_conditions or beat.block_when
    past = {*keeper_confirmed_beat_ids(session), *session.progress_state.completed_beats}
    return beat.beat_id in session.progress_state.blocked_beats or bool(shut) and any(
        one.beat_status_is and one.beat_status_is.status == ScenarioBeatStatus.COMPLETED and one.beat_status_is.beat_id in past
        for one in [shut, *shut.any_of])


def keeper_outcome_deadline_blocker(session: SessionState, outcome: KeeperOutcomeSpec) -> str | None:
    if outcome.deadline_timed_plot_id is None:
        return None
    entry = keeper_outcome_deadline(session, outcome)
    clock = session.canonical_state.world_time_state if session.canonical_state is not None else None
    if entry is None or clock is None or not clock.clock_configured:
        return "先设好剧情时间，才知道有没有过期。"
    if (clock.game_day, clock.minute_of_day) >= (entry.game_day, entry.minute_of_day):
        return "已经过了截止时间，请走别的分支。"
    return None


def _has_valid_deadline_receipt(session: SessionState, action: AuthoritativeAction, outcome: KeeperOutcomeSpec) -> bool:
    if outcome.deadline_timed_plot_id is None:
        return True
    entry = keeper_outcome_deadline(session, outcome)
    receipt = action.structured_action.get(OUTCOME_DEADLINE_RECEIPT_KEY)
    if entry is None or not isinstance(receipt, dict) or receipt.get("plan_id") != entry.plan_id:
        return False
    day, minute = receipt.get("game_day"), receipt.get("minute_of_day")
    return (type(day) is int and day >= 1 and type(minute) is int and 0 <= minute < MINUTES_PER_DAY
            and (day, minute) < (entry.game_day, entry.minute_of_day))


def is_authenticated_player_declaration(session: SessionState, action: AuthoritativeAction) -> bool:
    return (
        action.source_type == AuthoritativeActionSource.HUMAN_PLAYER
        and action.actor_type == ActorType.INVESTIGATOR
        and action.invalidated_by_rollback_version is None
        and action.structured_action.get("type") == "free_text_action"
        and action.structured_action.get(PLAYER_DECLARATION_ROLE_PROOF) is True
        and any(person.actor_id == action.actor_id and person.kind == ParticipantKind.HUMAN for person in session.participants)
    )


def human_declaration_seats(session: SessionState) -> set[str]:
    return {person.actor_id for person in session.participants if person.kind == ParticipantKind.HUMAN}


def scene_human_declaration_seats(session: SessionState, scene_id: str) -> set[str]:
    return human_declaration_seats(session).intersection(present_investigators_at_scene(session, scene_id))


def covers_declaration_seats(actors: tuple[str, ...], seats: set[str]) -> bool:
    return bool(actors) and len(actors) == len(seats) and set(actors) == seats


def covers_all_player_declarations(session: SessionState, actors: tuple[str, ...]) -> bool:
    return covers_declaration_seats(actors, human_declaration_seats(session))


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


def _keeper_record_confirms_beat(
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
        and all(_has_valid_deadline_receipt(session, action, beat.keeper_outcome)
                and _has_evidence_receipt(session, action, beat.keeper_outcome)
                for beat in session.scenario.beats if beat.beat_id == beat_id and beat.keeper_outcome is not None)
    )


def _confirmed_declaration_actors(session: SessionState, action: AuthoritativeAction) -> tuple[str, ...]:
    links = action.structured_action.get("source_player_action_ids")
    if not isinstance(links, list) or not links or not all(isinstance(link, str) for link in links):
        return ()
    required = set(links)
    if len(required) != len(links):
        return ()
    key = action.structured_action.get(KEEPER_CONFIRMED_BEAT_KEY)
    outcome = next((beat.keeper_outcome for beat in session.scenario.beats if beat.beat_id == key), None)
    actors: list[str] = []
    for previous in session.authoritative_actions:
        if previous.action_id == action.action_id:
            break
        if (previous.action_id in required and is_authenticated_player_declaration(session, previous)
                and matches_decision(session, previous, outcome)):
            required.remove(previous.action_id)
            actors.append(previous.actor_id)
    return tuple(actors) if not required else ()


def matches_keeper_narration(
    session: SessionState, action: AuthoritativeAction, event: SessionEvent | None, beat_id: str,
) -> bool:
    if event is None:
        return False
    payload = event.structured_payload
    return (
        event.is_authoritative and event.event_type == EventType.MANUAL_ACTION
        and event.actor_type == ActorType.KEEPER and event.actor_id == session.keeper_id
        and event.created_at == action.created_at and event.text == action.text
        and event.visibility_scope == action.visibility_scope and event.visible_to == action.visible_to
        and payload.get("type") == "keeper_narration"
        and payload.get("authoritative_action_id") == action.action_id
        and payload.get(KEEPER_CONFIRMED_BEAT_KEY) == beat_id
        and payload.get("source_player_action_ids") == action.structured_action.get("source_player_action_ids")
    )


def action_confirms_beat(session: SessionState, action: AuthoritativeAction, beat_id: str) -> bool:
    if not _keeper_record_confirms_beat(session, action, beat_id):
        return False
    beat = next((item for item in session.scenario.beats if item.beat_id == beat_id), None)
    if beat is None:
        return False
    outcome = beat.keeper_outcome
    if outcome is not None and outcome.requires_all_player_declarations:
        return covers_all_player_declarations(session, _confirmed_declaration_actors(session, action))
    if outcome is not None and outcome.requires_scene_player_declarations:
        # The service delivers only to the witnesses at confirmation. Their later movement
        # cannot change who made this decision.
        recipients = set(action.visible_to)
        scope = VisibilityScope.INVESTIGATOR_PRIVATE if len(recipients) == 1 else VisibilityScope.SHARED_SUBSET
        return (action.visibility_scope == scope and len(action.visible_to) == len(recipients)
                and covers_declaration_seats(_confirmed_declaration_actors(session, action), recipients))
    if outcome is None or not outcome.requires_player_declaration:
        return True
    # Personal endings do not complete global beats; their authority is checked separately.
    return not outcome.personal_ending_group and len(_confirmed_declaration_actors(session, action)) == 1


@dataclass(frozen=True)
class PersonalEndingReceipt:
    beat_id: str
    narration: str
    source_action_id: str


def _personal_ending_groups(session: SessionState) -> dict[str, str]:
    return {
        beat.beat_id: beat.keeper_outcome.personal_ending_group for beat in session.scenario.beats
        if beat.keeper_outcome is not None and beat.keeper_outcome.personal_ending_group
    }


def has_personal_ending_history(session: SessionState) -> bool:
    if any(entry.decision_group and entry.personal_receipts for entry in session.timed_plot):
        return True
    groups = _personal_ending_groups(session)
    # A backup may retain private narration invalidated by rollback.
    return bool(groups) and any(
        isinstance(beat_id := action.structured_action.get(KEEPER_CONFIRMED_BEAT_KEY), str) and beat_id in groups
        for action in session.authoritative_actions
    )


def investigator_personal_ending_choices(session: SessionState) -> dict[tuple[str, str], PersonalEndingReceipt]:
    """Return (investigator, personal ending group) to the confirmed branch."""
    groups = _personal_ending_groups(session)
    if not groups:
        return {}
    choices: dict[tuple[str, str], PersonalEndingReceipt] = {}
    for action in session.authoritative_actions:
        beat_id = action.structured_action.get(KEEPER_CONFIRMED_BEAT_KEY)
        if not isinstance(beat_id, str) or beat_id not in groups or not _keeper_record_confirms_beat(session, action, beat_id):
            continue
        actors = _confirmed_declaration_actors(session, action)
        if len(actors) == 1 and action.visibility_scope == VisibilityScope.INVESTIGATOR_PRIVATE and action.visible_to == list(actors):
            actor = actors[0]
            source_id, = action.structured_action["source_player_action_ids"]
            choices.setdefault((actor, groups[beat_id]), PersonalEndingReceipt(beat_id, action.text, source_id))
    return choices


def personal_endings_by_investigator(session: SessionState) -> dict[str, list[str]]:
    """Collect confirmed choices. Separately written epilogues stay in the original case."""
    endings: dict[str, list[str]] = {}
    for (actor, _), receipt in investigator_personal_ending_choices(session).items():
        endings.setdefault(actor, []).append(receipt.narration)
    return endings


def afterword_declarants(session: SessionState, requested: set[str]) -> dict[str, set[str]]:
    """Match the original declarations, never the current location or a later listener."""
    if not requested:
        return {}
    outcomes = {beat.beat_id: beat.keeper_outcome for beat in session.scenario.beats
                if beat.beat_id in requested and beat.keeper_outcome}
    events = {event.event_id: event for event in session.timeline}
    personal = investigator_personal_ending_choices(session)
    result: dict[str, set[str]] = {}
    for action in session.authoritative_actions:
        key = action.structured_action.get(KEEPER_CONFIRMED_BEAT_KEY)
        if not isinstance(key, str) or key not in outcomes:
            continue
        if not matches_keeper_narration(session, action, events.get(action.canonical_event_id or ""), key):
            continue
        outcome = outcomes[key]
        actors = _confirmed_declaration_actors(session, action)
        if outcome.personal_ending_group:
            if len(actors) != 1 or not _keeper_record_confirms_beat(session, action, key):
                continue
            choice = personal.get((actors[0], outcome.personal_ending_group))
            if not choice or choice.beat_id != key or choice.narration != action.text:
                continue
        elif key not in session.progress_state.completed_beats or not action_confirms_beat(session, action, key):
            continue
        result.setdefault(key, set()).update(actors)
    return result


def has_archived_personal_endings(character_states: Mapping[str, SessionCharacterState]) -> bool:
    return any(memory.personal_endings for state in character_states.values() for memory in state.case_memory_history)


def keeper_confirmed_beat_ids(session: SessionState) -> set[str]:
    return {
        beat.beat_id
        for beat in session.scenario.beats
        for action in session.authoritative_actions
        if action_confirms_beat(session, action, beat.beat_id)
    }


_DONE = re.compile("(?:^|\\n)\\s*做成以后[：:]\\s*(.+)", re.S)


def shown_when_done(keeper_note: str) -> str:
    """The last part of such a note may say what everybody sees once it is done. It is marked as such: the rest is for the Keeper alone."""
    return found[1].strip() if (found := _DONE.search(keeper_note)) else ""
