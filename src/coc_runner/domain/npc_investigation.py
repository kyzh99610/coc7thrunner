from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from hashlib import sha256
from typing import TYPE_CHECKING, Annotated, Literal, Self
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator

from coc_runner.domain.canonical_state import NpcRuntimeState, WorldTimeState
from coc_runner.domain.chase import ChaseStatus
from coc_runner.domain.check_difficulty import CheckDifficulty, meets_difficulty
from coc_runner.domain.combat import CombatStatus
from coc_runner.domain.dice import D100Roll, InvestigationRule, evaluate_d100_roll
from coc_runner.domain.npc_conversation import NpcConversationKind, NpcConversationRecord, NpcConversationStatus
from coc_runner.domain.npc_letter import AddressedReport
from coc_runner.domain.npc_seek import VisitPlan
from coc_runner.domain.scenario_authoring_limits import MAX_SCENE_CLUE_ROUTES, MAX_SCENE_CLUE_ROUTE_SIZE
from coc_runner.domain.scenario_clue_routes import complete_clue_routes, distinct_clue_routes
from coc_runner.domain.world_time import MINUTES_PER_DAY, format_world_time

if TYPE_CHECKING:
    from coc_runner.domain.models import SessionState


MAX_NPC_INVESTIGATIONS = 128
MAX_REPLY_DELAY = 7 * MINUTES_PER_DAY
InvestigationBranch = Literal["met", "missed", "either"]


