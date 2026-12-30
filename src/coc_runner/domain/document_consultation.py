"""Player-authored questions about a fragment, never a grant of the underlying clue."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from typing import TYPE_CHECKING, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from coc_runner.domain.notebook_communication import SharedNotebookExcerpt
from coc_runner.domain.field_visit import field_history

if TYPE_CHECKING:
    from coc_runner.domain.models import SessionState
    from coc_runner.domain.scenario_handouts import ObservationTexts
    from coc_runner.domain.scenario_handouts import ReceivedPage

MAX_STEPS = 512


def _fragment(quote: str, original: str) -> bool:
    return (bool(quote.strip()) and quote == quote.strip()
            and quote in original and quote != original.strip() and len(quote.splitlines()) == 1)


class Counterquote(BaseModel):
    """The reply can cite a personal visit to the same exhibit, not a different clue."""
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    observed_at: str = Field(min_length=1, max_length=40)
    quote: str = Field(min_length=1, max_length=120)


class OriginalQuote(BaseModel):
    """The source key is private. Neither participant learns the other's document identity."""
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    clue_id: str = Field(min_length=1, max_length=160)
    quote: str = Field(min_length=1, max_length=120)

    def matches(self, originals: dict[str, str]) -> bool:
        return _fragment(self.quote, originals.get(self.clue_id, ""))


