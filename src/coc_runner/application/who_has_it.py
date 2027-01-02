"""What the players have pocketed, torn up or burnt, read off the session: nothing of this is stored a second time."""
from __future__ import annotations

from collections.abc import Sequence

from coc_runner.domain.auto_table import known_as
from coc_runner.domain.belongings import Kept, ledger
from coc_runner.domain.blows import struck
from coc_runner.domain.companion_check import task_resolution_payload
from coc_runner.domain.going_by import first_name, other_names, with_names
from coc_runner.domain.models import SessionState
from coc_runner.domain.player_declaration import withdrawn_player_action_ids
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.turn_evidence import PLAYER_DECLARATION_ACTION_TYPE, effective_rule_check_receipt


def spelt_out(session: SessionState, actor_id: str, text: str) -> str:
    """The deed with names where the player has written “his”: for reading only, never to be shown."""
    return with_names(text, [*(person.display_name for person in session.participants if person.actor_id != actor_id), *(npc.name for npc in session.scenario.npcs)])


def rolled(session: SessionState, action_id: str) -> bool | None:
    """Whether the roll for this deed came off, or nothing if there was none."""
    first = next((action for action in session.authoritative_actions
                  if action.structured_action.get("source_player_action_id") == action_id and "success" in action.structured_action), None)
    return bool(task_resolution_payload(effective_rule_check_receipt(session.authoritative_actions, first)).get("success")) if first else None


def beaten(session: SessionState) -> dict[str, tuple[str, str]]:
    """Who of the people in the story has been struck by a player and is not likely to forget it: name -> (by whom, how)."""
    called = {person.actor_id: person.display_name for person in session.participants}
    people, withdrawn = [npc.name for npc in session.scenario.npcs], withdrawn_player_action_ids(session)
    return {whom: (called[action.actor_id], action.text) for action in session.authoritative_actions
            if action.actor_id in called and action.structured_action.get("type") == PLAYER_DECLARATION_ACTION_TYPE and action.action_id not in withdrawn
            and action.invalidated_by_rollback_version is None and (whom := struck(spelt_out(session, str(action.actor_id), action.text), called[action.actor_id], people)) and rolled(session, action.action_id)}


def kept(session: SessionState) -> list[Kept]:
    """Only what has been told already: what is still up in the air this round is in nobody's pocket."""
    called = {person.actor_id: person.display_name for person in session.participants}
    pending = {source.action_id for source in inspect_player_turn(session).source_actions}
    withdrawn = withdrawn_player_action_ids(session)
    deeds = []
    for action in session.authoritative_actions:
        if (action.actor_id not in called or action.structured_action.get("type") != PLAYER_DECLARATION_ACTION_TYPE or action.action_id in pending | withdrawn
                or action.invalidated_by_rollback_version is not None):
            continue
        worked, secret = rolled(session, action.action_id), action.visibility_scope == "investigator_private"
        if worked is False and not secret:
            continue  # On the sly, bad dice mean that he was seen, not that he did not get it.
        knows = None if not secret or worked is False else [called[one] for one in action.visible_to if one in called]
        deeds.append((called[action.actor_id], spelt_out(session, action.actor_id, action.text), knows))
    return ledger(deeds, called.values(), {name for npc in session.scenario.npcs for name in (npc.name, first_name(npc.name), *other_names(npc.name)) if len(name) > 1} | set(known_as(session)))


def spoken_of(held: Sequence[Kept], text: str, me: str) -> list[str]:
    """Where the things are that this deed is about, as far as he can know."""
    return [one.as_known_to(me) for one in held if any(one.thing[start:] in text for start in range(max(1, len(one.thing) - 1)))]