class NpcSearchChoice(BaseModel):
    """A private preference, never a witness, a promise or permission to depart."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    npc_id: str = Field(min_length=1, max_length=160)
    plan_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,159}$")
    selected: bool = Field(strict=True)
    favor_record_id: str | None = Field(default=None, min_length=1, max_length=80, exclude_if=lambda v: v is None)


class InvestigationStart(BaseModel):
    """A minute on the case calendar, not a UTC timestamp or the campaign day number."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    day: int = Field(ge=1, le=9999, strict=True)
    time: str = Field(pattern=r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$")

    @property
    def case_minute(self) -> int:
        hour, minute = map(int, self.time.split(":"))
        return (self.day - 1) * MINUTES_PER_DAY + hour * 60 + minute

    def elapsed_at(self, clock: WorldTimeState) -> int:
        opening = (clock.minute_of_day - clock.elapsed_minutes_total) % MINUTES_PER_DAY
        return self.case_minute - opening

    def label(self, clock: WorldTimeState | None) -> str:
        if not clock or not clock.clock_configured:
            return f"本案第 {self.day} 日 {self.time}"
        offset = self.elapsed_at(clock) - clock.elapsed_minutes_total
        days, minute = divmod(clock.minute_of_day + offset, MINUTES_PER_DAY)
        return format_world_time(game_day=clock.game_day + days, minute_of_day=minute)


class NpcInvestigationSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    npc_id: str = Field(min_length=1, max_length=160)
    assignment: str = Field(min_length=1, max_length=600)
    skill: str = Field(min_length=1, max_length=80)
    skill_value: int = Field(ge=1, le=99, strict=True)
    difficulty: CheckDifficulty
    dice_modifier: int = Field(default=0, ge=-2, le=2, strict=True)
    duration_minutes: int = Field(ge=1, le=1440, strict=True)
    midway_message: str | None = Field(default=None, min_length=1, max_length=400, exclude_if=lambda v: v is None)
    reply_delay_minutes: int = Field(default=0, ge=0, le=MAX_REPLY_DELAY, strict=True, exclude_if=lambda v: not v)
    clue_id: str | None = Field(default=None, min_length=1, max_length=160)

    @model_validator(mode="after")
    def check_midway_window(self) -> Self:
        if self.midway_message and self.duration_minutes < 2:
            raise ValueError("设置中途报信的查访至少需要 2 分钟。")
        return self

    @property
    def halfway_minutes(self) -> int:
        return (self.duration_minutes + 1) // 2


class NpcApproach(BaseModel):
    """An optional, private opening line for the Keeper, never a promise."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, frozen=True)
    line: str = Field(min_length=1, max_length=600)
    wait_minutes: int = Field(ge=0, le=MAX_REPLY_DELAY, strict=True)
    personal_stance: str | None = Field(default=None, min_length=1, max_length=120, exclude_if=lambda v: v is None)
    requires_kept_pledge: bool = Field(default=False, strict=True, exclude_if=lambda v: not v)


class NpcSearchTeam(NpcInvestigationSpec):
    """A partner contributes time and presence, not another roll or a new audience."""

    partner_id: str | None = Field(default=None, min_length=1, max_length=160, exclude_if=lambda v: v is None)

    @property
    def npc_ids(self) -> tuple[str, ...]:
        return (self.npc_id, self.partner_id) if self.partner_id else (self.npc_id,)


class NpcInvestigationPlan(NpcSearchTeam):
    """Private module preparation, not a registered or timed task."""

    plan_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,159}$")
    scene_id: str = Field(min_length=1, max_length=160)
    title: str = Field(min_length=1, max_length=120)
    requires_witnessed_promise: bool = Field(default=False, strict=True, exclude_if=lambda value: not value)
    required_briefing_clue_id: str | None = Field(
        default=None, min_length=1, max_length=120, exclude_if=lambda value: value is None,
    )
    briefing_routes: list[Annotated[
        list[Annotated[str, Field(min_length=1, max_length=120)]], Field(min_length=1, max_length=MAX_SCENE_CLUE_ROUTE_SIZE),
    ]] = Field(default_factory=list, max_length=MAX_SCENE_CLUE_ROUTES, exclude_if=lambda value: not value)
    guarded_reply: str = Field(default="", max_length=600, exclude_if=lambda value: not value)
    ready_reply: str = Field(default="", max_length=600, exclude_if=lambda value: not value)
    approach: NpcApproach | None = Field(default=None, exclude_if=lambda value: value is None)
    previous_plan_id: str | None = Field(default=None, min_length=1, max_length=160, exclude_if=lambda v: v is None)
    after_result: InvestigationBranch | None = Field(default=None, exclude_if=lambda v: v is None)
    earliest_start: InvestigationStart | None = Field(default=None, exclude_if=lambda v: v is None)
    latest_start: InvestigationStart | None = Field(default=None, exclude_if=lambda v: v is None)

    @property
    def briefing_paths(self) -> tuple[tuple[str, ...], ...]:
        common = [self.required_briefing_clue_id] if self.required_briefing_clue_id else []
        return complete_clue_routes(common, self.briefing_routes)

    @property
    def personal_invitation(self) -> bool:
        return bool(self.approach and self.approach.requires_kept_pledge)

    @model_validator(mode="after")
    def paired_condition(self) -> Self:
        if self.partner_id == self.npc_id:
            raise ValueError("执行人和协作人须是两位不同的 NPC。")
        paths = self.briefing_paths
        if self.approach and (not (paths or self.personal_invitation) or not self.requires_witnessed_promise):
            raise ValueError("主动搭话须指定出示材料或要求本人守约，并勾选须当面约定。搭话本身不算答应。")
        if len(paths) == 1 and len(set(paths[0])) != len(paths[0]):
            raise ValueError("同组出示材料不能重复。")
        if len(paths) > 1 and not distinct_clue_routes([], paths):
            raise ValueError("同组出示材料不能重复，不同组合不能重复或完全包含另一组。")
        if bool(self.guarded_reply) != bool(self.ready_reply) or (self.ready_reply and not paths):
            raise ValueError("请先指定出示材料，并同时填写材料不足和齐备时的两句备选回答。")
        if (self.previous_plan_id is None) != (self.after_result is None):
            raise ValueError("请同时选择上一项查访和衔接条件；独立查访则两项都留空。")
        if self.earliest_start and self.latest_start and self.earliest_start.case_minute > self.latest_start.case_minute:
            raise ValueError("查访最晚出发时间不能早于最早出发时间。")
        return self

    def start_blocker(self, clock: WorldTimeState | None, *, at_elapsed: int | None = None) -> str | None:
        if not self.earliest_start and not self.latest_start:
            return None
        if not clock or not clock.clock_configured:
            return "请先确认本案的游戏时钟"
        elapsed = clock.elapsed_minutes_total if at_elapsed is None else at_elapsed
        if self.earliest_start and elapsed < self.earliest_start.elapsed_at(clock):
            return f"尚未开放，最早 {self.earliest_start.label(clock)} 出发"
        if self.latest_start and elapsed > self.latest_start.elapsed_at(clock):
            return f"已错过出发时段（最晚 {self.latest_start.label(clock)}），请改走其他调查路径"
        return None


def validate_promise_assignment(
    session: SessionState, plan_id: str, *, npc_id: str, kind: NpcConversationKind, witnesses: list[str],
    invitation: NpcConversationRecord | None = None,
) -> None:
    plan = next((plan for plan in session.scenario.npc_investigation_plans if plan.plan_id == plan_id), None)
    if not plan or not plan.requires_witnessed_promise or plan.npc_id != npc_id:
        raise ValueError("请选择这位 NPC 在本场需要当面约定的查访方案。")
    if kind != NpcConversationKind.PROMISE or not witnesses:
        raise ValueError("请将本人答复记为约定，并确认有调查员在场听到；证言或私档不能授权查访。")
    if plan.personal_invitation and (
        not invitation or invitation.approach_plan_id != plan_id or invitation.heard_by_actor_ids != witnesses
    ):
        raise ValueError("请先由守约者本人在原地私下引用这次邀约，再确认人物是否答应查访。")
    if any(record.investigation_plan_id == plan_id for record in session.npc_conversations):
        raise ValueError("本次查访已有约定，请在原记录下跟进，不要重复登记。")


def investigation_promise_blocker(plan: NpcInvestigationPlan, record: NpcConversationRecord | None) -> str | None:
    if not plan.requires_witnessed_promise:
        return None
    if record is None or record.investigation_plan_id != plan.plan_id or record.npc_id != plan.npc_id:
        return "等待 NPC 当面答应这项查访"
    if record.status != NpcConversationStatus.OPEN:
        return "原约定已结束或已履行，请先核对当事人意愿并跟进原约定"
    return None


def require_investigation_promise(session: SessionState, plan_id: str | None) -> None:
    if plan_id is None:
        return
    plan = next((p for p in session.scenario.npc_investigation_plans if p.plan_id == plan_id), None)
    if plan is None:
        raise ValueError("找不到这次查访的原方案。")
    record = next((r for r in session.npc_conversations if r.investigation_plan_id == plan_id), None)
    if blocker := investigation_promise_blocker(plan, record):
        raise ValueError(blocker + "。")


@dataclass(frozen=True)
class BriefingProgress:
    missing: tuple[tuple[str, ...], ...] = ()
    record_ids: tuple[str, ...] = ()

    def missing_after(self, offered: set[str]) -> tuple[tuple[str, ...], ...]:
        """Preview an offer without treating it as a confirmed exchange."""
        remaining = tuple(tuple(key for key in path if key not in offered) for path in self.missing)
        return remaining if all(remaining) else ()

    @property
    def receipt(self) -> dict[str, object]:
        if len(self.record_ids) == 1:
            return {"briefing_record_id": self.record_ids[0]}
        return {"briefing_record_ids": list(self.record_ids)} if self.record_ids else {}


def investigation_briefing(
    plan: NpcInvestigationPlan, conversations: list[NpcConversationRecord],
) -> BriefingProgress:
    """Choose the first complete authored path, citing each actual exchange only once."""
    paths = plan.briefing_paths
    if not paths:
        return BriefingProgress()
    seen = {key: row.record_id for row in conversations if row.npc_id == plan.npc_id for key in row.briefed_clue_ids}
    for path in paths:
        if all(key in seen for key in path):
            return BriefingProgress(record_ids=tuple(dict.fromkeys(seen[key] for key in path)))
    return BriefingProgress(missing=tuple(tuple(key for key in path if key not in seen) for path in paths))


def check_independent_investigation(
    plans: list[NpcInvestigationPlan], spec: NpcInvestigationSpec, scene_id: str,
) -> None:
    """An improvised task must not silently replace a reserved clue search."""
    for plan in plans:
        if not (plan.partner_id or plan.briefing_paths or plan.requires_witnessed_promise or plan.previous_plan_id
                or plan.earliest_start or plan.latest_start or plan.reply_delay_minutes):
            continue
        if spec.npc_id not in plan.npc_ids or plan.scene_id != scene_id:
            continue
        if ((plan.clue_id is not None and spec.clue_id == plan.clue_id)
                or "".join(spec.assignment.split()) == "".join(plan.assignment.split())):
            if plan.earliest_start or plan.latest_start or plan.reply_delay_minutes:
                raise ValueError("这项查访或指定线索已有出发或回信时间约定，请按原方案登记。")
            if plan.previous_plan_id:
                raise ValueError("这项查访或指定线索有前置查访条件，请按原方案登记。")
            if plan.partner_id:
                raise ValueError("这项查访需两人配合，请按原方案核对双方意愿和地点。")
            if plan.briefing_paths:
                raise ValueError("这项查访或指定线索须核对当面出示记录，请按原方案登记。")
            raise ValueError("该人物在此地的这项查访或指定线索已有当面约定要求，请按原方案登记。")


def validate_npc_investigation_plans(
    plans: list[NpcInvestigationPlan], *, npc_ids: set[str], scene_clue_ids: dict[str, set[str]],
) -> None:
    by_id = {plan.plan_id: plan for plan in plans}
    available = set().union(*scene_clue_ids.values())
    if len(by_id) != len(plans):
        raise ValueError("NPC 查访方案编号不能重复。")
    for plan in plans:
        if not npc_ids.issuperset(plan.npc_ids) or plan.scene_id not in scene_clue_ids:
            raise ValueError("NPC 查访方案须引用本剧本已登记的人物和场景。")
        if plan.clue_id is not None and plan.clue_id not in scene_clue_ids[plan.scene_id]:
            raise ValueError("NPC 查访方案关联的线索须在该场景已有查访路径。")
        if any(not available.issuperset(path) for path in plan.briefing_paths):
            raise ValueError("当面出示的材料须是本案中有调查路径的线索。")
        seen = {plan.plan_id}
        chain = []
        previous = plan.previous_plan_id
        while previous:
            if previous in seen:
                raise ValueError("前置查访不能指向自身或形成循环。")
            parent = by_id.get(previous)
            if not parent or parent.npc_id != plan.npc_id:
                raise ValueError("上一项查访须是同一位 NPC 在本剧本中的方案。")
            seen.add(previous)
            chain.append(parent)
            previous = parent.previous_plan_id
        if plan.latest_start and chain:
            earliest = 0
            for parent in reversed(chain):
                if parent.earliest_start:
                    earliest = max(earliest, parent.earliest_start.case_minute)
                earliest += parent.duration_minutes + parent.reply_delay_minutes
            if earliest > plan.latest_start.case_minute:
                raise ValueError(f"「{plan.title}」最晚出发时间早于前置查访最早可能取得结果的时间。")


class MidwayReply(BaseModel):
    """One recipient's proposed words. The Keeper's private event records what happened."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True, str_strip_whitespace=True)
    revision: str = Field(default_factory=lambda: f"reply-{uuid4().hex}", pattern=r"^reply-[a-f0-9]{32}$")
    words: str = Field(min_length=1, max_length=240)
    decision: Literal["pending", "missed", "delivered", "helped"] = "pending"
    event_id: str | None = Field(default=None, pattern=r"^event-[a-f0-9]{32}$")

    @model_validator(mode="after")
    def require_review(self) -> Self:
        if (self.decision == "pending") != (self.event_id is None):
            raise ValueError("回信须与守秘人裁定一一对应。")
        return self

    def evidence(self, letter_id: str) -> dict[str, str]:
        return {"letter": letter_id, "revision": self.revision,
                "digest": sha256(self.words.encode()).hexdigest()}


class MidwayReceipt(BaseModel):
    """Keeper-side link to exactly one message, independent of the eventual result."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    event_id: str = Field(min_length=1, max_length=160)
    elapsed: int = Field(ge=1, strict=True)
    recipients: tuple[str, ...] = Field(min_length=1, max_length=4)
    text: str = Field(min_length=1, max_length=400)
    replies: dict[str, MidwayReply] = Field(default_factory=dict, max_length=4, exclude_if=lambda v: not v)

    @property
    def has_pending(self) -> bool:
        return any(r.decision == "pending" for r in self.replies.values())


class InvestigationBreak(BaseModel):
    """A Keeper-confirmed interval excluded from the NPC's work, not the shared clock."""

    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)
    stopped_at: int = Field(ge=0, strict=True)
    stop_event_id: str = Field(min_length=1, max_length=160)
    reason: str = Field(min_length=1, max_length=300)
    resumed_at: int | None = Field(default=None, ge=0, strict=True)
    resume_event_id: str | None = Field(default=None, min_length=1, max_length=160)

    @model_validator(mode="after")
    def validate_pair(self) -> Self:
        if ((self.resumed_at is None) != (self.resume_event_id is None)
                or self.resumed_at is not None and self.resumed_at < self.stopped_at):
            raise ValueError("查访续办回执或时间不符。")
        return self


