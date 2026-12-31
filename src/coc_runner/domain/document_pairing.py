"""Face-to-face translation. An invitation or a reply never confers knowledge."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping

from pydantic import BaseModel, ConfigDict, Field

from coc_runner.domain.chase import ChaseStatus
from coc_runner.domain.combat import CombatStatus
from coc_runner.domain.document_reading import ReadingOptions
from coc_runner.domain.investigator_activity import active_action_block_reason
from coc_runner.domain.investigator_location import investigator_scene, present_investigators_at_scene
from coc_runner.domain.models import (
    ActorType, AuditActionType, EventType, HandoutDelivery, SessionState, SessionStatus, VisibilityScope,
)
from coc_runner.domain.scenario_authoring import HandoutInsert

PAIRING = "document_pairing"
PAIR_NOTE = "已登记共读意愿，未交付译文。"


class ReadingPair(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    clue_id: str = Field(min_length=1, max_length=160)
    scene_id: str = Field(min_length=1, max_length=160)
    revised: bool
    reader: str = Field(min_length=1, max_length=80)
    translator: str = Field(min_length=1, max_length=80)
    # None means the translator already received exactly this edition.
    score: int | None = Field(ge=1)

    @property
    def actors(self) -> tuple[str, str]:
        return self.reader, self.translator

    @property
    def recipients(self) -> tuple[str, ...]:
        return (self.reader,) if self.score is None else self.actors


@dataclass
class Invitation:
    invitation_id: str
    pair: ReadingPair
    accepted: set[str] = field(default_factory=set)

    @property
    def ready(self) -> bool:
        return self.accepted == set(self.pair.actors)

    def require_reply(self, actor: str, choice: str) -> None:
        if actor not in self.pair.actors or not isinstance(choice, str) or choice not in (
            {"withdraw"} if actor in self.accepted else {"accept", "decline"}
        ):
            raise ValueError("这次一起看的邀请已经变了，请刷新。")

    def can_accept(self, session: SessionState, actor: str, revised: bool | None) -> bool:
        return (actor in self.pair.actors and actor not in self.accepted and self.pair.revised == revised
                and pairing_allowed(session) and not active_action_block_reason(session, actor)
                and investigator_scene(session, actor).scene_id == self.pair.scene_id)


@dataclass
class PairHistory:
    pending: dict[str, Invitation] = field(default_factory=dict)
    completed: list[ReadingPair] = field(default_factory=list)


def pairing_allowed(session: SessionState) -> bool:
    return (
        session.status == SessionStatus.ACTIVE and session.active_development_phase is None
        and not (session.combat_context and session.combat_context.status == CombatStatus.ACTIVE)
        and not (session.chase_context and session.chase_context.status in {
            ChaseStatus.SETUP, ChaseStatus.ACTIVE, ChaseStatus.AWAITING_KEEPER_RESOLUTION,
        })
    )


def possible_pairs(
    session: SessionState, key: str, revised: bool, minimum: int, options: Mapping[str, ReadingOptions],
    prior: Mapping[tuple[str, str], HandoutDelivery], qualified_holders: set[str],
) -> tuple[ReadingPair, ...]:
    """Keeper only: do not publish private skills or who else knows a clue."""
    if not options or not pairing_allowed(session):
        return ()
    scene = session.current_scene.scene_id
    present = set(present_investigators_at_scene(session, scene))
    readers = [actor for actor, option in options.items()
               if not option.study.check or option.study.check.finalized]
    translators: dict[str, int | None] = {}
    for actor in readers:
        score = options[actor].score
        if score is not None and score >= minimum:
            translators[actor] = score
    for (clue_id, actor), receipt in prior.items():
        if (clue_id == key and receipt.revised == revised and actor in qualified_holders
                and actor in present and not active_action_block_reason(session, actor)):
            translators[actor] = None
    return tuple(
        ReadingPair(clue_id=key, scene_id=scene, revised=revised, reader=reader, translator=helper, score=score)
        for reader in readers for helper, score in translators.items() if reader != helper
    )


def _check_invite(
    session: SessionState, pair: ReadingPair, actors: set[str], pages: Mapping[str, HandoutInsert],
    prior: Mapping[tuple[str, str], bool],
) -> None:
    page = pages.get(pair.clue_id)
    if (not page or not page.reading or pair.reader == pair.translator or not actors.issuperset(pair.actors)
            or pair.scene_id not in {s.scene_id for s in session.scenario.scenes}
            or (pair.clue_id, pair.reader) in prior or (pair.revised and not page.revised_from)):
        raise ValueError("共读邀请与团员、原件或地点不符。")
    previous = prior.get((pair.clue_id, pair.translator))
    if pair.score is None:
        if previous != pair.revised:
            raise ValueError("共读译者没有取得对应版本。")
    elif previous is not None or pair.score < page.reading.minimum:
        raise ValueError("一起读的人不会这门语言。")


def pairing_history(
    session: SessionState, pages: Mapping[str, HandoutInsert], actors: set[str],
) -> PairHistory:
    """Replay only this timeline branch; rollback retains the abandoned branch's audit entries."""
    records = [a for a in session.audit_log if a.action == AuditActionType.DOCUMENT_PAIRING]
    events = [e for e in session.timeline if e.structured_payload.get("control_type") == PAIRING or e.handout_delivery]
    history = PairHistory()
    if not records and not events:
        return history
    ids = {event.event_id for event in events}
    if any(not isinstance(a.details.get("event_id"), str) for a in records):
        raise ValueError("共读凭据缺少事件编号。")
    if any(a.action == AuditActionType.ROLLBACK for a in session.audit_log):
        records = [a for a in records if a.details["event_id"] in ids]
    if len(ids) != len(events) or [a.details["event_id"] for a in records] != [
        e.event_id for e in events if not e.handout_delivery
    ]:
        raise ValueError("共读凭据缺失或重复。")
    pending = history.pending
    prior: dict[tuple[str, str], bool] = {}
    entries = iter(records)
    for event in events:
        if receipt := event.handout_delivery:
            if receipt.reading and receipt.reading.method == "paired":
                invite = pending.pop(receipt.reading.invitation_id or "", None)
                if (not invite or not invite.ready or receipt.readers != invite.pair.recipients
                        or receipt.clue_id != invite.pair.clue_id or receipt.revised != invite.pair.revised):
                    raise ValueError("共同解读缺少双方确认，或交付对象、版本与邀请不符。")
                history.completed.append(invite.pair)
            if any(i.pair.clue_id == receipt.clue_id and set(i.pair.actors).intersection(receipt.readers)
                   for i in pending.values()):
                raise ValueError("还有一份一起读的邀请没处理完。")
            for actor in receipt.readers:
                prior[receipt.clue_id, actor] = receipt.revised
            continue
        entry = next(entries)
        data = event.structured_payload
        action = data.get("choice")
        actor = event.actor_id
        keeper = action in ("invite", "cancel")
        if (event.visibility_scope != VisibilityScope.KP_ONLY or event.visible_to or event.is_authoritative
                or event.event_type != EventType.MANUAL_ACTION or event.hallucination_flag or event.text != PAIR_NOTE
                or event.actor_type != (ActorType.KEEPER if keeper else ActorType.INVESTIGATOR)
                or (actor != session.keeper_id if keeper else actor not in actors)
                or actor != entry.actor_id or entry.created_at != event.created_at
                or entry.details != {"event_id": event.event_id, "pairing": data}):
            raise ValueError("共读确认与私档不符。")
        if action == "invite":
            pair = ReadingPair.model_validate(data.get("pair"))
            _check_invite(session, pair, actors, pages, prior)
            if (entry.subject_id != event.event_id or set(data) != {"control_type", "choice", "pair"}
                    or any(i.pair.clue_id == pair.clue_id and set(pair.actors).intersection(i.pair.actors)
                           for i in pending.values())):
                raise ValueError("共读邀请重复或对象不符。")
            pending[event.event_id] = Invitation(event.event_id, pair)
        else:
            invite = pending.get(entry.subject_id or "")
            if not invite or data != {"control_type": PAIRING, "choice": action, "invitation_id": entry.subject_id}:
                raise ValueError("找不到可回应的共读邀请。")
            if not keeper:
                invite.require_reply(actor, action)
            if action == "accept":
                invite.accepted.add(actor)
            else:
                del pending[invite.invitation_id]
    return history
