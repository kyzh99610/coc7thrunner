"""Authored endings that depend on a witnessed decision and work at other locations."""
from __future__ import annotations

from collections.abc import Iterable
from typing import Annotated, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field

from coc_runner.domain.npc_investigation import NpcInvestigationPlan
from coc_runner.domain.scenario_authoring_limits import ROW_LIMITS


_Key = TypeVar("_Key", int, str)


def check_simultaneous_sites(keys: list[_Key], sites: dict[_Key, _Key]) -> None:
    if not keys:
        return
    if not 2 <= len(keys) <= 4 or len(set(keys)) != len(keys):
        raise ValueError("同时揭晓要选 2–4 件不同的大事。")
    if any(key not in sites for key in keys):
        raise ValueError("一起揭晓的结果，得是现场每个人各自决定、没有附加效果的那种。")
    if len({sites[key] for key in keys}) != len(keys):
        raise ValueError("同时揭晓的各组要在不同地点。")


class JointFronts(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    scene_beat_id: str = Field(min_length=1, max_length=120)
    searches: dict[Annotated[str, Field(min_length=1, max_length=160)], Literal["met", "missed"]] = Field(
        min_length=1, max_length=ROW_LIMITS["npc"],
    )

    def check_locations(self, scene_id: str | None, plans: Iterable[NpcInvestigationPlan]) -> None:
        if not scene_id:
            raise ValueError("多线结局要对应一个由现场每个人各自决定的重大结果。")
        by_id = {plan.plan_id: plan for plan in plans}
        people: set[str] = set()
        places = {scene_id}
        for key in self.searches:
            plan = by_id.get(key)
            if plan is None:
                raise ValueError("多线结局引用了不存在的查访。")
            if plan.npc_id in people or plan.scene_id in places:
                raise ValueError("每条战线要在不同地点，同一位同伴不能同时分守两地。")
            people.add(plan.npc_id)
            places.add(plan.scene_id)
