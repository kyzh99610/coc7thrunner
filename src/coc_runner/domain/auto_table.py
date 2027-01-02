"""What an automatic Keeper is allowed to do next. The rules, the module and the saved game decide; no model is asked here."""
from __future__ import annotations

from collections import Counter
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime
import re

from coc_runner.domain.belongings import undoes
from coc_runner.domain.canonical_state import CanonicalSceneGateStatus
from coc_runner.domain.going_by import first_name, goes_by, other_names
from coc_runner.domain.investigator_location import investigator_scene, present_investigators_at_scene
from coc_runner.domain.joint_resolution import assess_fronts
from coc_runner.domain.loose_ends import Lead, leads
from coc_runner.domain.models import (
    AuthoritativeAction, AuthoritativeActionSource, ClueProgressState, KeeperOutcomeSpec, ScenarioBeat, ScenarioConclusion, ScenarioConclusionOutcome,
    ScenarioNPC, ScenarioScene, SessionState, VisibilityScope,
)
from coc_runner.domain.player_declaration import withdrawn_player_action_ids
from coc_runner.domain.scenario_beat_outcome import (
    is_ruled_out, keeper_confirmed_beat_ids, keeper_outcome_deadline_blocker, keeper_outcome_evidence_sources, outcome_place, requires_keeper_outcome,
)
from coc_runner.domain.scenario_resolution import assess_scenario_conclusion, keeper_ending_options
from coc_runner.domain.turn_evidence import KEEPER_SCENE_TRANSITION_ACTION_TYPE, PLAYER_DECLARATION_ACTION_TYPE
from coc_runner.domain.what_it_takes import Step, first_steps

_UNSEEN = {ClueProgressState.UNDISCOVERED, ClueProgressState.PARTIALLY_UNDERSTOOD}
_BEST_FIRST = (ScenarioConclusionOutcome.RESOLVED, ScenarioConclusionOutcome.PARTIAL, ScenarioConclusionOutcome.FAILED,
               ScenarioConclusionOutcome.ABANDONED)


def unseen(session: SessionState) -> list[Lead]:
    return [lead for lead in leads(session) if lead.clue.status in _UNSEEN]


_STUCK = 3  # rounds without a find


def _still_to_see(session: SessionState) -> dict[str, str]:
    """Core clues can turn up in a second place, so that nobody misses them for good. But “the note in the bookshop” is not in the villa
    while nobody has been to the bookshop: every such clue, and the place where it really is."""
    source = session.scenario.authoring_source
    if source is None:
        return {}
    places = {scene.scene_id.rpartition(".")[2]: scene for scene in session.scenario.scenes}
    clues = {clue.clue_id.rpartition(".")[2]: clue.clue_id for clue in session.scenario.clues}
    return {clues[str(one.key)]: first.scene_id for one in source.clues
            if len(one.source_scene_keys) > 1 and str(one.key) in clues and (first := places.get(str(one.primary_scene))) is not None
            and not been_in(session, first) and (_open(session, first) or first.entry_policy == "keeper") and first.visibility_scope == VisibilityScope.PUBLIC}


def _pairs(text: str) -> set[str]:
    return {run[at:at + 2] for run in re.findall("[一-龥]+", text) for at in range(len(run) - 1)}


def known_as(session: SessionState) -> dict[str, str]:
    """“老周” all through the module is 周守潮 in its list of people, as long as there is only one Zhou."""
    story = session.scenario
    book = "\n".join([story.hook, *(part for scene in story.scenes for part in (scene.summary, *scene.keeper_notes)), *(part for clue in story.clues for part in (clue.text, *clue.alternate_paths)),
                      *(part for npc in story.npcs for part in (npc.role or "", *npc.tells, *npc.keeper_notes))])
    listed = [npc.name for npc in story.npcs if re.fullmatch("[一-龥]{2,3}", npc.name)]
    return {called: name for name in listed if sum(other[0] == name[0] for other in listed) == 1
            for called in (f"老{name[0]}", f"小{name[0]}") if called in book and called not in "".join(listed)}


