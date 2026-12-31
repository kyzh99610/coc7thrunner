from __future__ import annotations

from collections.abc import Iterator
import re

import pytest
from fastapi.testclient import TestClient

from coc_runner.api import character_form
from coc_runner.api.character_form import default_form_values
from coc_runner.domain.character_age_adjustment import (
    apply_investigator_age_adjustment,
    investigator_age_adjustment_band,
    rebase_age_derived_skill_allocations,
)
from coc_runner.domain.character_creation import InvestigatorSkillAllocation
from coc_runner.domain.models import CharacterAttributes


def _attributes() -> CharacterAttributes:
    return CharacterAttributes(
        strength=50,
        constitution=55,
        size=60,
        dexterity=65,
        appearance=45,
        intelligence=70,
        power=60,
        education=75,
    )


def _roller(values: list[int]) -> Iterator[int]:
    return iter(values)


@pytest.mark.parametrize(
    ("age", "checks", "physical_loss", "appearance_loss"),
    [
        (20, 1, 0, 0),
        (39, 1, 0, 0),
        (40, 2, 5, 5),
        (50, 3, 10, 10),
        (60, 4, 20, 15),
        (70, 4, 40, 20),
        (80, 4, 80, 25),
    ],
)
def test_age_bands_follow_rulebook(
    age: int,
    checks: int,
    physical_loss: int,
    appearance_loss: int,
) -> None:
    band = investigator_age_adjustment_band(age)
    assert band.education_checks == checks
    assert band.physical_loss == physical_loss
    assert band.appearance_loss == appearance_loss


def test_age_42_applies_chosen_loss_and_sequential_education_checks() -> None:
    percentiles = _roller([90, 80])
    d10 = _roller([6])
    result = apply_investigator_age_adjustment(
        age=42,
        attributes=_attributes(),
        starting_luck=50,
        strength_loss=0,
        constitution_loss=0,
        dexterity_loss=5,
        size_loss=0,
        roll_percentile=lambda: next(percentiles),
        roll_d10=lambda: next(d10),
        roll_d6=lambda: 1,
    )
    assert result.attributes.dexterity == 60
    assert result.attributes.appearance == 40
    assert result.attributes.education == 81
    assert result.attributes.strength == 50
    assert result.starting_luck == 50
    assert [(item.percentile, item.gain) for item in result.education_rolls] == [
        (90, 6),
        (80, 0),
    ]


def test_teen_age_reduces_strength_and_size_and_uses_better_luck_roll() -> None:
    dice = _roller([4, 5, 6])
    result = apply_investigator_age_adjustment(
        age=17,
        attributes=_attributes(),
        starting_luck=50,
        strength_loss=2,
        constitution_loss=0,
        dexterity_loss=0,
        size_loss=3,
        roll_percentile=lambda: 1,
        roll_d10=lambda: 1,
        roll_d6=lambda: next(dice),
    )
    assert result.attributes.strength == 48
    assert result.attributes.size == 57
    assert result.attributes.education == 70
    assert result.starting_luck == 75
    assert result.alternate_luck_roll == 75


def test_education_improvement_caps_at_99() -> None:
    result = apply_investigator_age_adjustment(
        age=40,
        attributes=_attributes().model_copy(update={"education": 98}),
        starting_luck=50,
        strength_loss=5,
        constitution_loss=0,
        dexterity_loss=0,
        size_loss=0,
        roll_percentile=lambda: 100,
        roll_d10=lambda: 10,
        roll_d6=lambda: 1,
    )
    assert result.attributes.education == 99
    assert result.education_rolls[0].gain == 1


@pytest.mark.parametrize(
    ("age", "losses"),
    [
        (17, (0, 0, 0, 0)),
        (30, (5, 0, 0, 0)),
        (40, (4, 0, 0, 0)),
        (90, (0, 0, 0, 0)),
        (42, (-1, 0, 6, 0)),
    ],
)
def test_invalid_age_adjustment_never_rolls(
    age: int,
    losses: tuple[int, int, int, int],
) -> None:
    def unexpected_roll() -> int:
        raise AssertionError("invalid adjustment must not roll")

    with pytest.raises(ValueError):
        apply_investigator_age_adjustment(
            age=age,
            attributes=_attributes(),
            starting_luck=50,
            strength_loss=losses[0],
            constitution_loss=losses[1],
            dexterity_loss=losses[2],
            size_loss=losses[3],
            roll_percentile=unexpected_roll,
            roll_d10=unexpected_roll,
            roll_d6=unexpected_roll,
        )


