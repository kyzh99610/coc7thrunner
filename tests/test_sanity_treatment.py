from __future__ import annotations

from datetime import datetime, timezone

import pytest

from coc_runner.domain.sanity_treatment import (
    SanityTreatmentRecord, SanityTreatmentState, append_sanity_treatment,
    require_monthly_recovery_record, require_treatment_period, resolve_sanity_treatment,
    treatment_month_index,
)


def _resolve(**kwargs):
    return resolve_sanity_treatment(**{
        "method": "psychoanalysis", "roll_total": 20, "therapist_skill": 50,
        "sanity_before": 60, "mythos": 0, "effect_roll": 3, **kwargs,
    })


@pytest.mark.parametrize("roll,skill,difficulty,outcome,die,delta", [
    (1, 1, "hard", "beneficial", 3, 3),
    (25, 50, "hard", "beneficial", 2, 2),
    (26, 50, "hard", "no_effect", None, 0),
    (50, 50, "regular", "beneficial", 1, 1),
    (51, 50, "regular", "no_effect", None, 0),
    (96, 49, "regular", "adverse", 6, -6),
    (95, 60, "hard", "no_effect", None, 0),
    (96, 60, "hard", "adverse", 6, -6),
    (99, 60, "regular", "no_effect", None, 0),
    (100, 99, "regular", "adverse", 6, -6),
])
def test_psychoanalysis_fumbles_by_what_the_task_leaves_to_roll_under(roll, skill, difficulty, outcome, die, delta):
    result = _resolve(roll_total=roll, therapist_skill=skill, difficulty=difficulty, effect_roll=die)
    assert result.outcome == outcome and result.delta == delta
    assert result.therapist_terminated == (outcome == "adverse")
    assert not result.clinical_recovery_suggested and not result.recovery_check_allowed


@pytest.mark.parametrize("method,roll,die,care_roll,outcome,delta", [
    ("private_care", 1, None, 63, "beneficial", 3),
    ("private_care", 95, None, 64, "beneficial", 3),
    ("private_care", 96, 6, None, "adverse", -6),
    ("private_care", 100, 1, None, "adverse", -1),
    ("institution", 50, 3, 63, "beneficial", 3),
    ("institution", 51, None, None, "no_effect", 0),
    ("institution", 95, None, None, "no_effect", 0),
    ("institution", 96, 6, None, "adverse", -6),
])
def test_care_boundaries_and_san_check_uses_after_gain(method, roll, die, care_roll, outcome, delta):
    result = _resolve(method=method, roll_total=roll, therapist_skill=None, effect_roll=die, recovery_roll=care_roll)
    assert result.outcome == outcome and result.delta == delta
    assert result.clinical_recovery_suggested == (care_roll is not None and care_roll <= 63)
    assert result.recovery_suspended == (method == "institution" and outcome == "adverse")


@pytest.mark.parametrize("before,mythos,expected", [(98, 0, 99), (79, 20, 79), (80, 20, 80), (2, 99, 2)])
def test_cap_preserves_existing_surplus(before, mythos, expected):
    result = _resolve(sanity_before=before, mythos=mythos)
    assert result.sanity_after == expected


def test_adverse_loss_clamps_at_zero():
    result = _resolve(roll_total=100, sanity_before=2, effect_roll=6)
    assert result.sanity_after == 0 and result.delta == -2


@pytest.mark.parametrize("extra", [
    {"sanity_before": 0}, {"mythos": 100}, {"roll_total": 0}, {"roll_total": 101},
    {"effect_roll": None}, {"effect_roll": 4}, {"recovery_roll": 1},
    {"therapist_skill": None}, {"therapist_skill": 0},
    {"method": "private_care", "therapist_skill": None, "effect_roll": 3, "recovery_roll": 1},
    {"method": "institution", "therapist_skill": None, "effect_roll": 3, "recovery_roll": None},
    {"roll_total": 99, "effect_roll": 1}, {"difficulty": "extreme"},
])
def test_invalid_or_extra_dice_are_rejected(extra):
    with pytest.raises(ValueError):
        _resolve(**extra)


