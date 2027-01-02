from __future__ import annotations

from typing import TYPE_CHECKING, Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator, model_validator

from coc_runner.domain.campaign_settings import CampaignEra
from coc_runner.domain.case_ties import ScenarioCaseTie, validate_case_ties
from coc_runner.domain.companion_care import CompanionRestRule
from coc_runner.domain.dice import InvestigationRule
from coc_runner.domain.game_calendar import CalendarDate
from coc_runner.domain.joint_fronts import JointFronts, check_simultaneous_sites
from coc_runner.domain.scenario_investigator_tracks import MAX_INVESTIGATOR_TRACKS, ScenarioInvestigatorTrack, ScenarioSharedTrack
from coc_runner.domain.npc_combat_profile import NpcCombatPreparation, ScenarioNpcCombatProfile
from coc_runner.domain.scenario_authoring_limits import (
    MAX_MOMENT_TEXT, MAX_SCENE_MOMENTS,
    MAX_ADDITIONAL_CLUE_SOURCES, MAX_CLUE_HANDOUT_LENGTH, MAX_CLUE_METHOD_LENGTH, MAX_CONTENT_BYTES, MAX_ENDING_AFTERWORDS, MAX_ENDING_OUTCOME_ROUTES,
    MAX_ENDING_OUTCOME_ROUTE_SIZE, MAX_INSERT_TITLE, MAX_OBSERVATIONS, MAX_PERSONAL_ENDING_GROUP, MAX_SCENE_CLUE_ROUTES, MAX_SCENE_CLUE_ROUTE_SIZE, ROW_LIMITS,
)
from coc_runner.domain.scenario_clue_routes import complete_clue_routes, distinct_clue_routes
from coc_runner.domain.scenario_epilogue import (
    AfterwordText, EndingPriority, check_afterword_refs, check_ending_priorities,
)
from coc_runner.domain.npc_schedule import NpcScheduleTemplate, validate_npc_schedule_templates
from coc_runner.domain.check_difficulty import CheckDifficulty
from coc_runner.domain.npc_investigation import (
    MAX_REPLY_DELAY, InvestigationBranch, InvestigationStart, NpcApproach, NpcInvestigationPlan,
    validate_npc_investigation_plans,
)
from coc_runner.domain.timed_plot import (
    TimedPlotPlan, TimedSharedBranch, TimedTrackBranch, validate_decision_groups, validate_memory_prompt,
)
from coc_runner.domain.travel_timing import AuthoredTravelEstimate, MAX_TRAVEL_ESTIMATES, validate_travel_estimates
from coc_runner.domain.what_it_takes import MAX_FIRST_STEPS, check_first_steps

if TYPE_CHECKING:
    from coc_runner.domain.models import ScenarioScaffold


AUTHORING_FORMAT = "coc-original-scenario/v1"
AUTHORING_TAG = "原创表单/v1"
SceneEntryPolicy = Literal["keeper", "open", "clues"]


