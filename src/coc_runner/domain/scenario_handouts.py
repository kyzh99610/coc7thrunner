from __future__ import annotations

from dataclasses import dataclass

from coc_runner.domain.document_pairing import Invitation, PairHistory, ReadingPair, pairing_history, possible_pairs
from coc_runner.domain.document_reading import ReadingOptions, reading_options, reading_progress, validate_reading_receipt
from coc_runner.domain.document_study import StudyProgress
from coc_runner.domain.handout_recovery import missing_copies
from coc_runner.domain.investigator_activity import active_action_block_reason
from coc_runner.domain.investigator_location import investigator_scene, present_investigators_at_scene
from coc_runner.domain.models import (
    ActorType, AuditActionType, ClueProgressState, EventType, HandoutDelivery, ParticipantKind, ScenarioScaffold,
    SessionState, VisibilityScope,
)
from coc_runner.domain.npc_chronology import absolute_minute, case_chronology, dialogue_time
from coc_runner.domain.scenario_authoring import HandoutInsert
from coc_runner.domain.secrets import is_clue_known_to_investigator
from coc_runner.domain.world_time import format_world_time


DELIVERY = "keeper_handout_delivery"
RECEIPT_TEXT = "守秘人已当面交付资料附页。"


def authored_clue_handouts(scenario: ScenarioScaffold) -> dict[str, str]:
    """Keep handout text in the private source, out of generic clue models and prompts."""
    if (draft := scenario.authoring_source) is None:
        return {}
    return {f"{scenario.scenario_id}.clue.{clue.key}": clue.player_handout
            for clue in draft.clues if clue.player_handout}


def authored_inserts(scenario: ScenarioScaffold) -> dict[str, HandoutInsert]:
    if (draft := scenario.authoring_source) is None:
        return {}
    return {f"{scenario.scenario_id}.clue.{clue.key}": clue.handout_insert
            for clue in draft.clues if clue.handout_insert}


@dataclass(frozen=True)
class Observation:
    when: str
    text: str


@dataclass(frozen=True)
class _History:
    deliveries: dict[tuple[str, str], HandoutDelivery]
    progress: dict[tuple[str, str], StudyProgress]
    pairings: PairHistory
    observations: dict[tuple[str, str], list[Observation]]
    case_minute: int | None
    by_delivery: dict[str, Observation]


def _observation_number(page: HandoutInsert, minute: int) -> int:
    if not page.revised_from or minute < page.revised_from.case_minute:
        return 1
    return 2 + sum(change.starts.case_minute <= minute for change in page.later_editions)


def _history(session: SessionState) -> _History:
    """Rebuild from live receipts, not the whole audit history retained across rollbacks."""
    events = [e for e in session.timeline if e.handout_delivery or e.structured_payload.get("control_type") == DELIVERY]
    records = [a for a in session.audit_log if a.details.get("control_type") == DELIVERY]
    pages = authored_inserts(session.scenario)
    actors = {p.actor_id for p in session.participants if p.kind == ParticipantKind.HUMAN}
    progress = reading_progress(session, pages, actors)
    pairings = pairing_history(session, pages, actors)
    dynamic = any(page.observation_scene for page in pages.values())
    if not events and not records and not dynamic:
        return _History({}, progress, pairings, {}, None, {})
    ids = {event.event_id for event in events}
    if any(not isinstance(a.details.get("event_id"), str) for a in records):
        raise ValueError("附页交付缺少对应事件。")
    if any(a.action == AuditActionType.ROLLBACK for a in session.audit_log):
        records = [a for a in records if a.details.get("event_id") in ids]
    if len(events) != len(ids) or [a.details.get("event_id") for a in records] != [e.event_id for e in events]:
        raise ValueError("附页交付记录不完整或重复。")
    now = dialogue_time(session)
    timed = {e.event_id for e in events if e.recorded_world_time is not None}
    origin, times = case_chronology(session, now, timed) if now and (timed or dynamic) else (0, {})
    deliveries: dict[tuple[str, str], HandoutDelivery] = {}
    observations: dict[tuple[str, str], list[Observation]] = {}
    by_delivery: dict[str, Observation] = {}
    for event, entry in zip(events, records, strict=True):
        receipt = event.handout_delivery
        if (not receipt or receipt.clue_id not in pages or entry.subject_id != receipt.clue_id
                or entry.action != AuditActionType.KEEPER_LIVE_CONTROL or entry.actor_id != session.keeper_id
                or entry.details.get("delivery") != receipt.model_dump(mode="json")
                or entry.details["delivery"]["revised"] is not receipt.revised
                or event.actor_id != session.keeper_id or event.actor_type != ActorType.KEEPER
                or event.event_type != EventType.MANUAL_ACTION or not event.is_authoritative or event.hallucination_flag
                or event.visibility_scope != VisibilityScope.KP_ONLY or event.visible_to
                or event.text != RECEIPT_TEXT or event.structured_payload != {"control_type": DELIVERY}):
            raise ValueError("附页交付与主持人私档不符。")
        page = pages[receipt.clue_id]
        validate_reading_receipt(receipt, page.reading, progress)
        revised = False
        number = None
        if page.revised_from:
            if not now or event.event_id not in times:
                raise ValueError("分时附页缺少交付时刻。")
            if page.observation_scene:
                number = _observation_number(page, times[event.event_id] - origin)
                revised = number > 1
            else:
                clock = session.canonical_state.world_time_state
                elapsed = clock.elapsed_minutes_total + times[event.event_id] - absolute_minute(now)
                revised = elapsed >= page.revised_from.elapsed_at(clock)
        if (revised != receipt.revised or number != receipt.observation
                or (not page.revised_from and event.recorded_world_time is not None)):
            raise ValueError("附页版本与交付时刻不符。")
        if number and (stamp := event.recorded_world_time):
            when = format_world_time(game_day=stamp.game_day, minute_of_day=stamp.minute_of_day,
                                     calendar_date=stamp.calendar_date)
            by_delivery[event.event_id] = Observation(when, page.edition_text(number))
        for reader in receipt.readers:
            key = (receipt.clue_id, reader)
            previous = deliveries.get(key)
            if reader not in actors or (previous and (not number or number <= (previous.observation or 0))):
                raise ValueError("附页收件人无效或重复交付。")
            deliveries[key] = receipt
            if number:
                observations.setdefault(key, []).append(by_delivery[event.event_id])
    return _History(deliveries, progress, pairings, observations,
                    absolute_minute(now) - origin if now and dynamic else None, by_delivery)