class NpcInvestigation(NpcSearchTeam):
    investigation_rule: InvestigationRule = Field(
        default=InvestigationRule.STANDARD, exclude_if=lambda value: value == InvestigationRule.STANDARD,
    )
    task_id: str = Field(default_factory=lambda: f"npc-search-{uuid4().hex}", pattern=r"^npc-search-[0-9a-f]{32}$")
    scene_id: str = Field(min_length=1, max_length=160)
    start_elapsed: int = Field(ge=0, strict=True)
    due_day: int = Field(ge=1, strict=True)
    due_minute: int = Field(ge=0, le=1439, strict=True)
    status: Literal["pending", "suspended", "rolled", "reported", "cancelled", "withheld"] = "pending"
    breaks: tuple[InvestigationBreak, ...] = Field(default=(), exclude_if=lambda v: not v)
    roll: D100Roll | None = None
    resolution_event_id: str | None = Field(default=None, min_length=1, max_length=160)
    report_event_id: str | None = Field(default=None, min_length=1, max_length=160)
    midway_receipt: MidwayReceipt | None = Field(default=None, exclude_if=lambda v: v is None)
    letter: AddressedReport | None = Field(default=None, exclude_if=lambda v: v is None)
    seek: VisitPlan | None = Field(default=None, exclude_if=lambda v: v is None)
    report_elapsed: int | None = Field(default=None, ge=0, strict=True, exclude_if=lambda v: v is None)
    source_plan_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,159}$", exclude_if=lambda value: value is None)
    withheld_event_id: str | None = Field(default=None, min_length=1, max_length=160, exclude_if=lambda value: value is None)

    @property
    def addressed_report(self) -> AddressedReport | None:
        return self.seek.invitation if self.seek else self.letter

    @model_validator(mode="after")
    def consistent_result(self) -> Self:
        if self.seek and (self.letter or self.status not in {"rolled", "reported"}
                          or self.status == "reported" and not self.seek.invitation):
            raise ValueError("找人邀谈仅限已结算的单次回报，不能同时留信。")
        if self.letter and self.status not in {"rolled", "reported"}:
            raise ValueError("仅已结算的查访可以留信。")
        if self.partner_id and (not self.source_plan_id or self.partner_id == self.npc_id):
            raise ValueError("协作查访须来自指定不同人物的模组方案。")
        cursor = self.start_elapsed
        remaining = self.duration_minutes
        for index, gap in enumerate(self.breaks):
            remaining -= gap.stopped_at - cursor
            if gap.stopped_at < cursor or remaining <= 0:
                raise ValueError("只能在查访仍进行时暂停。")
            if gap.resumed_at is None:
                if index != len(self.breaks) - 1 or self.status not in {"suspended", "cancelled"}:
                    raise ValueError("中断的查访须先续办。")
            else:
                cursor = gap.resumed_at
        if self.status == "suspended" and (not self.breaks or self.breaks[-1].resumed_at is not None):
            raise ValueError("暂停查访缺少中断记录。")
        receipt = self.midway_receipt
        if receipt and (not self.midway_message or not self.in_midway_window(receipt.elapsed)
                        or len(set(receipt.recipients)) != len(receipt.recipients)):
            raise ValueError("中途报信的接收者或时间不符。")
        if receipt and (not receipt.replies.keys() <= set(receipt.recipients)
                        or self.effective_modifier > min(2, self.dice_modifier + 1)):
            raise ValueError("每封信只能由收件人回复，同一查访至多采纳一次奖励，净奖励不超过两骰。")
        if ((self.roll is not None) != (self.status in {"rolled", "reported", "withheld"})
                or (self.resolution_event_id is not None) != (self.status not in {"pending", "suspended"})
                or (self.report_event_id is not None) != (self.status == "reported")
                or (self.withheld_event_id is not None) != (self.status == "withheld")):
            raise ValueError("NPC 调查的状态与回执不一致。")
        if (self.report_elapsed is not None) != (self.status == "reported" and self.reply_delay_minutes > 0):
            raise ValueError("延时查访的回报时间与状态不符。")
        if self.report_elapsed is not None and self.report_elapsed < self.reply_elapsed:
            raise ValueError("不能在收到回信前回报查访结果。")
        if self.roll and (self.roll.target != self.skill_value
                          or self.roll.bonus_dice != max(0, self.effective_modifier)
                          or self.roll.penalty_dice != max(0, -self.effective_modifier)
                          or self.roll.outcome != evaluate_d100_roll(
                              self.roll.total, self.skill_value, rule=self.investigation_rule)):
            raise ValueError("NPC 调查的骰点与已登记的检定不一致。")
        return self

    @property
    def effective_modifier(self) -> int:
        replies = self.midway_receipt.replies if self.midway_receipt else {}
        return self.dice_modifier + sum(r.decision == "helped" for r in replies.values())

    @property
    def can_reward_reply(self) -> bool:
        return self.effective_modifier == self.dice_modifier and self.dice_modifier < 2

    @property
    def succeeded(self) -> bool:
        return self.roll is not None and meets_difficulty(self.roll.outcome, self.difficulty)

    @property
    def due_elapsed(self) -> int:
        return self.start_elapsed + self.duration_minutes + sum(
            gap.resumed_at - gap.stopped_at for gap in self.breaks if gap.resumed_at is not None
        )

    def worked_minutes(self, elapsed: int) -> int:
        worked = elapsed - self.start_elapsed
        for gap in self.breaks:
            if gap.stopped_at >= elapsed:
                break
            end = min(elapsed, gap.resumed_at) if gap.resumed_at is not None else elapsed
            worked -= end - gap.stopped_at
        return max(0, min(worked, self.duration_minutes))

    def in_midway_window(self, elapsed: int) -> bool:
        return self.halfway_minutes <= self.worked_minutes(elapsed) < self.duration_minutes

    def can_send_midway(self, clock: WorldTimeState | None) -> bool:
        return bool(self.status == "pending" and self.midway_message and not self.midway_receipt
                    and clock and clock.clock_configured and self.in_midway_window(clock.elapsed_minutes_total))

    def timing_points(self, now: int) -> Iterator[tuple[int, str]]:
        if self.status == "pending":
            end = self.due_elapsed
            if self.midway_message and not self.midway_receipt and now < end:
                yield end - self.duration_minutes + self.halfway_minutes, "中途报信"
            yield end, "可结算"
        elif self.status == "rolled" and self.reply_delay_minutes:
            yield self.reply_elapsed, "收到回信"

    @property
    def reply_elapsed(self) -> int:
        return self.due_elapsed + self.reply_delay_minutes

    def reply_label(self) -> str:
        days, minute = divmod(self.due_minute + self.reply_delay_minutes, MINUTES_PER_DAY)
        return format_world_time(game_day=self.due_day + days, minute_of_day=minute)

    def awaiting_reply(self, clock: WorldTimeState | None) -> bool:
        return self.reply_delay_minutes > 0 and (
            not clock or not clock.clock_configured or clock.elapsed_minutes_total < self.reply_elapsed
        )

    def validate_timing(self, plan: NpcInvestigationPlan | None, clock: WorldTimeState | None) -> None:
        if not (self.partner_id or self.breaks or self.midway_message or self.reply_delay_minutes
                or plan and (plan.earliest_start or plan.latest_start)):
            return
        if not clock or not clock.clock_configured or self.start_elapsed > clock.elapsed_minutes_total:
            raise ValueError("查访出发时间与本场时钟不符。")
        offset, minute = divmod(clock.minute_of_day - clock.elapsed_minutes_total + self.due_elapsed, MINUTES_PER_DAY)
        if (self.due_day, self.due_minute) != (clock.game_day + offset, minute):
            raise ValueError("查访到点时间与本场时钟不符。")
        if self.roll and self.due_elapsed > clock.elapsed_minutes_total:
            raise ValueError("不能提前结算查访。")
        if self.report_elapsed is not None and self.report_elapsed > clock.elapsed_minutes_total:
            raise ValueError("查访回报时间超出本场时钟。")
        if self.status == "withheld" and self.awaiting_reply(clock):
            raise ValueError("收到回信后才能选择仅留私档。")
        if plan and plan.start_blocker(clock, at_elapsed=self.start_elapsed):
            raise ValueError("查访出发时间不在原方案指定时段。")


