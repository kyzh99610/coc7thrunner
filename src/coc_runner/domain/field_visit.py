"""Private, repeatable field checks. Only a Keeper finding can be quoted."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
from typing import TYPE_CHECKING, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from coc_runner.domain.world_time import RecordedWorldTime, sighting_stamp

if TYPE_CHECKING:
    from coc_runner.domain.models import SessionState


MAX_STEPS = 512
Choice = Literal["ask", "withdraw", "same", "changed", "uncertain", "guide"]
FINDINGS = {"same": "和先前一样", "changed": "现场有变化", "uncertain": "没能查清"}
_STAMPED = {"same": "与先前相符", "changed": "现场有变化", "uncertain": "未能核实"}
PLAYER_CHOICES = {"ask", "withdraw"}


class VisitStep(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)

    step_id: str = Field(default_factory=lambda: uuid4().hex, pattern=r"^[0-9a-f]{32}$")
    owner: str = Field(min_length=1, max_length=80)
    clue_id: str = Field(min_length=1, max_length=160)
    scene_id: str = Field(min_length=1, max_length=160)
    choice: Choice
    text: str = Field(min_length=1, max_length=360)
    request_id: str = Field(default="", pattern=r"^([0-9a-f]{32})?$")
    clock: RecordedWorldTime | None = None

    def evidence(self) -> dict[str, str]:
        return {"choice": self.choice, "fingerprint": sha256(self.model_dump_json().encode()).hexdigest()}


@dataclass(frozen=True)
class Site:
    scene_id: str
    question: str


def field_sites(session: SessionState) -> dict[str, Site]:
    scenario = session.scenario
    if not (draft := scenario.authoring_source):
        return {}
    return {
        f"{scenario.scenario_id}.clue.{c.key}": Site(
            f"{scenario.scenario_id}.scene.{c.revisit_scene}", c.revisit_prompt,
        )
        for c in draft.clues if c.revisit_scene
    }


@dataclass(frozen=True)
class Visit:
    request: VisitStep
    response: VisitStep | None = None
    observed_at: str = ""


def field_history(session: SessionState) -> list[Visit]:
    visits: list[Visit] = []
    pending: dict[str, int] = {}
    counts: Counter[tuple[str, str]] = Counter()
    for step in session.field_visits:
        owner = step.owner
        if step.choice == "ask":
            if step.request_id or owner in pending:
                raise ValueError("上一次复查还没有答复，先等一等或撤回。")
            pending[owner] = len(visits)
            visits.append(Visit(step))
            continue
        index = pending.pop(owner, None)
        if index is None:
            raise ValueError("这次复查已经处理过了。")
        request = visits[index].request
        if (request.step_id != step.request_id or request.clue_id != step.clue_id
                or request.scene_id != step.scene_id):
            raise ValueError("请先看看原来的回现场申请。")
        label = ""
        if step.choice in FINDINGS:
            # A table may play without a clock or check twice in the same minute.
            # Count only delivered findings, never another player's private activity.
            key = (owner, step.clue_id)
            counts[key] += 1
            # The stamp travels with a reviewed excerpt so uncertainty cannot be stripped.
            label = f"{_STAMPED[step.choice]} · 复核 {counts[key]}"
            if clock := step.clock:
                label = sighting_stamp(game_day=clock.game_day, minute_of_day=clock.minute_of_day,
                                       calendar_date=clock.calendar_date, brief=True) + f" · {label}"
        visits[index] = Visit(request, step, label)
    return visits


def validate_field_visits(session: SessionState) -> None:
    from coc_runner.domain.models import AuditActionType, ParticipantKind

    records = [r for r in session.audit_log if r.action == AuditActionType.FIELD_VISIT]
    steps = session.field_visits
    if not steps and not records:
        return
    ids = {step.step_id for step in steps}
    if any(r.action == AuditActionType.ROLLBACK for r in session.audit_log):
        records = [r for r in records if r.subject_id in ids]
    if len(ids) != len(steps) or len(records) != len(steps):
        raise ValueError("这次回现场的记录不完整，或者重复了。")
    humans = {p.actor_id for p in session.participants if p.kind == ParticipantKind.HUMAN}
    sites = field_sites(session)
    for step, record in zip(steps, records, strict=True):
        actor = step.owner if step.choice in PLAYER_CHOICES else session.keeper_id
        site = sites.get(step.clue_id)
        if (step.owner not in humans or not site or site.scene_id != step.scene_id
                or record.subject_id != step.step_id or record.actor_id != actor or record.details != step.evidence()):
            raise ValueError("回现场的地点、内容或人和记录对不上。")
    field_history(session)


def known_field_sites(session: SessionState, actor: str) -> dict[str, Site]:
    from coc_runner.domain.scenario_handouts import known_clue_ids

    sites = field_sites(session)
    if not sites:
        return {}
    known = known_clue_ids(session, actor)
    return {key: site for key, site in sites.items() if key in known}