def normalize_clue_handout(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


class AuthoringFields(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @field_validator("*", mode="before")
    @classmethod
    def trim_text(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class SceneMoment(AuthoringFields):
    starts: InvestigationStart
    description: str = Field(min_length=1, max_length=MAX_MOMENT_TEXT, pattern=r"^[^\r\n]+$")

    @field_validator("description")
    @classmethod
    def single_line(cls, value: str) -> str:
        if len(value.splitlines()) != 1:
            raise ValueError("每段变化只能写一行。")
        return value


class AuthoredScene(AuthoringFields):
    key: int = Field(ge=1, le=ROW_LIMITS["scene"])
    title: str = Field(min_length=1, max_length=120)
    summary: str = Field(min_length=1, max_length=1200)
    objective: str = Field(min_length=1, max_length=400)
    keeper_notes: str = Field(default="", max_length=2000)
    entry_policy: SceneEntryPolicy = "keeper"
    required_clues: list[int] = Field(default_factory=list, max_length=ROW_LIMITS["clue"])
    alternative_clue_routes: list[Annotated[
        list[Annotated[int, Field(ge=1, le=ROW_LIMITS["clue"], strict=True)]],
        Field(min_length=1, max_length=MAX_SCENE_CLUE_ROUTE_SIZE),
    ]] = Field(default_factory=list, max_length=MAX_SCENE_CLUE_ROUTES, exclude_if=lambda value: not value)
    known_at_start: bool = Field(default=False, strict=True, exclude_if=lambda value: not value)
    moments: tuple[SceneMoment, ...] = Field(default=(), max_length=MAX_SCENE_MOMENTS, exclude_if=lambda v: not v)

    @model_validator(mode="after")
    def validate_entry_policy(self) -> Self:
        times = [m.starts.case_minute for m in self.moments]
        if times != sorted(set(times)):
            raise ValueError(f"场景 {self.key} 的变化要按时间先后写，同一个时间只写一段。")
        if self.known_at_start and self.entry_policy != "open":
            raise ValueError(f"场景 {self.key} 想让全桌一开场就知道，“什么时候能去”要选“开场就能去”。")
        has_clue_requirements = bool(self.required_clues or self.alternative_clue_routes)
        if self.entry_policy == "clues" and not has_clue_requirements:
            raise ValueError(f"场景 {self.key} 要拿到线索才能去，但还没选是哪些线索。")
        if self.entry_policy != "clues" and has_clue_requirements:
            raise ValueError(f"场景 {self.key} 选了需要的线索，“什么时候能去”也要选“拿到指定线索后能去”。")
        if not distinct_clue_routes(self.required_clues, self.alternative_clue_routes):
            raise ValueError(f"场景 {self.key} 的线索条件有重复。同一条线索别既写在“都要拿到”里又写在某一组里，两组也别互相包含。")
        return self


class AuthoredClueSource(AuthoringFields):
    scene: int = Field(ge=1, le=ROW_LIMITS["scene"], strict=True)
    method: str = Field(min_length=1, max_length=MAX_CLUE_METHOD_LENGTH, pattern=r"^[^\r\n]+$")


class HandoutReading(AuthoringFields):
    """A module-specific reading threshold, never a general language rule."""

    language: str = Field(min_length=1, max_length=40, pattern=r"^[^\r\n:：（）()]+$")
    minimum: int = Field(ge=1, le=100, strict=True)
    interpreters: tuple[Annotated[int, Field(ge=1, le=ROW_LIMITS["npc"], strict=True)], ...] = Field(
        default=(), max_length=8, exclude_if=lambda v: not v,
    )
    study_scene: int | None = Field(default=None, ge=1, le=ROW_LIMITS["scene"], strict=True, exclude_if=lambda v: v is None)
    study_minutes: int | None = Field(default=None, ge=1, le=1440, strict=True, exclude_if=lambda v: v is None)
    study_difficulty: CheckDifficulty | None = Field(default=None, exclude_if=lambda v: v is None)
    study_extra_minutes: int | None = Field(default=None, ge=1, le=1440, strict=True, exclude_if=lambda v: v is None)

    @model_validator(mode="after")
    def validate_routes(self) -> Self:
        if self.language in {"外语", "母语", "其他语言"}:
            raise ValueError("写明是哪种语言，例如英语。")
        if len(self.interpreters) != len(set(self.interpreters)):
            raise ValueError("同一位译者选了两次。")
        if (self.study_scene is None) != (self.study_minutes is None):
            raise ValueError("去哪里查字典、要查多少分钟，要一起填。")
        if (self.study_difficulty is None) != (self.study_extra_minutes is None):
            raise ValueError("图书馆使用的难度和没掷过时再查多少分钟，要一起填。")
        if self.study_difficulty and not self.study_scene:
            raise ValueError("要掷图书馆使用，先填去哪里查、查多久。")
        if not self.interpreters and not self.study_scene:
            raise ValueError("看不懂外文的人也要有办法：选一位译者，或一个能查字典的地方。")
        return self


class LaterEdition(AuthoringFields):
    starts: InvestigationStart
    text: str = Field(min_length=1, max_length=MAX_CLUE_HANDOUT_LENGTH)

    @field_validator("text", mode="before")
    @classmethod
    def normalize_text(cls, value: object) -> object:
        return normalize_clue_handout(value) if isinstance(value, str) else value


class HandoutInsert(AuthoringFields):
    """An immutable copy per reader, or per visit to a changing exhibit."""

    title: str = Field(min_length=1, max_length=MAX_INSERT_TITLE)
    text: str = Field(min_length=1, max_length=MAX_CLUE_HANDOUT_LENGTH)
    requires_clue: int | None = Field(default=None, ge=1, le=ROW_LIMITS["clue"], strict=True, exclude_if=lambda v: v is None)
    revised_from: InvestigationStart | None = Field(default=None, exclude_if=lambda v: v is None)
    revised_text: str = Field(default="", max_length=MAX_CLUE_HANDOUT_LENGTH, exclude_if=lambda v: not v)
    reading: HandoutReading | None = Field(default=None, exclude_if=lambda v: v is None)
    observation_scene: int | None = Field(default=None, ge=1, le=ROW_LIMITS["scene"], strict=True, exclude_if=lambda v: v is None)
    later_editions: tuple[LaterEdition, ...] = Field(default=(), max_length=MAX_OBSERVATIONS - 2, exclude_if=lambda v: not v)

    @field_validator("text", "revised_text", mode="before")
    @classmethod
    def normalize_page(cls, value: object) -> object:
        return normalize_clue_handout(value) if isinstance(value, str) else value

    @model_validator(mode="after")
    def check_revision(self) -> Self:
        if bool(self.revised_text) != (self.revised_from is not None):
            raise ValueError("新版从哪天几点起、写了什么，要一起填。")
        if self.later_editions and not self.observation_scene:
            raise ValueError("有好几版时，要选能回哪里再看。")
        if self.observation_scene:
            if self.reading or not self.revised_from:
                raise ValueError("“能回哪里再看”只用于会换版、又不需要翻译的那一页。")
            previous = self.revised_from.case_minute
            for edition in self.later_editions:
                if edition.starts.case_minute <= previous:
                    raise ValueError("每一版的时间都要比上一版晚。")
                previous = edition.starts.case_minute
        return self

    def edition_text(self, number: int) -> str:
        if number == 1:
            return self.text
        if number == 2:
            return self.revised_text
        return self.later_editions[number - 3].text


class AuthoredClue(AuthoringFields):
    key: int = Field(ge=1, le=ROW_LIMITS["clue"])
    title: str = Field(min_length=1, max_length=120)
    text: str = Field(min_length=1, max_length=1200)
    player_handout: str = Field(default="", max_length=MAX_CLUE_HANDOUT_LENGTH, exclude_if=lambda value: not value)
    handout_insert: HandoutInsert | None = Field(default=None, exclude_if=lambda v: v is None)
    revisit_scene: int | None = Field(default=None, ge=1, le=ROW_LIMITS["scene"], strict=True, exclude_if=lambda v: v is None)
    revisit_prompt: str = Field(default="", max_length=240, exclude_if=lambda v: not v)
    core_clue_flag: bool = Field(default=True, strict=True)
    primary_scene: int = Field(ge=1, le=ROW_LIMITS["scene"])
    alternate_scene: int | None = Field(default=None, ge=1, le=ROW_LIMITS["scene"])
    primary_method: str = Field(min_length=1, max_length=MAX_CLUE_METHOD_LENGTH)
    alternate_method: str = Field(default="", max_length=MAX_CLUE_METHOD_LENGTH)
    fail_forward: str = Field(default="", max_length=600)
    additional_sources: list[AuthoredClueSource] = Field(
        default_factory=list, max_length=MAX_ADDITIONAL_CLUE_SOURCES, exclude_if=lambda value: not value,
    )

    @field_validator("player_handout", mode="before")
    @classmethod
    def normalize_handout_newlines(cls, value: object) -> object:
        return normalize_clue_handout(value) if isinstance(value, str) else value

    @property
    def source_pairs(self) -> tuple[tuple[int, str], ...]:
        primary = ((self.primary_scene, self.primary_method),)
        alternate = ((self.alternate_scene, self.alternate_method),) if self.alternate_scene is not None else ()
        return (*primary, *alternate, *((source.scene, source.method) for source in self.additional_sources))

    @property
    def source_scene_keys(self) -> set[int]:
        return {scene for scene, _ in self.source_pairs}

    @model_validator(mode="after")
    def distinct_paths(self) -> Self:
        if bool(self.revisit_prompt) != bool(self.revisit_scene):
            raise ValueError("让玩家回现场，要写回哪里和提醒的问题。")
        if self.revisit_scene and self.handout_insert and self.handout_insert.observation_scene:
            raise ValueError("“回现场再查”和“换版后回去看”只能选一种。")
        if self.handout_insert and not self.player_handout:
            raise ValueError("要有夹在里面的一页，先写交给玩家的原文。")
        if self.core_clue_flag and (self.alternate_scene is None or not self.alternate_method or not self.fail_forward):
            raise ValueError("核心线索要能在两个地方找到，也要写掷骰失败时怎么办。")
        if (self.alternate_scene is not None) != bool(self.alternate_method):
            raise ValueError("另一个能找到的地方和怎么找到，要么都填，要么都不填。")
        if self.alternate_scene is not None and (self.primary_scene == self.alternate_scene or self.primary_method == self.alternate_method):
            raise ValueError("两个找到它的地方和办法要不一样。")
        methods = [method for _, method in self.source_pairs]
        if len(set(methods)) != len(methods):
            raise ValueError("找到它的办法有重复。")
        return self


class AuthoredNPC(AuthoringFields):
    key: int = Field(ge=1, le=ROW_LIMITS["npc"])
    name: str = Field(min_length=1, max_length=80)
    role: str = Field(min_length=1, max_length=200)
    motive: str = Field(min_length=1, max_length=600)
    boundary: str = Field(min_length=1, max_length=600)
    tells: str = Field(default="", max_length=600, exclude_if=lambda value: not value)  # One line for each thing they say when asked.
    initial_scene: int | None = Field(default=None, ge=1, le=ROW_LIMITS["scene"])
    initial_attitude: str = Field(default="", max_length=120)
    combat_profile: NpcCombatPreparation | None = Field(default=None, exclude_if=lambda value: value is None)

    @field_serializer("combat_profile")
    def export_preparation(self, value: ScenarioNpcCombatProfile | None) -> dict[str, object] | None:
        return value.model_dump(mode="json", exclude_computed_fields=True) if value is not None else None


SearchRef = Annotated[int, Field(ge=1, le=ROW_LIMITS["search"], strict=True)]


class AuthoredAfterword(AuthoringFields):
    outcome: int = Field(ge=1, le=ROW_LIMITS["result"], strict=True)
    text: AfterwordText


class AuthoredEnding(AuthoringFields):
    key: int = Field(ge=1, le=ROW_LIMITS["ending"])
    title: str = Field(min_length=1, max_length=120)
    outcome: Literal["resolved", "failed", "partial", "abandoned"] = "resolved"
    epilogue: str = Field(min_length=1, max_length=1200)
    recommendation_priority: EndingPriority | None = Field(default=None, exclude_if=lambda value: value is None)
    personal_afterwords: list[AuthoredAfterword] = Field(
        default_factory=list, max_length=MAX_ENDING_AFTERWORDS, exclude_if=lambda value: not value,
    )
    follow_up: str = Field(default="", max_length=600)
    keeper_notes: str = Field(default="", max_length=1200)
    required_clues: list[int] = Field(default_factory=list, max_length=ROW_LIMITS["clue"])
    required_timed_events: list[Annotated[int, Field(ge=1, le=ROW_LIMITS["timed"], strict=True)]] = Field(
        default_factory=list, max_length=ROW_LIMITS["timed"], exclude_if=lambda value: not value,
    )
    required_outcomes: list[Annotated[int, Field(ge=1, le=ROW_LIMITS["result"], strict=True)]] = Field(
        default_factory=list, max_length=ROW_LIMITS["result"], exclude_if=lambda value: not value,
    )
    simultaneous_outcomes: list[Annotated[int, Field(ge=1, le=ROW_LIMITS["result"], strict=True)]] = Field(
        default_factory=list, max_length=4, exclude_if=lambda value: not value,
    )
    joint_outcome: int | None = Field(
        default=None, ge=1, le=ROW_LIMITS["result"], strict=True, exclude_if=lambda v: v is None,
    )
    joint_successes: list[SearchRef] = Field(default_factory=list, max_length=ROW_LIMITS["npc"], exclude_if=lambda v: not v)
    joint_failures: list[SearchRef] = Field(default_factory=list, max_length=ROW_LIMITS["npc"], exclude_if=lambda v: not v)
    excluded_outcomes: list[Annotated[int, Field(ge=1, le=ROW_LIMITS["result"], strict=True)]] = Field(
        default_factory=list, max_length=ROW_LIMITS["result"], exclude_if=lambda value: not value,
    )
    alternative_outcome_routes: list[Annotated[
        list[Annotated[int, Field(ge=1, le=ROW_LIMITS["result"], strict=True)]],
        Field(min_length=1, max_length=MAX_ENDING_OUTCOME_ROUTE_SIZE),
    ]] = Field(default_factory=list, max_length=MAX_ENDING_OUTCOME_ROUTES, exclude_if=lambda value: not value)

    def compile_fronts(self, prefix: str) -> JointFronts | None:
        keys = self.joint_successes + self.joint_failures
        if bool(keys) != bool(self.joint_outcome):
            raise ValueError("现场的决定和同伴的查访，要一起选。")
        if not keys:
            return None
        if len(keys) != len(set(keys)):
            raise ValueError("同一次查访不能既要查到又要没查到。")
        return JointFronts(
            scene_beat_id=f"{prefix}.outcome.{self.joint_outcome}",
            searches={f"{prefix}.search.{key}": "met" if key in self.joint_successes else "missed" for key in keys},
        )

    @property
    def all_required_outcomes(self) -> list[int]:
        required = [*self.required_outcomes, *self.simultaneous_outcomes]
        if self.joint_outcome:
            required.append(self.joint_outcome)
        return list(dict.fromkeys(required))


class AuthoredKeeperOutcome(AuthoringFields):
    key: int = Field(ge=1, le=ROW_LIMITS["result"], strict=True)
    scene: int = Field(ge=1, le=ROW_LIMITS["scene"], strict=True)
    title: str = Field(min_length=1, max_length=120)
    keeper_note: str = Field(min_length=1, max_length=600)
    first_steps: str = Field(default="", max_length=MAX_FIRST_STEPS, exclude_if=lambda value: not value)
    reporter_npc: int | None = Field(
        default=None, ge=1, le=ROW_LIMITS["npc"], strict=True, exclude_if=lambda value: value is None,
    )
    deadline_timed_event: int | None = Field(
        default=None, ge=1, le=ROW_LIMITS["timed"], strict=True, exclude_if=lambda value: value is None,
    )
    required_clues: list[Annotated[int, Field(ge=1, le=ROW_LIMITS["clue"], strict=True)]] = Field(
        default_factory=list, max_length=ROW_LIMITS["clue"], exclude_if=lambda value: not value,
    )
    anywhere: bool = Field(default=False, strict=True, exclude_if=lambda value: not value)
    # Once the book is burnt, nobody reads it aloud any more.
    ruled_out_by: list[Annotated[int, Field(ge=1, le=ROW_LIMITS["result"], strict=True)]] = Field(
        default_factory=list, max_length=ROW_LIMITS["result"], exclude_if=lambda value: not value,
    )
    requires_player_declaration: bool = Field(default=False, strict=True, exclude_if=lambda value: not value)
    requires_all_player_declarations: bool = Field(default=False, strict=True, exclude_if=lambda value: not value)
    requires_scene_player_declarations: bool = Field(default=False, strict=True, exclude_if=lambda value: not value)
    personal_ending_group: str = Field(
        default="", strict=True, max_length=MAX_PERSONAL_ENDING_GROUP, exclude_if=lambda value: not value,
    )

    @model_validator(mode="after")
    def player_choice_cannot_be_reported(self) -> Self:
        if self.requires_all_player_declarations and (self.requires_player_declaration or self.personal_ending_group):
            raise ValueError("“全队都要决定”不能和别的决定方式、个人结局一起选。")
        if self.requires_scene_player_declarations and (
            self.requires_player_declaration or self.requires_all_player_declarations or self.personal_ending_group
        ):
            raise ValueError("“在场的每个人都要决定”不能和别的决定方式、个人结局一起选。")
        if self.personal_ending_group and not self.requires_player_declaration:
            raise ValueError("个人结局要勾“要有一名在场玩家亲口决定”。")
        if self.reporter_npc is not None and (
            self.requires_player_declaration or self.requires_all_player_declarations or self.requires_scene_player_declarations
        ):
            raise ValueError("要玩家亲口决定的结果，不能靠人物事后报信。")
        if self.anywhere and (self.reporter_npc is not None or self.requires_player_declaration or self.requires_all_player_declarations
                              or self.requires_scene_player_declarations):
            raise ValueError("勾了“在哪儿都算”，就不能再要求谁亲口决定，或由谁事后报信。")
        check_first_steps(self.first_steps)
        return self


class AuthoredNpcSchedule(AuthoringFields):
    key: int = Field(ge=1, le=ROW_LIMITS["schedule"])
    npc: int = Field(ge=1, le=ROW_LIMITS["npc"], strict=True)
    expected_origin_scene: int | None = Field(default=None, ge=1, le=ROW_LIMITS["scene"], strict=True)
    target_scene: int = Field(ge=1, le=ROW_LIMITS["scene"], strict=True)
    game_day: int = Field(ge=1, le=9999, strict=True)
    hour: int = Field(ge=0, le=23, strict=True)
    minute: int = Field(ge=0, le=59, strict=True)
    title: str = Field(min_length=1, max_length=120)
    keeper_note: str = Field(min_length=1, max_length=600)

    def compile(self, prefix: str) -> NpcScheduleTemplate:
        return NpcScheduleTemplate(
            plan_id=f"{prefix}.schedule.{self.key}", npc_id=f"{prefix}.npc.{self.npc}",
            expected_origin_scene_id=f"{prefix}.scene.{self.expected_origin_scene}" if self.expected_origin_scene is not None else None,
            target_scene_id=f"{prefix}.scene.{self.target_scene}", game_day=self.game_day,
            minute_of_day=self.hour * 60 + self.minute, title=self.title, keeper_note=self.keeper_note,
        )


class AuthoredTimedPlot(AuthoringFields):
    key: int = Field(ge=1, le=ROW_LIMITS["timed"], strict=True)
    scene: int | None = Field(ge=1, le=ROW_LIMITS["scene"], strict=True)
    game_day: int = Field(ge=1, le=9999, strict=True)
    hour: int = Field(ge=0, le=23, strict=True)
    minute: int = Field(ge=0, le=59, strict=True)
    title: str = Field(min_length=1, max_length=120)
    keeper_note: str = Field(min_length=1, max_length=600)
    clock_checkpoint: bool = Field(default=False, strict=True, exclude_if=lambda value: not value)
    individual_narration: bool = Field(default=False, strict=True, exclude_if=lambda value: not value)
    decision_group: str = Field(default="", strict=True, max_length=MAX_PERSONAL_ENDING_GROUP, exclude_if=lambda v: not v)
    additional_decision_scenes: list[Annotated[int, Field(ge=1, le=ROW_LIMITS["scene"], strict=True)]] = Field(
        default_factory=list, max_length=ROW_LIMITS["scene"] - 1, exclude_if=lambda v: not v,
    )
    memory_question: str = Field(default="", strict=True, max_length=240, exclude_if=lambda v: not v)
    track_branch: TimedTrackBranch | None = Field(default=None, exclude_if=lambda value: value is None)
    shared_branch: TimedSharedBranch | None = Field(default=None, exclude_if=lambda value: value is None)

    @field_validator("memory_question", mode="before")
    @classmethod
    def normalize_question(cls, value: object) -> object:
        return normalize_clue_handout(value) if isinstance(value, str) else value

    def compile(self, prefix: str) -> TimedPlotPlan:
        return TimedPlotPlan(
            plan_id=f"{prefix}.timed.{self.key}", scene_id=f"{prefix}.scene.{self.scene}" if self.scene is not None else None,
            game_day=self.game_day, minute_of_day=self.hour * 60 + self.minute, title=self.title, keeper_note=self.keeper_note,
            clock_checkpoint=self.clock_checkpoint, individual_narration=self.individual_narration,
            decision_group=self.decision_group, memory_question=self.memory_question,
            additional_decision_scene_ids=[f"{prefix}.scene.{key}" for key in self.additional_decision_scenes],
            track_branch=self.track_branch, shared_branch=self.shared_branch,
        )


class AuthoredNpcInvestigation(AuthoringFields):
    key: int = Field(ge=1, le=ROW_LIMITS["search"], strict=True)
    npc: int = Field(ge=1, le=ROW_LIMITS["npc"], strict=True)
    partner: int | None = Field(default=None, ge=1, le=ROW_LIMITS["npc"], strict=True, exclude_if=lambda v: v is None)
    scene: int = Field(ge=1, le=ROW_LIMITS["scene"], strict=True)
    clue: int | None = Field(default=None, ge=1, le=ROW_LIMITS["clue"], strict=True)
    title: str = Field(min_length=1, max_length=120)
    assignment: str = Field(min_length=1, max_length=600)
    skill: str = Field(min_length=1, max_length=80)
    skill_value: int = Field(ge=1, le=99, strict=True)
    difficulty: CheckDifficulty = CheckDifficulty.REGULAR
    dice_modifier: int = Field(default=0, ge=-2, le=2, strict=True)
    duration_minutes: int = Field(ge=1, le=1440, strict=True)
    requires_witnessed_promise: bool = Field(default=False, strict=True, exclude_if=lambda value: not value)
    briefing_clue: int | None = Field(default=None, ge=1, le=ROW_LIMITS["clue"], strict=True, exclude_if=lambda v: v is None)
    briefing_routes: list[Annotated[
        list[Annotated[int, Field(ge=1, le=ROW_LIMITS["clue"], strict=True)]],
        Field(min_length=1, max_length=MAX_SCENE_CLUE_ROUTE_SIZE),
    ]] = Field(default_factory=list, max_length=MAX_SCENE_CLUE_ROUTES, exclude_if=lambda v: not v)
    guarded_reply: str = Field(default="", max_length=600, exclude_if=lambda v: not v)
    ready_reply: str = Field(default="", max_length=600, exclude_if=lambda v: not v)
    approach: NpcApproach | None = Field(default=None, exclude_if=lambda v: v is None)
    previous_search: int | None = Field(default=None, ge=1, le=ROW_LIMITS["search"], strict=True, exclude_if=lambda v: v is None)
    after_result: InvestigationBranch | None = Field(default=None, exclude_if=lambda v: v is None)
    earliest_start: InvestigationStart | None = Field(default=None, exclude_if=lambda v: v is None)
    latest_start: InvestigationStart | None = Field(default=None, exclude_if=lambda v: v is None)
    reply_delay_minutes: int = Field(default=0, ge=0, le=MAX_REPLY_DELAY, strict=True, exclude_if=lambda v: not v)
    midway_message: str | None = Field(default=None, min_length=1, max_length=400, exclude_if=lambda v: v is None)

    def compile(self, prefix: str) -> NpcInvestigationPlan:
        return NpcInvestigationPlan(
            plan_id=f"{prefix}.search.{self.key}", npc_id=f"{prefix}.npc.{self.npc}", scene_id=f"{prefix}.scene.{self.scene}",
            partner_id=f"{prefix}.npc.{self.partner}" if self.partner else None,
            clue_id=f"{prefix}.clue.{self.clue}" if self.clue is not None else None,
            title=self.title, assignment=self.assignment, skill=self.skill, skill_value=self.skill_value,
            difficulty=self.difficulty, dice_modifier=self.dice_modifier, duration_minutes=self.duration_minutes,
            requires_witnessed_promise=self.requires_witnessed_promise,
            required_briefing_clue_id=f"{prefix}.clue.{self.briefing_clue}" if self.briefing_clue else None,
            briefing_routes=[[f"{prefix}.clue.{key}" for key in path] for path in self.briefing_routes],
            guarded_reply=self.guarded_reply, ready_reply=self.ready_reply, approach=self.approach,
            previous_plan_id=f"{prefix}.search.{self.previous_search}" if self.previous_search else None,
            after_result=self.after_result,
            earliest_start=self.earliest_start, latest_start=self.latest_start, reply_delay_minutes=self.reply_delay_minutes,
            midway_message=self.midway_message,
        )


class ScenarioAuthoringDraft(AuthoringFields):
    format: Literal["coc-original-scenario/v1"] = AUTHORING_FORMAT
    title: str = Field(min_length=1, max_length=120)
    hook: str = Field(min_length=1, max_length=1200)
    keeper_truth: str = Field(min_length=1, max_length=4000)
    suggested_campaign_era: CampaignEra | None = Field(default=None, exclude_if=lambda value: value is None)
    suggested_investigation_rule: InvestigationRule | None = Field(default=None, exclude_if=lambda value: value is None)
    suggested_companion_rest: CompanionRestRule | None = Field(default=None, exclude_if=lambda value: value is None)
    suggested_opening_date: CalendarDate | None = Field(default=None, exclude_if=lambda value: value is None)
    suggested_opening_time: str | None = Field(
        default=None, min_length=5, max_length=5, pattern=r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$",
        exclude_if=lambda value: value is None,
    )
    investigator_tracks: list[ScenarioInvestigatorTrack] = Field(
        default_factory=list, max_length=MAX_INVESTIGATOR_TRACKS, exclude_if=lambda value: not value,
    )
    shared_tracks: list[ScenarioSharedTrack] = Field(
        default_factory=list, max_length=ROW_LIMITS["shared"], exclude_if=lambda value: not value,
    )
    case_ties: list[ScenarioCaseTie] = Field(
        default_factory=list, max_length=ROW_LIMITS["tie"], exclude_if=lambda value: not value,
    )
    scenes: list[AuthoredScene] = Field(min_length=2, max_length=ROW_LIMITS["scene"])
    clues: list[AuthoredClue] = Field(min_length=1, max_length=ROW_LIMITS["clue"])
    npcs: list[AuthoredNPC] = Field(default_factory=list, max_length=ROW_LIMITS["npc"])
    endings: list[AuthoredEnding] = Field(min_length=1, max_length=ROW_LIMITS["ending"])
    npc_schedule: list[AuthoredNpcSchedule] = Field(default_factory=list, max_length=ROW_LIMITS["schedule"], exclude_if=lambda value: not value)
    timed_plot: list[AuthoredTimedPlot] = Field(default_factory=list, max_length=ROW_LIMITS["timed"], exclude_if=lambda value: not value)
    travel_estimates: list[AuthoredTravelEstimate] = Field(default_factory=list, max_length=MAX_TRAVEL_ESTIMATES,
                                                          exclude_if=lambda value: not value)
    npc_investigation_plans: list[AuthoredNpcInvestigation] = Field(default_factory=list, max_length=ROW_LIMITS["search"], exclude_if=lambda value: not value)
    keeper_outcomes: list[AuthoredKeeperOutcome] = Field(
        default_factory=list, max_length=ROW_LIMITS["result"], exclude_if=lambda value: not value,
    )

    @model_validator(mode="after")
    def validate_references(self) -> Self:
        for entries in (self.scenes, self.clues, self.npcs, self.endings, self.npc_schedule, self.timed_plot,
                        self.npc_investigation_plans, self.keeper_outcomes, self.investigator_tracks, self.shared_tracks,
                        self.case_ties):
            keys = [entry.key for entry in entries]
            if len(set(keys)) != len(keys):
                raise ValueError("有两条用了同一个编号，请重新打开草稿。")
        validate_case_ties(self.case_ties, self.investigator_tracks)
        scenes = {entry.key for entry in self.scenes}
        validate_travel_estimates(self.travel_estimates, scene_keys=scenes)
        clues = {entry.key for entry in self.clues}
        core_clues = {entry.key for entry in self.clues if entry.core_clue_flag}
        clue_locations = {clue.key: clue.source_scene_keys for clue in self.clues}
        npc_keys = {npc.key for npc in self.npcs}
        for clue in self.clues:
            if clue.revisit_scene and clue.revisit_scene not in scenes:
                raise ValueError(f"线索 {clue.key} 要回去的地方还没写。")
            if clue.handout_insert and (location := clue.handout_insert.observation_scene) and location not in scenes:
                raise ValueError(f"线索 {clue.key} 换版后回去看的地方还没写。")
            if clue.handout_insert and (reading := clue.handout_insert.reading):
                if not set(reading.interpreters) <= npc_keys:
                    raise ValueError(f"线索 {clue.key} 选的译者还没写。")
                if reading.study_scene is not None and reading.study_scene not in scenes:
                    raise ValueError(f"线索 {clue.key} 查字典的地方还没写。")
            if clue.handout_insert and (required := clue.handout_insert.requires_clue) is not None:
                if required == clue.key or required not in clues:
                    raise ValueError(f"线索 {clue.key} “还要先知道哪条线索”要选另一条已经写好的。")
            if not clue_locations[clue.key] <= scenes:
                raise ValueError(f"线索 {clue.key} 能找到的地方还没写。")
        for npc in self.npcs:
            if npc.initial_scene is not None and npc.initial_scene not in scenes:
                raise ValueError(f"人物 {npc.key} 一开始在的地方还没写。")
        for plan in self.timed_plot:
            if plan.scene is not None and plan.scene not in scenes:
                raise ValueError(f"定时事件 {plan.key} 发生的地方还没写。")
            if plan.track_branch:
                if not plan.individual_narration:
                    raise ValueError(f"定时事件 {plan.key} 按个人计数给提示，要勾“一个一个私下告诉在场的人”。")
                plan.track_branch.track(self.investigator_tracks)
            if plan.shared_branch:
                plan.shared_branch.track(self.shared_tracks)
        if any(p.decision_group or p.additional_decision_scenes or p.memory_question for p in self.timed_plot):
            plans = [p.compile("authoring") for p in self.timed_plot]
            validate_memory_prompt(plans)
            validate_decision_groups(
                plans,
                ((o.personal_ending_group, f"authoring.scene.{o.scene}",
                  f"authoring.timed.{o.deadline_timed_event}" if o.deadline_timed_event else None)
                 for o in self.keeper_outcomes),
            )
        validate_npc_schedule_templates(
            [plan.compile("authoring") for plan in self.npc_schedule],
            scene_ids={f"authoring.scene.{key}" for key in scenes},
            initial_locations={f"authoring.npc.{npc.key}": f"authoring.scene.{npc.initial_scene}" if npc.initial_scene is not None else None for npc in self.npcs},
        )
        if self.npc_investigation_plans:
            validate_npc_investigation_plans(
                [plan.compile("authoring") for plan in self.npc_investigation_plans],
                npc_ids={f"authoring.npc.{npc.key}" for npc in self.npcs},
                scene_clue_ids={f"authoring.scene.{key}": {f"authoring.clue.{clue.key}" for clue in self.clues
                    if key in clue_locations[clue.key]} for key in scenes},
            )
        entry_routes = {scene.key: complete_clue_routes(scene.required_clues, scene.alternative_clue_routes)
                        for scene in self.scenes}
        for key, routes in entry_routes.items():
            refs = {ref for route in routes for ref in route}
            if not refs <= clues:
                raise ValueError(f"场景 {key} 需要的线索里有一条还没写。")
            if not refs <= core_clues:
                raise ValueError("场景和结局只能要求核心线索。把那条线索改成核心线索，或者去掉这个条件。")
        if self.scenes[0].entry_policy == "clues":
            raise ValueError("开场地点不能要求先拿到线索。")
        # Manual locations are deliberately reachable with a Keeper decision.
        # A clue gate must have a route that does not depend on its own unlock.
        def obtainable_clues(reachable: set[int], excluded_clue: int | None = None) -> set[int]:
            return {key for key, locations in clue_locations.items() if key != excluded_clue and locations & reachable}

        def reachable_without(excluded_clue: int | None = None, *, blocked_scene: int | None = None) -> set[int]:
            reachable = {scene.key for scene in self.scenes if scene.entry_policy != "clues"}
            for _ in self.scenes:
                obtainable = obtainable_clues(reachable, excluded_clue)
                expanded = reachable | {key for key, routes in entry_routes.items() if key != blocked_scene
                                        and any(set(route) <= obtainable for route in routes)}
                if expanded == reachable:
                    break
                reachable = expanded
            return reachable

        blocked = scenes - reachable_without()
        if blocked:
            raise ValueError("这些场景永远去不了：" + "、".join(f"场景 {key}" for key in sorted(blocked))
                             + "。需要的线索只能在它们自己里面找到，请在别处也放一份。")
        for key, routes in entry_routes.items():
            if len(routes) > 1:
                obtainable = obtainable_clues(reachable_without(blocked_scene=key))
                for index, route in enumerate(routes, 1):
                    if not set(route) <= obtainable:
                        raise ValueError(f"场景 {key} 的第 {index} 组线索要先进去才找得到。"
                                         "请在别处也放一份。")
        for clue in self.clues:
            if clue.core_clue_flag and not clue_locations[clue.key] <= reachable_without(clue.key):
                raise ValueError(f"核心线索 {clue.key} 放在了要先拿到它才能去的地方。"
                                 "请换一个不靠它也能去的地方。")
        timed_events = {plan.key for plan in self.timed_plot}
        personal_events = {plan.key for plan in self.timed_plot if plan.individual_narration}
        outcomes = {outcome.key for outcome in self.keeper_outcomes}
        personal_endings = {outcome.key for outcome in self.keeper_outcomes if outcome.personal_ending_group}
        for outcome in self.keeper_outcomes:
            if outcome.scene not in scenes:
                raise ValueError(f"重大结果 {outcome.key} 发生的地方还没写。")
            if outcome.reporter_npc is not None and outcome.reporter_npc not in npc_keys:
                raise ValueError(f"重大结果 {outcome.key} 事后报信的人还没写。")
            if outcome.deadline_timed_event is not None and outcome.deadline_timed_event not in timed_events:
                raise ValueError(f"重大结果 {outcome.key} 要赶在前面的那件定时事件还没写。")
            if len(set(outcome.required_clues)) != len(outcome.required_clues) or set(outcome.required_clues) - core_clues:
                raise ValueError(f"重大结果 {outcome.key} 要求知道的线索，得是已经写好的核心线索，也不能重复。")
            if len(set(outcome.ruled_out_by)) != len(outcome.ruled_out_by) or set(outcome.ruled_out_by) - (outcomes - {outcome.key}):
                raise ValueError(f"重大结果 {outcome.key} 的“这些做成了就办不成”里，要写别的、已经写好的重大结果，也不能重复。")
        group_sites = {row.key: row.scene for row in self.keeper_outcomes if row.requires_scene_player_declarations}
        choices = set(group_sites) | {row.key for row in self.keeper_outcomes if row.requires_player_declaration}
        check_ending_priorities(ending.recommendation_priority for ending in self.endings)
        if all(ending.simultaneous_outcomes for ending in self.endings):
            raise ValueError("至少要有一个不用分头行动也能达成的结局。")
        for ending in self.endings:
            check_afterword_refs([row.outcome for row in ending.personal_afterwords], choices, ending.excluded_outcomes)
            check_simultaneous_sites(ending.simultaneous_outcomes, group_sites)
            if len(set(ending.required_clues)) != len(ending.required_clues) or not set(ending.required_clues).issubset(clues):
                raise ValueError(f"结局 {ending.key} 要拿到的线索里有重复，或有一条还没写。")
            if not set(ending.required_clues).issubset(core_clues):
                raise ValueError("场景和结局只能要求核心线索。把那条线索改成核心线索，或者去掉这个条件。")
            required_events = set(ending.required_timed_events)
            if len(required_events) != len(ending.required_timed_events) or not required_events <= timed_events:
                raise ValueError(f"结局 {ending.key} 要发生过的定时事件里有重复，或有一件还没写。")
            if required_events & personal_events:
                raise ValueError("结局不能要求只对个人说的定时事件。")
            required_outcomes = set(ending.required_outcomes)
            if len(required_outcomes) != len(ending.required_outcomes) or not required_outcomes <= outcomes:
                raise ValueError(f"结局 {ending.key} 要发生的重大结果里有重复，或有一个还没写。")
            if fronts := ending.compile_fronts("authoring"):
                scene_id = next((f"authoring.scene.{row.scene}" for row in self.keeper_outcomes
                                 if row.key == ending.joint_outcome and row.requires_scene_player_declarations), None)
                fronts.check_locations(scene_id, (plan.compile("authoring") for plan in self.npc_investigation_plans))
            required_outcomes = set(ending.all_required_outcomes)
            excluded_outcomes = set(ending.excluded_outcomes)
            if len(excluded_outcomes) != len(ending.excluded_outcomes) or not excluded_outcomes <= outcomes:
                raise ValueError(f"结局 {ending.key} 不能发生的重大结果里有重复，或有一个还没写。")
            if excluded_outcomes & required_outcomes:
                raise ValueError(f"结局 {ending.key} 同一个重大结果不能既要发生又不能发生。")
            references = required_outcomes | excluded_outcomes | {key for route in ending.alternative_outcome_routes for key in route}
            if references & personal_endings:
                raise ValueError(f"结局 {ending.key} 不能要求个人结局。")
            if ending.alternative_outcome_routes:
                routes = [frozenset(route) for route in ending.alternative_outcome_routes]
                if len(routes) < 2 or len(set(routes)) != len(routes):
                    raise ValueError(f"结局 {ending.key} “任意一组”里至少要有两组，而且不能一样。")
                for items, route in zip(ending.alternative_outcome_routes, routes, strict=True):
                    if len(items) != len(route) or not route <= outcomes or route & required_outcomes:
                        raise ValueError(f"结局 {ending.key} “任意一组”里有重复，或有一个还没写。都要发生的写在上面就够了。")
                    if route & excluded_outcomes:
                        raise ValueError(f"结局 {ending.key} 不能发生的重大结果，也写在了“任意一组”里。")
                if any(left < right for left in routes for right in routes):
                    raise ValueError(f"结局 {ending.key} “任意一组”里，有一组包含了另一组。")
        return self

    def portable_json(self) -> str:
        # Bound new modules without making older embedded authoring sources unreadable.
        payload = self.model_dump_json(exclude_computed_fields=True)
        if len(payload.encode("utf-8")) > MAX_CONTENT_BYTES:
            raise ValueError("剧本太长了（最多 256 KB）。可以拆成前后两场。")
        return payload

    def compile(self, namespace: str) -> ScenarioScaffold:
        self.portable_json()
        from coc_runner.domain.models import (
            ScenarioScaffold, ScenarioScene, ScenarioClue, ScenarioNPC, ScenarioBeat,
            ScenarioConclusion, SceneObjective, BeatCondition, KeeperOutcomeSpec, VisibilityScope,
        )

        if len(namespace) != 32 or any(char not in "0123456789abcdef" for char in namespace):
            raise ValueError("页面过期了，请重新打开。")
        prefix = f"original.{namespace}"
        def scene_id(key: int) -> str:
            return f"{prefix}.scene.{key}"

        def clue_id(key: int) -> str:
            return f"{prefix}.clue.{key}"
        first = self.scenes[0]
        clue_locations = {clue.key: clue.source_scene_keys for clue in self.clues}
        scenes = [ScenarioScene(
            scene_id=scene_id(scene.key), title=scene.title, summary=scene.summary,
            revealed=scene.key == first.key or scene.known_at_start,
            entry_policy=scene.entry_policy,
            entry_clue_ids=[clue_id(key) for key in scene.required_clues],
            entry_clue_routes=[[clue_id(key) for key in route] for route in scene.alternative_clue_routes],
            linked_clue_ids=[clue_id(clue.key) for clue in self.clues
                             if scene.key in clue_locations[clue.key]],
            scene_objectives=[SceneObjective(objective_id=f"{prefix}.objective.{scene.key}", text=scene.objective)],
            keeper_notes=([self.keeper_truth] if scene.key == first.key else [])
            + ([scene.keeper_notes] if scene.keeper_notes else []),
        ) for scene in self.scenes]
        # Clues remain Keeper-only until explicitly revealed through the existing review workflow.
        clues = [ScenarioClue(
            clue_id=clue_id(clue.key), title=clue.title, text=clue.text,
            visibility_scope=VisibilityScope.KP_ONLY, core_clue_flag=clue.core_clue_flag,
            alternate_paths=[method for _, method in clue.source_pairs],
            fail_forward_text=clue.fail_forward or None,
        ) for clue in self.clues]
        beats = [ScenarioBeat(
            beat_id=f"{prefix}.beat.{clue.key}", title=f"查清：{clue.title}"[:120],
            start_unlocked=True, scene_objective=clue.primary_method,
            complete_conditions=BeatCondition.model_validate({"clue_discovered": {"clue_id": clue_id(clue.key)}}),
        ) for clue in self.clues if clue.core_clue_flag]
        beats.extend(ScenarioBeat(
            beat_id=f"{prefix}.outcome.{outcome.key}", title=outcome.title, start_unlocked=True,
            block_conditions=BeatCondition.model_validate({"any_of": [
                {"beat_status_is": {"beat_id": f"{prefix}.outcome.{key}", "status": "completed"}} for key in outcome.ruled_out_by]})
            if outcome.ruled_out_by else None,
            keeper_confirmation_required=True,
            keeper_outcome=KeeperOutcomeSpec(
                scene_id=scene_id(outcome.scene), anywhere=outcome.anywhere, keeper_note=outcome.keeper_note, first_steps=outcome.first_steps,
                reporter_npc_id=f"{prefix}.npc.{outcome.reporter_npc}" if outcome.reporter_npc is not None else None,
                deadline_timed_plot_id=(f"{prefix}.timed.{outcome.deadline_timed_event}"
                                        if outcome.deadline_timed_event is not None else None),
                required_evidence_clue_ids=[clue_id(key) for key in outcome.required_clues],
                requires_player_declaration=outcome.requires_player_declaration,
                requires_all_player_declarations=outcome.requires_all_player_declarations,
                requires_scene_player_declarations=outcome.requires_scene_player_declarations,
                personal_ending_group=outcome.personal_ending_group,
            ),
        ) for outcome in self.keeper_outcomes)
        return ScenarioScaffold(
            scenario_id=prefix, title=self.title, hook=self.hook,
            starting_location=first.title, start_scene_id=scene_id(first.key),
            tags=["原创", AUTHORING_TAG], language_preference="zh-CN",
            authoring_source=self.model_copy(deep=True),
            npc_schedule=[plan.compile(prefix) for plan in self.npc_schedule],
            timed_plot=[plan.compile(prefix) for plan in self.timed_plot],
            npc_investigation_plans=[plan.compile(prefix) for plan in self.npc_investigation_plans],
            scenes=scenes, clues=clues, beats=beats,
            npcs=[ScenarioNPC(npc_id=f"{prefix}.npc.{npc.key}", name=npc.name,
                              role=npc.role, keeper_notes=[npc.motive, npc.boundary],
                              tells=[line.strip() for line in npc.tells.splitlines() if line.strip()],
                              initial_attitude=npc.initial_attitude or "neutral",
                              combat_profile=npc.combat_profile.model_copy(deep=True) if npc.combat_profile else None,
                              initial_scene_id=scene_id(npc.initial_scene) if npc.initial_scene is not None else None)
                  for npc in self.npcs],
            conclusions=[ScenarioConclusion(
                conclusion_id=f"{prefix}.ending.{ending.key}", title=ending.title,
                outcome=ending.outcome, public_epilogue=ending.epilogue,
                recommendation_priority=ending.recommendation_priority,
                afterword_by_beat_id={
                    f"{prefix}.outcome.{row.outcome}": row.text for row in ending.personal_afterwords
                },
                public_follow_up_hook=ending.follow_up or None,
                keeper_notes=[ending.keeper_notes] if ending.keeper_notes else [],
                required_discovered_clue_ids=[clue_id(key) for key in ending.required_clues],
                required_narrated_timed_plot_ids=[f"{prefix}.timed.{key}" for key in ending.required_timed_events],
                required_completed_beat_ids=[f"{prefix}.outcome.{key}" for key in ending.all_required_outcomes],
                simultaneous_beat_ids=[f"{prefix}.outcome.{key}" for key in ending.simultaneous_outcomes],
                joint_fronts=ending.compile_fronts(prefix),
                excluded_keeper_outcome_ids=[f"{prefix}.outcome.{key}" for key in ending.excluded_outcomes],
                alternative_keeper_outcome_routes=[
                    [f"{prefix}.outcome.{key}" for key in route] for route in ending.alternative_outcome_routes
                ],
            ) for ending in self.endings],
        )


def export_authored_draft(scenario: ScenarioScaffold) -> ScenarioAuthoringDraft:
    """Export authored module content only, never session ownership, knowledge or runtime state."""
    if scenario.authoring_source is None:
        raise ValueError("这个剧本不能单独下载。要备份整场游戏，请用“下载存档”。")
    return scenario.authoring_source.model_copy(deep=True)
