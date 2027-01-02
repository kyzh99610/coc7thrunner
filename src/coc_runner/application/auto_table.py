"""A table that plays by itself: the local model speaks for the seats the host gave it, one step at a time.

The model only chooses words and picks from lists. Dice, clues, places, decisions and endings go through the same service
calls a person's buttons use, and are refused there if the module does not allow them. If the model has nothing usable to
say, a plain ruling and a plain sentence take its place, so the table never stops for want of an answer.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType
from typing import Any

from pydantic import BaseModel

from coc_runner.application import auto_table_words as words
from coc_runner.application.auto_table_words import ActionRuling, Aside, PlayerTurns, Ruling, Telling, Told
from coc_runner.application.check_call import answer_check_call, check_call_block_reason, pending_check_calls, roll_check_prompt
from coc_runner.application.check_prompt_workflow import pending_check_prompts
from coc_runner.application.clue_share_workflow import pending_clue_share_requests
from coc_runner.application.combined_skill_check_workflow import pending_combined_skill_check_prompts
from coc_runner.application.straight_answers import AMBIENCE, BESIDE_THE_POINT, KEPT_BACK, beside_the_point, dodges, keeps_it_back, lately, no_shrugs, not_twice, says_again, without_old_pictures
from coc_runner.application.local_llm_service import (
    LocalLLMAssistantRequest, LocalLLMService, LocalTurnDraftUnavailable, require_this_computer,
)
from coc_runner.application.luck_spend_workflow import luck_spend_opportunities
from coc_runner.application.opposed_check_workflow import pending_opposed_check_prompts
from coc_runner.application.own_ideas import looks_for, own_part, same_prop, things_in, to_nobody, why_not, will_do, without_echo, without_staring, worn_out_thing
from coc_runner.application.player_turn_resolution import PlayerTurnBatch, inspect_player_turn
from coc_runner.application.push_check_workflow import (
    pending_push_check_authorizations, pending_push_check_requests, push_allowed_for_result,
)
from coc_runner.application.san_check_workflow import pending_san_check_prompts
from coc_runner.application.scenario_resolution import (
    blocker_label, collect_scenario_resolution_runtime_blockers, scenario_resolution_blocking_prompts,
)
from coc_runner.application.session_service import SessionService
from coc_runner.application.what_stands import OUT_OF_TURN, STEADY, UP_TO_HIM, as_he_told_it, besides_the_clue, clash, in_his_own_words, in_order_of_weight, insists, left_to_him, mate_asked, opens_his_mouth, somebody, told_this_round, what_about, without_bystanders
from coc_runner.application.table_talk import say_aside
from coc_runner.application.table_wounds import bandage, draw_blood, see_to, strike, to_see_to, what_came_of_it, wounds
from coc_runner.domain import auto_table
from coc_runner.domain.blows import at_odds
from coc_runner.domain.auto_seats import ANY_TEMPER, TEMPERS, AutoTable, give_tempers
from coc_runner.domain.clue_discovery import KEEPER_CLUE_DISCOVERY_RESOLUTION_ACTION_TYPE, ClueDiscoveryOutcomeKind
from coc_runner.domain.company import ALONG
from coc_runner.domain.companion_check import task_resolution_payload
from coc_runner.domain.dice import RollOutcome
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.investigator_activity import active_action_block_reason
from coc_runner.domain.investigator_location import investigator_scene, player_declaration_audience
from coc_runner.domain.what_it_takes import brings_about
from coc_runner.domain.models import (
    ActorType,
    KEEPER_SAN_CHECK_PROMPT_ACTION_TYPE, AuthoritativeAction, ClueProgressState, InvestigatorCombinedSkillCheckRequest,
    InvestigatorLuckSpendRequest, InvestigatorPromptedOpposedCheckRequest,
    InvestigatorSanCheckRequest, KeeperCheckPromptCancelRequest, KeeperCheckPromptRequest, KeeperClueDiscoveryResolutionRequest, KeeperClueShareDecision,
    KeeperClueShareDecisionRequest, KeeperNarrationNpcOutcome, KeeperNarrationRequest, KeeperPromptStatus,
    KeeperPushCheckDecision, KeeperPushCheckDecisionRequest, KeeperSanCheckPromptRequest, KeeperScenarioResolutionRequest, KeeperSceneTransitionRequest,
    LanguagePreference, PlayerActionRequest, QueuedKPPrompt, ScenarioClue, ScenarioNPC, ScenarioScene, SessionState, SessionStatus,
    UpdateKeeperPromptRequest, ViewerRole, VisibilityScope,
)
from coc_runner.domain.player_declaration import PlayerDeclarationWithdrawalRequest
from coc_runner.domain.table_talk import TableTalkRequest, talk, unanswered
from coc_runner.domain.secrets import is_clue_known_to_investigator
from coc_runner.domain.turn_evidence import KEEPER_NARRATION_ACTION_TYPE, PLAYER_DECLARATION_ACTION_TYPE

PLAYED_BY = "played_by"
AI_SEAT = "local_ai"
_CALM = 4  # Rounds between two frights, and how many one investigator has to stand in a game.
_FRIGHTS_EACH = 3
_LUCK_PRICE = 8
_LUCK_KEPT = 30
CROWD = 4  # So many people are introduced on arriving. The others step forward when somebody asks for them.
PATIENCE = 3  # Rounds without a step forward before the Keeper brings the next clue or the next place to the table.
_LIVELY = 0.6
_FAIR = 0.2
_SURE = 0.0
_ANSWER_ROOM = 1500  # Four people with something to say each; a sentence cut short is no answer at all.
_PUSH_PRICE = "再失手就会惊动别人，也要多耗掉一段时间。"
_ROLL_WORDS = {RollOutcome.CRITICAL_SUCCESS: "大成功", RollOutcome.EXTREME_SUCCESS: "极难成功", RollOutcome.HARD_SUCCESS: "困难成功",
               RollOutcome.SUCCESS: "成功", RollOutcome.FAILURE: "失败", RollOutcome.FUMBLE: "大失败"}


class Kind(StrEnum):
    DECLARE = "declare"  # AI players say what they do
    ROLL = "roll"  # an AI player's dice
    OPEN = "open"  # the story begins
    ALLOW = "allow"  # a pushed roll or a shared clue the Keeper has to agree to
    MEET = "meet"  # somebody standing here is introduced
    RULE = "rule"
    TELL = "tell"
    WOUND = "wound"  # somebody bleeding: awake or not, alive or not
    ANSWER = "answer"  # a question asked across the table
    LAST = "last"  # people are told that the story is about to end, and have one more round
    END = "end"
    FIGHT = "fight"  # D&D only: blows that nobody at the table has to strike
    TIDY = "tidy"  # D&D only: after a fight, experience and whoever is still down
    PLAYERS = "players"  # waiting for the people at the table
    KEEPER = "keeper"  # waiting for the person who runs it
    CLOSED = "closed"


WAITING = frozenset({Kind.PLAYERS, Kind.KEEPER, Kind.CLOSED})


@dataclass(frozen=True, slots=True)
class Next:
    kind: Kind
    actors: tuple[str, ...] = ()
    sources: tuple[AuthoritativeAction, ...] = ()
    why: str = ""
    item: Any = None


def _names(session: SessionState, actors: Sequence[str]) -> str:
    called = words.names(session)
    return "、".join(called.get(actor, actor) for actor in actors)


def _batches(turn: PlayerTurnBatch) -> list[tuple[AuthoritativeAction, ...]]:
    """Declarations that the same people may hear about are settled together, private ones on their own and first:
    nobody walks on, and nothing big is settled, while somebody is still waiting for an answer."""
    groups: dict[tuple[str, tuple[str, ...]], list[AuthoritativeAction]] = {}
    for source in turn.source_actions:
        groups.setdefault((source.visibility_scope, tuple(sorted(source.visible_to))), []).append(source)
    return sorted(map(tuple, groups.values()), key=lambda group: group[0].visibility_scope == VisibilityScope.PUBLIC)


def rolls_for(session: SessionState, actors: Sequence[str]) -> Next | None:
    """The first roll one of these investigators has been asked for."""
    wanted = set(actors)
    for prompt in pending_check_prompts(session):
        if prompt.structured_action["target_actor_id"] in wanted:
            return Next(Kind.ROLL, (prompt.structured_action["target_actor_id"],), item=("check", prompt))
    for name, waiting in (("sanity", pending_san_check_prompts(session.authoritative_actions)),
                          ("combined", pending_combined_skill_check_prompts(session.authoritative_actions)),
                          ("opposed", pending_opposed_check_prompts(session.authoritative_actions))):
        for prompt in waiting:
            if prompt.structured_action.get("target_actor_id") in wanted:
                return Next(Kind.ROLL, (str(prompt.structured_action["target_actor_id"]),), item=(name, prompt))
    for call in pending_check_calls(session):
        if call.structured_action["target_actor_id"] in wanted and not check_call_block_reason(session, call):
            return Next(Kind.ROLL, (call.structured_action["target_actor_id"],), item=("call", call))
    return None


def take_roll(sessions: SessionService, session: SessionState, step: Next) -> None:
    """Throw exactly what this investigator was asked for."""
    (kind, prompt), actor = step.item, step.actors[0]
    session_id, version = session.session_id, session.state_version
    if kind == "call":
        prompt_id = answer_check_call(sessions, session_id, actor_id=actor, call_action_id=prompt.action_id)
        roll_check_prompt(sessions, session_id, actor_id=actor, prompt_id=prompt_id, authenticated_investigator_id=actor)
    elif kind == "check":
        roll_check_prompt(sessions, session_id, actor_id=actor, prompt_id=prompt.action_id, authenticated_investigator_id=actor,
                          companion_choice="solo" if prompt.structured_action.get("companion_offer") else None)
    elif kind == "sanity":
        sessions.perform_investigator_san_check(session_id, InvestigatorSanCheckRequest(
            actor_id=actor, san_check_prompt_action_id=prompt.action_id, expected_state_version=version))
    elif kind == "combined":
        sessions.perform_investigator_combined_skill_check(session_id, InvestigatorCombinedSkillCheckRequest(
            actor_id=actor, combined_skill_prompt_action_id=prompt.action_id, expected_state_version=version))
    else:
        sessions.perform_investigator_prompted_opposed_check(session_id, InvestigatorPromptedOpposedCheckRequest(
            actor_id=actor, opposed_check_prompt_action_id=prompt.action_id, expected_state_version=version))


def undecided_failures(session: SessionState, actors: Sequence[str]) -> list[AuthoritativeAction]:
    """Failed rolls that could still be pushed or paid for, and whose owners have not said they will leave it at that."""
    table = session.auto_table
    settled = set(table.settled) if table else set()
    asked = {str(request.structured_action.get("rule_check_receipt_action_id") or "") for request in session.authoritative_actions
             if request.structured_action.get("type") == "investigator_push_check_request"}
    return [receipt for receipt in inspect_player_turn(session).rule_check_receipts
            if receipt.actor_id in set(actors) and receipt.action_id not in settled | asked
            and push_allowed_for_result(receipt.structured_action)]


def can_rethink(session: SessionState, actor: str) -> AuthoritativeAction | None:
    """The one plain roll this player has been asked for because of what they said, if the dice still lie on the table."""
    prompt = next((prompt for prompt in pending_check_prompts(session) if prompt.structured_action["target_actor_id"] == actor), None)
    return prompt if prompt and prompt.structured_action.get("source_player_action_id") and not prompt.structured_action.get("check_call_action_id") else None


def next_step(session: SessionState, rulings: Mapping[tuple[str, ...], Ruling] | None = None) -> Next:
    """Who has to do something now. Pure: the same saved game always gives the same answer."""
    table = session.auto_table
    if table is None or not table.on:
        return Next(Kind.CLOSED, why="没有让 AI 上桌。")
    if session.status != SessionStatus.ACTIVE:
        return Next(Kind.CLOSED, why={SessionStatus.PLANNED: "还没开场。", SessionStatus.PAUSED: "暂停着。"}.get(session.status, "这局已经结束。"))
    if session.combat_context and session.combat_context.status == "active":
        return Next(Kind.KEEPER, why="打起来了。战斗要由人来主持。")
    if session.chase_context and session.chase_context.status in {"setup", "active", "awaiting_keeper_resolution"}:
        return Next(Kind.KEEPER, why="正在追逐。追逐要由人来主持。")
    seats = [person.actor_id for person in session.participants if person.actor_id in table.seats]
    people = [person.actor_id for person in session.participants if person.actor_id not in table.seats]
    if table.keeper and (asked := unanswered(session, people, table.heard)):
        return Next(Kind.ANSWER, item=asked)
    if roll := rolls_for(session, seats):
        return roll
    turn = inspect_player_turn(session)
    had_his_turn = _had_their_turn(session, turn)
    able = [actor for actor in turn.waiting_actor_ids if active_action_block_reason(session, actor) is None and actor not in had_his_turn]
    if table.keeper:
        if len(_chores(session)) + len(wounds(session)) < len(scenario_resolution_blocking_prompts(session)):
            return Next(Kind.KEEPER, why="有人伤得不轻，或者精神撑不住了，要由人来处理。处理完它就接着来。")
        if wounds(session) and (found := to_see_to(session, last=not turn.source_actions and _time_to_end(session) is not None)):
            return Next(Kind.WOUND, (str(found[1].combat_actor_id),), item=found)
        if not turn.source_actions and _untold(session):
            return Next(Kind.OPEN)
        if waiting := pending_push_check_requests(session.authoritative_actions):
            return Next(Kind.ALLOW, (waiting[0].actor_id,), item=("push", waiting[0]))
        if waiting := pending_clue_share_requests(session.authoritative_actions):
            return Next(Kind.ALLOW, (waiting[0].actor_id,), item=("clue", waiting[0]))
        if not _in_the_way(session, ignore="unresolved_player_turn") and (stranger := _stranger_here(session)):
            return Next(Kind.MEET, item=stranger)
        if not turn.source_actions and (last := _time_to_end(session)):
            if roll := rolls_for(session, people):
                return Next(Kind.PLAYERS, roll.actors, why=f"等{_names(session, roll.actors)}掷骰。")
            if blocked := _in_the_way(session):
                return Next(Kind.KEEPER, why=f"故事可以收尾了，但{'、'.join(map(blocker_label, blocked))}。请主持人处理一下。")
            if not people or (called := _last_called(session)) and auto_table.rounds_since(session, called):
                return Next(Kind.END, item=last)
            if not called:
                return Next(Kind.LAST)
    if silent := [actor for actor in able if actor in table.seats]:
        return Next(Kind.DECLARE, tuple(silent))
    if roll := rolls_for(session, people):
        return Next(Kind.PLAYERS, roll.actors, why=f"等{_names(session, roll.actors)}掷骰。")
    if pushed := pending_push_check_authorizations(session.authoritative_actions):
        return Next(Kind.PLAYERS, tuple(action.structured_action["target_actor_id"] for action in pushed), why="等人孤注一掷。")
    if not table.keeper:
        return Next(Kind.KEEPER, why="等主持人。")
    if waiting := [actor for actor in able if actor not in table.seats]:
        return Next(Kind.PLAYERS, tuple(waiting), why=f"等{_names(session, waiting)}说要做什么。")
    if not turn.source_actions:
        return Next(Kind.KEEPER, why="没有人能行动了，请主持人看一看。")
    if turn.pending_draft_source_ids:
        return Next(Kind.KEEPER, why="有一份草稿还没看。先采用或退回。")
    if failed := undecided_failures(session, people):
        owners = tuple(dict.fromkeys(receipt.actor_id for receipt in failed))
        return Next(Kind.PLAYERS, owners, why=f"等{_names(session, owners)}决定要不要再试一次。")
    batch = _batches(turn)[0]
    decided = (rulings or {}).get(tuple(source.action_id for source in batch))
    return Next(Kind.RULE if decided is None else Kind.TELL, tuple(source.actor_id for source in batch), batch, item=decided)


def _had_their_turn(session: SessionState, turn: PlayerTurnBatch) -> set[str]:
    """What is done in secret is told on its own. Whoever has had his answer waits till the others have theirs."""
    if not turn.source_actions:
        return set()
    oldest, withdrawn = min(source.created_at for source in turn.source_actions), auto_table.withdrawn_player_action_ids(session)
    # The round began when the Keeper had last said something before that.
    began = max((event.created_at for event in session.timeline if event.actor_type == ActorType.KEEPER and event.created_at < oldest), default=None)
    return {str(action.actor_id) for action in session.authoritative_actions
            if (began is None or action.created_at > began) and action.structured_action.get("type") == PLAYER_DECLARATION_ACTION_TYPE
            and action.invalidated_by_rollback_version is None and action.action_id not in withdrawn}


def _untold(session: SessionState) -> bool:
    """Nobody has said a word at this table yet."""
    return not any(action.structured_action.get("type") in {KEEPER_NARRATION_ACTION_TYPE, PLAYER_DECLARATION_ACTION_TYPE}
                   for action in session.authoritative_actions)


def _in_the_way(session: SessionState, *, ignore: str = "") -> list[str]:
    """What the rules want settled first, apart from the reminders the automatic Keeper ticks off by itself."""
    return [code for code in collect_scenario_resolution_runtime_blockers(session) if code != ignore and (
        code != "active_keeper_prompt" or len(_chores(session)) + len(wounds(session)) < len(scenario_resolution_blocking_prompts(session)))]


def _stranger_here(session: SessionState) -> ScenarioNPC | None:
    """Somebody the module puts in this very place whom nobody has been introduced to."""
    here = session.current_scene.scene_id
    runtimes = session.canonical_state.npc_runtime if session.canonical_state else {}
    standing = [npc for npc in session.scenario.npcs if (runtime := runtimes.get(npc.npc_id)) and runtime.present_in_scene
                and runtime.active_scene_id == here and not runtime.known_to_investigators]
    met = sum(bool(runtime.known_to_investigators and runtime.active_scene_id == here) for runtime in runtimes.values())
    return next(iter([*(standing if met < CROWD else ()), *auto_table.in_plain_sight(session)]), None)


def _time_to_end(session: SessionState) -> auto_table.Finale | None:
    """All that was hoped for has happened, or there is nothing left to find out here."""
    if session.pending_clock_plan is not None or not (last := auto_table.finale(session)):
        return None
    table = session.auto_table
    everyone = table is not None and all(person.actor_id in table.seats for person in session.participants)
    if last.satisfying and (everyone or not auto_table.unseen(session)):
        # One more turn at the table before the curtain, so that somebody can still open the door they have found.
        return last if auto_table.rounds_without_a_find(session) or not everyone else None
    if not last.satisfying and auto_table.better_to_come(session) and auto_table.rounds_without_a_find(session) < 3 * PATIENCE:
        return None
    decided = {*last.ending.required_completed_beat_ids, *(beat for route in last.ending.alternative_keeper_outcome_routes for beat in route)}
    settled = {beat.beat_id for beat in session.scenario.beats if beat.keeper_outcome and beat.beat_id in session.progress_state.completed_beats}
    return last if decided & settled or auto_table.nothing_left(session) else None


SAID_BEFORE = "上一遍写给{}的，都是 recently 里讲过的话。这次写这一手带来的新变化：对方换了什么态度、松了什么口，或者为什么还是不肯。"
SAID_NOTHING = "{}开口问了人，上一遍那个人只是躲闪，没说出东西来。这次让他写出原话，照 can_say 里最对得上的一条说；没有 can_say，就让他干脆地说知道还是不知道。"
NOT_ANSWERED = "{}开口问了人，上一遍没写对方怎么回答。这次让被问的人用自己的话答上一句，推脱也行；这里没有这个人，就写明没人应声。"
_IT_IS_DONE = "{}的结果讲成了没做成，可是这一轮他们已经把这件事做成了：[]。照 how_it_goes 写做成的经过，不再写谁不肯、谁没动。"
_AS_IT_FELL = "{}动了手，上一遍写的跟 blow 对不上。这次照 blow 写：打没打中、谁受了伤、伤得多重，都跟它一样。"
_IT_WORKED = "{}掷成功了，上一遍却写成没做成。这次照做成了写：他动手的那件事办到了；要是还差一步，就写清楚差在哪里。他是在套话、说服或者吓唬人，就让对方松口，说出一件具体的事。"
LAST_CALL = "故事快走到头了。收尾之前还有一轮：还想做什么、问什么、跟谁说句话，现在来。"


def _last_called(session: SessionState) -> datetime | None:
    """When the people at this table were told that it is about to be over."""
    return next((event.created_at for event in reversed(session.timeline) if event.actor_type == ActorType.KEEPER and event.text == LAST_CALL), None)


@dataclass(slots=True)
class AutoTableService:
    """One step at a time, so that it can be stopped between any two of them."""

    sessions: SessionService
    calls: int = 0  # How often the model has been asked, for whoever wants to keep count.
    _rulings: dict[str, dict[tuple[str, ...], Ruling]] = field(default_factory=dict)
    _refused: dict[str, set[str]] = field(default_factory=dict)
    _tried: dict[str, set[str]] = field(default_factory=dict)  # Big things that were tried too early.
    _owed: dict[str, list[tuple[str, dict[str, Any]]]] = field(default_factory=dict)  # Done in secret while the others were still waiting: put on record after them.
    _cues: dict[str, list[str]] = field(default_factory=dict)

    # --- the host's switches -----------------------------------------------------------------------------------------

    def seat(
        self, session_id: str, *, operator_id: str, keeper: bool, seats: Sequence[str], expected_version: int,
        tempers: Mapping[str, str] = MappingProxyType({}),
    ) -> AutoTable:
        session = self._load(session_id)
        if operator_id != session.keeper_id:
            raise PermissionError("只有本团主持人可以这样做。")
        if session.state_version != expected_version:
            raise ConflictError("桌面刚刚变了，这次没有保存。看一眼最新情况再试。")
        if session.status == SessionStatus.COMPLETED:
            raise ConflictError("这局已经结束了。")
        people = [person.actor_id for person in session.participants]
        if set(seats) - set(people):
            raise ValueError("选的人不在这个团里，请重新选。")
        if set(tempers.values()) - {*TEMPERS, ANY_TEMPER}:
            raise ValueError("没有这种性格，请重新选。")
        before, taken = session.auto_table or AutoTable(), [actor for actor in people if actor in set(seats)]
        table = AutoTable(keeper=keeper, seats=taken, settled=before.settled, along=before.along, tempers=give_tempers(taken, tempers, before.tempers),
                          heard=before.heard if before.keeper else [event.event_id for event in talk(session)][-64:])
        session.auto_table = table if table.on else None
        self._save(session, "auto_table_seats")
        self._rulings.pop(session_id, None)
        return table

    def settle(self, session_id: str, actor_id: str) -> None:
        """A player leaves a failed roll as it is, so the automatic Keeper can go on."""
        session = self._load(session_id)
        if session.auto_table is None or not session.auto_table.keeper:
            raise ConflictError("现在不是 AI 在主持。")
        if not (failed := undecided_failures(session, [actor_id])):
            raise ConflictError("没有等你决定的掷骰了。")
        kept = [*session.auto_table.settled, *(receipt.action_id for receipt in failed)][-64:]
        session.auto_table = session.auto_table.model_copy(update={"settled": kept})
        self._save(session, "auto_table_settled")

    def rethink(self, session_id: str, actor_id: str) -> None:
        """Hearing what would have to be rolled, a player would rather do something else. The dice have not been touched yet."""
        session = self._load(session_id)
        if session.auto_table is None or not session.auto_table.keeper:
            raise ConflictError("现在不是 AI 在主持。")
        if not (prompt := can_rethink(session, actor_id)):
            raise ConflictError("现在没有可以改主意的掷骰。")
        source = str(prompt.structured_action["source_player_action_id"])
        self.sessions.cancel_investigator_check(session_id, prompt.action_id, KeeperCheckPromptCancelRequest(
            operator_id=session.keeper_id, expected_state_version=session.state_version))
        self.sessions.withdraw_player_declaration(session_id, PlayerDeclarationWithdrawalRequest(
            actor_id=actor_id, source_player_action_id=source, expected_state_version=self._load(session_id).state_version,
            reason="换个做法", withdrawal_confirmed=True))
        self._rulings.pop(session_id, None)

    def _load(self, session_id: str) -> SessionState:
        return self.sessions._load_session(session_id, language=LanguagePreference.ZH_CN)

    def _save(self, session: SessionState, reason: str) -> None:
        expected = session.state_version
        session.state_version += 1
        self.sessions._save_session(session, expected_version=expected, reason=reason, language=session.language_preference)

    # --- one step ----------------------------------------------------------------------------------------------------

    def look(self, session_id: str) -> Next:
        return next_step(self._load(session_id), self._rulings.get(session_id))

    def advance(self, session_id: str, llm: LocalLLMService, *, still_on: Callable[[], bool] = lambda: True) -> Next:
        """Do the next thing if it is up to the AI. Returns what was done, or whom the table is waiting for."""
        session = self._load(session_id)
        step = next_step(session, self._rulings.get(session_id))
        if step.kind in WAITING:
            return step
        if step.kind in {Kind.DECLARE, Kind.RULE, Kind.TELL, Kind.ANSWER}:
            llm = llm.for_players() if step.kind == Kind.DECLARE else llm
            require_this_computer(llm)
        doing = {Kind.DECLARE: self._declare, Kind.RULE: self._rule, Kind.TELL: self._tell, Kind.ANSWER: self._answer}.get(step.kind)
        if doing:
            doing(session, step, llm, still_on)
        else:
            {Kind.ROLL: self._roll, Kind.ALLOW: self._allow, Kind.OPEN: self._open, Kind.MEET: self._meet, Kind.LAST: self._last, Kind.END: self._end, Kind.WOUND: self._wound}[step.kind](session, step)
        return step

    def _ask[Answer: BaseModel](
        self, llm: LocalLLMService, key: str, label: str, context: dict[str, Any], schema: dict[str, Any], answer: type[Answer],
        temperature: float,
    ) -> Answer | None:
        """One try and one more if the answer was unusable. No answer at all stops the table instead of guessing for ever."""
        for _ in range(2):
            self.calls += 1
            result = llm.generate_assistant(LocalLLMAssistantRequest(
                workspace_key=key, task_key=key, task_label=label, context=context, answer_schema=schema, temperature=temperature,
                max_output_tokens=_ANSWER_ROOM), answer)
            if isinstance(result.assistant, answer):
                return result.assistant
            if not result.unusable:
                raise LocalTurnDraftUnavailable(result.error_message or "本地 AI 现在用不了。")
        return None

    # --- players -----------------------------------------------------------------------------------------------------

    def _declare(self, session: SessionState, step: Next, llm: LocalLLMService, still_on: Callable[[], bool]) -> None:
        session_id, seats, seats_taken = session.session_id, step.actors, session.auto_table.seats if session.auto_table else ()
        views = {actor: self.sessions.get_session_view(session_id, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR)
                 for actor in seats}
        places = {actor: investigator_scene(session, actor).scene_id for actor in seats}
        alone = [actor for actor in seats if words.knows_more(session, actor, views) or words.done_to(session, actor)]
        rest: dict[str, list[str]] = {}
        for actor in seats:
            if actor not in alone:
                rest.setdefault(places[actor], []).append(actor)
        called = words.names(session)
        # Whoever knows something the others do not thinks alone, so it cannot slip into a friend's mouth.
        for group in [*rest.values(), *([actor] for actor in alone)]:
            if not still_on():
                return
            said = [f"{called[source.actor_id]}：{words.cut(source.text, 120)}" for source in inspect_player_turn(self._load(session_id)).source_actions
                    if source.visibility_scope == VisibilityScope.PUBLIC or set(group) <= set(source.visible_to)]
            taken, asks = [line.partition("：")[2] for line in said], len(seats_taken) < len(session.participants)
            objections: dict[str, str] = {}
            earlier = [one for person in session.participants for one in words._own_words(session, person.actor_id, 10)]
            lately = [one for person in session.participants for one in words._own_words(session, person.actor_id, 1)]
            somebody_here = bool(words.voices_here(session, group[0]))
            heard = [event.text for event in session.timeline[-30:] if event.actor_type == ActorType.KEEPER and event.visibility_scope == VisibilityScope.PUBLIC]
            still_hides = "".join(part for lead in auto_table.unseen(session) for part in (lead.clue.title, lead.clue.text, *lead.clue.alternate_paths))
            plain_things = [thing for thing in things_in(investigator_scene(session, group[0]).summary) if thing[-2:] not in still_hides]
            ways = [scene.title for scene in auto_table.exits(session)] if asks and places[group[0]] == session.current_scene.scene_id else []
            # Whoever had nothing of his own to offer thinks once more and is told what was wrong. After that the program has an idea for him.
            for last_try in (False, True):
                thinking = [actor for actor in group if not last_try or actor in objections]
                if not thinking:
                    break
                context, schema = words.player_context(session, thinking, views, said)
                for one in context["you_play"]:
                    one |= {"not_that": objections[actor] for actor in thinking if last_try and called[actor] == one["name"]}
                turns = self._ask(llm, "auto_player", "说出这一轮要做的事", context, schema, PlayerTurns, _LIVELY)
                for actor in thinking:
                    turn = turns.root.get(called[actor]) if turns else None
                    text = own_part(words.as_a_proposal(words.as_declaration(turn, words._own_words(session, actor, 8), asks=asks) if turn else "", ways, taken), taken)
                    text = without_staring(without_echo(text, heard), [*lately, *taken])
                    text = text if somebody_here or words.mate_asked(text, called.values(), called[actor]) else to_nobody(text)
                    objection = why_not(words.by_their_names(session, text), me=called[actor], taken=taken, players=called.values(), here=investigator_scene(session, actor).title,
                                        places=[scene.title for scene in session.scenario.scenes], too_early=words.ahead_of_its_time(session, text),
                                        away="" if words.where_to([text], [scene.title for scene in auto_table.exits(session)]) else (words.not_here(session, text) or ("", ""))[1],
                                        again=words.same_again(text, [*words._own_words(session, actor, 3), *taken]), earlier=earlier,
                                        lately=lately, worn=worn_out_thing(text, earlier, plain_things), prop=same_prop(text, words._own_words(session, actor, 4)), not_there=words.not_his_to_take(session, actor, text),
                                        right_here=looks_for(text, [called[one] for one in words.standing_by(session, actor)]),
                                        against=words.against_himself(session, actor, text), mark=words.looked_for_it(session, text), wronged=words.lets_it_pass(session, actor, text, turn.goes_to if turn else ""), elsewhere="" if turn and turn.goes_to.strip() else words.lies_elsewhere(session, text))
                    if objection and turns and not last_try:
                        objections[actor] = objection
                        continue
                    if objection and not will_do(objection):
                        text = words.with_his_answer(words.as_a_proposal(words.spare_action(session, actor, taken), ways, taken), turn, context["you_play"], called[actor])
                    taken.append(text)
                    said.append(f"{called[actor]}：{words.cut(text, 120)}")
                    if not still_on():
                        return
                    self._say(session_id, actor, text, hidden=bool(turn and turn.hidden == "是" and not turn.goes_to.strip()))

    def _say(self, session_id: str, actor: str, text: str, *, hidden: bool = False) -> None:
        now = self._load(session_id)
        if now.auto_table is None or actor not in now.auto_table.seats or actor not in inspect_player_turn(now).waiting_actor_ids:
            return  # Somebody took the seat back, or it has spoken already.
        self.sessions.submit_player_action(session_id, PlayerActionRequest(
            actor_id=actor, action_text=text, expected_state_version=now.state_version,
            structured_action={"type": "free_text_action", PLAYED_BY: AI_SEAT},
            # Nobody is knocked down, or spoken to, without noticing.
            **player_declaration_audience(now, actor, private_to_keeper=hidden and not words.noticed(now, actor, text)),
        ), authenticated_investigator_id=actor)

    def _roll(self, session: SessionState, step: Next) -> None:
        take_roll(self.sessions, session, step)
        if step.item[0] == "check":
            self._pay_with_luck(session.session_id, step.actors[0])

    def _wound(self, session: SessionState, step: Next) -> None:
        what, prompt = step.item
        see_to(self.sessions, session, what, prompt)
        now, actor = self._load(session.session_id), step.actors[0]
        if now.character_states[actor].death_confirmed and not session.character_states[actor].death_confirmed:
            self._narrate(session.session_id, f"{_names(now, [actor])}没撑过去，死了。", [])

    def _pay_with_luck(self, session_id: str, actor: str) -> None:
        """A near miss is worth a little Luck, as long as plenty is left."""
        now = self._load(session_id)
        state = now.character_states.get(actor)
        near = [chance for chance in luck_spend_opportunities(now.authoritative_actions, actor_id=actor)
                if chance.luck_cost <= _LUCK_PRICE and state and state.current_luck - chance.luck_cost >= _LUCK_KEPT]
        if near and (not words.all_ai(now) or self._worth_it(session_id, near[-1].receipt)):
            self._quietly(lambda: self.sessions.spend_investigator_luck(session_id, InvestigatorLuckSpendRequest(
                actor_id=actor, rule_check_receipt_action_id=near[-1].receipt.action_id, expected_state_version=now.state_version)))

    def _worth_it(self, session_id: str, receipt: AuthoritativeAction) -> bool:
        """Luck does not grow back in one evening, so none goes into looking where nothing is.

        Only asked where no people play: from what an AI player pays for, they could tell where something is hidden."""
        asked = receipt.structured_action.get("source_player_action_id")
        for ids, ruling in self._rulings.get(session_id, {}).items():
            if asked in ids:
                one = ruling.rulings.get(words.names(self._load(session_id)).get(receipt.actor_id or "", ""))
                return one is None or bool(one.finds) or not words.only_looks(one.roll)
        return True

    # --- the Keeper --------------------------------------------------------------------------------------------------

    def _allow(self, session: SessionState, step: Next) -> None:
        kind, request = step.item
        if kind == "push":
            self.sessions.decide_investigator_pushed_check(session.session_id, KeeperPushCheckDecisionRequest(
                operator_id=session.keeper_id, decision=KeeperPushCheckDecision.APPROVE, failure_consequence=_PUSH_PRICE,
                expected_state_version=session.state_version), push_request_action_id=request.action_id)
        else:
            self.sessions.decide_investigator_clue_share(session.session_id, KeeperClueShareDecisionRequest(
                operator_id=session.keeper_id, decision=KeeperClueShareDecision.APPROVE, expected_state_version=session.state_version),
                clue_share_request_action_id=request.action_id)

    def _answer(self, session: SessionState, step: Next, llm: LocalLLMService, still_on: Callable[[], bool]) -> None:
        """A short word across the table. Nobody's turn is used up, and nothing in the story moves."""
        session_id, asked = session.session_id, step.item
        context, schema = words.answer_context(session, asked)
        said = self._ask(llm, "auto_answer", "回答玩家在桌边问的话", context, schema, Aside, _FAIR)
        if not still_on():
            return
        audience = asked[0].visible_to or [person.actor_id for person in session.participants]
        text = words.withhold(session, audience, words.whole(said.answer), allowed=[event.text for event in asked]) if said else ""
        if text:
            say_aside(self.sessions, session_id, TableTalkRequest(actor_id=session.keeper_id, text=words.cut(text, 200)), keeper=True, answers=asked)
        now = self._load(session_id)
        if now.auto_table is not None:
            heard = [*now.auto_table.heard, *(event.event_id for event in asked)][-64:]
            now.auto_table = now.auto_table.model_copy(update={"heard": heard})
            self._save(now, "auto_table_heard")

    def _open(self, session: SessionState, _: Next) -> None:
        """The module's own first words, which are the players' to know anyway."""
        said = dict.fromkeys(text.strip() for text in (session.scenario.hook, session.current_scene.summary) if text and text.strip())
        self._narrate(session.session_id, "\n".join(said) or "故事开始了。", [])

    def _last(self, session: SessionState, _: Next) -> None:
        self._narrate(session.session_id, LAST_CALL, [])

    def _meet(self, session: SessionState, step: Next) -> None:
        self._introduce(session, step.item)

    def _introduce(self, session: SessionState, npc: ScenarioNPC) -> None:
        self._cues.setdefault(session.session_id, []).extend(_cues(session))
        self._tidy(session.session_id)
        session = self._load(session.session_id)
        who = f"{npc.name}，{npc.role}".rstrip("，。；") if npc.role else npc.name
        if nick := next((called for called, name in auto_table.known_as(session).items() if name == npc.name and called not in who), ""):
            who = f"{npc.name}，大家叫“{nick}”{who.removeprefix(npc.name)}"  # The module writes of nobody else, and the players wonder who that is.
        self.sessions.record_keeper_narration(session.session_id, KeeperNarrationRequest(
            operator_id=session.keeper_id, expected_state_version=session.state_version, narration_text=f"这里有个人：{who}。",
            narration_confirmed=True, npc_outcome=KeeperNarrationNpcOutcome(
                npc_id=npc.npc_id, introduction_only=True, present_in_current_scene=True, update_confirmed=True)))

    def _rule(self, session: SessionState, step: Next, llm: LocalLLMService, still_on: Callable[[], bool]) -> None:
        session_id, sources = session.session_id, words.as_tried(session, step.sources)
        rolled = {str(receipt.structured_action.get("source_player_action_id")) for receipt in inspect_player_turn(session).rule_check_receipts}
        public = sources[0].visibility_scope != VisibilityScope.INVESTIGATOR_PRIVATE or len(session.participants) == 1
        offered = words.offers(session, sources, rolled=rolled, refused=self._refused.get(session_id, ()), public=public,
                               frights=words.FRIGHTS if _may_frighten(session, sources) else ())
        waited = auto_table.rounds_without_a_find(session)
        lost = waited >= PATIENCE and not (offered.clues and auto_table.just_arrived(session))
        way = auto_table.best_way_on(session) if public else None
        pace = ""
        last = auto_table.finale(session)
        if last and last.satisfying:
            done = "、".join(auto_table.settled(session))
            pace = (f"他们已经做成了这件事：{done}。这是最后一轮：讲做成以后眼前变成了什么样，别再等谁去做，让故事有个着落。" if done
                    else "事情已经查清了。这是最后一轮：把他们要做的事做成，让故事有个着落。")
        elif lost and offered.clues:
            pace = f"大家已经几轮没有进展了。这一轮把“{words.nearest(offered, offered.clues, ''.join(source.text for source in sources))}”交到他们手里，不用掷骰。谁拦着，就让他松口或者走开。"
        elif lost and way:
            pace = f"这里已经没有要查的了。让他们想到去{way.title}。"
        elif not offered.clues and way:
            pace = f"这里的线索都找到了。可以自然地提到{way.title}。"
        elif offered.decisions:
            pace = "该查的差不多了，把眼前要做的选择摆到他们面前。"
        reminders = [*self._cues.get(session_id, []), *_cues(session)][-3:]
        context, schema = words.ruling_context(session, sources, offered, pace=pace, reminders=reminders)
        if all(words.names(session)[source.actor_id] in offered.claims or words.goes_for(session, source) or words.snatches(session, source)[0] for source in sources):
            ruling = Ruling(rulings={})  # Nobody has done anything yet, so there is nothing for the model to rule on.
        else:
            ruling = self._ask(llm, "auto_ruling", "裁定这一轮的行动", context, schema, Ruling, _FAIR) or words.guess_ruling(session, sources, offered)
        if not still_on():
            return
        ruling = self._fair(session, sources, offered, ruling, lost=lost, way=way)
        self._cues.pop(session_id, None)
        self._rulings.setdefault(session_id, {})[tuple(source.action_id for source in sources)] = ruling
        called = words.names(session)
        for source in sources:
            one = ruling.rulings[called[source.actor_id]]
            if source.action_id not in rolled and called[source.actor_id] not in ruling.claims and (mate := words.goes_for(session, source) or words.snatches(session, source)[0]):
                strike(self.sessions, self._load(session_id), source, mate)
                continue
            if one.roll == words.NO_ROLL or source.action_id in rolled:
                continue
            kind, _, name = offered.rolls[called[source.actor_id]][one.roll].partition(":")
            self.sessions.request_investigator_check(session_id, KeeperCheckPromptRequest(
                operator_id=session.keeper_id, target_actor_id=source.actor_id, source_player_action_id=source.action_id,
                check_kind=kind, check_name=name, difficulty=words.DIFFICULTIES[one.difficulty],
                expected_state_version=self._load(session_id).state_version))

    def _fair(
        self, session: SessionState, sources: Sequence[AuthoritativeAction], offered: words.Offers, ruling: Ruling, *,
        lost: bool, way: ScenarioScene | None,
    ) -> Ruling:
        """Hold the model to what it was offered, and to a few promises this table makes to its players."""
        called, taken, rulings = words.names(session), set(), {}
        fighting = [source for source in sources if called[source.actor_id] not in offered.claims and (words.goes_for(session, source) or words.snatches(session, source)[0])]
        honest = [source for source in sources if called[source.actor_id] not in offered.claims and source not in fighting]
        if not honest:
            return Ruling(rulings={called[source.actor_id]: ActionRuling() for source in sources}, claims=dict(offered.claims))
        decision = next(filter(None, (words.undone_by(session, source.text, offered.decisions) for source in honest)), "") or (ruling.decision if ruling.decision in offered.decisions and any(brings_about(source.text, ruling.decision) for source in honest) and not words.falls_short(
            session, ruling.decision, [source.text for source in honest]) else next(filter(None, (words.settles_it(source.text, offered.decisions) or words.talks_into_it(session, source.text, offered.decisions) for source in honest)), ""))
        decision, lacking = self._ready(session, sources, offered.decisions, decision)
        rulings |= {name: ActionRuling() for name in [*offered.claims, *(called[source.actor_id] for source in fighting)]}
        for source in honest:
            name = called[source.actor_id]
            one = ruling.rulings.get(name) or ActionRuling()
            one = one.model_copy(update={"finds": words.what_it_was(session, source.text, one.finds, offered)}) if one.finds in offered.clues else one
            finds = one.finds if one.finds in offered.clues and one.finds not in taken and not decision and not is_clue_known_to_investigator(offered.clues[one.finds], actor_id=source.actor_id) else ""
            roll = one.roll if one.roll in offered.rolls[name] else words.NO_ROLL
            if ruling.goes_to and words.just_walks(session, source, offered, name, roll):
                roll = words.NO_ROLL
            roll = words.what_fits(session, source, offered.rolls[name], roll)
            if words.wants_a_bed(source.text):
                roll, finds = words.NO_ROLL, ""  # Nobody has to be good at going to sleep.
            if words.only_asks(session, source.text):
                finds = finds if finds and words.by_talking(session, offered.clues[finds], source.text) else ""
                roll = roll if finds else words.NO_ROLL
            if gone := words.not_here(session, source.text):
                roll = words.NO_ROLL  # There is nobody to talk round, and nothing he could hand over.
                finds = "" if finds and words.has_to_do_with(offered.clues[finds], *gone) else finds
            if finds:
                taken.add(finds)
                if _tried_before(session, offered.clues[finds]):
                    roll = words.NO_ROLL  # A second look always pays off: no clue is lost to bad dice for good.
            if words.who_might_see(session, source) and (quick := words.quick_hands(session, str(source.actor_id))):
                roll, offered.rolls[name][quick[0]] = quick  # Behind their backs, but in the same room.
            if roll == words.NO_ROLL and words.strikes(session, source):
                roll = next(iter(offered.rolls[name]), roll)
            if decision and (wrestled := words.taken_by_dice(session, source, decision)):
                roll, offered.rolls[name][wrestled[0]] = wrestled
            elif decision and words.strikes(session, source) and brings_about(source.text, decision):
                roll = words.NO_ROLL  # To cut him loose is no fight with him, though it is done with a knife.
            if words.looks_after(session, source) and "急救" in offered.rolls[name]:
                roll, finds = "急救", ""  # A life hangs on it, so the dice come out.
            hard = one.difficulty == "困难" and offered.rolls[name].get(roll) != "attribute:luck"
            rulings[name] = ActionRuling(roll=roll, difficulty="困难" if hard else "普通", finds=finds)
        spare = [title for title in offered.clues if title not in taken]
        if spare and not taken and not decision:
            # Somebody searches the right place with nothing in particular in mind: a good roll has to be worth something.
            searching = next((source for source in honest if words.is_search(offered, called[source.actor_id], rulings[called[source.actor_id]].roll)), None)
            new = [title for title in spare if searching and not is_clue_known_to_investigator(offered.clues[title], actor_id=searching.actor_id) and words.could_turn_up(searching.text, offered.clues[title])]
            if searching and new:
                finds, its = words.nearest(offered, new, searching.text), rulings[called[searching.actor_id]]
                its.finds = finds
                its.roll = words.NO_ROLL if _tried_before(session, offered.clues[finds]) else its.roll
                taken.add(finds)
        # Somebody who is asking a question wants it answered. What lies about here can wait until he looks up.
        looking = [source for source in honest if words.all_ai(session) or not words.only_asks(session, source.text)]
        for source in looking if lost and not taken and spare and not decision else ():
            if new := [title for title in spare if not is_clue_known_to_investigator(offered.clues[title], actor_id=source.actor_id)]:
                rulings[called[source.actor_id]] = ActionRuling(finds=words.nearest(offered, new, "".join(each.text for each in sources)))
                break
        goes_to, stays = ruling.goes_to if ruling.goes_to in offered.ways else "", ""
        table = session.auto_table
        people = [source for source in sources if table is not None and source.actor_id not in table.seats]
        said = ["" if called[source.actor_id] in offered.claims else words.own_way(source.text) for source in people]  # Being told that it is not so, nobody has agreed to go.
        if people and all(words.only_a_question(source.text) for source in people):
            goes_to = ""
        wanted = [words.heads_for(session, text, offered.ways) for text in said]
        if wanted and all(wanted) and len(set(wanted)) == 1 or goes_to and any(wanted) and goes_to not in wanted:
            goes_to = next(filter(None, wanted))
        near = [f"{scene.title}{scene.summary}" for scene in [session.current_scene, *offered.ways.values()]]
        if not any(wanted) and (nobody_knows := words.names_one_of(
                said, [scene.title for scene in auto_table.shut(session) if scene.title not in offered.ways], here=f"{session.current_scene.title}{session.current_scene.summary}")):
            goes_to, stays = "", f"有人想去{nobody_knows}，可是现在还没有人知道那里在哪、怎么进去。讲眼下缺什么，不说那里是什么样。谁也没有离开。"
        elif said and not any(wanted) and all(words.wants_a_bed(text) for text in said):
            goes_to, stays = "", words.NIGHT.format(session.current_scene.title)
        elif goes_to and not any(wanted) and any(words.already_here(text, session.current_scene.title, offered.ways) for text in said):
            goes_to, stays = "", f"大家已经在{session.current_scene.title}了，这一轮就在这里，谁也没有离开。"
        elif goes_to and people and not words.agreed_to_go(said, goes_to) and goes_to not in wanted:
            # An AI player may propose it. Nobody is dragged along.
            goes_to, stays = "", f"有人提议去{goes_to}，还没有都答应。这一轮大家都留在这里，没有人离开。"
        elif astray := words.led_astray(said, goes_to, offered.ways[goes_to].summary) if goes_to and not any(wanted) else "":
            goes_to, stays = "", f"有人想去{astray}，可是眼下还没有找到去那里的路。编一个具体的缘由来讲，只说缺什么。谁也没有离开。"
        elif off := next(filter(None, (words.off_the_map(text, near) for text in said)), ""):
            goes_to, stays = "", f"有人想{off}，那里不在这个故事里，这一轮走不成。讲是什么把人留住了：天气、末班车，或者这里的人和事。谁也没有离开。"
        everyone = words.all_ai(session)
        # People may wander as long as they like. A table of nothing but AI players is led on, and not back and forth.
        if everyone and not goes_to and not decision:
            bound = Counter(filter(None, (words.heads_for(session, source.text, offered.ways) for source in honest)))
            goes_to = next((place for place, many in bound.most_common(1) if many * 2 > len(honest)), "")
        if everyone and goes_to and offered.clues and auto_table.been_in(session, offered.ways[goes_to]) and not lost and not (way and way.title == goes_to):
            goes_to = ""  # They have only just come from there, and have not looked about them here.
        if everyone and goes_to and not offered.clues and not lost and (best := auto_table.next_decision(session)) and best.beat_id in offered.decisions.values():
            goes_to = ""  # What it all hangs on can be done right here.
        if everyone and goes_to and auto_table.worn_out(session, offered.ways[goes_to]):
            goes_to, stays = way.title if way else "", "" if way else "大家想了想，那边已经没有什么可看的了，就留在这里。"
        # Whoever does something behind the others' backs has not settled anything for all of them.
        in_sight = sources[0].visibility_scope != VisibilityScope.INVESTIGATOR_PRIVATE or len(session.participants) == 1
        if everyone and lost and in_sight and not decision and offered.decisions and not offered.clues and (
                not goes_to or auto_table.been_in(session, offered.ways[goes_to])):
            # Everything is known and they keep walking to and fro: it is settled here, or where the best ending waits.
            best = auto_table.next_decision(session)
            here = next((title for title, beat in offered.decisions.items() if best and beat == best.beat_id), "")
            if here or not (best and way):
                harmless = (title for title, beat in offered.decisions.items() if not auto_table.spoils(session, beat))
                decision, lacking = self._ready(session, sources, offered.decisions, here or next(harmless, "" if best else next(iter(offered.decisions))), pushed=True)
        if everyone and not decision and not offered.clues and way and (lost or not goes_to and not offered.decisions and not auto_table.just_arrived(session)):
            goes_to = way.title
        if everyone and goes_to and not any(words.heads_for(session, source.text, offered.ways) == goes_to for source in honest) and (last := auto_table.finale(session)) and last.satisfying:
            goes_to = ""  # It ends where it was settled.
        if decision or fighting:
            goes_to = ""  # Nobody strolls off while two of them are at each other's throats.
        other_way = goes_to != ruling.goes_to or decision != ruling.decision  # What was written does not lead there.
        told = {} if stays or lacking or other_way or fighting or any(words.not_here(session, source.text) for source in honest) or any(words.split_up(source.text) for source in people) or any(one.roll != words.NO_ROLL for one in rulings.values()) else ruling.results
        return ruling.model_copy(update={"rulings": rulings, "goes_to": goes_to, "stays": stays, "decision": decision, "lacking": lacking, "results": told, "claims": dict(offered.claims),
                                         "together": words.TOGETHER.format(goes_to) if goes_to and any(words.split_up(source.text) for source in people) else "",
                                         "enters": ruling.enters if ruling.enters in offered.entering else words.asked_for(said, offered.entering.values()),
                                         "fright": ruling.fright if ruling.fright in offered.frights else "不用"})

    @staticmethod
    def _ready(session: SessionState, sources: Sequence[AuthoritativeAction], decisions: Mapping[str, str], decision: str, *, pushed: bool = False) -> tuple[str, str]:
        """(what is settled now, what it still lacks). “Strike it three times” does not do it while he cannot remember whom he is waiting for."""
        beat = next((beat for beat in session.scenario.beats if decision and beat.beat_id == decisions.get(decision)), None)
        left = auto_table.still_to_do(session, beat, "\n".join(source.text for source in sources)) if beat else []
        if not left or pushed and words.all_ai(session) and auto_table.rounds_without_a_find(session) >= 3 * PATIENCE:
            return decision, ""  # A table of nothing but AI players that does not see it after all that time is helped over it.
        return "", f"{decision}\n{left[0]}"

    def _tell(self, session: SessionState, step: Next, llm: LocalLLMService, still_on: Callable[[], bool]) -> None:
        session_id, sources, ruling = session.session_id, words.as_tried(session, step.sources), step.item
        called, turn = words.names(session), inspect_player_turn(session)
        receipts = {str(receipt.structured_action.get("source_player_action_id")): receipt for receipt in turn.rule_check_receipts}
        clues = {clue.title: clue for clue in session.scenario.clues}
        told, finds, hit_points, grabbed = [], {}, dict[str, int](), dict[str, str]()
        for source in sources:
            name, receipt = called[source.actor_id], receipts.get(source.action_id)
            if name in ruling.claims:
                continue
            payload = task_resolution_payload(receipt) if receipt else {}
            passed = bool(payload.get("success")) if receipt else None
            clue = clues.get(ruling.rulings[name].finds)
            learns, seen = "", next(iter(words.who_might_see(session, source)), "") if passed is False else ""
            if clue is not None and seen:  # He has it, and somebody saw him take it.
                finds[source.action_id], learns = (clue, None, None), clue.text
            elif clue is not None:
                finds[source.action_id] = clue, receipt, passed
                learns = clue.text if passed is not False else (clue.fail_forward_text or "") if clue.core_clue_flag else ""
            roll = {"what": payload.get("check_label") or payload.get("check_name"),
                    "result": _ROLL_WORDS.get(str(payload.get("effective_outcome") or (payload.get("roll") or {}).get("outcome")),
                                              "成功" if passed else "失败") if passed or passed is None
                    else "大失败" if (payload.get("roll") or {}).get("outcome") == RollOutcome.FUMBLE else "失败"} if receipt else None
            blow = what_came_of_it(session, source, receipt, hit_points, grabbed)
            told.append(Told(source, name, {**roll, "result": words.NOT_UNSEEN} if seen and roll else roll, learns, missed=passed is False and not seen, blow=blow, caught=seen))
        # Torn up in somebody else's hands: whether it came to that, only the dice could say.
        if gone := next(filter(None, (words.undone_by(session, one.action.text, words.may_be_settled(session, sources, self._refused.get(session_id, set()))) for one in told if one.blow and one.blow.grabs and one.blow.lands)), ""):
            ruling = ruling.model_copy(update={"decision": gone, "goes_to": "", "stays": "", "together": ""})
        elif ruling.decision and (by := [one for one in told if words.made_an_end(session, one.action.text, ruling.decision)]) and all(one.missed for one in by):
            # He never got his hands on it, so what somebody else did at the same time still counts.
            others, left = [one.action for one in told if not one.missed], words.may_be_settled(session, sources, {*self._refused.get(session_id, set()), *(beat.beat_id for beat in session.scenario.beats if beat.title == ruling.decision)})
            decision, lacking = self._ready(session, [one.action for one in told], left, next(filter(None, (
                words.undone_by(session, one.text, left) or words.settles_it(one.text, left) or words.talks_into_it(session, one.text, left) for one in others)), ""))
            ruling = ruling.model_copy(update={"decision": decision, "lacking": lacking, "results": {}, "after": ""})
        steps = [step for beat, step in auto_table.just_done(session, [one.action for one in told]) if ruling.decision in ("", beat.title)]
        read_out = [step.then for step in steps if step.then]
        if comes := next(filter(None, (words.who_comes(session, line) for line in read_out)), ""):
            ruling = ruling.model_copy(update={"enters": comes})
        then = {key: value for key, value in (("how_it_goes", words.how_it_goes(session, ruling.decision)), ("goes_to", ruling.goes_to), ("stays", ruling.stays), ("together", ruling.together), ("decision", ruling.decision),
                                              ("fright", ruling.fright if words.FRIGHTS[ruling.fright] else "")) if value}
        short_of, _, lacking = ruling.lacking.partition("\n")
        if lacking:
            then["not_yet"] = words.NOT_YET.format(short_of, lacking)
        if steps:
            then["just_done"] = words.JUST_DONE.format("”“".join(step.what for step in steps)) + (words.AND_THEN.format("".join(read_out)) if read_out else "")
        if ruling.goes_to and any(words.works_on(one.action.text, [ruling.goes_to]) for one in told):
            then["first"] = words.ON_THE_WAY.format(ruling.goes_to)
        if ruling.goes_to and (slipped := [one.name for one in told if one.missed]):
            then["cost"] = words.AT_A_COST.format("、".join(slipped), ruling.goes_to)
        # Whoever has just been talked at in vain does not come along.
        walking, called_npc = words.company(session, [one.action.text for one in told if not one.missed]), {npc.npc_id: npc.name for npc in session.scenario.npcs}
        if newly := [called_npc[one] for one in walking if one not in (session.auto_table.along if session.auto_table else [])]:
            then["along"] = ALONG.format("、".join(newly))
        before, theirs = words.told_lately(session, sources, 12), [event.text for event in session.timeline if event.actor_type == ActorType.INVESTIGATOR][-8:]
        players = [called[person.actor_id] for person in session.participants]
        # Two people may give the same answer to the same question. That is not saying it twice.
        heard = {one.name: words.told_lately(session, sources, 12, but=one.action.text) if words.talks_to(session, one.action.text) else before for one in told}

        cast, asked = [npc.name for npc in session.scenario.npcs], {one.name: words.asks_somebody(session, one.action.text) for one in told}
        meant = {one.name: words.talks_to(session, one.action.text) for one in told}
        people = [*words.cast(session), *(somebody(name, "") for name in dict.fromkeys(meant.values()) if name and name not in cast and not words.is_crowd(name))]
        mates = {one.name: "" if meant[one.name] else mate_asked(one.action.text, players, one.name) for one in told}
        out_of_turn: set[str] = set()  # Whoever asked one person and was answered by another.

        def news(answer: Ruling | Telling | None, *, again: bool = False) -> dict[str, str]:
            found = {one.name: words.nobody_speaks_for([name for name in players if name != one.name], cast, words.in_nobodys_mouth(cast, words.fresh(
                words.told_by_keeper(words.without_undoing(words.by_their_names(session, words.whole(answer.results.get(one.name, ""))), ruling.decision if again else ""), one.name, cast), does=one.action.text, before=[] if again else heard[one.name], learns=one.learns, theirs=theirs), one.name, learns=one.learns))
                     for one in told} if answer else {}
            own = {one.name: opens_his_mouth(words.headless(in_his_own_words(text, meant[one.name], people, players, keep=one.learns))) for one in told if (text := found.get(one.name)) is not None}
            out_of_turn.clear()
            out_of_turn.update(name for name, text in own.items() if found[name] and not text)
            clues = {one.name: one.learns for one in told}
            return {name: left_to_him(text, mates[name]) or ("" if clues[name] else UP_TO_HIM.format(mates[name])) if mates[name] else text for name, text in own.items()}

        def silent(texts: Mapping[str, str], after: str) -> list[str]:
            return [one.name for one in told if texts.get(one.name) and words.left_unanswered(
                one.action.text, f"{texts[one.name]}{after}", players, hears=words.listener(session, one.action.text))]
        # A question deserves an answer. Whoever has just failed to talk somebody round may be sent away.
        became = words.what_became(session)
        says = {one.name: words.can_say(session, one.action.text, name) for one in told if not one.missed and not one.learns and (name := asked[one.name]) and name not in became}

        asked_for = {one.name: one.action.text for one in told}

        def evasive(texts: Mapping[str, str]) -> list[str]:
            return [name for name, lines in says.items() if texts.get(name) and dodges(texts[name], [*lines, *words.mentioned(session, asked_for[name])])]

        def beside(texts: Mapping[str, str]) -> list[str]:
            return [one.name for one in told if meant[one.name] and not one.learns and not one.missed and beside_the_point(one.action.text, texts.get(one.name, ""))]

        def hidden(texts: Mapping[str, str]) -> list[str]:
            return [one.name for one in told if not one.learns and not one.missed and not meant[one.name] and keeps_it_back(one.action.text, texts.get(one.name, ""))]
        texts, after, tries = news(ruling), ruling.after, [ruling]
        context, schema = words.telling_context(session, told, then=then) if told else ({}, {})
        if "along" in then or not all(texts.get(one.name) for one in told) or silent(texts, after) or evasive(texts) or beside(texts) or hidden(texts):
            telling = self._ask(llm, "auto_telling", "讲出这一轮的结果", context, schema, Telling, _LIVELY)
            texts, after = news(telling), telling.after if telling else ""
            tries.append(telling)
            jumped = {name: meant[name] for name in out_of_turn}
            stale = [one.name for one in told if telling and telling.results.get(one.name) and not texts.get(one.name) and one.name not in jumped]
            wrong = [one.name for one in told if words.takes_it_back(one, texts.get(one.name, ""))]
            bloodless = [one.name for one in told if one.blow and at_odds(texts.get(one.name, ""), one.blow)]
            undone = [one.name for one in told if words.undone(texts.get(one.name, ""), ruling.decision)]
            mute = silent(texts, after)
            vague = [name for name in evasive(texts) if name not in mute]
            missed, secret = [name for name in beside(texts) if name not in {*mute, *vague}], hidden(texts)
            if (stale or bloodless or wrong or undone or mute or vague or missed or secret or jumped) and still_on():
                # Nothing but what was said a round ago, or a good roll told as a failure: once more, and told so.
                reminders = [line.format("、".join(names)) for line, names in ((SAID_BEFORE, stale), (_IT_WORKED, wrong), (_AS_IT_FELL, bloodless), (_IT_IS_DONE.replace("[]", ruling.decision), undone), (NOT_ANSWERED, mute), (SAID_NOTHING, vague), (BESIDE_THE_POINT, missed), (KEPT_BACK, secret)) if names]
                reminders += [OUT_OF_TURN.format(name, who) for name, who in jumped.items()]
                tries.append(self._ask(llm, "auto_telling", "换个说法再讲一次", {**context, "reminders": reminders}, schema, Telling, _LIVELY))
                again = news(tries[-1])
                texts |= {name: text for name, text in again.items() if text and name in {*stale, *bloodless, *wrong, *undone, *mute, *vague, *missed, *secret, *jumped}}
                texts |= {one.name: "" for one in told if one.name in wrong and words.takes_it_back(one, texts[one.name])}
            texts |= {name: words.without_undoing(texts[name], ruling.decision) for name in undone}
            texts |= dict.fromkeys(evasive(texts), "")  # Twice nothing: then the module speaks for them.
        insisted = {name: text for one in tries for name, text in news(one, again=True).items() if asked[name] and says_again(asked_for[name], text, asked[name])}

        def unsteady(texts: Mapping[str, str]) -> dict[str, str]:
            """By player: the line of the record that this cannot be true along with. Whoever has been talked round may change his story."""
            said = {one.name: besides_the_clue(text, f"{one.learns}{one.missed or ''}") if one.learns else text for one in told if (text := texts.get(one.name, ""))}
            return {one.name: line for one in told if said.get(one.name) and not (one.roll and not one.missed and words.talks_round(one.action.text))
                    and (line := self._clashes(llm, session, sources, said[one.name], one.action.text, asked[one.name], so_far=told_this_round(list(texts.items()), one.name, people, players, texts[one.name])))}
        if still_on() and (odd := unsteady(texts)):
            again = news(self._ask(llm, "auto_telling", "换个说法再讲一次", {**context, "reminders": [STEADY.format(name, line) for name, line in odd.items()]}, schema, Telling, _LIVELY))
            better = {name: again.get(name, "") for name in odd}
            still = unsteady(better)
            insisted = {name: text for name, text in insisted.items() if name not in odd} | {name: line for name in still if (line := insists(still[name], asked[name], asked_for[name], [event.text for event in session.timeline]))}
            texts |= better | dict.fromkeys([*still, *evasive(better)], "")
        insisted = {one.name: line for one in told if (who := asked[one.name]) and who not in became and (line := as_he_told_it(words.answered_before(session, sources, one.action.text), who, [event.text for event in session.timeline]))} | insisted
        if not still_on():
            return
        audience = [person.actor_id for person in session.participants] if sources[0].visibility_scope == VisibilityScope.PUBLIC else sources[0].visible_to
        # Not what the players said themselves: a good guess at a secret is neither confirmed nor denied.
        allowed = [ruling.decision, then.get("how_it_goes", ""), *(one.learns for one in told), *(line for lines in says.values() for line in lines), *(clue.title for clue, _, passed in finds.values() if passed is not False)]
        facts = [*allowed, *(source.text for source in sources), *before, *words.known_facts(session)]

        done = [one.action.text for one in told if not one.missed]
        # Whoever is talked out of a key does hand it over.
        won = [one.action.text for one in told if one.roll and not one.missed and words.leans_on_somebody(one.action.text)]
        has = "\n".join([*allowed, *won, *(fact for source in sources for fact in words.on_file(session, source)[0])])

        def safe(text: str) -> str:
            return words.only_who_is_here(session, words.withhold(session, audience, words.nothing_handed_over(text, has=has), allowed=allowed), allowed=facts, goes_to=ruling.goes_to, comes=ruling.enters, deeds=done)
        denied = [source.text for source in sources if called[source.actor_id] in ruling.claims]
        gone = {one.name: words.missing_here(session, one.action.text, ruling.goes_to) for one in told}
        elsewhere = [scene.title for scene in auto_table.exits(session) if scene.title != ruling.goes_to]
        everybody, painted = [*players, *words.all_names(session)], lately(before)

        its_time = words.how_it_goes(session, short_of)
        moved = {one.name for one in told if any(word in one.action.text for step in steps for word in step.words)}

        def kept(one: words.Told) -> str:
            text, (who, where) = words.before_its_time(words.before_its_time(safe(texts.get(one.name, "")), its_time), "".join(read_out), most=.33), gone[one.name]
            text = text if any(one.blow for one in told) else words.without_old_wounds(session, text)
            text = words.mended(part for part in words.sentences(text) if not words.nothing_moved(part)) if one.name in moved else text
            text = text if ruling.goes_to else words.stays_in_the_room(text, one.action.text, one.name, cast)
            text = "" if text and words.only_his_own_deed(text, one.action.text, one.name) else text
            text = words.on_the_way(words.meets_them(session, text, ruling.goes_to), ruling.goes_to, elsewhere) if ruling.goes_to else words.stays_put(session, words.nobody_is_missing(session, text))
            text = without_old_pictures(words.not_so(denied, text), used=painted, names=everybody, does=one.action.text, keep="".join([one.learns, *says.get(one.name, [])]), told=heard[one.name])
            # Somebody else has answered in his name, or nobody says that he is not there.
            return "" if who and not one.learns and "不在" not in text or evasive({one.name: text}) else text
        texts |= {one.name: "" for one in told if one.blow and at_odds(texts.get(one.name, ""), one.blow)}
        said = {one.name: words.cut(kept(one), 400) or words.cut(safe(insisted.get(one.name, "")), 400) or (f"{asked[one.name]}没有应声。" if asked[one.name] in became else "") or words.plain_result(one, len(session.timeline), goes_to=ruling.goes_to, hears=words.asks_somebody(session, one.action.text) or words.listener(session, one.action.text), gone=gone[one.name][1], stays=ruling.stays, says=says.get(one.name, []), knows=words.mentioned(session, one.action.text)) for one in told}
        if len(session.participants) > 1:
            spoken_to, clues = {one.name: words.listener(session, one.action.text) for one in told}, {one.name: one.learns for one in told}
            said = {name: words.by_name(text, name, hears=spoken_to[name], keep=clues[name]) for name, text in said.items()}
        said |= {one.name: words.beaten_out_of_him(session, one, said[one.name]) for one in told if one.blow and one.blow.marks and one.blow.lands}
        said = words.seen_once(words.said_once(said))
        said |= {one.name: words.with_what_they_learn(said[one.name], one.learns, does=one.action.text, name=one.name) for one in told if one.learns}
        said |= {name: f"{name}，{answer}" for name, answer in ruling.claims.items()}
        # “No, there is no gun on your sheet”, and then the shot rings through the hall.
        after = words.fresh("" if ruling.claims else words.nobody_speaks_for(players, cast, words.whole(after)), does="".join(one.action.text for one in told), before=[*before, *said.values()])
        if len(session.participants) > 1:
            after = words.to_all(after)
        if not any(one.blow for one in told):
            after = words.without_old_wounds(session, after)
        after = words.before_its_time(words.before_its_time(after, its_time), "".join(read_out), most=.33)
        if moved:
            after = words.mended(part for part in words.sentences(after) if not words.nothing_moved(part))
        if not ruling.stays:
            after = words.without_wishes(after)
        if not ruling.goes_to and not ruling.decision:
            after = words.stays_put(session, words.nobody_is_missing(session, words.nothing_settled(after)))
        painted = lately([*before, *said.values()])
        after = words.cut(without_old_pictures(no_shrugs(safe(after)), used=painted | (AMBIENCE if painted & AMBIENCE else set()), names=everybody, keep=ruling.stays + ruling.decision, told=before), 200)
        if not then:
            after = not_twice(after, said.values())
        for mate in filter(None, mates.values()):
            after = left_to_him(after, mate)
        if any(meant.values()) and not then:
            after = without_bystanders(after, people, players)
        if after and self._clashes(llm, session, sources, after, "".join(one.action.text for one in told)):
            after = ""
        turned = words.turns_round(session, [one.action.text for one in told], ruling.goes_to) if ruling.goes_to else ""
        after = "\n".join(filter(None, [turned, words.on_the_way(after, ruling.goes_to, elsewhere) if turned else after, words.no_way_yet(ruling.stays, "".join([after, *said.values()])), *read_out, self._one_more_step(session, short_of, lacking)]))
        self._publish(session, sources, ruling, told=said, after=after, finds=finds, walking=walking)
        for one in told:
            if one.caught:
                self._narrate(session_id, words.seen_doing(one.caught, one.name, one.action.text), [])
            if one.blow and one.blow.hurt and one.blow.damage:
                self._quietly(lambda blow=one.blow: draw_blood(self.sessions, self._load(session_id), blow))
            elif one.roll and not one.missed and (mate := words.looks_after(now := self._load(session_id), one.action)):
                self._quietly(lambda now=now, mate=mate: bandage(self.sessions, now, mate))
        self._pay_up(session_id)
        self._rulings.pop(session_id, None)

    def _one_more_step(self, session: SessionState, decision: str, lacking: str) -> str:
        """People are left to puzzle over it once. From then on, and with AI players at once, it is said in plain words."""
        if not lacking:
            return ""
        tried = self._tried.setdefault(session.session_id, set())
        again = decision in tried or words.all_ai(session)
        tried.add(decision)
        return words.ONE_MORE_STEP.format(lacking) if again else ""

    def _clashes(self, llm: LocalLLMService, session: SessionState, sources: Sequence[AuthoritativeAction], text: str, does: str, who: str = "", so_far: Sequence[str] = ()) -> str:
        """What the players have been told that cannot be true if this is. The model is asked, and only if there is something to compare."""
        here = [npc.name for npc in words.voices_here(session, sources[0].actor_id) if npc.name not in words.lost(session)]
        return clash(lambda key, context, schema, shape: self._ask(llm, key, "核对一句话", context, schema, shape, _SURE),
                     text, does, [*so_far, *in_order_of_weight(words.answered_before(session, sources, does), words.own_lines(session, text, who), who), *words.stands(session, sources, what_about(does, text, who, words.cast(session)), who)], here)

    def _publish(
        self, session: SessionState, sources: Sequence[AuthoritativeAction], ruling: Ruling, *, told: Mapping[str, str], after: str,
        finds: Mapping[str, tuple[ScenarioClue, AuthoritativeAction | None, bool | None]], walking: Sequence[str],
    ) -> None:
        """Newcomers first, then what was found, then everything else, then the way out of here."""
        session_id, called = session.session_id, words.names(session)
        self._tidy(session_id)  # What the module wanted said has just been said.
        comes_back = None
        if npc := next((npc for npc in session.scenario.npcs if npc.name == ruling.enters), None):
            runtime = session.canonical_state.npc_runtime.get(npc.npc_id) if session.canonical_state else None
            if runtime and (runtime.known_to_investigators or runtime.active_scene_id not in (None, session.current_scene.scene_id)):
                comes_back = KeeperNarrationNpcOutcome(
                    npc_id=npc.npc_id, stance=runtime.stance, present_in_current_scene=True, update_confirmed=True)
            else:
                self._quietly(lambda: self._introduce(self._load(session_id), npc))
        left = []
        for source in sources:
            text = told[called[source.actor_id]]
            if source.action_id in finds and self._discover(session_id, source, text, *finds[source.action_id]):
                continue
            left.append((source, text))
        scope: dict[str, Any] = {"visibility_scope": sources[0].visibility_scope}
        if sources[0].visibility_scope == VisibilityScope.SHARED_SUBSET and len(sources[0].visible_to) > 1:
            scope["recipient_actor_ids"] = list(sources[0].visible_to)
        elif sources[0].visibility_scope != VisibilityScope.PUBLIC:
            scope = {"visibility_scope": VisibilityScope.INVESTIGATOR_PRIVATE, "recipient_actor_id": sources[0].actor_id}
        body = "\n".join([*words.together([text for _, text in left], words.names(session).values()), *([after] if after else [])])
        ids = [source.action_id for source, _ in left]
        if ruling.decision and left:
            self._decide(session, ruling.decision, left, after, scope)
            if npc and comes_back:
                self._quietly(lambda: self._narrate(session_id, f"{npc.name}也到了这里。", [], npc_outcome=comes_back))
        elif body and not (comes_back and self._quietly(
                lambda: self._narrate(session_id, body, ids, npc_outcome=comes_back, **scope))):
            self._narrate(session_id, body, ids, **scope)
        self._walk_with(self._load(session_id), walking)
        if ruling.goes_to:
            self._quietly(lambda: self._go(self._load(session_id), ruling.goes_to))
        if losses := words.FRIGHTS[ruling.fright]:
            for source in sources:
                self._quietly(lambda actor=source.actor_id: self._frighten(self._load(session_id), actor, losses))
            return
        if ruling.wraps_up == "是" and not ruling.goes_to:
            now = self._load(session_id)
            if not inspect_player_turn(now).source_actions and (last := auto_table.finale(now)):
                self._quietly(lambda: self._end(now, Next(Kind.END, item=last)))

    def _narrate(self, session_id: str, text: str, ids: Sequence[str], **more: Any) -> None:
        now = self._load(session_id)
        self.sessions.record_keeper_narration(session_id, KeeperNarrationRequest(
            operator_id=now.keeper_id, expected_state_version=now.state_version, narration_text=words.cut(text, 1900),
            source_player_action_ids=list(ids), narration_confirmed=True, **more))

    @staticmethod
    def _quietly(change: Callable[[], object]) -> bool:
        """Extras the rules may turn down. The table goes on without them."""
        try:
            change()
        except (ValueError, LookupError, ConflictError):
            return False
        return True

    def _discover(
        self, session_id: str, source: AuthoritativeAction, text: str, clue: ScenarioClue, receipt: AuthoritativeAction | None, passed: bool | None,
    ) -> bool:
        now = self._load(session_id)
        shared = {VisibilityScope.PUBLIC: ClueDiscoveryOutcomeKind.SHARED_WITH_PARTY,
                  VisibilityScope.SHARED_SUBSET: ClueDiscoveryOutcomeKind.SHARED_WITH_ORIGINAL_GROUP}.get(
                      source.visibility_scope, ClueDiscoveryOutcomeKind.PRIVATE_TO_INVESTIGATOR)
        if source.visibility_scope == VisibilityScope.SHARED_SUBSET and len(source.visible_to) < 2:
            shared = ClueDiscoveryOutcomeKind.PRIVATE_TO_INVESTIGATOR
        outcome = (shared if passed is not False
                   else ClueDiscoveryOutcomeKind.PARTIAL_FAIL_FORWARD if clue.core_clue_flag and (clue.fail_forward_text or clue.alternate_paths)
                   else ClueDiscoveryOutcomeKind.NO_NEW_INFORMATION)
        return self._quietly(lambda: self.sessions.resolve_keeper_clue_discovery(session_id, clue.clue_id, KeeperClueDiscoveryResolutionRequest(
            operator_id=now.keeper_id, expected_state_version=now.state_version, source_player_action_id=source.action_id,
            rule_check_receipt_action_id=receipt.action_id if receipt else None, no_check_required_confirmed=receipt is None,
            no_check_reason=None if receipt else "他们查对了地方。", outcome=outcome, result_narration=words.cut(text, 590),
            resolution_confirmed=True)))

    def _decide(
        self, session: SessionState, decision: str, left: Sequence[tuple[AuthoritativeAction, str]], after: str, scope: dict[str, Any],
    ) -> None:
        """A decision the whole ending hangs on: the module says who must have spoken for it."""
        session_id = session.session_id
        beat = next(beat for beat in session.scenario.beats if beat.title == decision)
        outcome = beat.keeper_outcome
        waiting = {source.action_id for source in inspect_player_turn(self._load(session_id)).source_actions} - {source.action_id for source, _ in left}
        later = bool(waiting) and not (outcome and outcome.requires_player_declaration)
        mine, others = list(left), []
        if outcome and outcome.requires_player_declaration:
            mine, others = mine[:1], mine[1:]
        # The whole ending hangs on it, so somebody has to say it happened.
        named = len(words.runs(decision, size=2) & words.runs(after, *(text for _, text in mine), size=2)) >= .6 * len(words.runs(decision, size=2))
        texts, after, whole = words.with_all_of_it("" if later else words.seen_when_done(session, decision), [text for _, text in mine], after)
        settled = "" if named and not whole else words.SO_IT_IS.format(decision)
        # They all know what has to be done, and talk of other things: then somebody gets up and does it, and that is told as well.
        at_last = "" if later or any(brings_about(text, decision) for source, told in left for text in (source.text, told)) else words.does_it_at_last(session, decision, [source for source, _ in left])
        body = "\n".join([*words.together(texts, words.names(session).values()), *filter(None, [at_last, after])])
        ids = [source.action_id for source, _ in mine]
        if later:
            self._owed.setdefault(session_id, []).append((beat.beat_id, scope))
            self._narrate(session_id, body, ids, **scope)
        elif not self._quietly(lambda: self._narrate(session_id, "\n".join(filter(None, (body, settled))), ids, confirmed_beat_id=beat.beat_id, beat_outcome_confirmed=True, **scope)):
            self._refused.setdefault(session_id, set()).add(beat.beat_id)
            self._narrate(session_id, body, ids, **scope)
        if others:
            self._narrate(session_id, "\n".join(words.together([text for _, text in others], words.names(session).values())), [source.action_id for source, _ in others], **scope)

    def _pay_up(self, session_id: str) -> None:
        """What was settled while somebody was still waiting for an answer goes on record now that nobody is."""
        if not self._owed.get(session_id) or inspect_player_turn(now := self._load(session_id)).source_actions:
            return
        called, told = {beat.beat_id: beat.title for beat in now.scenario.beats}, [event.text for event in now.timeline[-12:] if event.actor_type == ActorType.KEEPER]
        for beat_id, scope in self._owed.pop(session_id):
            _, shown, whole = words.with_all_of_it(words.seen_when_done(now, called[beat_id]), told, "")
            self._quietly(lambda: self._narrate(session_id, "\n".join([*([shown] if whole else []), words.SO_IT_IS.format(called[beat_id])]), [], confirmed_beat_id=beat_id, beat_outcome_confirmed=True, **scope))

    def _walk_with(self, session: SessionState, along: list[str]) -> None:
        if session.auto_table and session.auto_table.along != along:
            session.auto_table = session.auto_table.model_copy(update={"along": along})
            self._save(session, "auto_table_company")

    def _go(self, session: SessionState, title: str) -> None:
        scene = next(scene for scene in [*auto_table.exits(session), *auto_table.shut(session)] if scene.title == title)
        runtime = session.canonical_state.scene_runtime.get(scene.scene_id) if session.canonical_state else None
        been = runtime is not None and runtime.entry_count > 0
        along = words.company(session, [])
        self.sessions.transition_keeper_scene(session.session_id, KeeperSceneTransitionRequest(
            operator_id=session.keeper_id, expected_state_version=session.state_version, target_scene_id=scene.scene_id,
            reason="大家又回到这里。" if been or not scene.summary.strip() else words.cut(scene.summary, 190), transition_confirmed=True, accompanying_npc_ids=along, npc_travel_confirmed=bool(along), keeper_override_confirmed=not auto_table.is_open(session, scene)))
        self._refused.pop(session.session_id, None)

    def _frighten(self, session: SessionState, actor: str, losses: tuple[str, str]) -> None:
        self.sessions.request_investigator_san_check(session.session_id, KeeperSanCheckPromptRequest(
            operator_id=session.keeper_id, target_actor_id=actor, source_label="刚才的惊吓", success_loss=losses[0],
            failure_loss=losses[1], expected_state_version=session.state_version))

    def _tidy(self, session_id: str) -> None:
        for prompt in _chores(self._load(session_id)):
            now = self._load(session_id)
            done = KeeperPromptStatus.DISMISSED if prompt.category == "san_aftermath" else KeeperPromptStatus.COMPLETED
            self._quietly(lambda: self.sessions.update_keeper_prompt_status(session_id, prompt.prompt_id, UpdateKeeperPromptRequest(
                operator_id=now.keeper_id, expected_state_version=now.state_version, status=done)))

    def _end(self, session: SessionState, step: Next) -> None:
        ending = step.item.ending
        self._tidy(session.session_id)
        session = self._load(session.session_id)
        self.sessions.resolve_keeper_scenario(session.session_id, KeeperScenarioResolutionRequest(
            operator_id=session.keeper_id, expected_state_version=session.state_version, conclusion_id=ending.conclusion_id,
            public_epilogue=ending.public_epilogue, resolution_confirmed=True))
        for memory in (self._rulings, self._refused, self._tried, self._cues, self._owed):
            memory.pop(session.session_id, None)