def joint_searches(session: SessionState) -> set[str]:
    return {key for ending in session.scenario.conclusions if ending.joint_fronts
            for key in ending.joint_fronts.searches}


def next_joint_pause(session: SessionState) -> int | None:
    clock = session.canonical_state.world_time_state if session.canonical_state else None
    if not clock or not clock.clock_configured:
        return None
    now = clock.elapsed_minutes_total
    plans = joint_searches(session)
    stops = (at - now for task in session.npc_investigations if task.source_plan_id in plans
             for at, _ in task.timing_points(now) if at > now)
    return min(stops, default=None)


def next_investigation_pause(
    clock: WorldTimeState | None, tasks: Iterable[NpcInvestigation], *,
    priority_minutes: int | None = None, joint_minutes: int | None = None,
) -> int | None:
    """Combine future paced search stops with the Keeper's next pinned reminder."""
    if not clock or not clock.clock_configured:
        return None
    now = clock.elapsed_minutes_total
    pauses = [at - now for task in tasks if task.midway_message
              for at, _ in task.timing_points(now) if at > now]
    pauses.extend(stop for stop in (priority_minutes, joint_minutes) if stop is not None and stop > 0)
    return min(pauses, default=None)


def investigation_branch_blocker(
    plan: NpcInvestigationPlan, tasks: Mapping[str, NpcInvestigation],
    *, plans: Mapping[str, NpcInvestigationPlan] | None = None, clock: WorldTimeState | None = None,
) -> str | None:
    if not plan.previous_plan_id:
        return None
    previous = tasks.get(plan.previous_plan_id)
    if previous is None:
        # For a longer route, distinguish waiting from a path already ruled out upstream.
        if plans:
            step = plans[plan.previous_plan_id]
            for _ in range(len(plans)):
                if (clock and clock.clock_configured and step.latest_start
                        and step.latest_start.elapsed_at(clock) < clock.elapsed_minutes_total):
                    return "更早的查访已错过出发时段，本路线不适用"
                if not step.previous_plan_id:
                    break
                if step.previous_plan_id in tasks:
                    parent = tasks[step.previous_plan_id]
                    if parent.roll and parent.awaiting_reply(clock):
                        return "等待更早的查访收到回信"
                    if parent.status == "cancelled" or (parent.roll and investigation_branch_blocker(step, tasks, clock=clock)):
                        return "更早的查访已取消或未满足分支条件，本路线不适用"
                    break
                step = plans[step.previous_plan_id]
        return "等待上一项查访"
    if previous.status == "cancelled":
        return "上一项已取消，不算检定失败"
    if previous.roll is None:
        return "等待上一项结算检定"
    if previous.awaiting_reply(clock):
        return f"等待上一项回信，预计 {previous.reply_label()}"
    if plan.after_result == "met" and not previous.succeeded:
        return "上一项未达标，本分支不适用"
    if plan.after_result == "missed" and previous.succeeded:
        return "上一项已达标，本分支不适用"
    return None