class Passage(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    clue_id: str = Field(min_length=1, max_length=160)
    target: str = Field(min_length=1, max_length=80)
    quote: str = Field(min_length=1, max_length=120)
    observed_at: str = Field(default="", max_length=40, exclude_if=lambda v: not v)

    def matches(self, original: str) -> bool:
        return _fragment(self.quote, original)


class ConsultationStep(BaseModel):
    """Private record, not part of the player-facing timeline or model context."""
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    step_id: str = Field(default_factory=lambda: f"excerpt-{uuid4().hex}", pattern=r"^excerpt-[0-9a-f]{32}$")
    thread: str = Field(default="", pattern=r"^(excerpt-[0-9a-f]{32})?$")
    actor: str = Field(min_length=1, max_length=80)
    choice: Literal["ask", "show", "reject", "withdraw", "reply", "decline", "retract", "relay", "return"]
    passage: Passage | None = None
    message: str = Field(default="", max_length=200)
    counterquote: Counterquote | OriginalQuote | None = Field(default=None, exclude_if=lambda v: v is None)

    @field_validator("message")
    @classmethod
    def clean_message(cls, value: str) -> str:
        if any(not ch.isprintable() and not ch.isspace() for ch in value):
            raise ValueError("请使用可读文字。")
        return value.strip()

    @model_validator(mode="after")
    def check_shape(self) -> ConsultationStep:
        asking = self.choice == "ask"
        if (bool(self.thread) == asking or (self.passage is not None) != asking
                or (self.counterquote is not None and self.choice != "reply")
                or bool(self.message) != (self.choice in {"ask", "reply"})):
            raise ValueError("请核对本次摘句求助的文字和收件人。")
        return self

    def evidence(self, receipt: SharedNotebookExcerpt | None) -> dict[str, str]:
        digest = sha256(self.model_dump_json().encode())
        if receipt:
            digest.update(receipt.model_dump_json().encode())
        return {"step_id": self.step_id, "choice": self.choice, "fingerprint": digest.hexdigest()}


@dataclass
class Consultation:
    identity: str
    asker: str
    passage: Passage
    question: str
    status: Literal["pending", "open", "answering", "answered", "declined", "withdrawn", "rejected"] = "pending"
    reply: str = ""
    returned_reply: str = ""
    counterquote: Counterquote | OriginalQuote | None = None

    @property
    def audience(self) -> tuple[str, str]:
        return self.asker, self.passage.target

    def choices(self, actor: str, keeper: str) -> tuple[str, ...]:
        if self.status == "pending":
            if actor == keeper:
                return ("show", "reject")
            if actor == self.asker:
                return ("withdraw",)
        if self.status == "open" and actor == self.passage.target:
            return ("reply", "decline")
        if self.status == "answering":
            if actor == keeper:
                return ("relay", "return")
            if actor == self.passage.target:
                return ("retract",)
        return ()

    def advance(self, step: ConsultationStep, keeper: str) -> None:
        if step.choice not in self.choices(step.actor, keeper):
            raise ValueError("没有可处理的摘句求助，请刷新后核对。")
        if step.choice == "return":
            self.returned_reply = self.reply
        elif step.choice in {"reply", "decline"}:
            self.returned_reply = ""
        if step.choice in {"reply", "retract", "return"}:
            self.reply = step.message
            self.counterquote = step.counterquote
        self.status = {
            "show": "open", "reject": "rejected", "withdraw": "withdrawn",
            "reply": "answering", "decline": "declined", "retract": "open",
            "relay": "answered", "return": "open",
        }[step.choice]

    def receipt(
        self, session: SessionState, step: ConsultationStep, when: datetime,
    ) -> SharedNotebookExcerpt:
        asking = step.choice == "show"
        author = self.asker if asking else self.passage.target
        name = next(p.display_name for p in session.participants if p.actor_id == author)
        title = "摘句求助" if asking else "队友答复"
        text = f"原文摘句：{self.passage.quote}\n提问：{self.question}"
        if self.passage.observed_at:
            title = "现场核对" if asking else "现场答复"
            text = f"提问人所见 · {self.passage.observed_at}\n{self.passage.quote}"
            if asking:
                text += f"\n提问：{self.question}"
            elif isinstance(self.counterquote, Counterquote):
                title = "双方现场对照"
                text += f"\n答复人所见 · {self.counterquote.observed_at}\n{self.counterquote.quote}"
        elif not asking and isinstance(self.counterquote, OriginalQuote):
            # Both players already have the question. Keep this receipt under 600 characters.
            title = "双方原件对照"
            text = f"提问人摘句：{self.passage.quote}\n答复人摘句：{self.counterquote.quote}"
        if not asking:
            text += f"\n答复：{self.reply}"
        return SharedNotebookExcerpt(
            share_id=step.step_id, source_session_id=session.session_id, source_actor_id=author,
            source_actor_name=name, operator_id=session.keeper_id, approved_at=when,
            language_preference=session.language_preference.value, title=title, text=text,
        )


def advance_consultation(
    threads: dict[str, Consultation], step: ConsultationStep, keeper: str, humans: set[str], originals: dict[str, str],
    observations: ObservationTexts,
) -> Consultation:
    if passage := step.passage:
        original = (observations.get((step.actor, passage.clue_id, passage.observed_at), "")
                    if passage.observed_at else originals.get(passage.clue_id, ""))
        if (step.actor == passage.target or not {step.actor, passage.target} <= humans
                or not passage.matches(original)):
            raise ValueError("请指定一名队友，并只摘录本人原件或所选现场记录中的一段原话。")
        if any(t.asker == step.actor and t.passage == passage and t.status in {"pending", "open", "answering"}
               for t in threads.values()):
            raise ValueError("这段话已向该队友求助，请先等候答复或撤回申请。")
        thread = Consultation(step.step_id, step.actor, passage, step.message)
        threads[step.step_id] = thread
        return thread
    if thread := threads.get(step.thread):
        other = step.counterquote
        if isinstance(other, OriginalQuote):
            if thread.passage.observed_at or not other.matches(originals):
                raise ValueError("请用自己的资料原件回答摘句问题，只摘录一段连续原文。")
        elif other:
            source = observations.get((step.actor, thread.passage.clue_id, other.observed_at), "")
            if not thread.passage.observed_at or not _fragment(other.quote, source):
                raise ValueError("只能对照同一份资料中本人所见的一段原话。")
        thread.advance(step, keeper)
        return thread
    raise ValueError("没有可处理的摘句求助，请刷新后核对。")


def consultation_history(session: SessionState) -> dict[str, Consultation]:
    from coc_runner.domain.models import AuditActionType, ParticipantKind
    from coc_runner.domain.scenario_handouts import DELIVERY, authored_clue_handouts, observation_receipts

    threads: dict[str, Consultation] = {}
    delivered = {(actor, item.share_id): item for actor, items in session.notebook_communications.items()
                 for item in items if item.share_id.startswith("excerpt-") and item.source_session_id == session.session_id}
    records = [a for a in session.audit_log if a.action == AuditActionType.DOCUMENT_CONSULTATION]
    steps = session.document_consultations
    if not steps and not records and not delivered:
        return threads
    ids = {step.step_id for step in steps}
    if any(a.action == AuditActionType.ROLLBACK for a in session.audit_log):
        if any(not isinstance(a.details.get("step_id"), str) for a in records):
            raise ValueError("摘句求助缺少审核编号。")
        records = [a for a in records if a.details.get("step_id") in ids]
    if len(ids) != len(steps) or len(records) != len(steps):
        raise ValueError("摘句求助记录缺失或重复。")
    originals = authored_clue_handouts(session.scenario)
    humans = {p.actor_id for p in session.participants if p.kind == ParticipantKind.HUMAN}
    # Only receipts already issued at the time of the question/reply count, even after rollback.
    observations: ObservationTexts = {}
    evidence = observation_receipts(session) if any(
        isinstance(s.counterquote, Counterquote) or (s.passage and s.passage.observed_at) for s in steps
    ) else {}
    for visit in field_history(session):
        if visit.observed_at and (reply := visit.response):
            evidence[reply.step_id] = {(reply.owner, reply.clue_id, visit.observed_at): reply.text}
    for sighting in session.sightings:
        evidence[sighting.receipt] = {
            (actor, sighting.scene_id, sighting.observed_at): sighting.description for actor in sighting.witnesses
        }
    audit = iter(session.audit_log)
    for step, record in zip(steps, records, strict=True):
        if record.actor_id != step.actor or record.subject_id != (step.thread or step.step_id):
            raise ValueError("摘句求助与审核记录不符。")
        if evidence:
            for event in audit:
                if event is record:
                    break
                if event.details.get("control_type") == DELIVERY:
                    observations.update(evidence.get(event.details["event_id"], {}))
                elif event.action in {AuditActionType.FIELD_VISIT, AuditActionType.SCENE_SIGHTING}:
                    observations.update(evidence.get(event.subject_id, {}))
        thread = advance_consultation(threads, step, session.keeper_id, humans, originals, observations)
        receipt = None
        if step.choice in {"show", "relay"}:
            # A new card can rename the author. The audit fingerprint binds the original name and language.
            receipt = delivered.pop((thread.asker, step.step_id), None)
            other = delivered.pop((thread.passage.target, step.step_id), None)
            if not receipt or receipt != other or receipt != thread.receipt(session, step, record.created_at).model_copy(
                update={"source_actor_name": receipt.source_actor_name, "language_preference": receipt.language_preference}
            ):
                raise ValueError("摘句交付与双方收到的记录不一致。")
        if record.details != step.evidence(receipt):
            raise ValueError("摘句求助与审核记录不符。")
    if delivered:
        raise ValueError("摘句交付未经确认或超出范围。")
    return threads


def consultation_targets(session: SessionState, actor: str) -> dict[str, str]:
    """Use only public presence. Do not advertise other players' skills, health or holdings."""
    from coc_runner.domain.document_pairing import pairing_allowed
    from coc_runner.domain.investigator_activity import active_action_block_reason
    from coc_runner.domain.investigator_location import investigator_scene, present_investigators_at_scene
    from coc_runner.domain.models import ParticipantKind

    if not pairing_allowed(session) or active_action_block_reason(session, actor):
        return {}
    present = present_investigators_at_scene(session, investigator_scene(session, actor).scene_id)
    if actor not in present:
        return {}
    return {p.actor_id: p.display_name for p in session.participants
            if p.actor_id != actor and p.actor_id in present and p.kind == ParticipantKind.HUMAN}


@dataclass(frozen=True)
class ComparisonSource:
    thread: str
    reader: str
    peer: str
    source_id: str
    source_kind: Literal["scene", "clue"]


def comparison_sources(session: SessionState, actor: str) -> dict[str, ComparisonSource]:
    """Bind final receipts to this reader's own source, never infer a source from words."""
    if not session.document_consultations:
        return {}
    threads = consultation_history(session)
    sites = {s.scene_id for s in session.sightings if actor in s.witnesses}
    result = {}
    for step in session.document_consultations:
        if step.choice != "relay":
            continue
        thread = threads[step.thread]
        if actor not in thread.audience or not thread.counterquote:
            continue
        asker, respondent = thread.audience
        key = thread.passage.clue_id
        if actor == respondent and isinstance(thread.counterquote, OriginalQuote):
            key = thread.counterquote.clue_id
        result[step.step_id] = ComparisonSource(
            step.thread, actor, respondent if actor == asker else asker, key,
            "scene" if thread.passage.observed_at and key in sites else "clue",
        )
    return result


def unseen_consultation_steps(session: SessionState, actor: str) -> int:
    """Count effect-free updates outside this seat's view, including drafts pending review."""
    unseen = 0
    participants: dict[str, tuple[str, str]] = {}
    for step in session.document_consultations:
        if step.passage:
            participants[step.step_id] = (step.actor, step.passage.target)
        asker, respondent = participants[step.thread or step.step_id]
        if step.choice in {"ask", "withdraw", "reject"}:
            unseen += actor != asker
        elif step.choice in {"reply", "retract", "return"}:
            unseen += actor != respondent
        else:
            unseen += actor not in (asker, respondent)
    return unseen


def observation_sources(session: SessionState, actor: str) -> dict[str, ReceivedPage]:
    """Only personal findings, not the method, coach's hint or unfinished attempts."""
    from coc_runner.domain.scenario_handouts import Observation, ReceivedPage, known_clue_ids, received_pages

    pages = {key: page for key, page in received_pages(session, actor_id=actor).items() if page.observations}
    if session.field_visits:
        known = known_clue_ids(session, actor)
        seen: dict[str, list[Observation]] = {}
        for visit in field_history(session):
            if (visit.observed_at and (reply := visit.response) and reply.owner == actor and reply.clue_id in known):
                seen.setdefault(reply.clue_id, []).append(Observation(visit.observed_at, reply.text))
        for clue in session.scenario.clues:
            if items := seen.get(clue.clue_id):
                pages[clue.clue_id] = ReceivedPage(clue.title, "", tuple(items))
    if session.sightings:
        by_scene: dict[str, list[Observation]] = {}
        for entry in session.sightings:
            if actor in entry.witnesses:
                by_scene.setdefault(entry.scene_id, []).append(Observation(entry.observed_at, entry.description))
        for scene in session.scenario.scenes:
            if entries := by_scene.get(scene.scene_id):
                pages[scene.scene_id] = ReceivedPage(scene.title, "", tuple(entries))
    return pages


def personal_observations(session: SessionState, actor: str) -> ObservationTexts:

    return {(actor, key, observation.when): observation.text
            for key, page in observation_sources(session, actor).items()
            for observation in page.observations}


def may_pass(session: SessionState, thread: Consultation) -> bool:
    from coc_runner.domain.scenario_handouts import investigator_originals

    asker, target = thread.audience
    if target not in consultation_targets(session, asker) or asker not in consultation_targets(session, target):
        return False
    key = thread.passage.clue_id
    if thread.status == "pending" and thread.passage.observed_at:
        source = personal_observations(session, asker).get((asker, key, thread.passage.observed_at), "")
        return thread.passage.matches(source)
    if thread.status == "answering" and (reply := thread.counterquote):
        if isinstance(reply, OriginalQuote):
            return reply.matches(investigator_originals(session, target))
        source = personal_observations(session, target).get((target, key, reply.observed_at), "")
        return _fragment(reply.quote, source)
    # Once shown, the other player may discuss what they saw even if the original is no longer held.
    return thread.status != "pending" or thread.passage.matches(
        investigator_originals(session, asker).get(thread.passage.clue_id, "")
    )