ObservationTexts = dict[tuple[str, str, str], str]


def observation_receipts(session: SessionState) -> dict[str, ObservationTexts]:
    """For replaying private exchanges in audit order, never a player's current inventory."""
    by_delivery = _history(session).by_delivery
    return {
        event.event_id: {(actor, receipt.clue_id, item.when): item.text for actor in receipt.readers}
        for event in session.timeline
        if (receipt := event.handout_delivery) and (item := by_delivery.get(event.event_id))
    }


def delivered_pages(session: SessionState) -> dict[tuple[str, str], HandoutDelivery]:
    return _history(session).deliveries


def known_clue_ids(session: SessionState, actor_id: str) -> set[str]:
    return {clue.clue_id for clue in session.scenario.clues
            if clue.status not in {ClueProgressState.UNDISCOVERED, ClueProgressState.PARTIALLY_UNDERSTOOD}
            and is_clue_known_to_investigator(clue, actor_id=actor_id)}


def known_handout_ids(session: SessionState, actor_id: str) -> set[str]:
    return known_clue_ids(session, actor_id).intersection(authored_clue_handouts(session.scenario))


def investigator_originals(session: SessionState, actor_id: str) -> dict[str, str]:
    """Only complete original handouts, never the separately delivered inserts."""
    known = known_clue_ids(session, actor_id)
    missing = missing_copies(session)
    return {key: text for key, text in authored_clue_handouts(session.scenario).items()
            if key in known and (actor_id, key) not in missing}


def _requires(session: SessionState, page: HandoutInsert) -> str | None:
    return f"{session.scenario.scenario_id}.clue.{page.requires_clue}" if page.requires_clue else None


@dataclass(frozen=True)
class PageOffer:
    title: str
    page: HandoutInsert
    requirement: str | None
    revised: bool | None
    recipients: tuple[str, ...]
    blockers: dict[str, str]
    reading_options: dict[str, ReadingOptions]
    pairs: tuple[ReadingPair, ...]
    invitations: tuple[Invitation, ...]
    completed_pairs: tuple[ReadingPair, ...]
    observation: int | None
    prior_counts: dict[str, int]

    @property
    def edition(self) -> str:
        if self.observation:
            return f"observation-{self.observation}"
        return "revised" if self.revised else "original"

    @property
    def available_pairs(self) -> tuple[ReadingPair, ...]:
        reserved = {actor for invite in self.invitations for actor in invite.pair.actors}
        return tuple(pair for pair in self.pairs if reserved.isdisjoint(pair.actors))