def _speaker_away(session: SessionState, clue: ScenarioClue) -> bool:
    """The clue is what somebody says, and he is not here to say it."""
    runtimes, nicknames = session.canonical_state.npc_runtime if session.canonical_state else {}, known_as(session)
    said = [*re.findall("([^。！？“”\n]{0,60}?)[：“]", clue.text)[:3], *re.findall("^[^，。！？]{2,8}", clue.text)]
    everybody = [npc.name for npc in session.scenario.npcs]
    speakers = [npc for npc in session.scenario.npcs for called in (*goes_by(npc.name, everybody), *(nick for nick, name in nicknames.items() if name == npc.name))
                if any(re.search(f"{re.escape(called)}(?!的|家|写|留|签|记|画)", lead) for lead in said)]
    return bool(speakers) and not any((one := runtimes.get(npc.npc_id)) and one.present_in_scene and one.active_scene_id == session.current_scene.scene_id for npc in speakers)


def within_reach(session: SessionState, said: str = "", by: Iterable[str] = ()) -> list[Lead]:
    """What can be found where somebody is standing now. ``said``: what they do. Whoever hits on the second way takes it.

    ``by``: who is looking. What one of them has found behind the others' backs is still there for the others to find."""
    looking = set(by)
    here, elsewhere, stuck = session.current_scene.scene_id, _still_to_see(session), rounds_without_a_find(session) >= _STUCK
    ways = {one.key: " ".join(method for scene, method in one.source_pairs if here.endswith(f".scene.{scene}"))
            for one in (session.scenario.authoring_source.clues if elsewhere and session.scenario.authoring_source else ())}
    people = _pairs(" ".join(npc.name for npc in session.scenario.npcs))

    def offered(clue: ScenarioClue) -> bool:
        if elsewhere.get(clue.clue_id, here) == here:
            return True
        if _speaker_away(session, clue):
            return False  # “He turns the gong over and says”, and he is down at the shore.
        way = ways.get(int(clue.clue_id.rpartition(".")[2]), "")
        return stuck or len((_pairs(way) & _pairs(said)) - people) >= (3 if len(way) > 80 else 2)
    still = [lead for lead in leads(session) if lead.clue.status in _UNSEEN or looking & set(lead.here) - set(lead.known_to)]
    return [lead for lead in still if lead.here and offered(lead.clue)]


def _open(session: SessionState, scene: ScenarioScene) -> bool:
    gate = session.canonical_state.scene_gate_runtime.get(scene.scene_id) if session.canonical_state else None
    return gate.status != CanonicalSceneGateStatus.LOCKED if gate else scene.revealed


def _hides_something(session: SessionState, scene: ScenarioScene) -> bool:
    wanted, elsewhere = {lead.clue.clue_id for lead in unseen(session)}, _still_to_see(session)
    return any(clue in wanted and elsewhere.get(clue, scene.scene_id) == scene.scene_id for clue in scene.linked_clue_ids)


def _awaits_a_decision(session: SessionState, scene: ScenarioScene) -> bool:
    """Something to hope for is settled there. Nobody stands about waiting to fail."""
    return any(beat.keeper_outcome and beat.keeper_outcome.scene_id == scene.scene_id and _worth_hoping_for(session, beat) for beat in _undecided(session))


def shut(session: SessionState) -> list[ScenarioScene]:
    """Places this Keeper may open and has not yet, in the order of the module. A place behind clues stays shut until they are found."""
    return [scene for scene in session.scenario.scenes if scene.visibility_scope == VisibilityScope.PUBLIC and scene.entry_policy == "keeper"
            and scene.scene_id != session.current_scene.scene_id and not _open(session, scene)]