def _chores(session: SessionState) -> list[QueuedKPPrompt]:
    """Reminders the automatic Keeper may tick off. Wounds and real madness stay on a person's desk."""
    def only_shaken(prompt: QueuedKPPrompt) -> bool:
        return (prompt.san_loss_applied or 0) < 5 and not (prompt.san_loss_period and prompt.san_loss_period.indefinite_review_suggested)

    return [prompt for prompt in scenario_resolution_blocking_prompts(session)
            if prompt.category != "combat_follow_up" and not prompt.combat_actor_id
            and (prompt.category != "san_aftermath" or only_shaken(prompt))]


def _cues(session: SessionState) -> list[str]:
    """What the module asks the Keeper to bring up in this place."""
    return [prompt.prompt_text for prompt in _chores(session)
            if prompt.category != "san_aftermath" and prompt.scene_id in {None, session.current_scene.scene_id}]


def _may_frighten(session: SessionState, sources: Sequence[AuthoritativeAction]) -> bool:
    """Now and then, and never close to the point where the rules would call for madness."""
    asked = [action for action in session.authoritative_actions
             if action.structured_action.get("type") == KEEPER_SAN_CHECK_PROMPT_ACTION_TYPE and action.invalidated_by_rollback_version is None]
    if asked and auto_table.rounds_since(session, asked[-1].created_at) < _CALM:
        return False
    for source in sources:
        state = session.character_states.get(source.actor_id)
        period = state.sanity_loss_period if state else None
        if state is None or state.current_sanity < 20 or (period and (period.loss_total + 3) * 5 >= period.baseline_sanity):
            return False
        if sum(action.structured_action.get("target_actor_id") == source.actor_id for action in asked) >= _FRIGHTS_EACH:
            return False
    return True


def _tried_before(session: SessionState, clue: ScenarioClue) -> bool:
    return clue.status == ClueProgressState.PARTIALLY_UNDERSTOOD or any(
        action.structured_action.get("type") == KEEPER_CLUE_DISCOVERY_RESOLUTION_ACTION_TYPE
        and action.structured_action.get("clue_id") == clue.clue_id and action.invalidated_by_rollback_version is None
        for action in session.authoritative_actions)
