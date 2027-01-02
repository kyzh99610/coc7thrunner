"""Blood at a table without a person in the Keeper's chair: one player strikes another, and somebody bleeds.

Who hits whom comes from what the player has written. The dice, the damage and what it does to the body come from the same service calls
a person's buttons use."""
from __future__ import annotations

from coc_runner.application import auto_table_words as words
from coc_runner.application.scenario_resolution import scenario_resolution_blocking_prompts
from coc_runner.application.session_service import SessionService
from coc_runner.domain import auto_table
from coc_runner.domain.belongings import the_same
from coc_runner.domain.blows import Blow, damage_done, how_bad, in_hand, wound
from coc_runner.domain.companion_check import task_resolution_payload
from coc_runner.domain.dice import RollOutcome
from coc_runner.domain.dying import DYING_ROLL_RECEIPT
from coc_runner.domain.environmental_damage import KeeperEnvironmentalDamageRequest
from coc_runner.domain.investigator_activity import active_defense_block_reason
from coc_runner.domain.models import (
    AuthoritativeAction, KeeperCheckPromptRequest, KeeperDyingRollRequest, KeeperOpposedCheckPromptRequest, KeeperPromptStatus,
    KeeperWoundResolution, KeeperWoundResolutionRequest, QueuedKPPrompt, SessionParticipant, SessionState, UpdateKeeperPromptRequest,
)
from coc_runner.domain.wound_consciousness import KeeperWoundConsciousnessRequest

_DEEP = {RollOutcome.HARD_SUCCESS, RollOutcome.EXTREME_SUCCESS, RollOutcome.CRITICAL_SUCCESS}
HITS_BACK, DODGES, HOLDS_ON = "还手", "闪避", "攥着不放"


def strike(sessions: SessionService, session: SessionState, source: AuthoritativeAction, mate: SessionParticipant) -> None:
    """Ask for the roll. Against fists and blades the other one does what he is better at; nobody dodges a bullet, or a knife while unconscious."""
    grabs = words.goes_for(session, source) is None
    weapon = in_hand("" if grabs else source.text, _person(session, str(source.actor_id)).character)
    skill, _ = words.skill_for(session, str(source.actor_id), weapon.skill, "手枪" if weapon.gun else "斗殴", "斗殴")
    common = {"operator_id": session.keeper_id, "target_actor_id": source.actor_id, "source_player_action_id": source.action_id,
              "expected_state_version": session.state_version}
    if weapon.gun or active_defense_block_reason(session, mate.actor_id) is not None:
        sessions.request_investigator_check(session.session_id, KeeperCheckPromptRequest(check_kind="skill", check_name=skill, **common))
        return
    dodge, fists = (words.skill_for(session, mate.actor_id, name)[1] for name in ("闪避", "斗殴"))
    if grabs:
        sessions.request_investigator_opposed_check_prompt(session.session_id, KeeperOpposedCheckPromptRequest(
            actor_check_kind="skill", actor_check_name=skill, opponent_label=f"{mate.display_name}{HOLDS_ON}", opponent_goal="不松手",
            opponent_target_value=max(dodge, fists, 1), even_goes_to="opponent", **common))
        return
    sessions.request_investigator_opposed_check_prompt(session.session_id, KeeperOpposedCheckPromptRequest(
        actor_check_kind="skill", actor_check_name=skill, opponent_label=f"{mate.display_name}{HITS_BACK if fists > dodge else DODGES}",
        opponent_goal="不挨这一下", opponent_target_value=max(dodge, fists, 1), even_goes_to="actor" if fists > dodge else "opponent", **common))


def what_came_of_it(session: SessionState, source: AuthoritativeAction, receipt: AuthoritativeAction | None, hit_points: dict[str, int],
                    grabbed: dict[str, str]) -> Blow | None:
    """Read off the dice. ``hit_points``: what is left of everybody this round, for two may go for the same man.
    ``grabbed``: who has got hold of what this round. Whoever comes second finds an empty hand."""
    mate, thing = words.goes_for(session, source), ""
    if mate is None:
        mate, thing = words.snatches(session, source)
    if mate is None and receipt is not None and (on := words.strikes(session, source)):
        by, payload = _person(session, str(source.actor_id)), task_resolution_payload(receipt)
        weapon, deep = in_hand(source.text, by.character), str(payload.get("effective_outcome") or (payload.get("roll") or {}).get("outcome")) in _DEEP
        return Blow(by=by.display_name, on=on, weapon=weapon, lands=bool(payload.get("success")), how_bad=wound(source.text, on, weapon, deep=deep), marks=True)
    if mate is None or receipt is None:
        return None
    by, payload = _person(session, str(source.actor_id)), task_resolution_payload(receipt)
    if thing:
        late = next((who for what, who in grabbed.items() if the_same(what, thing)), "")
        lands = bool(payload.get("success")) and not late
        if lands:
            grabbed[thing] = by.display_name
        return Blow(by=by.display_name, on=mate.display_name, weapon=in_hand("", by.character), lands=lands, grabs=thing, late=late)
    weapon, lands = in_hand(source.text, by.character), bool(payload.get("success"))
    turned = not lands and payload.get("resolution") == "opponent_win" and str(payload.get("opponent_label") or "").endswith(HITS_BACK)
    if not (lands or turned):
        return Blow(by=by.display_name, on=mate.display_name, weapon=weapon, lands=False)
    hurt = by if turned else mate
    outcome = str(payload.get("effective_outcome") or (payload.get("roll") or {}).get("outcome") or RollOutcome.SUCCESS)
    # Hitting back is never the perfect blow, and is done with whatever the hand is: a fist.
    raw = damage_done(in_hand("", mate.character), mate.character, RollOutcome.SUCCESS, throw=source.action_id) if turned else damage_done(weapon, by.character, outcome, throw=source.action_id)
    before = hit_points.setdefault(hurt.actor_id, session.character_states[hurt.actor_id].current_hit_points)
    done = max(0, raw - hurt.character.armor_value)
    hit_points[hurt.actor_id] = max(0, before - done)
    return Blow(by=by.display_name, on=mate.display_name, weapon=weapon, lands=lands, turned=turned, damage=raw,
                how_bad=how_bad(done, before=before, most=hurt.character.max_hit_points))


