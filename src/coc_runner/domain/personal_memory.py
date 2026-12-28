"""Optional, player-authored recollections scoped to one seat in one case."""
from __future__ import annotations

from hashlib import sha256
from typing import Annotated, Literal, Self, TYPE_CHECKING
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator

if TYPE_CHECKING:
    from coc_runner.domain.models import SessionState


MEMORY_RECALL = "keeper_personal_recall"
MemoryId = Annotated[str, Field(strict=True, pattern=r"^memory-[0-9a-f]{32}$")]


class PersonalMemory(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True, strict=True)

    invitation: MemoryId
    revision: MemoryId
    question: str = Field(min_length=1, max_length=240)
    status: Literal["asked", "offered", "declined", "recalled"]
    subject: str = Field(default="", max_length=60)
    detail: str = Field(default="", max_length=240)
    event_id: str | None = Field(default=None, pattern=r"^event-[a-f0-9]{32}$")
    # Omit unbound invitations so their existing signed-off wording still verifies on load.
    recall_plan_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,159}$",
                                       exclude_if=lambda v: v is None)

    @model_validator(mode="after")
    def consistent(self) -> Self:
        shared = self.status in {"offered", "recalled"}
        if shared != bool(self.subject) or shared != bool(self.detail):
            raise ValueError("请同时填写回忆对象和一件小事。")
        if (self.status == "recalled") != bool(self.event_id):
            raise ValueError("回忆与交付状态不符。")
        return self

    @classmethod
    def ask(cls, question: str, *, recall_plan_id: str | None = None) -> Self:
        identity = f"memory-{uuid4().hex}"
        return cls(invitation=identity, revision=identity, question=question, status="asked",
                   recall_plan_id=recall_plan_id)

    def original(self) -> Self:
        return type(self)(invitation=self.invitation, revision=self.invitation, question=self.question,
                          status="asked", recall_plan_id=self.recall_plan_id)

    def respond(self, *, decline: bool, subject: str = "", detail: str = "") -> Self:
        if self.status == "recalled" or (decline and self.status == "declined"):
            raise ValueError("这段回忆已经处理，请刷新核对。")
        return type(self)(invitation=self.invitation, revision=f"memory-{uuid4().hex}", question=self.question,
                          recall_plan_id=self.recall_plan_id,
                          status="declined" if decline else "offered", subject=subject, detail=detail)

    def can_recall_at(self, plan_id: str | None) -> bool:
        return self.status == "offered" and (self.recall_plan_id is None or self.recall_plan_id == plan_id)

    def recall(self, event_id: str) -> Self:
        if self.status != "offered":
            raise ValueError("没有获得本人同意的可用回忆。")
        return type(self)(**(self.model_dump() | {"status": "recalled", "event_id": event_id}))

    def evidence(self) -> dict[str, str]:
        # Bind the exact wording to this revision without duplicating it in audit summaries.
        return {"status": self.status, "revision": self.revision,
                "digest": sha256(self.model_dump_json().encode()).hexdigest()}


def memory_window_open(session: SessionState, actor: str, plan_id: str) -> bool:
    """The invitation may precede clock setup, but not this seat's delivery or a skip."""
    if not any(p.plan_id == plan_id and p.memory_question for p in session.scenario.timed_plot):
        return False
    return not session.timed_plot or any(
        p.plan_id == plan_id and p.status == "pending" and actor not in p.personal_receipts
        for p in session.timed_plot
    )


def reset_stale_offers(current: SessionState, restored: SessionState) -> None:
    # Rolling back play must not revive an offer that was replaced, withdrawn or already used.
    for actor, memory in restored.personal_memories.items():
        if memory.status == "offered" and current.personal_memories.get(actor) != memory:
            restored.personal_memories[actor] = memory.original()


def validate_personal_memories(session: SessionState) -> None:
    from coc_runner.domain.models import ActorType, AuditActionType, EventType, ParticipantKind, VisibilityScope
    from coc_runner.domain.timed_plot import TIMED_PLOT_PRIVATE_NARRATION

    records = session.personal_memories
    if not records:
        return
    humans = {p.actor_id for p in session.participants if p.kind == ParticipantKind.HUMAN}
    if not records.keys() <= humans:
        raise ValueError("私人回忆与本场接收人不符。")
    events = {e.event_id: e for e in session.timeline}
    for actor, memory in records.items():
        if memory.recall_plan_id and not any(
            p.plan_id == memory.recall_plan_id and p.memory_question for p in session.scenario.timed_plot
        ):
            raise ValueError("私人回忆找不到指定的回收事件。")
        receipts = [a for a in session.audit_log if a.action == AuditActionType.PERSONAL_MEMORY and a.subject_id == actor]
        evidence = memory.evidence()
        receipt = next((a for a in reversed(receipts) if a.details == evidence), None)
        writer = session.keeper_id if memory.status in {"asked", "recalled"} else actor
        prompt = memory.original().evidence()
        if (not receipt or receipt.actor_id != writer
                or not any(a.actor_id == session.keeper_id and a.details == prompt for a in receipts)
                or (memory.status == "offered" and receipt != receipts[-1])):
            raise ValueError("私人回忆与本人或守秘人的确认记录不符。")
        if not memory.event_id:
            continue
        offered = memory.model_copy(update={"status": "offered", "event_id": None}).evidence()
        if not any(a.actor_id == actor and a.details == offered for a in receipts):
            raise ValueError("回忆缺少本人同意的原文。")
        event = events.get(memory.event_id)
        if (not event or event.actor_type != ActorType.KEEPER or event.actor_id != session.keeper_id
                or event.event_type != EventType.MANUAL_ACTION or not event.is_authoritative
                or event.visibility_scope != VisibilityScope.INVESTIGATOR_PRIVATE or event.visible_to != [actor]
                or event.created_at != receipt.created_at):
            raise ValueError("回忆必须只交付给原调查员。")
        kind = event.structured_payload.get("type")
        if kind == TIMED_PLOT_PRIVATE_NARRATION:
            if not any(p.personal_receipts.get(actor) == memory.event_id
                       and (memory.recall_plan_id is None or p.plan_id == memory.recall_plan_id)
                       for p in session.timed_plot):
                raise ValueError("私人回忆缺少对应的个人事件。")
        elif kind != MEMORY_RECALL or memory.recall_plan_id:
            raise ValueError("回忆对应的事件不正确。")