def exits(session: SessionState) -> list[ScenarioScene]:
    """Where the party can go from here. When every open place is used up, the module's own order opens one more."""
    here = session.current_scene.scene_id
    others = [scene for scene in session.scenario.scenes if scene.scene_id != here and scene.visibility_scope == VisibilityScope.PUBLIC]
    free = [scene for scene in others if _open(session, scene)]
    known = [scene for scene in session.scenario.scenes if scene.scene_id == here or scene in free]
    if any(_hides_something(session, scene) for scene in known):
        return free
    closed = shut(session)
    more = [scene for scene in closed if _hides_something(session, scene)]
    if not more and not any(_awaits_a_decision(session, scene) for scene in known):
        more = [scene for scene in closed if _awaits_a_decision(session, scene)]
    return [*free, *more[:1]]


def been_in(session: SessionState, scene: ScenarioScene) -> bool:
    runtime = session.canonical_state.scene_runtime.get(scene.scene_id) if session.canonical_state else None
    return bool(runtime and runtime.entry_count)


def worn_out(session: SessionState, scene: ScenarioScene) -> bool:
    """They have been there, and nothing is left to be found or decided."""
    return been_in(session, scene) and not _hides_something(session, scene) and not _awaits_a_decision(session, scene)


def is_open(session: SessionState, scene: ScenarioScene) -> bool:
    return _open(session, scene)


def _undecided(session: SessionState) -> list[ScenarioBeat]:
    """Big decisions still to come that lead to an ending this table can really reach."""
    settled = keeper_confirmed_beat_ids(session)
    live = {*session.progress_state.unlocked_beats, *session.progress_state.completed_beats, session.progress_state.current_beat}
    return [beat for beat in session.scenario.beats
            if requires_keeper_outcome(session, beat) and beat.beat_id not in settled and beat.beat_id in live and not is_ruled_out(session, beat)
            and not (beat.keeper_outcome and (beat.keeper_outcome.personal_ending_group
                                              or keeper_outcome_deadline_blocker(session, beat.keeper_outcome)))
            and any(_reachable(session, ending) for ending in session.scenario.conclusions if beat.beat_id in _beats_of(ending))]


def settled(session: SessionState) -> list[str]:
    """What an ending hangs on and the party has done, by its title. What only one player knows is left out."""
    done, counts = keeper_confirmed_beat_ids(session), set().union(*(_beats_of(ending) for ending in session.scenario.conclusions))
    return [beat.title for beat in session.scenario.beats
            if beat.beat_id in done & counts and not (beat.keeper_outcome and beat.keeper_outcome.personal_ending_group)]


def _beats_of(ending: ScenarioConclusion) -> set[str]:
    return {*ending.required_completed_beat_ids, *(beat for route in ending.alternative_keeper_outcome_routes for beat in route)}


def _reachable(session: SessionState, ending: ScenarioConclusion) -> bool:
    """Endings that need two groups acting in the same minute are left to a person."""
    return (not ending.simultaneous_beat_ids
            and not (ending.joint_fronts and any(not front.satisfied for front in assess_fronts(session, ending.joint_fronts)))
            and not set(ending.excluded_keeper_outcome_ids) & keeper_confirmed_beat_ids(session))


def _pairs(text: str) -> set[str]:
    plain = re.sub(r"\W+", "", text)
    return {plain[index:index + 2] for index in range(len(plain) - 1)}


_ONLY_SAID = re.compile("[吗？?]|如果|要是|要不要|能不能|商量|建议|打听|别|不|没")
_LEFT_UNDONE = re.compile("未能|未|没能|没有|没|无法|不能")  # “没能拦住他” is nothing anybody sets out to do, and the words are those of trying to.


def _pairs_of(*texts: str) -> set[str]:
    return set().union(*map(_pairs, texts))


