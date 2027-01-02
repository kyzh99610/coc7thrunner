"""Private, case-local reasons to investigate, agreed at the table before play."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
import random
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
            raise ValueError("哪一项计数、从多少开始，要一起填。")
        return self

    def brief(self) -> CaseTieBrief:
        return CaseTieBrief(title=self.title, motivation=self.motivation, prior_knowledge=self.prior_knowledge)


def validate_case_ties(ties: Sequence[ScenarioCaseTie], tracks: Sequence[ScenarioInvestigatorTrack]) -> None:
    if len({tie.title.casefold() for tie in ties}) != len(ties):
        raise ValueError("每份来历的名字要不一样。")
    limits = {track.key: track.maximum for track in tracks}
    for tie in ties:
        if tie.track_key is not None and tie.initial is not None:
            if tie.track_key not in limits or tie.initial > limits[tie.track_key]:
                raise ValueError(f"开场关系 {tie.key} 引用了未填写的个人计数或起始值超过上限。")


def resolve_case_tie_keys(
    ties: Sequence[ScenarioCaseTie], keys: Mapping[str, int], humans: set[str],
) -> dict[str, ScenarioCaseTie]:
    """Opening and save restore must enforce the same recipient restrictions."""
    lookup = {tie.key: tie for tie in ties}
    assigned: dict[str, ScenarioCaseTie] = {}
    for actor, key in keys.items():
        tie = lookup.get(key)
        if tie is None or actor not in humans:
            raise ValueError("这个开场关系不能给他，请刷新页面。")
        if not tie.repeatable and tie in assigned.values():
            raise ValueError(f"开场关系 {key} 只能选一个人，请看看有没有选重。")
        assigned[actor] = tie
    return assigned


class CaseTieChoice(BaseModel):
    model_config = ConfigDict(extra="forbid")

    actor_id: str = Field(min_length=1, max_length=80)
    tie_key: TieKey | None  # Explicit null means that this player chose the public opening only.
    dealt: bool = Field(default=False, strict=True, exclude_if=lambda value: not value)  # Or that whatever nobody else has is dealt face down.

    @model_validator(mode="after")
    def chosen_or_dealt(self) -> Self:
        if self.dealt and self.tie_key is not None:
            raise ValueError("来历要么自己选，要么随机发，不能两样都要。")
        return self


class CaseTieDistribution(BaseModel):
    model_config = ConfigDict(extra="forbid")

    choices: list[CaseTieChoice] = Field(min_length=1, max_length=4)
    confirmed: bool = Field(strict=True)

    def resolve(
        self, ties: Sequence[ScenarioCaseTie], humans: set[str], values: Mapping[str, Mapping[int, int]],
    ) -> dict[str, ScenarioCaseTie]:
        if not self.confirmed:
            raise ValueError("请先和玩家说好各选哪份来历，再确认。")
        if len(self.choices) != len(humans) or {choice.actor_id for choice in self.choices} != humans:
            raise ValueError("每位调查员都要选一份来历，或选“只听公开委托”。")
        keys = {choice.actor_id: choice.tie_key for choice in self.choices if choice.tie_key is not None}
        once, again = [tie for tie in ties if not tie.repeatable and tie.key not in keys.values()], [tie for tie in ties if tie.repeatable]
        for actor in random.sample(dealt := [choice.actor_id for choice in self.choices if choice.dealt], len(dealt)):
            fits = [[tie for tie in some if tie.track_key is None or tie.track_key not in values.get(actor, {})] for some in (once, again)]
            if left := fits[0] or fits[1]:
                keys[actor] = (tie := random.choice(left)).key
                once = [one for one in once if one.key != tie.key]
        assigned = resolve_case_tie_keys(ties, keys, humans)
        for actor, tie in assigned.items():
            if tie.track_key is not None and tie.track_key in values.get(actor, {}):
                raise ValueError("这个人的计数已经变过了，不能再用来历改掉。")
        return assigned
