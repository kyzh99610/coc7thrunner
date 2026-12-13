"""Keeper-confirmed investigation consequences, separate from HP and combat injuries."""
from __future__ import annotations

from enum import StrEnum
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from coc_runner.domain.dice import D100Roll, RollOutcome
from coc_runner.domain.errors import ConflictError

REST_MINUTES = 120
MishapSource = Literal["together", "delegate", "relief", "independent"]
CareChoice = Literal["mark", "rest", "waive", "clear"]


class CompanionRestRule(StrEnum):
    TWO = "two_marks"
    THREE = "three_marks"
    THREE_DIRECT = "three_marks_direct_100"

    @property
    def threshold(self) -> int:
        return 2 if self == self.TWO else 3


class CompanionMishap(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    evidence_id: str = Field(min_length=1)
    source: MishapSource
    skill: str = Field(min_length=1)
    total: int = Field(ge=96, le=100, strict=True)


class CompanionCondition(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str = Field(min_length=1)
    marks: int = Field(default=0, ge=0, le=2, strict=True)
    pending: CompanionMishap | None = None
    rest_until: int | None = Field(default=None, ge=REST_MINUTES, strict=True)

    def remaining(self, elapsed: int) -> int:
        return max(0, (self.rest_until or 0) - elapsed)

    def unavailable(self, elapsed: int) -> bool:
        return self.pending is not None or self.remaining(elapsed) > 0


class CompanionCare(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rule: CompanionRestRule
    conditions: dict[str, CompanionCondition] = Field(default_factory=dict)

    @model_validator(mode="after")
    def valid_conditions(self) -> Self:
        for entry in self.conditions.values():
            if entry.marks >= self.rule.threshold or (entry.pending and entry.rest_until is not None):
                raise ValueError("同伴伤势与休息状态冲突。")
        return self

    def can_change_rule(self, elapsed: int) -> bool:
        return not any(c.marks or c.unavailable(elapsed) for c in self.conditions.values())

    def offer_decision(
        self, npc_id: str, name: str, *, elapsed: int, evidence_id: str,
        source: MishapSource, skill: str, roll: D100Roll,
    ) -> None:
        # Observe the companion die even when the investigator won the joint check.
        if roll.outcome != RollOutcome.FUMBLE:
            return
        prior = self.conditions.get(npc_id)
        if prior and prior.unavailable(elapsed):
            raise ConflictError("同伴尚未恢复，不能再进行调查。")
        self.conditions[npc_id] = CompanionCondition(
            name=name, marks=prior.marks if prior else 0,
            pending=CompanionMishap(evidence_id=evidence_id, source=source, skill=skill, total=roll.total),
        )

    def decide(
        self, npc_id: str, *, elapsed: int, evidence_id: str | None,
        choice: CareChoice, reason: str,
    ) -> CompanionCondition:
        condition = self.conditions.get(npc_id)
        if not condition:
            raise ConflictError("没有这位同伴的待处理记录。")
        pending = condition.pending
        marks = condition.marks
        if choice in {"clear", "waive"} and not reason.strip():
            raise ValueError("请写明本次人工裁定的原因，仅主持人可见。")
        if choice == "clear":
            if pending or evidence_id or not (marks or condition.remaining(elapsed)):
                raise ConflictError("请先裁定大失败，或刷新后确认是否仍需清除伤势。")
            updated = CompanionCondition(name=condition.name)
        else:
            if not pending or pending.evidence_id != evidence_id:
                raise ConflictError("该次同伴大失败已裁定或记录已变化。")
            expected = "rest" if pending.total == 100 else "mark"
            if choice not in {expected, "waive"}:
                raise ValueError("请按照这次同伴的实际骰点选择后果。")
            if choice == "mark":
                marks += 1
            reached = marks == self.rule.threshold
            updated = CompanionCondition(
                name=condition.name, marks=0 if reached else marks,
                rest_until=elapsed + REST_MINUTES if reached or choice == "rest" else None,
            )
        self.conditions[npc_id] = updated
        return updated