def test_age_rebase_changes_only_verified_attribute_derived_skill_bases() -> None:
    allocations = [
        InvestigatorSkillAllocation(
            skill_name="闪避", base_value=32, occupation_points=0, personal_interest_points=10
        ),
        InvestigatorSkillAllocation(
            skill_name="母语（中文）", base_value=75, occupation_points=0, personal_interest_points=0
        ),
        InvestigatorSkillAllocation(
            skill_name="闪避（自定义）", base_value=12, occupation_points=0, personal_interest_points=5
        ),
        InvestigatorSkillAllocation(
            skill_name="侦查", base_value=25, occupation_points=20, personal_interest_points=0
        ),
    ]
    adjusted = _attributes().model_copy(update={"dexterity": 60, "education": 80})
    rebased = rebase_age_derived_skill_allocations(
        allocations,
        original_attributes=_attributes(),
        adjusted_attributes=adjusted,
    )
    assert [item.base_value for item in rebased] == [30, 80, 12, 25]
    assert [item.personal_interest_points for item in rebased] == [10, 0, 5, 0]


def test_web_age_assistant_preserves_form_and_rebases_derived_skill_values(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    percentiles = _roller([90, 20])
    monkeypatch.setattr(character_form, "_roll_age_percentile", lambda: next(percentiles))
    monkeypatch.setattr(character_form, "_roll_age_d10", lambda: 5)
    values = default_form_values()
    values.update(
        {
            "investigator_name": "测试调查员",
            "age": "42",
            "age_strength_loss": "0",
            "age_constitution_loss": "0",
            "age_dexterity_loss": "5",
            "age_size_loss": "0",
            "skills_text": "闪避=32+0+10\n母语（中文）=75+0+0\n信用评级=0+20+0",
            "intent": "apply_age_adjustment",
        }
    )
    response = client.post("/app/investigators/new", data=values)
    assert response.status_code == 200
    assert 'name="attribute_dexterity"' in response.text
    assert 'value="60"' in response.text
    assert re.search(r'name="skill_row_0_base"[^>]*value="30"', response.text)
    assert re.search(r'name="skill_row_0_interest"[^>]*value="10"', response.text)
    assert re.search(r'name="skill_row_1_base"[^>]*value="80"', response.text)
    assert "年龄已经算进去了" in response.text
    assert "测试调查员" in response.text
    assert 'name="age_adjustment_applied" value="confirmed"' in response.text


def test_web_age_assistant_rebuilds_grid_from_adjusted_skill_bases(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(character_form, "_roll_age_percentile", lambda: 1)
    values = default_form_values()
    values.update(
        {
            "age": "42",
            "age_dexterity_loss": "5",
            "skill_entry_mode": "grid",
            "skill_grid_row_count": "3",
            "skill_row_0_name": "闪避",
            "skill_row_0_base": "32",
            "skill_row_0_occupation": "0",
            "skill_row_0_interest": "10",
            "skill_row_1_name": "母语（中文）",
            "skill_row_1_base": "75",
            "skill_row_1_occupation": "0",
            "skill_row_1_interest": "0",
            "skill_row_2_name": "信用评级",
            "skill_row_2_base": "0",
            "skill_row_2_occupation": "20",
            "skill_row_2_interest": "0",
            "intent": "apply_age_adjustment",
        }
    )

    response = client.post("/app/investigators/new", data=values)

    assert response.status_code == 200
    assert re.search(r'name="skill_row_0_base"[^>]*value="30"', response.text)
    assert re.search(r'name="skill_row_1_base"[^>]*value="\d+"', response.text)


def test_age_assistant_can_run_before_required_identity_fields(client: TestClient) -> None:
    response = client.get("/app/investigators/new")
    assert response.status_code == 200
    assert 'value="apply_age_adjustment" formnovalidate' in response.text


def test_web_age_adjustment_then_keeper_save_uses_adjusted_final_attributes(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from coc_runner.domain.character_background import CREATION_BACKGROUND_REQUIRED_FIELDS
    from tests.test_manual_investigator_creation import _form

    percentiles = _roller([90, 20])
    monkeypatch.setattr(character_form, "_roll_age_percentile", lambda: next(percentiles))
    monkeypatch.setattr(character_form, "_roll_age_d10", lambda: 5)
    values = default_form_values()
    values.update(
        {
            "creation_request_id": "1" * 32,
            "investigator_name": "老记者",
            "age": "42",
            "age_strength_loss": "5",
        }
    )
    notice = character_form.apply_age_adjustment(values)
    assert "按年龄调整好了" in notice
    values.update({key: _form()[key] for key in CREATION_BACKGROUND_REQUIRED_FIELDS})
    values["keeper_review_confirmed"] = "confirmed"
    saved = client.post(
        "/app/investigators/new",
        data={**values, "intent": "save"},
        follow_redirects=False,
    )
    assert saved.status_code == 303
    assert saved.headers["location"].endswith("manual-character-" + "1" * 32)
    detail = client.get(saved.headers["location"])
    assert detail.status_code == 200
    assert "老记者" in detail.text


def test_web_age_assistant_rejects_second_application_without_state_change(
    client: TestClient,
) -> None:
    values = default_form_values()
    values.update(
        {
            "age": "42",
            "age_strength_loss": "5",
            "age_adjustment_applied": "confirmed",
            "intent": "apply_age_adjustment",
        }
    )
    response = client.post("/app/investigators/new", data=values)
    assert response.status_code == 400


def test_web_undo_age_adjustment_restores_original_form_without_saving(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(character_form, "_roll_age_percentile", lambda: 1)
    values = default_form_values()
    values.update({"age": "42", "age_dexterity_loss": "5"})
    original_skill_text = values["skills_text"]
    character_form.apply_age_adjustment(values)
    response = client.post(
        "/app/investigators/new",
        data={**values, "intent": "undo_age_adjustment"},
    )
    assert response.status_code == 200
    assert 'name="attribute_dexterity"' in response.text
    assert 'value="65"' in response.text
    for index, line in enumerate(original_skill_text.splitlines()):
        assert re.search(rf'name="skill_row_{index}_name"[^>]*value="{re.escape(line.partition("=")[0])}"', response.text)
        assert re.search(rf'name="skill_row_{index}_base"[^>]*value="{line.partition("=")[2].partition("+")[0]}"', response.text)
    assert 'value="apply_age_adjustment" formnovalidate' in response.text


def test_web_undo_rejects_missing_backup(client: TestClient) -> None:
    values = default_form_values()
    values.update({"age_adjustment_applied": "confirmed", "intent": "undo_age_adjustment"})
    response = client.post("/app/investigators/new", data=values)
    assert response.status_code == 400


def test_web_age_change_after_adjustment_cannot_be_saved(client: TestClient) -> None:
    values = default_form_values()
    values.update(
        {
            "investigator_name": "测试调查员",
            "age": "43",
            "age_adjustment_applied": "confirmed",
            "age_adjustment_applied_age": "42",
            "keeper_review_confirmed": "confirmed",
            "intent": "save",
        }
    )
    response = client.post("/app/investigators/new", data=values)
    assert response.status_code == 400


def test_web_age_assistant_rejects_invalid_distribution_before_roll(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        character_form,
        "_roll_age_percentile",
        lambda: (_ for _ in ()).throw(AssertionError("unexpected roll")),
    )
    values = default_form_values()
    values.update(
        {"age": "42", "age_strength_loss": "4", "intent": "apply_age_adjustment"}
    )
    response = client.post("/app/investigators/new", data=values)
    assert response.status_code == 400
    assert "这个年龄段要减的点数或属性不对" in response.text
