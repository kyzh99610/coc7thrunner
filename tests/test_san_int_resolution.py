from __future__ import annotations

import pytest
from pydantic import ValidationError

from coc_runner.domain.models import SanIntCheckRequest
from coc_runner.domain.san_int import resolve_san_int
from coc_runner.api.web_san_int import render_investigator_san_int


@pytest.mark.parametrize("intelligence,total,review", [
    (60, 1, True), (60, 12, True), (60, 30, True), (60, 60, True),
    (60, 61, False), (60, 100, False), (49, 96, False), (99, 99, True),
])
def test_success_understands_shock_and_failure_does_not_trigger_temporary_insanity(
    intelligence: int, total: int, review: bool,
) -> None:
    result = resolve_san_int(loss_applied=5, intelligence=intelligence, roll_total=total)
    assert result.int_success is review
    assert result.temporary_insanity_review_required is review
    assert result.intelligence == intelligence
    assert "duration_rounds" not in result.model_dump()
    assert "manifestation" not in result.model_dump()


@pytest.mark.parametrize("loss,intelligence,total", [(4, 60, 1), (100, 60, 1), (5, 0, 1), (5, 60, 101)])
def test_invalid_parameters_fail_closed(loss: int, intelligence: int, total: int) -> None:
    with pytest.raises(ValueError):
        resolve_san_int(loss_applied=loss, intelligence=intelligence, roll_total=total)


@pytest.mark.parametrize("extra", ["seed", "bonus_dice", "pushed", "luck_points", "intelligence", "roll_total"])
def test_player_cannot_choose_parameters_or_roll_result(extra: str) -> None:
    with pytest.raises(ValidationError):
        SanIntCheckRequest(actor_id="investigator-1", expected_state_version=1, **{extra: 1})


def test_source_caption_and_form_identifiers_are_escaped() -> None:
    html = render_investigator_san_int(session_id='session"<img>', actor_id='actor"<img>', view={
        "session_status": "active", "state_version": 1,
        "own_san_int_opportunities": [{"prompt_id": 'prompt"<img>', "source_label": '<img src=x onerror=alert(1)>', "loss_applied": 5}],
    })
    assert "<img" not in html
    assert "&lt;img" in html
    assert "&quot;" in html
