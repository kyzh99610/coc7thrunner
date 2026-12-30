from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, Mapping

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from coc_runner.compat import StrEnum
from coc_runner.domain.canonical_state import CanonicalVisibilityScope, NpcRuntimeState


ReportDelivery = Literal["in_person", "remote", "rendezvous"]
RecordedDelivery = ReportDelivery | Literal["visit"]
PledgeOutcome = Literal["fulfilled", "broken", "closed"]
PLEDGE_LABELS = {"open": "待赴约", "fulfilled": "已兑现", "broken": "失约", "closed": "已解除"}


class NpcConversationKind(StrEnum):
    STATEMENT = "statement"
    PROMISE = "promise"


class NpcConversationStatus(StrEnum):
    OPEN = "open"
    CORROBORATED = "corroborated"
    DISPUTED = "disputed"
    FULFILLED = "fulfilled"
    BROKEN = "broken"
    CLOSED = "closed"


KIND_LABELS = {NpcConversationKind.STATEMENT: "证言", NpcConversationKind.PROMISE: "约定"}
STATUS_LABELS = {
    NpcConversationStatus.OPEN: "待追问 / 核验",
    NpcConversationStatus.CORROBORATED: "已有佐证",
    NpcConversationStatus.DISPUTED: "存在矛盾",
    NpcConversationStatus.FULFILLED: "约定已履行",
    NpcConversationStatus.BROKEN: "未能守约",
    NpcConversationStatus.CLOSED: "Keeper 已结束跟进",
}


def conversation_text(value: str) -> str:
    normalized = " ".join(value.split())
    if not normalized:
        raise ValueError("对话记录不能留空。")
    return normalized


def allowed_conversation_statuses(kind: NpcConversationKind) -> tuple[NpcConversationStatus, ...]:
    outcomes = (
        (NpcConversationStatus.CORROBORATED, NpcConversationStatus.DISPUTED)
        if kind == NpcConversationKind.STATEMENT
        else (NpcConversationStatus.FULFILLED,)
    )
    return (NpcConversationStatus.OPEN, *outcomes, NpcConversationStatus.CLOSED)


def npc_conversation_witnesses(
    runtime: NpcRuntimeState, *, current_scene_id: str, scene_witness_ids: list[str]
) -> list[str]:
    if not runtime.present_in_scene or runtime.active_scene_id not in {None, current_scene_id}:
        raise ValueError("NPC 不在当前场景，不能登记为调查员亲耳听见的对话。")
    witnesses = [
        actor_id for actor_id in scene_witness_ids
        if runtime.known_to_investigators and (
            runtime.visibility_scope == CanonicalVisibilityScope.PUBLIC
            or runtime.visibility_scope == CanonicalVisibilityScope.SHARED_SUBSET
            and actor_id in runtime.visible_to
        )
    ]
    if not witnesses:
        raise ValueError("当前场景没有已认识此 NPC 的调查员；请先单独介绍 NPC。")
    return witnesses


class NpcConversationFollowUp(BaseModel):
    session_id: str = Field(min_length=1, max_length=80)
    operator_id: str = Field(min_length=1, max_length=80)
    status: NpcConversationStatus
    note: str = Field(min_length=1, max_length=600)
    created_at: datetime

    _normalize_note = field_validator("note")(conversation_text)


class RecognitionBeat(BaseModel):
    """A change in personal recognition, not a change in who witnessed the original words."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    kind: Literal["forgot_you", "unfamiliar", "recognized"]
    memory_id: str = Field(min_length=1, max_length=80)


class NpcEncounter(BaseModel):
    """One person's observable reaction to another, not proof of identity or motive."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    peer_id: str = Field(min_length=1, max_length=120)
    peer_name: str = Field(min_length=1, max_length=80)
    manner: Literal["familiar", "stranger"]


class VisibleNpcConversation(BaseModel):
    record_id: str
    npc_id: str
    npc_name: str
    kind: NpcConversationKind
    text: str
    source_session_id: str
    status: NpcConversationStatus
    follow_up_notes: list[str] = Field(default_factory=list)
    created_at: datetime
    relayed_by: str | None = Field(default=None, exclude_if=lambda value: value is None)
    addressed_to_you: bool = Field(default=False, strict=True, exclude_if=lambda value: not value)
    recognition: RecognitionBeat | None = Field(default=None, exclude_if=lambda v: v is None)
    encounter: NpcEncounter | None = Field(default=None, exclude_if=lambda v: v is None)
    pledged_words: str | None = Field(default=None, exclude_if=lambda v: v is None)
    pledge_outcome: PledgeOutcome | None = Field(default=None, exclude_if=lambda v: v is None)
    report_delivery: RecordedDelivery | None = Field(default=None, exclude_if=lambda value: value is None)
    reply_to_record_id: str | None = Field(default=None, exclude_if=lambda value: value is None)