def _speaks_of(session: SessionState, said: str, beat: ScenarioBeat) -> bool:
    """The players mean this very deed. Naming the place or a person is not enough, and nobody fails by a slip of the tongue."""
    if undoes(said, beat.title, beat.keeper_outcome.keeper_note if beat.keeper_outcome else "", [person.display_name for person in session.participants]):
        return True
    names = _pairs_of(session.scenario.title, *(scene.title for scene in session.scenario.scenes), *(npc.name for npc in session.scenario.npcs))
    deed = {pair for pair in _pairs(beat.title) - names if "的" not in pair}
    if _worth_hoping_for(session, beat):
        return len(deed & _pairs(said)) >= 2
    # “We load up all six thousand pounds and open the gate for him”: in other words than the title, and in those of the module all the same.
    done = "，".join(part for part in re.split("[，。！；\n“”]", said) if not _ONLY_SAID.search(part))
    spelt = {pair for pair in _pairs(beat.keeper_outcome.keeper_note if beat.keeper_outcome else "") - names if "的" not in pair and "了" not in pair}
    if not _LEFT_UNDONE.match(beat.title) and len(deed & _pairs(done)) >= 2 and len((deed | spelt) & _pairs(done)) >= 5:
        return True
    return not _LEFT_UNDONE.match(beat.title) and len(deed & _pairs(said)) >= max(2, round(.4 * len(deed)))


def decisions_here(session: SessionState, said: str = "") -> list[ScenarioBeat]:
    """What could be settled in this place: once the case is clear, or as soon as the players themselves bring it up."""
    here = session.current_scene.scene_id
    witnesses = present_investigators_at_scene(session, here)
    clear = not any(lead.clue.core_clue_flag and (lead.here or lead.places) for lead in unseen(session)) and not any(
        _hides_something(session, scene) for scene in shut(session))  # Half the module unseen is no clear case.
    return [beat for beat in _undecided(session)
            if (clear and _worth_hoping_for(session, beat) or _speaks_of(session, said, beat))
            and (not (outcome := beat.keeper_outcome) or (outcome_place(session, outcome) == here and witnesses and not (
                set(outcome.required_evidence_clue_ids) - keeper_outcome_evidence_sources(session, outcome, witnesses).keys())))]


def still_to_do(session: SessionState, beat: ScenarioBeat, said: str = "") -> list[str]:
    """What has to happen before he gives in, and nobody in that place has said or done yet. A name called out at home has not reached him down in the yard."""
    outcome = beat.keeper_outcome
    if outcome is None or not (steps := first_steps(outcome.first_steps)):
        return []
    told = [said, *_said_there(session, outcome)]
    return [step.what for step in steps if not _has_been_done(step, told)]


def just_done(session: SessionState, deeds: Sequence[AuthoritativeAction]) -> list[tuple[ScenarioBeat, Step]]:
    """The first steps these deeds have taken, and none before them."""
    now, this_round = [deed.text for deed in deeds], {deed.action_id for deed in deeds}
    found = []
    for beat in _undecided(session):
        outcome = beat.keeper_outcome
        if outcome and (steps := first_steps(outcome.first_steps)) and (outcome.anywhere or outcome_place(session, outcome) == session.current_scene.scene_id):
            before = _said_there(session, outcome, but=this_round)
            found += [(beat, step) for step in steps if _has_been_done(step, now) and not _has_been_done(step, before)]
    return found


def _has_been_done(step: Step, told: Iterable[str]) -> bool:
    return any(word in text for text in told for word in step.words)


def _said_there(session: SessionState, outcome: KeeperOutcomeSpec, but: Collection[str] = ()) -> list[str]:
    """What the players have said and done where the big thing happens."""
    place = next((scene.title for scene in session.scenario.scenes if scene.scene_id == outcome.scene_id), "")
    start = next((scene.title for scene in session.scenario.scenes if scene.scene_id == session.scenario.start_scene_id), session.scenario.starting_location)
    moves = [(event.created_at, str(event.structured_payload.get("current_scene_title"))) for event in session.timeline
             if event.structured_payload.get("type") == KEEPER_SCENE_TRANSITION_ACTION_TYPE and event.structured_payload.get("current_scene_title")]
    withdrawn, told = {*withdrawn_player_action_ids(session), *but}, []
    for action in session.authoritative_actions:
        if (action.source_type == AuthoritativeActionSource.HUMAN_PLAYER and action.invalidated_by_rollback_version is None and action.action_id not in withdrawn
                and action.structured_action.get("type") == PLAYER_DECLARATION_ACTION_TYPE
                and (outcome.anywhere or next((title for at, title in reversed(moves) if at <= action.created_at), start) == place)):
            told.append(action.text)
    return told