def draw_blood(sessions: SessionService, session: SessionState, blow: Blow) -> None:
    """Off the sheet it goes. Whoever is down already and is struck once more does not get up again."""
    hurt = next(person for person in session.participants if person.display_name == blow.hurt)
    if session.character_states[hurt.actor_id].current_hit_points <= 0:
        _decide(sessions, session, hurt.actor_id, KeeperWoundResolution.CONFIRM_DEATH if _by_itself(session, hurt.actor_id)
                else KeeperWoundResolution.KEEP_RESCUE_WINDOW_OPEN)
        return
    sessions.record_keeper_environmental_damage(session.session_id, KeeperEnvironmentalDamageRequest(
        operator_id=session.keeper_id, expected_state_version=session.state_version, target_actor_id=hurt.actor_id,
        damage_label=f"挨了{blow.on if blow.turned else blow.by}一下", damage_expression=str(blow.damage), armor_mode="apply",
        reason=f"{blow.by}冲{blow.on}动了手。", damage_confirmed=True))


def bandage(sessions: SessionService, session: SessionState, mate: SessionParticipant) -> None:
    _decide(sessions, session, mate.actor_id, KeeperWoundResolution.STABILIZE_UNCONSCIOUS)


def wounds(session: SessionState) -> list[QueuedKPPrompt]:
    """Reminders about wounds that the dice can settle. Whether a person's investigator is really dead is for a person to say."""
    return [prompt for prompt in scenario_resolution_blocking_prompts(session)
            if prompt.category == "combat_follow_up" and (state := session.character_states.get(prompt.combat_actor_id or ""))
            and not (state.is_dying and state.dying_roll and not state.dying_roll.held_on and not _by_itself(session, str(prompt.combat_actor_id)))]


def to_see_to(session: SessionState, *, last: bool = False) -> tuple[str, QueuedKPPrompt] | None:
    """What has to be done about somebody's wounds now. Dying takes a while: one roll a round, and in between the others may still save him.

    ``last``: the story is over, and nobody is left hanging between life and death."""
    for prompt in wounds(session):
        state = session.character_states[str(prompt.combat_actor_id)]
        if prompt.wound_consciousness_pending:
            return "awake", prompt
        if not state.is_dying or state.death_confirmed:
            return "noted", prompt
        rolls = [event.created_at for event in session.timeline if event.structured_payload.get("control_type") == DYING_ROLL_RECEIPT
                 and event.structured_payload.get("target_actor_id") == prompt.combat_actor_id and event.created_at > prompt.created_at]
        if state.dying_roll and not state.dying_roll.held_on:
            return "dead", prompt
        if last and rolls:
            return "saved", prompt
        if last or auto_table.rounds_since(session, rolls[-1] if rolls else prompt.created_at):
            return "hangs_on", prompt
    return None


def see_to(sessions: SessionService, session: SessionState, what: str, prompt: QueuedKPPrompt) -> None:
    actor, version = str(prompt.combat_actor_id), session.state_version
    if what == "awake":
        sessions.record_keeper_wound_consciousness(session.session_id, actor, KeeperWoundConsciousnessRequest(
            operator_id=session.keeper_id, expected_state_version=version, prompt_id=prompt.prompt_id, check_confirmed=True))
    elif what == "hangs_on":
        sessions.record_dying_roll(session.session_id, actor, KeeperDyingRollRequest(operator_id=session.keeper_id, expected_state_version=version))
    elif what in {"dead", "saved"}:
        _decide(sessions, session, actor, KeeperWoundResolution.CONFIRM_DEATH if what == "dead" else KeeperWoundResolution.STABILIZE_UNCONSCIOUS)
    else:
        sessions.update_keeper_prompt_status(session.session_id, prompt.prompt_id, UpdateKeeperPromptRequest(
            operator_id=session.keeper_id, expected_state_version=version, status=KeeperPromptStatus.COMPLETED))


def _person(session: SessionState, actor_id: str) -> SessionParticipant:
    return next(person for person in session.participants if person.actor_id == actor_id)


def _by_itself(session: SessionState, actor_id: str) -> bool:
    return bool(session.auto_table and actor_id in session.auto_table.seats)


def _decide(sessions: SessionService, session: SessionState, actor_id: str, how: KeeperWoundResolution) -> None:
    sessions.resolve_keeper_wound_status(session.session_id, actor_id, KeeperWoundResolutionRequest(operator_id=session.keeper_id, resolution=how))
