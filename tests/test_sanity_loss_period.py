from __future__ import annotations

import pytest
from pydantic import ValidationError

from coc_runner.domain.sanity_loss import SanityLossPeriod, record_sanity_loss


@pytest.mark.parametrize("baseline", [1, 4, 5, 6, 49, 50, 51, 60, 99])
def test_threshold_is_at_least_an_exact_fifth_of_period_baseline(baseline: int) -> None:
    period = SanityLossPeriod(
        period_id="test-day", baseline_sanity=baseline, baseline_source="keeper_confirmed",
    )
    threshold = period.review_threshold
    assert threshold * 5 >= baseline
    assert (threshold - 1) * 5 < baseline
    before = record_sanity_loss(period, previous_sanity=baseline, applied_loss=threshold - 1, new_period_id="unused")
    assert not before.indefinite_review_suggested
    after = record_sanity_loss(before, previous_sanity=baseline - threshold + 1, applied_loss=1, new_period_id="unused")
    assert after.indefinite_review_suggested
    assert period.loss_total == 0
    assert after.period_id == period.period_id
    assert SanityLossPeriod.model_validate_json(after.model_dump_json()) == after


def test_healing_does_not_erase_accumulated_loss_or_change_baseline() -> None:
    period = record_sanity_loss(None, previous_sanity=60, applied_loss=4, new_period_id="first")
    for _ in range(2):
        period = record_sanity_loss(period, previous_sanity=60, applied_loss=4, new_period_id="unused")
    assert period.baseline_sanity == 60
    assert period.loss_total == 12
    assert period.entry_count == 3
    assert period.indefinite_review_suggested
    assert period.baseline_source == "first_tracked_check"


@pytest.mark.parametrize("san,loss", [(0, 0), (100, 1), (60, -1), (60, 61)])
def test_rejects_non_applied_loss(san: int, loss: int) -> None:
    with pytest.raises(ValueError):
        record_sanity_loss(None, previous_sanity=san, applied_loss=loss, new_period_id="bad")


def test_old_character_state_has_no_invented_loss_history() -> None:
    from coc_runner.domain.models import SessionCharacterState

    state = SessionCharacterState(actor_id="actor", current_sanity=60, current_hit_points=10, current_magic_points=12)
    assert state.sanity_loss_period is None
    assert "sanity_loss_period" not in state.model_dump()
    with pytest.raises(ValidationError):
        SanityLossPeriod(period_id="bad", baseline_sanity=0, baseline_source="keeper_confirmed")