class CommonNpcConversation(BaseModel):
    record_id: str
    npc_name: str
    kind: NpcConversationKind
    text: str
    status: NpcConversationStatus | None
    follow_up_notes: list[str]
    reply_to_record_id: str | None = None


class NpcConversationShare(BaseModel):
    share_id: str = Field(min_length=1, max_length=80)
    session_id: str = Field(min_length=1, max_length=80)
    source_actor_id: str = Field(min_length=1, max_length=80)
    source_actor_name: str = Field(min_length=1, max_length=80)
    target_actor_ids: list[str] = Field(min_length=1, max_length=8)
    snapshot: VisibleNpcConversation
    knowledge_time: datetime
    created_at: datetime
    decision: str = Field(default="pending", pattern="^(pending|approved|rejected)$")
    decided_at: datetime | None = None
    operator_id: str | None = None

    @model_validator(mode="after")
    def validate_share(self) -> "NpcConversationShare":
        if (len(set(self.target_actor_ids)) != len(self.target_actor_ids)
                or self.source_actor_id in self.target_actor_ids
                or any(not actor.strip() for actor in self.target_actor_ids)):
            raise ValueError("转述对象必须是其他唯一的调查员。")
        if (self.decision == "pending") != (self.decided_at is None and self.operator_id is None):
            raise ValueError("转述决定必须由 Keeper 留下完整确认记录。")
        if self.decision != "pending" and (self.decided_at is None or not self.operator_id):
            raise ValueError("转述决定缺少 Keeper 或确认时间。")
        times = [self.knowledge_time, self.created_at, *([self.decided_at] if self.decided_at else [])]
        if any(time.tzinfo is None or time.utcoffset() is None for time in times) or times != sorted(times):
            raise ValueError("转述时间必须含时区，且不能早于已知记录。")
        return self