def _worth_hoping_for(session: SessionState, beat: ScenarioBeat) -> bool:
    """Giving up is the players' idea or nobody's, unless the module knows no other way out."""
    ways = [ending for ending in session.scenario.conclusions if beat.beat_id in _beats_of(ending) and _reachable(session, ending)]
    hopeful = {ScenarioConclusionOutcome.RESOLVED, ScenarioConclusionOutcome.PARTIAL}
    return any(ending.outcome in hopeful for ending in ways) or not any(
        ending.outcome in hopeful and _reachable(session, ending) and _beats_of(ending) for ending in session.scenario.conclusions)


def next_decision(session: SessionState) -> ScenarioBeat | None:
    """What is left to settle once everything is known: whatever leads to the best ending, as far as they hold the proof it takes."""
    people = [person.actor_id for person in session.participants]

    def promise(beat: ScenarioBeat) -> int:
        return min(_BEST_FIRST.index(ending.outcome) for ending in session.scenario.conclusions if beat.beat_id in _beats_of(ending) and _reachable(session, ending))
    ready = [beat for beat in _undecided(session) if (outcome := beat.keeper_outcome) and _worth_hoping_for(session, beat)
             and not set(outcome.required_evidence_clue_ids) - keeper_outcome_evidence_sources(session, outcome, people).keys()]
    # Cutting him loose comes before the switch that kills everything that has grown together with it.
    return min(ready, key=lambda beat: (promise(beat), not any(_shuts(one, beat) for one in ready)), default=None)


def _shuts(one: ScenarioBeat, other: ScenarioBeat) -> bool:
    """Once the one is done, the other cannot be done any more."""
    shut = other.block_conditions or other.block_when
    return bool(shut) and any(each.beat_status_is and each.beat_status_is.beat_id == one.beat_id for each in [shut, *shut.any_of])


def spoils(session: SessionState, beat_id: str) -> bool:
    """Once this is done, the best ending still within reach is gone. Players may do so. Nobody does it for them."""
    def best(endings: Iterable[ScenarioConclusion]) -> int:
        return min((_BEST_FIRST.index(ending.outcome) for ending in endings if _beats_of(ending)), default=len(_BEST_FIRST))
    within_reach = [ending for ending in session.scenario.conclusions if _reachable(session, ending)]
    return best(ending for ending in within_reach if beat_id not in ending.excluded_keeper_outcome_ids) > best(within_reach)


_GONE = re.compile("失踪|下落不明|困|遇害|遇难|死去|去世")
_NO_GUEST = re.compile("不是人|和[^，。]{2,20}是同一个人")  # An old book in the shop speaks of the thing in the cave. That does not bring it into the shop.
_ELSEWHERE = re.compile("先别|别说|别提|不在|去[^，。]{1,8}找")
_LIES_THERE = "(?:先生|夫人|太太|小姐)?的?(?:墓|坟|棺|尸|遗体|遗像|遗物|画像|照片|葬)"


def _never_comes(npc: ScenarioNPC) -> bool:
    """He is here already, under his other name. Or she lies there, and is not introduced."""
    return bool(re.match("和[^，。]{2,20}是同一个人|故事开始前就死了", "".join(npc.keeper_notes[:1])))