@pytest.mark.parametrize("month", ["1987-13", "1987-00", "1987-1", "1987-01-01", "tomorrow", "", "0000-01"])
def test_only_explicit_valid_game_months(month):
    with pytest.raises(ValueError):
        treatment_month_index(month)


def _record(method="private_care", month="1987-12", **kwargs):
    return SanityTreatmentRecord(
        record_id="record-1", session_id="origin", receipt_action_id="receipt-1", actor_id="owner",
        month=month, condition_id="condition-1", therapist_id="doctor-1" if method == "psychoanalysis" else None,
        resolution=_resolve(method=method, therapist_skill=50 if method == "psychoanalysis" else None,
                            effect_roll=3 if method != "private_care" else None,
                            recovery_roll=62 if method != "psychoanalysis" else None, **kwargs),
        operator_id="keeper", reason="确认一个完整游戏月的疗程", created_at=datetime.now(timezone.utc), dice_source="table",
    )


def test_same_month_care_switch_and_old_month_do_not_repeat():
    state = append_sanity_treatment(SanityTreatmentState(), _record())
    for method, month in [("private_care", "1987-12"), ("institution", "1987-12"), ("private_care", "1987-11")]:
        with pytest.raises(ValueError):
            require_treatment_period(state, method=method, month=month, therapist_id=None)
    assert require_treatment_period(state, method="psychoanalysis", month="1987-12", therapist_id="doctor")
    assert require_treatment_period(state, method="institution", month="1988-01", therapist_id=None)


def test_month_gates_survive_bounded_history():
    record = _record()
    state = append_sanity_treatment(SanityTreatmentState(history=[record] * 50), record)
    assert len(state.history) == 50
    with pytest.raises(ValueError):
        require_treatment_period(state, method="institution", month=record.month, therapist_id=None)


def test_private_care_refusal_blocks_next_month_clinical_check_not_san_gain():
    record = _record().model_copy(update={"resolution": _resolve(method="private_care", therapist_skill=None,
                       roll_total=96, effect_roll=6, recovery_roll=None)})
    state = append_sanity_treatment(SanityTreatmentState(), record)
    assert state.care_recovery_not_before_month == treatment_month_index("1988-02")
    result = _resolve(method="private_care", therapist_skill=None, effect_roll=None,
                      recovery_roll=None, clinical_check_allowed=False)
    assert result.delta == 3 and not result.clinical_recovery_suggested


def test_fumble_terminates_same_therapist_even_after_history_pruning():
    record = _record("psychoanalysis").model_copy(update={"resolution": _resolve(roll_total=100, effect_roll=6)})
    state = append_sanity_treatment(SanityTreatmentState(), record).model_copy(update={"history": []})
    with pytest.raises(ValueError):
        require_treatment_period(state, month="1988-01", method="psychoanalysis", therapist_id="doctor-1")
    assert require_treatment_period(state, month="1988-01", method="psychoanalysis", therapist_id="doctor-2")


def test_institution_recovery_suspension_cannot_be_switched_away():
    record = _record("institution").model_copy(update={"resolution": _resolve(method="institution", therapist_skill=None,
                     roll_total=100, effect_roll=6, recovery_roll=None)})
    state = append_sanity_treatment(SanityTreatmentState(), record)
    for method in ("psychoanalysis", "private_care", "institution"):
        with pytest.raises(ValueError):
            require_treatment_period(state, month="1988-01", method=method, therapist_id="other")


@pytest.mark.parametrize("extra", [{"record_id": "missing"}, {"condition_id": "other"}, {"current_sanity": 62}])
def test_monthly_recovery_is_bound_to_latest_record_condition_and_san(extra):
    record = _record()
    state = append_sanity_treatment(SanityTreatmentState(), record)
    args = dict(record_id=record.record_id, condition_id="condition-1", current_sanity=63,
                condition_updated_at=record.created_at)
    assert require_monthly_recovery_record(state, **args) == record
    with pytest.raises(ValueError):
        require_monthly_recovery_record(state, **{**args, **extra})