class NpcConversationRecord(BaseModel):
    record_id: str = Field(min_length=1, max_length=80)
    npc_id: str = Field(min_length=1, max_length=120)
    npc_name: str = Field(min_length=1, max_length=80)
    kind: NpcConversationKind
    text: str = Field(min_length=1, max_length=600)
    source_session_id: str = Field(min_length=1, max_length=80)
    source_scene_id: str = Field(min_length=1, max_length=120)
    source_event_id: str = Field(min_length=1, max_length=80)
    private_address: bool = Field(default=False, strict=True, exclude_if=lambda value: not value)
    recognition: RecognitionBeat | None = Field(default=None, exclude_if=lambda v: v is None)
    encounter: NpcEncounter | None = Field(default=None, exclude_if=lambda v: v is None)
    pledged_words: str | None = Field(default=None, min_length=1, max_length=1200, exclude_if=lambda v: v is None)
    pledged_by: str | None = Field(default=None, min_length=1, max_length=80, exclude_if=lambda v: v is None)
    pledge_outcome: PledgeOutcome | None = Field(default=None, exclude_if=lambda v: v is None)
    approach_plan_id: str | None = Field(default=None, min_length=1, max_length=160, exclude_if=lambda v: v is None)
    report_delivery: RecordedDelivery | None = Field(default=None, exclude_if=lambda value: value is None)
    # Private Keeper linkage. Never copy the assignment into testimony or its shared snapshots.
    briefed_clue_id: str | None = Field(
        default=None, min_length=1, max_length=120, exclude_if=lambda value: value is None,
    )
    additional_briefed_clue_ids: list[str] = Field(
        default_factory=list, max_length=3, exclude_if=lambda value: not value,
    )

    @property
    def briefed_clue_ids(self) -> tuple[str, ...]:
        return (self.briefed_clue_id, *self.additional_briefed_clue_ids) if self.briefed_clue_id else ()

    investigation_plan_id: str | None = Field(
        default=None, min_length=1, max_length=160, exclude_if=lambda value: value is None,
    )
    reply_to_record_id: str | None = Field(
        default=None, min_length=1, max_length=80, exclude_if=lambda value: value is None
    )
    heard_by_actor_ids: list[str] = Field(default_factory=list, max_length=8)
    status: NpcConversationStatus = NpcConversationStatus.OPEN
    follow_ups: list[NpcConversationFollowUp] = Field(default_factory=list, max_length=128)
    shares: list[NpcConversationShare] = Field(
        default_factory=list, max_length=128, exclude_if=lambda value: not value
    )
    created_at: datetime

    _normalize_text = field_validator("text", "npc_name")(conversation_text)

    @model_validator(mode="after")
    def validate_record(self) -> "NpcConversationRecord":
        if self.encounter and (
            self.encounter.peer_id == self.npc_id or self.kind != NpcConversationKind.STATEMENT
            or not self.heard_by_actor_ids or self.recognition or self.private_address or self.shares
            or self.is_pledge_exchange or self.approach_plan_id or self.investigation_plan_id
            or self.report_delivery or self.briefed_clue_id or self.follow_ups
            or self.reply_to_record_id and (len(self.heard_by_actor_ids) != 1 or self.encounter.manner != "familiar")
        ):
            raise ValueError("人物碰面须有在场目击者，不兼作其他对话、核验或转述。")
        if self.recognition and (
            len(self.heard_by_actor_ids) != 1 or self.kind != NpcConversationKind.STATEMENT
            or self.is_pledge_exchange or self.shares or self.approach_plan_id or self.investigation_plan_id
            or self.report_delivery or self.briefed_clue_id or self.follow_ups
            or self.reply_to_record_id and (self.recognition.kind != "recognized"
                                            or self.reply_to_record_id != self.recognition.memory_id)
        ):
            raise ValueError("相认经过只能单独留给当事人，不兼作私约、查访或转述。")
        if (self.pledged_words is None) != (self.pledged_by is None) or (
            self.pledged_by and self.heard_by_actor_ids != [self.pledged_by]
        ):
            raise ValueError("不能把私约交给另一名调查员。")
        if self.is_pledge_exchange:
            if (len(self.heard_by_actor_ids) != 1 or self.investigation_plan_id or self.shares
                    or self.report_delivery or self.briefed_clue_id or self.private_address):
                raise ValueError("个人约定只属于声明本人，不兼作查访、转述或出示记录。")
            if self.pledged_words is not None:
                if (self.kind != NpcConversationKind.PROMISE or not self.pledged_words.strip()
                        or self.pledge_outcome or self.reply_to_record_id or len(self.follow_ups) > 1
                        or any(f.status == NpcConversationStatus.OPEN for f in self.follow_ups)):
                    raise ValueError("个人约定需要本人承诺的原话，只能裁定一次。")
            elif self.kind != NpcConversationKind.STATEMENT or not self.reply_to_record_id or self.follow_ups:
                raise ValueError("履约回应须接续一条个人约定。")
        if self.approach_plan_id and (not self.private_address or self.kind != NpcConversationKind.STATEMENT):
            raise ValueError("主动搭话只能记作单独交谈，不是约定。")
        if self.private_address and (len(self.heard_by_actor_ids) != 1 or self.report_delivery
                                     or self.reply_to_record_id or self.briefed_clue_id):
            raise ValueError("单独交谈必须是人物向一名调查员发起的现场对话。")
        if self.additional_briefed_clue_ids and (
            not self.briefed_clue_id or len(set(self.briefed_clue_ids)) != len(self.briefed_clue_ids)
        ):
            raise ValueError("出示记录缺少主要材料或重复登记了材料。")
        if self.briefed_clue_id and (len(self.heard_by_actor_ids) != 1 or self.report_delivery or self.reply_to_record_id):
            raise ValueError("出示线索须对应一名调查员的当面问答，不能通过转述或查访回报补记。")
        if self.report_delivery and (self.kind != NpcConversationKind.STATEMENT
                                     or not self.heard_by_actor_ids or self.reply_to_record_id):
            raise ValueError("查访回报只能记为有接收者的独立证言。")
        if self.investigation_plan_id and (self.kind != NpcConversationKind.PROMISE or not self.heard_by_actor_ids):
            raise ValueError("查访只能关联有现场听众的约定，不能使用证言或私档。")
        if self.reply_to_record_id == self.record_id:
            raise ValueError("NPC 回答不能引用自身作为旧证言。")
        if len(self.heard_by_actor_ids) != len(set(self.heard_by_actor_ids)) or any(
            not actor_id.strip() for actor_id in self.heard_by_actor_ids
        ):
            raise ValueError("对话知情范围必须是唯一的调查员 ID。")
        if any(item.status not in allowed_conversation_statuses(self.kind)
               and not (self.pledged_words and item.status == NpcConversationStatus.BROKEN) for item in self.follow_ups):
            raise ValueError("证言核验与约定履行不能混用。")
        if self.status != (self.follow_ups[-1].status if self.follow_ups else NpcConversationStatus.OPEN):
            raise ValueError("对话状态必须来自 Keeper 的跟进记录。")
        times = [self.created_at, *(item.created_at for item in self.follow_ups)]
        if any(time.tzinfo is None or time.utcoffset() is None for time in times):
            raise ValueError("对话时间必须包含时区。")
        if times != sorted(times):
            raise ValueError("对话跟进记录必须按时间排列。")
        if len({item.share_id for item in self.shares}) != len(self.shares):
            raise ValueError("转述请求 ID 不能重复。")
        for share_index, share in enumerate(self.shares):
            snapshot = share.snapshot
            if (snapshot.addressed_to_you or snapshot.pledged_words is not None or snapshot.pledge_outcome
                    or snapshot.recognition or snapshot.encounter):
                raise ValueError("转述不能冒充人物当面发起的单独交谈。")
            if snapshot.report_delivery != self.report_delivery:
                raise ValueError("转述不能改变原始查访的联络方式。")
            if snapshot.reply_to_record_id is not None:
                raise ValueError("转述副本不能夹带原证言关联；接收者需分别获知原记录。")
            if (snapshot.record_id, snapshot.npc_id, snapshot.npc_name, snapshot.kind, snapshot.text,
                    snapshot.source_session_id, snapshot.created_at) != (
                    self.record_id, self.npc_id, self.npc_name, self.kind, self.text,
                    self.source_session_id, self.created_at):
                raise ValueError("转述副本必须对应原始 NPC 对话。")
            if snapshot.status not in allowed_conversation_statuses(self.kind):
                raise ValueError("转述状态不能改变证言或约定类型。")
            if len(snapshot.follow_up_notes) > 1:
                raise ValueError("转述只包含当时获知的最新跟进，不传递完整历史。")
            known_status = NpcConversationStatus.OPEN
            known_notes: list[str] = []
            known_time = self.created_at
            if share.source_actor_id in self.heard_by_actor_ids:
                history = [item for item in self.follow_ups if item.created_at <= share.knowledge_time]
                if history:
                    known_status, known_notes, known_time = history[-1].status, [history[-1].note], history[-1].created_at
            else:
                prior = [item for item in self.shares[:share_index] if item.decision == "approved"
                         and item.decided_at is not None and item.decided_at <= share.created_at
                         and item.knowledge_time <= share.knowledge_time
                         and share.source_actor_id in item.target_actor_ids and item.share_id != share.share_id]
                if not prior:
                    raise ValueError("转述者必须先获知此记录，不能代传 Keeper 秘密。")
                source = max(prior, key=lambda item: item.knowledge_time)
                known_status, known_notes, known_time = source.snapshot.status, source.snapshot.follow_up_notes, source.knowledge_time
            if (share.knowledge_time != known_time or snapshot.status != known_status
                    or snapshot.follow_up_notes != known_notes):
                raise ValueError("转述副本只能包含转述者当时已获知的记录。")
        return self

    @property
    def is_pledge_exchange(self) -> bool:
        return self.pledged_words is not None or self.pledge_outcome is not None