def report_text(npc_name: str, delivery: str, narration: str) -> str:
    if delivery == "visit":
        return f"{npc_name}找到你，单独告诉你：{narration}"
    if delivery == "letter":
        return f"{npc_name}留给你的信：{narration}"
    lead = "赶来碰面，带回消息" if delivery == "rendezvous" else "回报"
    return f"{npc_name}{lead}：{narration}"


def _validate_report_statements(session: SessionState, origins: set[str]) -> None:
    """A testimony can be carried into another case, but here its audience must match the delivery."""
    statements = {r.record_id: r for r in session.npc_conversations if r.report_delivery}
    reports = {t.report_event_id: t for t in session.npc_investigations if t.report_event_id}
    if not statements and not reports:
        return
    for event in session.timeline:
        task = reports.get(event.event_id)
        key = event.structured_payload.get("npc_conversation_record_id")
        if task is None or key is None:
            continue
        record = statements.pop(key, None) if isinstance(key, str) else None
        if (record is None or not record.report_delivery or record.source_session_id not in origins
                or record.source_event_id != event.event_id or record.npc_id != task.npc_id
                or record.created_at != event.created_at or record.heard_by_actor_ids != event.visible_to
                or event.actor_id != session.keeper_id or event.actor_type.value != "keeper"
                or not event.is_authoritative or event.event_type.value != "manual_action"
                or event.visibility_scope.value != "shared_subset"
                or event.structured_payload.get("type") != "keeper_npc_investigation_report"
                or record.report_delivery != event.structured_payload.get("delivery")
                or record.npc_name != event.structured_payload.get("npc_name")
                or event.text != report_text(record.npc_name, record.report_delivery, record.text)):
            raise ValueError("查访证言与原回报的人物、原话或接收者不符。")
    if any(r.source_session_id in origins or r.source_event_id in reports for r in statements.values()):
        raise ValueError("查访证言缺少对应的本场回报。")


