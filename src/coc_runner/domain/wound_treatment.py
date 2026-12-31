from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from coc_runner.domain.check_difficulty import CheckDifficulty, difficulty_target, meets_difficulty
from coc_runner.domain.dice import RollOutcome, evaluate_d100_roll


WOUND_TREATMENT_RECEIPT = "keeper_wound_treatment_receipt"
TreatmentMethod = Literal["first_aid", "medicine", "stability_check"]
METHOD_LABELS = {"first_aid": "急救", "medicine": "医学", "stability_check": "看伤势"}
ACTION_LABELS = {"first_aid": "急救", "medicine": "治疗", "stability_check": "检查伤势"}
RULE_REFERENCE = "COC7th核心规则书v1.2.1.pdf · p46、p51、p95–96；房规 8.3"


class WoundTreatmentRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    record_id: str = Field(default_factory=lambda: f"treatment-{uuid4().hex}")
    method: TreatmentMethod
    caregiver_actor_id: str | None = None
    caregiver_name: str | None = None
    skill_value: int = Field(ge=1, le=100)
    roll_total: int = Field(ge=1, le=100)
    outcome: RollOutcome
    difficulty: CheckDifficulty
    success: bool
    healing_roll: int | None = Field(default=None, ge=1, le=3)
    hp_before: int = Field(ge=0)
    hp_after: int = Field(ge=0)
    hp_delta: int
    temporary_hit_point: bool
    needs_medical_care: bool
    injury_age_minutes: int | None = Field(default=None, ge=0)
    game_minute: int | None = Field(default=None, ge=0)
    treatment_minutes: int = Field(ge=0)
    pushed: bool = False
    cooperative_first_aid: bool = False
    dice_source: Literal["server", "table"]
    reason: str = Field(min_length=1, max_length=300)
    recorded_at: datetime


class WoundTreatmentState(BaseModel):
    model_config = ConfigDict(extra="forbid")

    injury_id: str = Field(default_factory=lambda: f"injury-{uuid4().hex}")
    injured_game_minute: int | None = Field(default=None, ge=0)
    first_aid_succeeded: bool = False
    medicine_succeeded: bool = False
    first_aid_attempted: bool = False
    medicine_attempted: bool = False
    temporary_hit_point: bool = False
    needs_medical_care: bool = False
    stabilized_game_minute: int | None = Field(default=None, ge=0)
    stabilized_injury_age_minutes: int | None = Field(default=None, ge=0)
    stability_checked_elapsed_minutes: int = Field(default=0, ge=0)
    last_medicine_game_minute: int | None = Field(default=None, ge=0)
    last_medicine_injury_age_minutes: int | None = Field(default=None, ge=0)
    medical_recovery_bonus_available: bool = False
    history: list[WoundTreatmentRecord] = Field(default_factory=list, max_length=50)


@dataclass(frozen=True, slots=True)
class TreatmentPlan:
    method: TreatmentMethod
    difficulty: CheckDifficulty
    injury_age_minutes: int | None
    game_minute: int | None
    stability_elapsed_minutes: int | None


