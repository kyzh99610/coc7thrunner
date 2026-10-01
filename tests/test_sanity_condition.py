from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from coc_runner.domain.sanity_condition import (
    SanityCondition, confirm_sanity_condition, finish_sanity_bout,
    recover_sanity_condition, san_loss_is_blocked,
)

NOW = datetime(2026, 10, 1, tzinfo=timezone.utc)


def _condition(kind: str = "temporary") -> SanityCondition:
    return confirm_sanity_condition(
        previous=None, kind=kind, actor_id="investigator-1", condition_id="condition-1",
        session_id="session-1", prompt_id="prompt-1", source_action_id="receipt-1",
        operator_id="keeper-1", current_time=NOW, manifestation="害怕镜中倒影",
        reason="人工核对原始回执并确认表现", temporary_hours=7 if kind == "temporary" else None,
        game_day_confirmed=True,
    )


@pytest.mark.parametrize("kind", ["temporary", "indefinite", "permanent"])
def test_condition_is_structured_frozen_roundtrip_and_only_bout_blocks_san(kind: str) -> None:
    condition = _condition(kind)
    assert SanityCondition.model_validate_json(condition.model_dump_json()) == condition
    assert san_loss_is_blocked(condition) is (kind != "permanent")
    with pytest.raises(ValidationError):
        condition.phase = "recovered"


def test_bout_end_is_not_recovery_and_does_not_reset_original_duration() -> None:
    condition = _condition()
    underlying = finish_sanity_bout(condition, reason="同伴帮助下即时发作结束", current_time=NOW + timedelta(minutes=1))
    assert underlying.phase == "underlying" and underlying.recovery_basis is None
    assert underlying.temporary_hours == 7 and underlying.confirmed_at == NOW
    assert not san_loss_is_blocked(underlying)
    with pytest.raises(ValueError):
        finish_sanity_bout(underlying, reason="再点一次结束按钮", current_time=NOW + timedelta(minutes=2))


@pytest.mark.parametrize("basis,hours,rest,valid", [
    ("elapsed_duration", 6.9, False, False), ("elapsed_duration", 7, False, True),
    ("safe_night_rest", 0, False, False), ("safe_night_rest", 0, True, True),
    ("keeper_ruling", 7, True, False),
])
def test_temporary_recovery_requires_elapsed_original_duration_or_confirmed_safe_rest(
    basis: str, hours: float, rest: bool, valid: bool,
) -> None:
    condition = finish_sanity_bout(_condition(), reason="即时发作表现已由人工结束", current_time=NOW)
    args = dict(basis=basis, reason="人工确认休息与治疗的有效依据", current_time=NOW,
                elapsed_hours=hours, safe_rest_confirmed=rest)
    if valid:
        assert recover_sanity_condition(condition, **args).phase == "recovered"
    else:
        with pytest.raises(ValueError):
            recover_sanity_condition(condition, **args)


@pytest.mark.parametrize("basis", ["elapsed_duration", "safe_night_rest"])
def test_indefinite_is_not_cured_by_time_or_sleep(basis: str) -> None:
    condition = finish_sanity_bout(_condition("indefinite"), reason="人工确认发作已经结束", current_time=NOW)
    with pytest.raises(ValueError):
        recover_sanity_condition(condition, basis=basis, reason="夜间已经充分安全休息", current_time=NOW,
                                  elapsed_hours=100, safe_rest_confirmed=True)
    recovered = recover_sanity_condition(condition, basis="keeper_ruling", reason="本模组结束，Keeper 明确裁定康复",
                                         current_time=NOW, elapsed_hours=0, safe_rest_confirmed=False)
    assert recovered.recovery_basis == "keeper_ruling"


@pytest.mark.parametrize("kind", ["temporary", "permanent"])
def test_active_bout_or_permanent_cannot_be_cured(kind: str) -> None:
    with pytest.raises(ValueError):
        recover_sanity_condition(_condition(kind), basis="keeper_ruling", reason="试图直接绕过状态要求恢复",
                                  current_time=NOW, elapsed_hours=20, safe_rest_confirmed=True)


def test_relapse_keeps_identity_and_duration_even_in_new_session() -> None:
    condition = finish_sanity_bout(_condition(), reason="人工确认即时发作结束", current_time=NOW)
    kwargs = dict(previous=condition, kind="temporary", actor_id="investigator-1", condition_id="unused",
                  session_id="session-2", prompt_id="prompt-2", source_action_id="receipt-2",
                  operator_id="keeper-2", current_time=NOW + timedelta(hours=1), manifestation="再次回避镜面",
                  reason="潜在疯狂期间再失去一点 SAN", temporary_hours=None, game_day_confirmed=False)
    relapse = confirm_sanity_condition(**kwargs)
    assert relapse.condition_id == condition.condition_id and relapse.confirmed_at == NOW
    assert relapse.origin_session_id == "session-1" and relapse.latest_trigger_session_id == "session-2"
    assert relapse.source_action_id == "receipt-1" and relapse.latest_trigger_action_id == "receipt-2"
    assert relapse.temporary_hours == 7 and relapse.phase == "bout"
    with pytest.raises(ValueError):
        confirm_sanity_condition(**{**kwargs, "temporary_hours": 10})


@pytest.mark.parametrize("changes", [{"temporary_hours": None}, {"temporary_hours": 11},
    {"phase": "recovered"}, {"updated_at": NOW - timedelta(hours=1)}, {"raw_profile": "extra"}])
def test_invalid_lifecycle_and_extra_payload_fail_closed(changes: dict) -> None:
    with pytest.raises(ValidationError):
        SanityCondition.model_validate({**_condition().model_dump(), **changes})
