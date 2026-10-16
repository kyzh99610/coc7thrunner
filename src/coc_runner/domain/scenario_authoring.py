from __future__ import annotations

import re
from typing import TYPE_CHECKING, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator, model_validator

from coc_runner.domain.npc_combat_profile import ScenarioNpcCombatProfile, ScenarioNpcFirearmProfile
from coc_runner.domain.firearm_profiles import FirearmDamageBand

if TYPE_CHECKING:
    from coc_runner.domain.models import ScenarioScaffold


AUTHORING_FORMAT = "coc-original-scenario/v1"
AUTHORING_TAG = "原创表单/v1"
SceneEntryPolicy = Literal["keeper", "open", "clues"]
SCENE_ENTRY_LABELS = {
    "keeper": "由 Keeper 临场开放（默认）",
    "open": "从开场即可安排前往",
    "clues": "取得全部必要线索后可前往",
}


class AuthoringFields(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @field_validator("*", mode="before")
    @classmethod
    def trim_text(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class AuthoredScene(AuthoringFields):
    key: int = Field(ge=1, le=8)
    title: str = Field(min_length=1, max_length=120)
    summary: str = Field(min_length=1, max_length=1200)
    objective: str = Field(min_length=1, max_length=400)
    keeper_notes: str = Field(default="", max_length=2000)
    entry_policy: SceneEntryPolicy = "keeper"
    required_clues: list[int] = Field(default_factory=list, max_length=16)

    @model_validator(mode="after")
    def validate_entry_policy(self) -> Self:
        if self.entry_policy == "clues" and not self.required_clues:
            raise ValueError(f"场景 {self.key} 按线索开放时，请填写必要线索序号。")
        if self.entry_policy != "clues" and self.required_clues:
            raise ValueError(f"场景 {self.key} 已填写必要线索，请选择按线索开放。")
        return self


class AuthoredClue(AuthoringFields):
    key: int = Field(ge=1, le=16)
    title: str = Field(min_length=1, max_length=120)
    text: str = Field(min_length=1, max_length=1200)
    primary_scene: int = Field(ge=1, le=8)
    alternate_scene: int = Field(ge=1, le=8)
    primary_method: str = Field(min_length=1, max_length=400)
    alternate_method: str = Field(min_length=1, max_length=400)
    fail_forward: str = Field(min_length=1, max_length=600)

    @model_validator(mode="after")
    def distinct_paths(self) -> Self:
        if self.primary_scene == self.alternate_scene or self.primary_method == self.alternate_method:
            raise ValueError("核心线索需要两个不同场景中的不同获取方法。")
        return self


class AuthoredNPC(AuthoringFields):
    key: int = Field(ge=1, le=8)
    name: str = Field(min_length=1, max_length=80)
    role: str = Field(min_length=1, max_length=200)
    motive: str = Field(min_length=1, max_length=600)
    boundary: str = Field(min_length=1, max_length=600)
    initial_scene: int | None = Field(default=None, ge=1, le=8)
    initial_attitude: str = Field(default="", max_length=120)
    combat_profile: ScenarioNpcCombatProfile | None = Field(default=None, exclude_if=lambda value: value is None)

    @field_validator("combat_profile", mode="before")
    @classmethod
    def preparation_only(cls, value: object) -> object:
        # Authored content cannot import runtime wounds, jams, knowledge or ownership.
        if isinstance(value, dict):
            if set(value) - ScenarioNpcCombatProfile.model_fields.keys():
                raise ValueError("NPC 战斗资料只允许初始配置，不能导入当前 HP 或运行状态。")
            firearm = value.get("firearm_profile")
            if isinstance(firearm, dict):
                if set(firearm) - ScenarioNpcFirearmProfile.model_fields.keys():
                    raise ValueError("NPC 枪械资料含不支持的运行状态字段。")
                bands = firearm.get("range_damage_bands", [])
                for band in bands if isinstance(bands, list) else []:
                    if isinstance(band, dict) and set(band) - FirearmDamageBand.model_fields.keys():
                        raise ValueError("NPC 枪械分段只允许射程与伤害。")
        return value

    @field_serializer("combat_profile")
    def export_preparation(self, value: ScenarioNpcCombatProfile | None) -> dict[str, object] | None:
        return value.model_dump(mode="json", exclude_computed_fields=True) if value is not None else None

    @model_validator(mode="after")
    def bounded_damage(self) -> Self:
        if self.combat_profile is not None:
            profile = self.combat_profile
            expressions = [profile.damage_expression]
            if profile.firearm_profile is not None:
                expressions += [profile.firearm_profile.damage_expression]
                expressions += [band.damage_expression for band in profile.firearm_profile.range_damage_bands]
            # Imported preparation must not schedule unbounded dice work in a later turn.
            for expression in expressions:
                for count, sides in re.findall(r"(\d+)d(\d+)", expression.lower()):
                    if not (1 <= int(count) <= 100 and 1 <= int(sides) <= 1000):
                        raise ValueError("NPC 伤害骰须为 1–100 个、每个 1–1000 面；请核对录入。")
        return self


class AuthoredEnding(AuthoringFields):
    key: int = Field(ge=1, le=4)
    title: str = Field(min_length=1, max_length=120)
    outcome: Literal["resolved", "failed", "partial", "abandoned"] = "resolved"
    epilogue: str = Field(min_length=1, max_length=1200)
    follow_up: str = Field(default="", max_length=600)
    keeper_notes: str = Field(default="", max_length=1200)
    required_clues: list[int] = Field(default_factory=list, max_length=16)


class ScenarioAuthoringDraft(AuthoringFields):
    format: Literal["coc-original-scenario/v1"] = AUTHORING_FORMAT
    title: str = Field(min_length=1, max_length=120)
    hook: str = Field(min_length=1, max_length=1200)
    keeper_truth: str = Field(min_length=1, max_length=4000)
    scenes: list[AuthoredScene] = Field(min_length=2, max_length=8)
    clues: list[AuthoredClue] = Field(min_length=1, max_length=16)
    npcs: list[AuthoredNPC] = Field(default_factory=list, max_length=8)
    endings: list[AuthoredEnding] = Field(min_length=1, max_length=4)

    @model_validator(mode="after")
    def validate_references(self) -> Self:
        for entries in (self.scenes, self.clues, self.npcs, self.endings):
            keys = [entry.key for entry in entries]
            if len(set(keys)) != len(keys):
                raise ValueError("场景、线索、NPC 与结局的序号不能重复。")
        scenes = {entry.key for entry in self.scenes}
        clues = {entry.key for entry in self.clues}
        for clue in self.clues:
            if not {clue.primary_scene, clue.alternate_scene}.issubset(scenes):
                raise ValueError(f"线索 {clue.key} 指向了未填写的场景。")
        for npc in self.npcs:
            if npc.initial_scene is not None and npc.initial_scene not in scenes:
                raise ValueError(f"NPC {npc.key} 的初始地点指向了未填写的场景。")
        for scene in self.scenes:
            if len(set(scene.required_clues)) != len(scene.required_clues) or not set(scene.required_clues).issubset(clues):
                raise ValueError(f"场景 {scene.key} 的必要线索无效或重复。")
        if self.scenes[0].entry_policy == "clues":
            raise ValueError("首个场景是开场地点，不能以尚未取得的线索作为进入前提。")
        # Manual locations are deliberately reachable with a Keeper decision.
        # A clue gate must have a route that does not depend on its own unlock.
        def reachable_without(excluded_clue: int | None = None) -> set[int]:
            reachable = {scene.key for scene in self.scenes if scene.entry_policy != "clues"}
            for _ in self.scenes:
                obtainable = {clue.key for clue in self.clues if clue.key != excluded_clue
                              and {clue.primary_scene, clue.alternate_scene} & reachable}
                expanded = reachable | {scene.key for scene in self.scenes
                                        if set(scene.required_clues).issubset(obtainable)}
                if expanded == reachable:
                    break
                reachable = expanded
            return reachable

        blocked = scenes - reachable_without()
        if blocked:
            raise ValueError("场景进入条件形成无法取证的循环：" + "、".join(map(str, sorted(blocked)))
                             + "。请把至少一条取证路径放在已可达场景。")
        for clue in self.clues:
            if not {clue.primary_scene, clue.alternate_scene} <= reachable_without(clue.key):
                raise ValueError(f"核心线索 {clue.key} 的取证路径被自身或间接进入条件锁住。"
                                 "请让两处取证地点在尚未取得这条线索时也能抵达。")
        for ending in self.endings:
            if len(set(ending.required_clues)) != len(ending.required_clues) or not set(ending.required_clues).issubset(clues):
                raise ValueError(f"结局 {ending.key} 的必要线索无效或重复。")
        return self

    def compile(self, namespace: str) -> ScenarioScaffold:
        from coc_runner.domain.models import (
            ScenarioScaffold, ScenarioScene, ScenarioClue, ScenarioNPC, ScenarioBeat,
            ScenarioConclusion, SceneObjective, BeatCondition, VisibilityScope,
        )

        if len(namespace) != 32 or any(char not in "0123456789abcdef" for char in namespace):
            raise ValueError("开团请求标识无效，请重新打开编写页面。")
        prefix = f"original.{namespace}"
        def scene_id(key: int) -> str:
            return f"{prefix}.scene.{key}"

        def clue_id(key: int) -> str:
            return f"{prefix}.clue.{key}"
        first = self.scenes[0]
        scenes = [ScenarioScene(
            scene_id=scene_id(scene.key), title=scene.title, summary=scene.summary,
            revealed=scene.key == first.key,
            entry_policy=scene.entry_policy,
            entry_clue_ids=[clue_id(key) for key in scene.required_clues],
            linked_clue_ids=[clue_id(clue.key) for clue in self.clues
                             if scene.key in {clue.primary_scene, clue.alternate_scene}],
            scene_objectives=[SceneObjective(objective_id=f"{prefix}.objective.{scene.key}", text=scene.objective)],
            keeper_notes=([self.keeper_truth] if scene.key == first.key else [])
            + ([scene.keeper_notes] if scene.keeper_notes else []),
        ) for scene in self.scenes]
        # Clues remain Keeper-only until explicitly revealed through the existing review workflow.
        clues = [ScenarioClue(
            clue_id=clue_id(clue.key), title=clue.title, text=clue.text,
            visibility_scope=VisibilityScope.KP_ONLY, core_clue_flag=True,
            alternate_paths=[clue.primary_method, clue.alternate_method], fail_forward_text=clue.fail_forward,
        ) for clue in self.clues]
        beats = [ScenarioBeat(
            beat_id=f"{prefix}.beat.{clue.key}", title=f"核对：{clue.title}"[:120],
            start_unlocked=True, scene_objective=clue.primary_method,
            complete_conditions=BeatCondition.model_validate({"clue_discovered": {"clue_id": clue_id(clue.key)}}),
        ) for clue in self.clues]
        return ScenarioScaffold(
            scenario_id=prefix, title=self.title, hook=self.hook,
            starting_location=first.title, start_scene_id=scene_id(first.key),
            tags=["原创", AUTHORING_TAG], language_preference="zh-CN",
            authoring_source=self.model_copy(deep=True),
            scenes=scenes, clues=clues, beats=beats,
            npcs=[ScenarioNPC(npc_id=f"{prefix}.npc.{npc.key}", name=npc.name,
                              role=npc.role, keeper_notes=[npc.motive, npc.boundary],
                              initial_attitude=npc.initial_attitude or "neutral",
                              combat_profile=npc.combat_profile.model_copy(deep=True) if npc.combat_profile else None,
                              initial_scene_id=scene_id(npc.initial_scene) if npc.initial_scene is not None else None)
                  for npc in self.npcs],
            conclusions=[ScenarioConclusion(
                conclusion_id=f"{prefix}.ending.{ending.key}", title=ending.title,
                outcome=ending.outcome, public_epilogue=ending.epilogue,
                public_follow_up_hook=ending.follow_up or None,
                keeper_notes=[ending.keeper_notes] if ending.keeper_notes else [],
                required_discovered_clue_ids=[clue_id(key) for key in ending.required_clues],
            ) for ending in self.endings],
        )


def export_authored_draft(scenario: ScenarioScaffold) -> ScenarioAuthoringDraft:
    """Export authored module content only, never session ownership, knowledge or runtime state."""
    if scenario.authoring_source is None:
        raise ValueError("此剧本不是表单编写的原创剧本，请使用存档导出保存整场游戏。")
    return scenario.authoring_source.model_copy(deep=True)
