"""Keeper-approved reports for one listener, either in writing or face to face."""
from __future__ import annotations

import json
from hashlib import sha256
from typing import TYPE_CHECKING
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from coc_runner.domain.world_time import RecordedWorldTime

if TYPE_CHECKING:
    from coc_runner.domain.models import ScenarioClue, SessionState
    from coc_runner.domain.npc_investigation import NpcInvestigation


class AddressedReport(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)

    letter_id: str = Field(default_factory=lambda: uuid4().hex, pattern=r"^[a-f0-9]{32}$")
    scene_id: str = Field(min_length=1, max_length=160)
    recipient: str = Field(min_length=1, max_length=80)
    sender: str = Field(min_length=1, max_length=120)
    message: str = Field(min_length=1, max_length=600)
    clock: RecordedWorldTime
    enclosure: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    record_statement: bool = Field(default=False, strict=True, exclude_if=lambda value: not value)

    def approval(self, task: NpcInvestigation) -> dict[str, str]:
        # Bind the sealed copy to the actual check, not to a similarly named assignment.
        body = [task.task_id, task.npc_id, task.resolution_event_id, task.clue_id,
                task.roll.model_dump(mode="json") if task.roll else None, self.model_dump(mode="json")]
        if task.seek:
            body.append(task.seek.model_dump(mode="json", exclude={"invitation"}))
        return {"task_id": task.task_id, "digest": sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()}


def enclosure_digest(clue: ScenarioClue) -> str:
    return sha256(json.dumps([clue.clue_id, clue.title, clue.text]).encode()).hexdigest()


def deposit_options(session: SessionState, task: NpcInvestigation) -> tuple[str, list[str]] | None:
    from coc_runner.domain.document_pairing import pairing_allowed
    from coc_runner.domain.models import ParticipantKind
    from coc_runner.domain.npc_investigation import available_npc_for_investigation, require_investigation_promise
    from coc_runner.domain.scenario_runtime import is_npc_known_to_investigator

    if (task.status != "rolled" or task.letter or task.seek or not pairing_allowed(session) or not session.canonical_state
            or not session.canonical_state.world_time_state.clock_configured
            or task.awaiting_reply(session.canonical_state.world_time_state)):
        return None
    try:
        require_investigation_promise(session, task.source_plan_id)
        npc = available_npc_for_investigation(session, task.npc_id)
    except (ValueError, LookupError):
        return None
    place = npc.active_scene_id
    if not npc.present_in_scene or not place or not any(s.scene_id == place for s in session.scenario.scenes):
        return None
    recipients = [p.actor_id for p in session.participants
                  if p.kind == ParticipantKind.HUMAN and is_npc_known_to_investigator(npc, p.actor_id)]
    return (place, recipients) if recipients else None


def can_open(session: SessionState, task: NpcInvestigation, actor: str) -> bool:
    from coc_runner.domain.handout_recovery import at_source
    from coc_runner.domain.npc_investigation import require_investigation_promise
    from coc_runner.domain.scenario_runtime import is_npc_known_to_investigator

    letter = task.letter
    if not letter or letter.recipient != actor or task.status != "rolled" or not session.canonical_state:
        return False
    # The sender may have left. Only the recipient has to be at the drop now.
    npc = session.canonical_state.npc_runtime.get(task.npc_id)
    if not npc or not is_npc_known_to_investigator(npc, actor) or not at_source(session, actor, letter.scene_id):
        return False
    try:
        require_investigation_promise(session, task.source_plan_id)
    except ValueError:
        return False
    if letter.enclosure:
        clue = next((c for c in session.scenario.clues if c.clue_id == task.clue_id), None)
        if not clue or not task.succeeded or enclosure_digest(clue) != letter.enclosure:
            return False
    return True


def reset_stale_letters(current: SessionState, restored: SessionState) -> None:
    # Undoing a withdrawal or an opening must not renew permission to release a clue.
    live = {t.task_id: t.addressed_report for t in current.npc_investigations if t.status == "rolled"}
    for task in restored.npc_investigations:
        if task.status == "rolled" and task.addressed_report and live.get(task.task_id) != task.addressed_report:
            task.letter = None
            task.seek = None


