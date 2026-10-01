from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from coc_runner.domain.dice import RollOutcome, evaluate_d100_roll


TreatmentMethod = Literal["psychoanalysis", "private_care", "institution"]
TREATMENT_RECEIPT = "keeper_sanity_treatment_receipt"
TREATMENT_RULE_REFERENCE = "COC7 核心规则书 v1.2.1 · p54–55、p137–138"
METHOD_LABELS = {"psychoanalysis": "精神分析", "private_care": "私人护理", "institution": "机构护理"}


def treatment_month_index(value: str) -> int:
    """Use an explicit fictional calendar month, not wall-clock time or 30-day guesses."""
    try:
        parsed = date.fromisoformat(value + "-01")
    except (ValueError, TypeError) as exc:
        raise ValueError("请填写游戏年月（YYYY-MM），由 Keeper 确认完整月度疗程。") from exc
    if value != f"{parsed.year:04d}-{parsed.month:02d}":
        raise ValueError("游戏年月须使用 YYYY-MM。")
    return parsed.year * 12 + parsed.month


class TreatmentResolution(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    method: TreatmentMethod
    roll_total: int = Field(ge=1, le=100)
    therapist_skill: int | None = Field(default=None, ge=1, le=99)
    difficulty: Literal["regular", "hard"] = "regular"
    effect_roll: int | None = Field(default=None, ge=1, le=6)
    recovery_roll: int | None = Field(default=None, ge=1, le=100)
    sanity_before: int = Field(ge=1, le=99)
    mythos: int = Field(ge=0, le=99)
    sanity_after: int = Field(ge=0, le=99)
    delta: int
    outcome: Literal["beneficial", "no_effect", "adverse"]
    recovery_check_allowed: bool
    clinical_recovery_suggested: bool
    therapist_terminated: bool
    recovery_suspended: bool


def treatment_effect(method: TreatmentMethod, roll: int, skill: int | None, difficulty: str) -> str:
    if not 1 <= roll <= 100 or difficulty not in {"regular", "hard"}:
        raise ValueError("无效的治疗百分骰或难度。")
    if method == "psychoanalysis":
        if skill is None or not 1 <= skill <= 99:
            raise ValueError("精神分析须确认治疗者的有效技能值。")
        result = evaluate_d100_roll(roll, skill)
        if result == RollOutcome.FUMBLE:
            return "adverse"
        threshold = skill if difficulty == "regular" else max(1, skill // 2)
        return "beneficial" if roll <= threshold else "no_effect"
    if method not in {"private_care", "institution"} or skill is not None or difficulty != "regular":
        raise ValueError("护理使用疗效表，不使用治疗者技能或困难难度。")
    if roll >= 96:
        return "adverse"
    return "beneficial" if roll <= (95 if method == "private_care" else 50) else "no_effect"


def resolve_sanity_treatment(
    *, method: TreatmentMethod, roll_total: int, sanity_before: int, mythos: int,
    therapist_skill: int | None = None, difficulty: Literal["regular", "hard"] = "regular",
    effect_roll: int | None = None, recovery_roll: int | None = None,
    clinical_check_allowed: bool = True,
) -> TreatmentResolution:
    if not 1 <= sanity_before <= 99 or not 0 <= mythos <= 99:
        raise ValueError("SAN 归零不能使用普通治疗；请核对神话技能与人物状态。")
    outcome = treatment_effect(method, roll_total, therapist_skill, difficulty)
    needs_die = outcome == "adverse" or (outcome == "beneficial" and method != "private_care")
    sides = 6 if outcome == "adverse" else 3
    if needs_die != (effect_roll is not None) or (effect_roll is not None and not 1 <= effect_roll <= sides):
        raise ValueError("疗效骰须与结果对应：成功 1D3（私人护理固定 3），不良结果 1D6，无效果不掷骰。")
    amount = -(effect_roll or 0) if outcome == "adverse" else (3 if method == "private_care" else effect_roll or 0) if outcome == "beneficial" else 0
    # Existing surplus is not silently reduced by a recovery award.
    after = max(0, sanity_before + amount) if amount < 0 else max(sanity_before, min(99 - mythos, sanity_before + amount))
    check_allowed = method != "psychoanalysis" and outcome == "beneficial" and clinical_check_allowed
    if check_allowed != (recovery_roll is not None) or (recovery_roll is not None and not 1 <= recovery_roll <= 100):
        raise ValueError("只有有效的护理成功才进行康复 SAN 检定。")
    return TreatmentResolution(
        method=method, roll_total=roll_total, therapist_skill=therapist_skill, difficulty=difficulty,
        effect_roll=effect_roll, recovery_roll=recovery_roll, sanity_before=sanity_before, mythos=mythos,
        sanity_after=after, delta=after - sanity_before, outcome=outcome,
        recovery_check_allowed=check_allowed,
        clinical_recovery_suggested=check_allowed and int(recovery_roll or 100) <= after,
        therapist_terminated=method == "psychoanalysis" and outcome == "adverse",
        recovery_suspended=method == "institution" and outcome == "adverse",
    )


class SanityTreatmentRecord(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    record_id: str = Field(min_length=1)
    session_id: str = Field(min_length=1)
    receipt_action_id: str = Field(min_length=1)
    actor_id: str = Field(min_length=1)
    month: str
    therapist_id: str | None = None
    condition_id: str | None = None
    resolution: TreatmentResolution
    operator_id: str = Field(min_length=1)
    reason: str = Field(min_length=5, max_length=300)
    created_at: datetime
    dice_source: Literal["server", "table"]


class SanityTreatmentState(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    last_therapy_month: int = Field(default=0, ge=0)
    last_care_month: int = Field(default=0, ge=0)
    care_recovery_not_before_month: int = Field(default=0, ge=0)
    terminated_therapists: list[str] = Field(default_factory=list, max_length=100)
    recovery_suspended: bool = False
    history: list[SanityTreatmentRecord] = Field(default_factory=list, max_length=50)


def require_treatment_period(
    state: SanityTreatmentState, *, month: str, method: TreatmentMethod, therapist_id: str | None,
) -> int:
    index = treatment_month_index(month)
    # Therapy and comprehensive care can coexist; switching care type cannot repeat a month.
    last = state.last_therapy_month if method == "psychoanalysis" else state.last_care_month
    if index <= last or index < max(state.last_therapy_month, state.last_care_month):
        raise ValueError("该游戏月已结算或早于现有治疗记录；换治疗者或护理方式不能重复结算。")
    if state.recovery_suspended:
        raise ValueError("机构护理的不良结果暂停了 SAN 恢复，须 Keeper 明确另行裁定，不能改名绕过。")
    if method == "psychoanalysis" and (not therapist_id or therapist_id in state.terminated_therapists):
        raise ValueError("请核对治疗者；与该治疗者的疗程已终止，不能重复尝试。")
    if method == "psychoanalysis" and len(state.terminated_therapists) >= 100:
        raise ValueError("治疗者记录已达上限，不能删除旧终止记录后重新尝试。")
    return index


def append_sanity_treatment(state: SanityTreatmentState, record: SanityTreatmentRecord) -> SanityTreatmentState:
    method = record.resolution.method
    index = require_treatment_period(state, month=record.month, method=method, therapist_id=record.therapist_id)
    blocked = list(state.terminated_therapists)
    if record.resolution.therapist_terminated:
        blocked.append(str(record.therapist_id))
    return SanityTreatmentState(
        last_therapy_month=index if method == "psychoanalysis" else state.last_therapy_month,
        last_care_month=index if method != "psychoanalysis" else state.last_care_month,
        care_recovery_not_before_month=max(state.care_recovery_not_before_month,
                                         index + 2 if method == "private_care" and record.resolution.outcome == "adverse" else 0),
        terminated_therapists=blocked, recovery_suspended=record.resolution.recovery_suspended,
        history=[*state.history[-49:], record],
    )


def require_monthly_recovery_record(
    state: SanityTreatmentState | None, *, record_id: str, condition_id: str,
    condition_updated_at: datetime, current_sanity: int,
) -> SanityTreatmentRecord:
    record = next((r for r in state.history if r.record_id == record_id), None) if state else None
    if (not state or state.recovery_suspended or not record or record != state.history[-1]
            or record.condition_id != condition_id or record.created_at < condition_updated_at
            or record.resolution.sanity_after != current_sanity
            or treatment_month_index(record.month) < state.care_recovery_not_before_month):
        raise ValueError("康复护理回执缺失或已过期；须重新核对当前状态，不能复用旧检定。")
    resolved = resolve_sanity_treatment(**{key: value for key, value in record.resolution.model_dump().items()
                                        if key in {"method", "roll_total", "sanity_before", "mythos", "therapist_skill", "difficulty", "effect_roll", "recovery_roll"}},
                                      clinical_check_allowed=record.resolution.recovery_check_allowed)
    if not resolved.clinical_recovery_suggested or resolved != record.resolution:
        raise ValueError("该护理结果不能确认临床康复，精神分析或失败检定不支持此操作。")
    return record