def _could_walk_in(npc: ScenarioNPC, about: str, place: str) -> bool:
    called = {npc.name, first_name(npc.name), *(one for one in other_names(npc.name) if len(one) >= 3)}
    told = [part for part in re.split(r"[。！？；\n]", about) if any(name in part for name in called)]
    told = [part for part in told if not any(re.search(f"{re.escape(name)}{_LIES_THERE}", part) for name in called)]
    if _never_comes(npc):
        return False
    if _GONE.search("".join([npc.role or "", *npc.keeper_notes[:1]])):
        return any(re.search("这里|这儿", part) and not _ELSEWHERE.search(part) for part in told)  # Whoever is missing is only found where the module says so.
    return any(not _ELSEWHERE.search(part) for part in told) or bool(_pairs(npc.role or "") & _pairs(place))


def in_plain_sight(session: SessionState) -> list[ScenarioNPC]:
    """People the players can already read about on arriving, though the module never says where they are kept."""
    runtimes = session.canonical_state.npc_runtime if session.canonical_state else {}
    return [npc for npc in session.scenario.npcs if npc.initial_scene_id is None and re.search(f"{re.escape(npc.name)}(?!{_LIES_THERE})", session.current_scene.summary) and not _never_comes(npc)
            and (runtime := runtimes.get(npc.npc_id)) and runtime.active_scene_id is None]


def may_enter(session: SessionState) -> list[ScenarioNPC]:
    """People the module gives no fixed place, if its notes for this place speak of them."""
    here = session.current_scene.scene_id
    scene = next((scene for scene in session.scenario.scenes if scene.scene_id == here), None)
    if scene is None or session.canonical_state is None:
        return []
    clues = [clue for clue in session.scenario.clues if clue.clue_id in scene.linked_clue_ids]
    own = "\n".join([scene.summary, *scene.keeper_notes])
    about = "\n".join([own, *(part for clue in clues for part in (
        clue.text, clue.fail_forward_text or "", *clue.alternate_paths))])
    free = [npc for npc in session.scenario.npcs
            if npc.initial_scene_id is None and _could_walk_in(npc, own if _NO_GUEST.match("".join(npc.keeper_notes[:1])) else about, scene.title)
            and (runtime := session.canonical_state.npc_runtime.get(npc.npc_id)) is not None
            and not (runtime.present_in_scene and runtime.active_scene_id == here)]
    # In a crowded place not everybody is introduced on arriving. They are still there.
    waiting = [npc for npc in session.scenario.npcs if (runtime := session.canonical_state.npc_runtime.get(npc.npc_id)) is not None
               and runtime.present_in_scene and runtime.active_scene_id == here and not runtime.known_to_investigators]
    return [*free, *waiting]


@dataclass(frozen=True, slots=True)
class Finale:
    ending: ScenarioConclusion
    satisfying: bool  # Everything the module hoped for has happened.


def finale(session: SessionState) -> Finale | None:
    """The best ending the table has earned so far, by the module's own conditions."""
    earned = [ending for ending, verdict in keeper_ending_options(session) if verdict.eligible]
    earned.sort(key=lambda ending: _BEST_FIRST.index(ending.outcome))
    return Finale(earned[0], earned[0].outcome == ScenarioConclusionOutcome.RESOLVED) if earned else None


def better_to_come(session: SessionState) -> bool:
    """A good ending is still within reach: whatever it lacks can still be had, or there is more to find that may lead to it."""
    decisions = {beat.beat_id for beat in _undecided(session)}
    clues = {lead.clue.clue_id for lead in unseen(session) if lead.here or lead.places}
    ways = exits(session)

    def can_have(code: str, ending: ScenarioConclusion) -> bool:
        kind, _, what = code.partition(":")
        if clues and kind in {"missing_discovered_clue", "missing_keeper_beat_outcome", "missing_completed_beat",
                              "no_confirmed_outcome_route", "current_scene_not_allowed"}:
            return True
        if kind == "missing_keeper_beat_outcome":
            return what in decisions
        if kind == "missing_completed_beat":
            return what in decisions
        if kind == "no_confirmed_outcome_route":
            settled = keeper_confirmed_beat_ids(session)
            return any(set(route) <= decisions | settled for route in ending.alternative_keeper_outcome_routes)
        return kind == "current_scene_not_allowed" and any(scene.scene_id in ending.required_current_scene_ids for scene in ways)

    return any(all(can_have(code, ending) for code in assess_scenario_conclusion(session, ending).blocker_codes)
               for ending in session.scenario.conclusions
               if ending.outcome == ScenarioConclusionOutcome.RESOLVED and _reachable(session, ending))


