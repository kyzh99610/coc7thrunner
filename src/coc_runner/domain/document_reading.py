"""Evidence for understanding an authored document, separate from possessing it."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from pydantic import BaseModel, ConfigDict, Field

from coc_runner.domain.character_creation import effective_investigator_skill_scores, reading_language_score
from coc_runner.domain.document_study import STUDY_SKILL, StudyProgress, verified_study
from coc_runner.domain.investigator_location import investigator_scene
from coc_runner.domain.models import (
    ActorType, AuditActionType, EventType, HandoutDelivery, ReadingEvidence, SessionState, VisibilityScope,
)
from coc_runner.domain.npc_conversation import npc_conversation_witnesses
from coc_runner.domain.npc_investigation import available_npc_for_investigation
from coc_runner.domain.scenario_authoring import HandoutInsert, HandoutReading

STUDY = "keeper_document_study"
STUDY_RECEIPT = "守秘人已核对个人查阅时间。"


class StudyRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    clue_id: str = Field(min_length=1, max_length=160)
    actor_id: str = Field(min_length=1, max_length=80)
    scene_id: str = Field(min_length=1, max_length=160)


def reading_progress(
    session: SessionState, pages: Mapping[str, HandoutInsert], actors: set[str],
) -> dict[tuple[str, str], StudyProgress]:
    """Credit only a private study record tied to a live, confirmed advance of the game clock."""
    records = [a for a in session.audit_log if "handout_study" in a.details]
    indexes = [i for i, event in enumerate(session.timeline)
               if event.structured_payload.get("control_type") == STUDY]
    if not records and not indexes:
        return {}
    # The private receipt immediately precedes the matching public clock tick.
    # Audit records can outlive their timeline branch after a rollback.
    if any(not isinstance(a.details.get("event_id"), str) for a in records):
        raise ValueError("查阅记录没有对应的游戏时钟。")
    if any(a.action == AuditActionType.ROLLBACK for a in session.audit_log):
        live = {e.event_id for e in session.timeline}
        records = [a for a in records if a.details["event_id"] in live]
    if len(records) != len(indexes) or len({a.details["event_id"] for a in records}) != len(records):
        raise ValueError("个人查阅凭据缺失或重复。")
    delivered_at = {
        (event.handout_delivery.clue_id, actor): i
        for i, event in enumerate(session.timeline) if event.handout_delivery
        for actor in event.handout_delivery.readers
    }
    ticks: dict[tuple[str, str], list[tuple[int, int]]] = {}
    for index, entry in zip(indexes, records, strict=True):
        if index + 1 >= len(session.timeline):
            raise ValueError("个人查阅缺少计时记录。")
        private, event = session.timeline[index:index + 2]
        record = StudyRecord.model_validate(entry.details["handout_study"])
        if (private.actor_id != session.keeper_id or private.actor_type != ActorType.KEEPER
                or private.event_type != EventType.MANUAL_ACTION or private.text != STUDY_RECEIPT
                or not private.is_authoritative or private.hallucination_flag or private.visible_to
                or private.visibility_scope != VisibilityScope.KP_ONLY or private.created_at != entry.created_at
                or private.structured_payload != {"control_type": STUDY, "reader": record.model_dump(mode="json")}):
            raise ValueError("查阅人和主持人记录不符。")
        page = pages.get(record.clue_id)
        reading = page.reading if page else None
        minutes = entry.details.get("elapsed_minutes")
        if (not reading or not reading.study_minutes or record.actor_id not in actors
                or record.scene_id != f"{session.scenario.scenario_id}.scene.{reading.study_scene}"
                or entry.action != AuditActionType.KEEPER_LIVE_CONTROL or entry.actor_id != session.keeper_id
                or entry.subject_id != session.session_id or type(minutes) is not int or minutes <= 0
                or entry.details.get("control_type") != "keeper_world_time_advanced"
                or event.event_id != entry.details["event_id"]
                or event.actor_type != ActorType.KEEPER or event.actor_id != session.keeper_id
                or event.event_type != EventType.MANUAL_ACTION or not event.is_authoritative or event.hallucination_flag
                or event.visibility_scope != VisibilityScope.PUBLIC or event.created_at != entry.created_at
                or event.structured_payload.get("control_type") != "keeper_world_time_advanced"
                or event.structured_payload.get("elapsed_minutes") != minutes):
            raise ValueError("资料查阅与已确认的游戏时间不符。")
        key = record.clue_id, record.actor_id
        if key in delivered_at and delivered_at[key] <= index + 1:
            raise ValueError("不能在交付译文后补计查阅时间。")
        ticks.setdefault(key, []).append((index + 1, minutes))
    return {key: verified_study(session, key, pages[key[0]].reading, times, delivered_at.get(key))
            for key, times in ticks.items()}


def validate_reading_receipt(
    receipt: HandoutDelivery, reading: HandoutReading | None, progress: Mapping[tuple[str, str], StudyProgress],
) -> None:
    # A later skill change or NPC departure must not revoke a confirmed reading.
    proof = receipt.reading
    if reading is None and proof is None:
        return
    if reading and proof and proof.method == "paired":
        # The invitation history verifies the exact edition, approvals and recipients.
        for actor in receipt.readers:
            check = progress.get((receipt.clue_id, actor), StudyProgress()).check
            if check and not check.finalized:
                raise ValueError("须先裁定双方已有的查阅检定。")
        return
    study = progress.get((receipt.clue_id, receipt.readers[0]), StudyProgress())
    if (not reading or not proof or len(receipt.readers) != 1
            or proof.method == "self" and (proof.score or 0) < reading.minimum
            or proof.method == "interpreter" and proof.interpreter not in reading.interpreters
            or proof.method == "study" and (not study.completed(reading)
                or proof.check_receipt_id != (study.check.receipt_id if study.check else None))):
        raise ValueError("译文缺少有效的个人解读依据。")


@dataclass(frozen=True)
class ReadingOptions:
    score: int | None
    interpreters: dict[int, str]
    study: StudyProgress
    library_skill: int
    remaining: int
    study_block: str | None

    @property
    def spent(self) -> int:
        return self.study.spent

    def confirm(self, rule: HandoutReading, method: str, reason: str) -> ReadingEvidence:
        if self.study.check and not self.study.check.finalized:
            raise ValueError("请先处理查阅检定和对应的行动，再交付译文。")
        if method == "ruling" and reason.strip():
            return ReadingEvidence(method="ruling", reason=reason)
        if reason.strip():
            raise ValueError("只有另行裁定才能填写原因。")
        if method == "self" and self.score is not None and self.score >= rule.minimum:
            return ReadingEvidence(method="self", score=self.score)
        if method == "study" and self.study.completed(rule):
            return ReadingEvidence(method="study", check_receipt_id=self.study.check.receipt_id if self.study.check else None)
        for key in self.interpreters:
            if method == f"npc:{key}":
                return ReadingEvidence(method="interpreter", interpreter=key)
        raise ValueError("请核对语种技能、在场译者或已用查阅时间；另行裁定时须注明原因。")


def reading_options(
    session: SessionState, actor: str, rule: HandoutReading, study: StudyProgress, *, include_interpreters: bool,
) -> ReadingOptions:
    person = next(p for p in session.participants if p.actor_id == actor)
    skills = effective_investigator_skill_scores(
        attributes=person.character.attributes, listed_skills=person.character.skills,
        current_skills=session.character_states[actor].skill_baseline,
    )
    interpreters: dict[int, str] = {}
    for key in rule.interpreters if include_interpreters else ():
        npc_id = f"{session.scenario.scenario_id}.npc.{key}"
        if npc_id in session.active_npc_searches or any(
            t.status == "rolled" and t.npc_id == npc_id for t in session.npc_investigations
        ):
            continue
        try:
            runtime = available_npc_for_investigation(session, npc_id)
            npc_conversation_witnesses(runtime, current_scene_id=session.current_scene.scene_id, scene_witness_ids=[actor])
        except (LookupError, ValueError):
            continue
        interpreters[key] = next(n.name for n in session.scenario.npcs if n.npc_id == npc_id)
    remaining = study.required_minutes(rule) - study.spent
    block = None
    if remaining or rule.study_difficulty and not study.completed(rule):
        if investigator_scene(session, actor).scene_id != f"{session.scenario.scenario_id}.scene.{rule.study_scene}":
            block = "请先到指定查阅地点"
        elif not session.canonical_state or not session.canonical_state.world_time_state.clock_configured:
            block = "请先确认游戏时钟"
        elif session.pending_clock_plan is not None:
            block = "请先完成或放弃原有计时计划"
    return ReadingOptions(reading_language_score(skills, rule.language), interpreters, study,
                          skills.get(STUDY_SKILL, 0), remaining, block)