def _known_conversation(
    record: NpcConversationRecord, actor_id: str
) -> tuple[VisibleNpcConversation, datetime] | None:
    if actor_id in record.heard_by_actor_ids:
        return VisibleNpcConversation(
            record_id=record.record_id, npc_id=record.npc_id, npc_name=record.npc_name,
            kind=record.kind, text=record.text, source_session_id=record.source_session_id,
            status=record.status, follow_up_notes=[item.note for item in record.follow_ups],
            created_at=record.created_at, report_delivery=record.report_delivery, encounter=record.encounter,
        ), record.follow_ups[-1].created_at if record.follow_ups else record.created_at
    shares = [share for share in record.shares
              if share.decision == "approved" and actor_id in share.target_actor_ids]
    if not shares:
        return None
    latest = max(shares, key=lambda share: (share.knowledge_time, share.decided_at))
    return latest.snapshot.model_copy(update={"relayed_by": latest.source_actor_name}, deep=True), latest.knowledge_time


def project_npc_conversations(
    records: list[NpcConversationRecord], *, keeper: bool, viewer_id: str | None
) -> list[VisibleNpcConversation]:
    projected: list[VisibleNpcConversation] = []
    for record in records:
        if keeper:
            projected.append(VisibleNpcConversation(
                record_id=record.record_id, npc_id=record.npc_id, npc_name=record.npc_name,
                kind=record.kind, text=record.text, source_session_id=record.source_session_id,
                status=record.status, follow_up_notes=[item.note for item in record.follow_ups],
                created_at=record.created_at, report_delivery=record.report_delivery, encounter=record.encounter,
            ))
        elif viewer_id is not None and (known := _known_conversation(record, viewer_id)):
            # Addressing is a property of the original audience, not of a shareable quote.
            direct = record.private_address and viewer_id in record.heard_by_actor_ids
            projected.append(known[0].model_copy(update={
                "addressed_to_you": direct, "pledged_words": record.pledged_words, "pledge_outcome": record.pledge_outcome,
                "recognition": record.recognition,
            }))
    visible_ids = {record.record_id for record in projected}
    replies = {record.record_id: record.reply_to_record_id for record in records}
    # A reply can be shared alone; its private parent must not appear even as an ID.
    return [record.model_copy(update={"reply_to_record_id": replies[record.record_id]})
            if replies[record.record_id] in visible_ids else record for record in projected]