def _validate_departures(session: SessionState, plans: dict[str, NpcInvestigationPlan]) -> None:
    """Later conversations cannot retroactively satisfy an earlier departure."""
    required = {p.plan_id for p in plans.values() if p.briefing_paths or p.personal_invitation}
    if not required:
        return
    departures = {task.task_id: task for task in session.npc_investigations if task.source_plan_id in required}
    if not departures:
        return
    by_event = {r.source_event_id: r for r in session.npc_conversations if r.briefed_clue_id}
    promises = {r.source_event_id: r.investigation_plan_id for r in session.npc_conversations if r.investigation_plan_id}
    agreed: set[str] = set()
    heard: list[NpcConversationRecord] = []
    for event in session.timeline:
        if key := promises.get(event.event_id):
            agreed.add(key)
        if event.event_id in by_event:
            heard.append(by_event[event.event_id])
        payload = event.structured_payload
        if payload.get("type") != "keeper_npc_investigation_started":
            continue
        task = departures.pop(str(payload.get("task_id")), None)
        if task is None:
            continue
        plan = plans[task.source_plan_id]
        if plan.personal_invitation and plan.plan_id not in agreed:
            raise ValueError("查访出发前缺少守约者回应后的人物约定。")
        proof = investigation_briefing(plan, heard)
        receipt = {key: payload[key] for key in ("briefing_record_id", "briefing_record_ids") if key in payload}
        if (proof.missing or receipt != proof.receipt
                or event.actor_id != session.keeper_id or not event.is_authoritative
                or event.actor_type.value != "keeper" or event.event_type.value != "manual_action"
                or event.visibility_scope.value != "kp_only" or payload.get("source_plan_id") != plan.plan_id):
            raise ValueError("查访出发前缺少该人物对应的当面出示记录。")
    if departures:
        if any(plans[task.source_plan_id].personal_invitation for task in departures.values()):
            raise ValueError("守约邀约的查访缺少出发记录。")
        raise ValueError("需要当面出示的查访缺少出发记录。")


