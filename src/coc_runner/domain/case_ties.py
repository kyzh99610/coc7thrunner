"""Private, case-local reasons to investigate, agreed at the table before play."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from coc_runner.domain.scenario_investigator_tracks import ScenarioInvestigatorTrack, TrackKey, TrackValue


MAX_CASE_TIES = 12
TieKey = Annotated[int, Field(strict=True, ge=1, le=MAX_CASE_TIES)]


class CaseTieBrief(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=80)
    motivation: str = Field(min_length=1, max_length=400)
    prior_knowledge: str = Field(default="", max_length=600, exclude_if=lambda value: not value)


class ScenarioCaseTie(CaseTieBrief):
    key: TieKey
    repeatable: bool = Field(default=False, strict=True, exclude_if=lambda value: not value)
    keeper_note: str = Field(default="", max_length=600, exclude_if=lambda value: not value)
    track_key: TrackKey | None = Field(default=None, exclude_if=lambda value: value is None)
    initial: TrackValue | None = Field(default=None, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def paired_track(self) -> Self:
        if (self.track_key is None) != (self.initial is None):
            raise ValueError("开场关系的个人计量和起始值请同时填写，或同时留空。")
        return self

    def brief(self) -> CaseTieBrief:
        return CaseTieBrief(title=self.title, motivation=self.motivation, prior_knowledge=self.prior_knowledge)


def validate_case_ties(ties: Sequence[ScenarioCaseTie], tracks: Sequence[ScenarioInvestigatorTrack]) -> None:
    if len({tie.title.casefold() for tie in ties}) != len(ties):
        raise ValueError("请给每份开场关系起不同的名称，方便对照接收人。")
    limits = {track.key: track.maximum for track in tracks}
    for tie in ties:
        if tie.track_key is not None and tie.initial is not None:
            if tie.track_key not in limits or tie.initial > limits[tie.track_key]:
                raise ValueError(f"开场关系 {tie.key} 引用了未填写的个人计量或起始值超过上限。")


def resolve_case_tie_keys(
    ties: Sequence[ScenarioCaseTie], keys: Mapping[str, int], humans: set[str],
) -> dict[str, ScenarioCaseTie]:
    """Opening and save restore must enforce the same recipient restrictions."""
    lookup = {tie.key: tie for tie in ties}
    assigned: dict[str, ScenarioCaseTie] = {}
    for actor, key in keys.items():
        tie = lookup.get(key)
        if tie is None or actor not in humans:
            raise ValueError("开场关系与本案或接收人不符。")
        if not tie.repeatable and tie in assigned.values():
            raise ValueError(f"开场关系 {key} 仅限一人，请核对重复选择。")
        assigned[actor] = tie
    return assigned


class CaseTieChoice(BaseModel):
    model_config = ConfigDict(extra="forbid")

    actor_id: str = Field(min_length=1, max_length=80)
    tie_key: TieKey | None  # Explicit null means that this player chose the public opening only.


class CaseTieDistribution(BaseModel):
    model_config = ConfigDict(extra="forbid")

    choices: list[CaseTieChoice] = Field(min_length=1, max_length=4)
    confirmed: bool = Field(strict=True)

    def resolve(
        self, ties: Sequence[ScenarioCaseTie], humans: set[str], values: Mapping[str, Mapping[int, int]],
    ) -> dict[str, ScenarioCaseTie]:
        if not self.confirmed:
            raise ValueError("请核对接收人与玩家商定的开场关系并确认。")
        if len(self.choices) != len(humans) or {choice.actor_id for choice in self.choices} != humans:
            raise ValueError("请为每名真人调查员各选一次开场关系，或明确选择只听公开委托。")
        keys = {choice.actor_id: choice.tie_key for choice in self.choices if choice.tie_key is not None}
        assigned = resolve_case_tie_keys(ties, keys, humans)
        for actor, tie in assigned.items():
            if tie.track_key is not None and tie.track_key in values.get(actor, {}):
                raise ValueError("该个人计量已有记录，不能用开场关系覆盖，请重新核对。")
        return assigned