def project_common_npc_conversations(
    records: list[NpcConversationRecord], *, viewer_ids: list[str],
) -> list[CommonNpcConversation]:
    """Intersect actual knowledge, including frozen secondhand copies, not witnesses alone."""
    if not viewer_ids:
        return []
    views = [
        {item.record_id: item for item in project_npc_conversations(records, keeper=False, viewer_id=actor)}
        for actor in dict.fromkeys(viewer_ids)
    ]
    common_ids = set(views[0]).intersection(*(set(view) for view in views[1:]))
    result: list[CommonNpcConversation] = []
    for record in records:
        if record.record_id not in common_ids or record.is_pledge_exchange or record.recognition or record.encounter:
            continue
        known = [view[record.record_id] for view in views]
        first = known[0]
        shared_notes = [note for note in first.follow_up_notes
                        if all(note in item.follow_up_notes for item in known[1:])]
        # Equal words do not imply equal knowledge of a later verification or fulfillment.
        shared_status = all(
            (item.status, item.follow_up_notes[-1:]) == (first.status, first.follow_up_notes[-1:])
            for item in known[1:]
        )
        result.append(CommonNpcConversation(
            record_id=first.record_id, npc_name=first.npc_name, kind=first.kind, text=first.text,
            status=first.status if shared_status else None, follow_up_notes=shared_notes,
            reply_to_record_id=record.reply_to_record_id if record.reply_to_record_id in common_ids else None,
        ))
    return result


def prepare_npc_conversation_share(
    record: NpcConversationRecord, *, actor_id: str, target_actor_ids: list[str],
    colocated_actor_ids: list[str],
) -> tuple[VisibleNpcConversation, datetime]:
    known = _known_conversation(record, actor_id)
    if known is None or record.is_pledge_exchange or record.recognition or record.encounter:
        raise ValueError("无法转述未获知的 NPC 对话；请刷新并选择自己的已知记录。")
    if actor_id not in colocated_actor_ids or any(target not in colocated_actor_ids for target in target_actor_ids):
        raise ValueError("面对面转述需要所有对象在同一地点；请会合后再申请。")
    if any((target_known := _known_conversation(record, target)) and target_known[1] >= known[1]
           for target in target_actor_ids):
        raise ValueError("所选对象已获知这段记录或更新的跟进；无需重复转述。")
    if any(share.decision == "pending" and set(share.target_actor_ids) & set(target_actor_ids)
           for share in record.shares):
        raise ValueError("这些对象已有待 Keeper 决定的转述请求；请先处理旧请求。")
    return known[0].model_copy(update={"follow_up_notes": known[0].follow_up_notes[-1:]}, deep=True), known[1]