def validate_investigation_sequence(session: SessionState, *, origins: set[str]) -> None:
    """A restored branch needs the actual private roll, not a later report or a matching title."""
    _validate_report_statements(session, origins)
    plans = {plan.plan_id: plan for plan in session.scenario.npc_investigation_plans}
    _validate_departures(session, plans)
    parents = {plan.previous_plan_id for plan in plans.values() if plan.previous_plan_id}
    parents.update(joint_searches(session))
    verified_rolls = parents | {p.plan_id for p in plans.values() if p.partner_id}
    clock = session.canonical_state.world_time_state if session.canonical_state else None
    events = {event.event_id: event for event in session.timeline} if verified_rolls else {}
    earlier: dict[str, NpcInvestigation] = {}
    for task in session.npc_investigations:
        plan = plans.get(task.source_plan_id or "")
        task.validate_timing(plan, clock)
        if not plan:
            continue
        if blocker := investigation_branch_blocker(plan, earlier, clock=clock):
            raise ValueError(f"前置查访不符：{blocker}。")
        if plan.previous_plan_id:
            parent = earlier[plan.previous_plan_id]
            if task.start_elapsed < parent.reply_elapsed:
                raise ValueError("后续查访不能早于前置查访到点。")
        if plan.plan_id in verified_rolls and task.roll:
            event = events.get(task.resolution_event_id or "")
            if (not event or not event.is_authoritative or event.actor_id != session.keeper_id
                    or event.actor_type.value != "keeper" or event.visibility_scope.value != "kp_only"
                    or event.event_type.value != "manual_action"
                    or event.structured_payload.get("type") != "keeper_npc_investigation_rolled"
                    or event.structured_payload.get("task_id") != task.task_id
                    or event.structured_payload.get("source_plan_id") != plan.plan_id
                    or event.structured_payload.get("roll_total") != task.roll.total):
                raise ValueError("前置查访缺少匹配的 Keeper 私有检定记录。" if plan.plan_id in parents
                                 else "双人查访缺少匹配的 Keeper 私有检定记录。")
        earlier[plan.plan_id] = task