def validate_letters(session: SessionState) -> None:
    from coc_runner.domain.models import ActorType, AuditActionType, EventType, ParticipantKind, VisibilityScope
    from coc_runner.domain.npc_chronology import absolute_minute, dialogue_time, event_minutes
    from coc_runner.domain.npc_investigation import report_text

    tasks = [t for t in session.npc_investigations if t.addressed_report]
    letters = {t.addressed_report.letter_id: t for t in tasks}
    reports = {e.event_id: e for e in session.timeline if e.actor_type == ActorType.KEEPER
               and e.structured_payload.get("type") == "keeper_npc_investigation_report"
               and e.structured_payload.get("delivery") in ("letter", "visit")}
    stamps = [r for r in session.audit_log if r.action in (AuditActionType.NPC_LETTER, AuditActionType.NPC_VISIT)]
    humans = {p.actor_id for p in session.participants if p.kind == ParticipantKind.HUMAN}
    if any(t.seek and t.seek.recipient not in humans for t in session.npc_investigations):
        raise ValueError("邀谈对象必须是本团真人调查员。")
    if not (stamps or reports or tasks):
        return
    if len(letters) != len(tasks) or len(reports) != sum(t.status == "reported" for t in tasks):
        raise ValueError("私人回报与查访回执不符。")
    if any(r.action == AuditActionType.ROLLBACK for r in session.audit_log):
        stamps = [r for r in stamps if r.subject_id in letters]
    seals = {}
    opened = {}
    for r in stamps:
        key = r.subject_id
        if r.details.get("step") == "seal" and r.actor_id == session.keeper_id and key not in seals:
            seals[key] = r
        elif key not in seals or key in opened or r.action != seals[key].action:
            raise ValueError("私人回报与确认次序不符。")
        elif r.details == {"step": "withdraw"} and r.actor_id == session.keeper_id:
            del seals[key]
        elif r.action == AuditActionType.NPC_VISIT and (
            r.details == {"step": "interrupted"} and r.actor_id is None
            or r.details == {"step": "declined"} and r.actor_id == seals[key].details.get("recipient")
        ):
            del seals[key]
        elif r.details.get("step") == "open":
            opened[key] = r
        else:
            raise ValueError("私人回报接收次序错误。")
    if seals.keys() != letters.keys() or len(opened) != len(reports):
        raise ValueError("私人回报缺少确认或接收记录。")
    if not tasks:
        return
    now = dialogue_time(session)
    if not now or not session.canonical_state:
        raise ValueError("私人回报缺少游戏时间。")
    origin = absolute_minute(now) - session.canonical_state.world_time_state.elapsed_minutes_total
    events = {e.event_id: e for e in session.timeline}
    times = event_minutes(session, now, set(reports) | {t.resolution_event_id for t in tasks})
    sites = {s.scene_id for s in session.scenario.scenes}
    for key, task in letters.items():
        letter = task.addressed_report
        delivery = "visit" if task.seek else "letter"
        action = AuditActionType.NPC_VISIT if task.seek else AuditActionType.NPC_LETTER
        expected = {"step": "seal", **letter.approval(task)}
        if task.seek:
            expected["recipient"] = task.seek.recipient
        roll = events.get(task.resolution_event_id)
        sealed = absolute_minute(letter.clock)
        if (not roll or not roll.is_authoritative or roll.event_type != EventType.MANUAL_ACTION
                or roll.actor_type != ActorType.KEEPER or roll.actor_id != session.keeper_id
                or roll.visibility_scope != VisibilityScope.KP_ONLY
                or roll.structured_payload.get("type") != "keeper_npc_investigation_rolled"
                or not max(times[roll.event_id], origin + task.reply_elapsed) <= sealed <= absolute_minute(now)
                or letter.scene_id not in sites or letter.recipient not in humans
                or letter.enclosure and (not task.succeeded or not task.clue_id)
                or letter.record_statement and not task.seek
                or seals[key].action != action or seals[key].details != expected):
            raise ValueError("私人回报与原查访、接收人或守秘人的确认不符。")
        if task.status == "reported":
            event = reports.pop(task.report_event_id, None)
            receipt = opened.get(key)
            if (not event or not receipt or receipt.actor_id != letter.recipient
                    or receipt.details != {"step": "open", "event_id": event.event_id}
                    or event.actor_id != session.keeper_id or event.event_type != EventType.MANUAL_ACTION
                    or not event.is_authoritative or not event.recorded_world_time or times[event.event_id] < sealed
                    or event.visibility_scope != VisibilityScope.SHARED_SUBSET or event.visible_to != [letter.recipient]
                    or event.structured_payload.get("delivery") != delivery
                    or bool(event.structured_payload.get("npc_conversation_record_id")) != letter.record_statement
                    or event.text != report_text(letter.sender, delivery, letter.message)
                    or task.seek and times[event.event_id] != sealed
                    or event.structured_payload.get("npc_name") != letter.sender
                    or event.structured_payload.get("clue_id") != (task.clue_id if letter.enclosure else None)):
                raise ValueError("私人回报内容或接收人不符。")