def needs_two_groups(session: SessionState) -> bool:
    """The good endings of this module all hang on people acting at once in different places."""
    good = [ending for ending in session.scenario.conclusions if ending.outcome == ScenarioConclusionOutcome.RESOLVED]
    return bool(good) and not any(_reachable(session, ending) for ending in good)


def rounds_without_a_find(session: SessionState) -> int:
    """How many times round the table since anybody last learned or settled something. Walking about does not count."""
    moments = [clue.last_updated_at for clue in session.scenario.clues if clue.status != ClueProgressState.UNDISCOVERED]
    moments += [action.created_at for action in session.authoritative_actions
                if action.applied_beat_transitions and action.invalidated_by_rollback_version is None]
    return rounds_since(session, max(moments, default=None))


def rounds_since(session: SessionState, last: datetime | None) -> int:
    withdrawn = withdrawn_player_action_ids(session)
    said = Counter(action.actor_id for action in session.authoritative_actions
                   if action.source_type == AuthoritativeActionSource.HUMAN_PLAYER and action.invalidated_by_rollback_version is None
                   and action.structured_action.get("type") == PLAYER_DECLARATION_ACTION_TYPE and action.action_id not in withdrawn
                   and (last is None or action.created_at > last))
    return max(said.values(), default=0)


def just_arrived(session: SessionState) -> bool:
    """Nobody has been round the table in this place yet, or only once."""
    came = next((event.created_at for event in reversed(session.timeline)
                 if event.structured_payload.get("type") == KEEPER_SCENE_TRANSITION_ACTION_TYPE), None)
    return came is not None and rounds_since(session, came) < 2


def nothing_left(session: SessionState) -> bool:
    """No clue within reach, no way on and no decision open."""
    return (not any(lead.here or lead.places for lead in unseen(session)) and not _undecided(session)
            and not any(_hides_something(session, scene) for scene in exits(session)))


def way_to_the_ending(session: SessionState) -> ScenarioScene | None:
    """The place where a good ending is already earned, if standing in the wrong place is all that is missing."""
    for ending in session.scenario.conclusions:
        if ending.outcome != ScenarioConclusionOutcome.RESOLVED or not ending.required_current_scene_ids:
            continue
        verdict = assess_scenario_conclusion(session, ending)
        if not verdict.current_scene_allowed and len(verdict.blocker_codes) == 1:
            return next((scene for scene in exits(session) if scene.scene_id in ending.required_current_scene_ids), None)
    return None


def best_way_on(session: SessionState) -> ScenarioScene | None:
    """Where a lost party should be led: to the ending, then to core clues, then to anything unsettled."""
    if there := way_to_the_ending(session):
        return there
    core = {lead.clue.clue_id for lead in unseen(session) if lead.clue.core_clue_flag}
    ways = sorted(exits(session), key=lambda scene: been_in(session, scene))  # A clue with two places is found where nobody has been yet.
    best = next_decision(session)
    if not core and best and best.keeper_outcome and best.keeper_outcome.scene_id == session.current_scene.scene_id:
        return None  # It is settled right here.
    return next((scene for scene in ways if core & set(scene.linked_clue_ids)), None) or next(
        (scene for scene in ways if _hides_something(session, scene)), None) or next(
        (scene for scene in ways if best and best.keeper_outcome and scene.scene_id == best.keeper_outcome.scene_id), None) or next(
        (scene for scene in ways if _awaits_a_decision(session, scene)), None)


def together(session: SessionState) -> bool:
    return len({investigator_scene(session, person.actor_id).scene_id for person in session.participants}) <= 1