def npc_investigation_is_due(clock: WorldTimeState | None, task: NpcInvestigation) -> bool:
    return bool(task.status == "pending" and clock and clock.clock_configured
                and clock.elapsed_minutes_total >= task.due_elapsed)


def available_npc_for_investigation(session: SessionState, npc_id: str) -> NpcRuntimeState:
    runtime = session.canonical_state.npc_runtime.get(npc_id) if session.canonical_state else None
    if runtime is None or not any(npc.npc_id == npc_id for npc in session.scenario.npcs):
        raise LookupError("找不到本局已登记的 NPC。")
    if session.companion_care and (condition := session.companion_care.conditions.get(npc_id)):
        clock = session.canonical_state.world_time_state
        if not clock.clock_configured or condition.unavailable(clock.elapsed_minutes_total):
            raise ValueError("同伴正在休息或等待主持人裁定伤势，暂不能查访或回报。")
    combat, chase = session.combat_context, session.chase_context
    if (runtime.combat_status is not None and runtime.combat_status.value == "defeated"
            or combat is not None and combat.status == CombatStatus.ACTIVE
            and (npc_id in combat.selected_npc_ids or any(entry.actor_id == npc_id for entry in combat.turn_order))
            or chase is not None and chase.quarry_id == npc_id
            and chase.status in {ChaseStatus.SETUP, ChaseStatus.ACTIVE, ChaseStatus.AWAITING_KEEPER_RESOLUTION}):
        raise ValueError("此 NPC 正在冲突中或已失去行动能力，不能进行调查或回报。")
    return runtime


def partner_blocker(session: SessionState, search: NpcInvestigationPlan | NpcInvestigation) -> str | None:
    partner = search.partner_id
    if not partner:
        return None
    name = next(n.name for n in session.scenario.npcs if n.npc_id == partner)
    assigned = session.active_npc_searches.get(partner)
    if assigned and (not isinstance(search, NpcInvestigation) or assigned.task_id != search.task_id):
        return f"协作人{name}另有查访，请先暂停、结算或取消那一项"
    try:
        runtime = available_npc_for_investigation(session, partner)
    except (ValueError, LookupError) as exc:
        return f"协作人{name}：{exc}"
    if not runtime.present_in_scene or runtime.active_scene_id != search.scene_id:
        return f"协作人{name}不在查访地点，请先核对去向"
    return None