def page_offers(session: SessionState, *, reader: str | None = None) -> dict[str, PageOffer]:
    pages = authored_inserts(session.scenario)
    if not pages:
        return {}
    titles = {c.clue_id: c.title for c in session.scenario.clues}
    scene = investigator_scene(session, reader) if reader else session.current_scene
    local = present_investigators_at_scene(session, scene.scene_id)
    knowledge = {p.actor_id: known_clue_ids(session, p.actor_id) for p in session.participants
                 if p.kind == ParticipantKind.HUMAN and (reader is None or p.actor_id == reader)}
    clock = session.canonical_state.world_time_state if session.canonical_state else None
    history = _history(session)
    deliveries, progress = history.deliveries, history.progress
    missing = missing_copies(session)
    offers = {}
    for key, page in pages.items():
        if key not in titles:
            continue
        extra = _requires(session, page)
        revised: bool | None = False
        observation = None
        if page.observation_scene:
            if history.case_minute is not None:
                observation = _observation_number(page, history.case_minute)
            revised = observation > 1 if observation else None
        elif page.revised_from:
            revised = (clock.elapsed_minutes_total >= page.revised_from.elapsed_at(clock)
                       if clock and clock.clock_configured else None)
        blockers: dict[str, str] = {}
        recipients: list[str] = []
        options: dict[str, ReadingOptions] = {}
        prior_counts = {}
        for actor, known in knowledge.items():
            delivered = deliveries.get((key, actor))
            if page.observation_scene:
                prior_counts[actor] = len(history.observations.get((key, actor), ()))
            if delivered and (not page.observation_scene or delivered.observation == observation):
                if page.observation_scene:
                    blockers[actor] = "本版已记录"
                    continue
                blockers[actor] = "已收新版" if delivered.revised else "已收原版"
                if proof := delivered.reading:
                    label = {"self": f"自读，技能值 {proof.score}", "study": "完成查阅", "paired": "当面共读",
                             "interpreter": f"译者编号 {proof.interpreter}", "ruling": f"另行裁定：{proof.reason}"}
                    blockers[actor] += f"（{label[proof.method]}）"
                    if proof.check_receipt_id:
                        study = progress[key, actor]
                        result = "达标" if study.check.passed else "未达标，已补查"
                        blockers[actor] += (f" · 骰点 {study.check.total} / 阈值 {study.check.threshold}"
                                            f" · {result} · 共 {study.spent} 分钟")
            elif key not in known:
                blockers[actor] = "尚未完整取得正文"
            elif extra and extra not in known:
                blockers[actor] = "缺少前置证据"
            elif (actor, key) in missing or (extra and (actor, extra) in missing):
                blockers[actor] = "原件待找回"
            elif actor not in local:
                blockers[actor] = "不在当前现场"
            elif page.observation_scene and scene.scene_id != f"{session.scenario.scenario_id}.scene.{page.observation_scene}":
                blockers[actor] = "请切换至复查地点"
            elif revised is None:
                blockers[actor] = "请先确认游戏时钟"
            elif (page.reading or page.observation_scene) and active_action_block_reason(session, actor):
                blockers[actor] = "当前无法参与解读" if page.reading else "当前无法观察"
            else:
                recipients.append(actor)
                if page.reading:
                    options[actor] = reading_options(
                        session, actor, page.reading, progress.get((key, actor), StudyProgress()),
                        include_interpreters=reader is None,
                    )
        holders = {actor for actor, known in knowledge.items() if key in known and (actor, key) not in missing
                   and (not extra or extra in known and (actor, extra) not in missing)}
        invitations = tuple(i for i in history.pairings.pending.values() if i.pair.clue_id == key
                            and (reader is None or reader in holders and reader in i.pair.actors))
        completed = tuple(p for p in history.pairings.completed if p.clue_id == key
                          and (reader is None or reader in holders and reader in p.actors))
        pairs = ()
        if reader is None and page.reading and revised is not None:
            pairs = possible_pairs(session, key, revised, page.reading.minimum, options, deliveries, holders)
        for invite in invitations:
            for actor in invite.pair.actors:
                if options.pop(actor, None):
                    recipients.remove(actor)
                    blockers[actor] = "共读确认中，改用其他方式前请先取消"
        offers[key] = PageOffer(titles[key], page, titles.get(extra) if extra else None, revised,
                                tuple(recipients), blockers, options, pairs, invitations, completed, observation, prior_counts)
    return offers


@dataclass(frozen=True)
class ReceivedPage:
    title: str
    text: str
    observations: tuple[Observation, ...]

    def as_text(self) -> str:
        body = "\n\n".join(f"【{item.when}】\n{item.text}" for item in self.observations) or self.text
        return f"附页 · {self.title}\n{body}"


def received_pages(session: SessionState, *, actor_id: str) -> dict[str, ReceivedPage]:
    pages = authored_inserts(session.scenario)
    if not pages:
        return {}
    history = _history(session)
    known = known_clue_ids(session, actor_id)
    copies = {}
    for key, page in pages.items():
        receipt = history.deliveries.get((key, actor_id))
        extra = _requires(session, page)
        if key in known and receipt and (not extra or extra in known):
            observations = tuple(history.observations.get((key, actor_id), ()))
            body = "" if observations else page.edition_text(2 if receipt.revised else 1)
            copies[key] = ReceivedPage(page.title, body, observations)
    return copies


def investigator_inserts(session: SessionState, *, actor_id: str) -> dict[str, str]:
    return {key: page.as_text() for key, page in received_pages(session, actor_id=actor_id).items()}


def investigator_clue_handouts(session: SessionState, *, actor_id: str) -> dict[str, str]:
    if actor_id not in {person.actor_id for person in session.participants}:
        return {}
    copies = investigator_originals(session, actor_id)
    for key, page in investigator_inserts(session, actor_id=actor_id).items():
        # Delivered translations and past observations are independent records.
        copies[key] = f"{copies[key]}\n\n{page}" if key in copies else page
    return copies