def decide_npc_conversation_share(
    record: NpcConversationRecord, *, share_id: str, approved: bool,
    operator_id: str, decided_at: datetime, colocated_actor_ids: list[str],
) -> NpcConversationRecord:
    share = next((item for item in record.shares if item.share_id == share_id), None)
    if share is None or share.decision != "pending":
        raise ValueError("转述请求不存在或已处理；请刷新页面。")
    if approved:
        # Validate recipients again, but never replace the submitted snapshot with newer private notes.
        remaining = record.model_copy(update={"shares": [item for item in record.shares if item.share_id != share_id]})
        prepare_npc_conversation_share(remaining, actor_id=share.source_actor_id,
            target_actor_ids=share.target_actor_ids, colocated_actor_ids=colocated_actor_ids)
        if any((known := _known_conversation(record, target)) and known[1] >= share.knowledge_time
               for target in share.target_actor_ids):
            raise ValueError("对象已获知此记录；不能以旧副本覆盖新记录。")
    updated = share.model_copy(update={
        "decision": "approved" if approved else "rejected", "operator_id": operator_id,
        "decided_at": decided_at,
    })
    return NpcConversationRecord.model_validate({**record.model_dump(), "shares": [
        updated if item.share_id == share_id else item for item in record.shares
    ]})


def npc_conversation_action_reference(
    records: list[NpcConversationRecord], *, record_id: str, actor_id: str,
    candidate_witness_ids: list[str],
) -> tuple[VisibleNpcConversation, list[str]]:
    record = next((item for item in records if item.record_id == record_id), None)
    known = _known_conversation(record, actor_id) if record is not None else None
    if record is None or known is None:
        raise ValueError("无法引用未获知的 NPC 对话；请刷新并选择自己的已知记录。")
    audience = list(dict.fromkeys([
        actor_id,
        *(witness for witness in candidate_witness_ids
          if (other := _known_conversation(record, witness)) and other[1] >= known[1]),
    ]))
    if (record.is_pledge_exchange or record.recognition or record.encounter
            or record.private_address and actor_id in record.heard_by_actor_ids):
        audience = [actor_id]
    reference = known[0]
    # The full history remains in the record; an action carries only the latest follow-up.
    return reference.model_copy(update={"follow_up_notes": reference.follow_up_notes[-1:]}), audience


def npc_conversation_reference_payload(structured_action: Mapping[str, Any]) -> dict[str, Any]:
    reference = structured_action.get("npc_conversation_reference")
    if not isinstance(reference, dict):
        return {}
    # Re-project imported metadata rather than forwarding arbitrary nested fields.
    projected = VisibleNpcConversation.model_validate(reference)
    return {"npc_conversation_reference": projected.model_copy(
        update={"follow_up_notes": projected.follow_up_notes[-1:], "reply_to_record_id": None,
                "pledged_words": None, "pledge_outcome": None}
    ).model_dump(mode="json")}


def follow_up_npc_conversation(
    record: NpcConversationRecord, follow_up: NpcConversationFollowUp
) -> NpcConversationRecord:
    if record.follow_ups and (
        record.follow_ups[-1].note == follow_up.note and record.status == follow_up.status
    ):
        raise ValueError("这条跟进说明已经记录；请刷新页面。")
    return NpcConversationRecord.model_validate({
        **record.model_dump(), "status": follow_up.status,
        "follow_ups": [*record.follow_ups, follow_up],
    })


def npc_conversation_context_lines(records: list[VisibleNpcConversation], limit: int = 8) -> list[str]:
    known = {record.record_id: record for record in records}
    prioritized = sorted(
        records, key=lambda record: (record.status != NpcConversationStatus.OPEN, -record.created_at.timestamp())
    )
    return [
        f"NPC {KIND_LABELS[record.kind]}（记录其说法，不等同事实）：{record.npc_name} · "
        f"{STATUS_LABELS[record.status]} · {record.text[:240]}"
        + (f" · 队友 {record.relayed_by} 转述，非亲耳证言" if record.relayed_by else "")
        + (f" · 最新跟进：{record.follow_up_notes[-1][:160]}" if record.follow_up_notes else "")
        + (f" · 接续已知证言：{known[record.reply_to_record_id].text[:120]}"
           if record.reply_to_record_id in known else "")
        for record in prioritized[:limit]
    ]