def plan_wound_treatment(
    state: WoundTreatmentState, *, method: TreatmentMethod, hp: int, maximum: int,
    dying: bool, dead: bool, game_minute: int | None, injury_age_minutes: int | None,
    same_day: bool | None, treatment_minutes: int, pushed: bool,
    timing_confirmed: bool, stability_elapsed_minutes: int | None = None,
    cooperative_first_aid: bool = False, caregiver_actor_id: str | None = None, slipped_away: bool = False,
) -> TreatmentPlan:
    """Use table time, never wall time, and reject invalid work before any dice."""
    if dead or hp < 0 or hp > maximum:
        raise ValueError("他现在的状态不能这样治疗。")
    if slipped_away:
        raise ValueError("他没撑住。先决定是留一口气，还是确认死亡。")
    if not timing_confirmed:
        raise ValueError("没有保存，请再确认一次。")
    if cooperative_first_aid and (method != "first_aid" or pushed):
        raise ValueError("两人一起只能用在急救上，也不能和孤注一掷一起用。")
    if state.temporary_hit_point and hp != 1:
        raise ValueError("伤势记录对不上，请主持人先处理伤势。")
    age = injury_age_minutes
    if state.injured_game_minute is not None and game_minute is not None:
        age = game_minute - state.injured_game_minute
        if age < 0 or (injury_age_minutes is not None and injury_age_minutes != age):
            raise ValueError("受伤时间和剧情时间对不上。")
        same_day = (game_minute - treatment_minutes) // 1440 == state.injured_game_minute // 1440
    if method == "stability_check":
        if not state.temporary_hit_point or not state.needs_medical_care or pushed:
            raise ValueError("现在不用看伤势有没有恶化。")
        elapsed = stability_elapsed_minutes
        if game_minute is not None and state.stabilized_game_minute is not None:
            elapsed = game_minute - state.stabilized_game_minute
        if elapsed is None or elapsed < state.stability_checked_elapsed_minutes + 60:
            raise ValueError("要再过一个小时才能检查伤势。")
        return TreatmentPlan(method, CheckDifficulty.REGULAR, age, game_minute, state.stability_checked_elapsed_minutes + 60)
    if age is None or age < 0:
        raise ValueError("不知道这处伤是什么时候受的，请填受伤后过了多少分钟。")
    if hp >= maximum:
        raise ValueError("生命是满的，不用治疗。")
    if treatment_minutes > age:
        raise ValueError("治疗用的时间比受伤到现在还长，请改短一点。")
    if pushed:
        if not getattr(state, method + "_attempted"):
            raise ValueError("还没有失败过，不能孤注一掷。")
        if any(record.method == method and record.pushed for record in state.history):
            raise ValueError("这种治疗已经孤注一掷过了，不能再试。")
    if method == "first_aid":
        if age > 60 and not dying:
            raise ValueError("受伤超过一小时，急救没用了，请用医学。")
        if state.first_aid_succeeded and not dying:
            raise ValueError("这次的伤已经急救过了。")
        if cooperative_first_aid:
            attempts = [record for record in state.history if record.method == "first_aid"]
            if (len(attempts) != 1 or attempts[0].success or attempts[0].pushed
                    or not caregiver_actor_id or attempts[0].caregiver_actor_id == caregiver_actor_id
                    or attempts[0].game_minute != game_minute
                    or (game_minute is None and attempts[0].injury_age_minutes != age)):
                raise ValueError("要另一个人同时帮忙，而且只能帮一次。")
        if state.first_aid_attempted and not dying and not pushed and not cooperative_first_aid:
            raise ValueError("再试一次急救算孤注一掷，请先说好失败会怎样。")
        if pushed and dying:
            raise ValueError("濒死时可以一直抢救，不用孤注一掷。")
        difficulty = CheckDifficulty.REGULAR
    else:
        if dying:
            raise ValueError("濒死要先用急救稳定，医学不能替代抢救。")
        if treatment_minutes < 60 or same_day is None:
            raise ValueError("医学治疗至少一小时，还要选是不是受伤当天开始的。")
        if state.medicine_succeeded:
            raise ValueError("这次的伤已经治疗过了。")
        if state.medicine_attempted and not pushed:
            raise ValueError("再试一次医学算孤注一掷，请先说好失败会怎样。")
        if state.last_medicine_game_minute is not None and game_minute is not None:
            if game_minute - treatment_minutes < state.last_medicine_game_minute:
                raise ValueError("这段治疗时间已经算过了，要重新治疗。")
        elif state.last_medicine_injury_age_minutes is not None:
            if age - treatment_minutes < state.last_medicine_injury_age_minutes:
                raise ValueError("这段治疗时间已经算过了，要重新治疗。")
        if state.temporary_hit_point and game_minute is not None and state.stabilized_game_minute is not None:
            if game_minute - treatment_minutes < state.stabilized_game_minute:
                raise ValueError("要先用急救稳住伤势，才能做医学治疗。")
        elif state.temporary_hit_point and state.stabilized_injury_age_minutes is not None:
            if age - treatment_minutes < state.stabilized_injury_age_minutes:
                raise ValueError("要先用急救稳住伤势，才能做医学治疗。")
        difficulty = CheckDifficulty.REGULAR if same_day else CheckDifficulty.HARD
    return TreatmentPlan(method, difficulty, age, game_minute, None)


@dataclass(frozen=True, slots=True)
class TreatmentResolution:
    success: bool
    outcome: RollOutcome
    hp_after: int
    temporary_hit_point: bool
    needs_medical_care: bool
    dying_after: bool
    wake_up: bool
    clears_major_wound: bool


def resolve_wound_treatment(
    plan: TreatmentPlan, *, state: WoundTreatmentState, hp: int, maximum: int,
    dying: bool, skill_value: int, roll_total: int, healing_roll: int | None,
) -> TreatmentResolution:
    outcome = evaluate_d100_roll(roll_total, skill_value, needed=difficulty_target(skill_value, plan.difficulty))
    success = meets_difficulty(outcome, plan.difficulty)
    if plan.method == "medicine" and success:
        if healing_roll is None or not 1 <= healing_roll <= 3:
            raise ValueError("成功医学须提供 1D3 治疗出目。")
    elif healing_roll is not None:
        raise ValueError("治疗成功才能掷恢复骰。")
    after, temporary, needs_care, dying_after, wake = hp, state.temporary_hit_point, state.needs_medical_care, dying, False
    if plan.method == "stability_check":
        if not success:
            after, temporary, needs_care, dying_after = max(0, hp - 1), False, True, True
    elif success:
        after = min(maximum, hp + (1 if plan.method == "first_aid" else int(healing_roll)))
        if plan.method == "first_aid" and dying:
            temporary, needs_care, dying_after = True, True, False
        else:
            temporary, needs_care, dying_after, wake = False, False, False, after > 0
    clears_major = success and plan.method != "stability_check" and not temporary and after * 2 >= maximum
    return TreatmentResolution(success, outcome, after, temporary, needs_care, dying_after, wake, clears_major)


def append_treatment(
    state: WoundTreatmentState, record: WoundTreatmentRecord, *, stability_elapsed_minutes: int | None = None,
) -> WoundTreatmentState:
    changes: dict[str, object] = {
        "history": [*state.history[-49:], record], "temporary_hit_point": record.temporary_hit_point,
        "needs_medical_care": record.needs_medical_care,
    }
    if record.method == "stability_check":
        changes["stability_checked_elapsed_minutes"] = stability_elapsed_minutes
    else:
        changes[record.method + "_attempted"] = True
        if record.success:
            changes[record.method + "_succeeded"] = True
        if record.method == "medicine":
            changes["last_medicine_game_minute"] = record.game_minute
            changes["last_medicine_injury_age_minutes"] = record.injury_age_minutes
            if record.success:
                changes["medical_recovery_bonus_available"] = True
        elif record.success and record.temporary_hit_point:
            changes["stabilized_game_minute"] = record.game_minute
            changes["stabilized_injury_age_minutes"] = record.injury_age_minutes
            changes["stability_checked_elapsed_minutes"] = 0
    return WoundTreatmentState.model_validate({**state.model_dump(), **changes})
