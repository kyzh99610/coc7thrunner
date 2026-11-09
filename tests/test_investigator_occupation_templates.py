"""Original occupation templates constrain occupation points, not interests."""

import pytest

from coc_runner.api.routes.playtest_setup import _playtest_investigator_profiles
from coc_runner.api.routes.web_app import _default_manual_investigator_form_values
from coc_runner.application.investigator_creation import (
    build_manual_investigator_preview,
    build_manual_investigator_source,
    manual_investigator_draft_from_source,
)
from coc_runner.api.routes.web_app import _build_manual_investigator_draft_from_form
from coc_runner.domain.investigator_occupation_templates import (
    ORIGINAL_OCCUPATION_TEMPLATES,
)


@pytest.mark.parametrize("profile", _playtest_investigator_profiles(), ids=lambda p: p["profile_id"])
def test_original_preset_matches_reviewed_template(profile: dict[str, object]) -> None:
    template_id = str(profile["profile_id"])
    template = ORIGINAL_OCCUPATION_TEMPLATES[template_id]
    values = _default_manual_investigator_form_values(preset_id=template_id)
    values["investigator_name"] = "测试调查员"
    draft = _build_manual_investigator_draft_from_form(values)
    review = build_manual_investigator_preview(draft).occupation_template_review

    assert template.occupation == profile["occupation"]
    assert template.occupation_skills == frozenset(profile["skills"])
    assert review.status == "verified"
    assert review.save_allowed is True
    assert review.issues == ()


def _preset_values() -> dict[str, str]:
    from coc_runner.domain.character_background import CREATION_BACKGROUND_REQUIRED_FIELDS
    from tests.test_manual_investigator_creation import _form

    values = _default_manual_investigator_form_values(preset_id="archive_researcher")
    values.update({key: _form()[key] for key in CREATION_BACKGROUND_REQUIRED_FIELDS})
    values["investigator_name"] = "测试调查员"
    values["keeper_review_confirmed"] = "confirmed"
    return values


def test_occupation_points_outside_template_are_previewed_and_blocked() -> None:
    values = _preset_values()
    values["skills_text"] += "\n急救=30+1+0"
    draft = _build_manual_investigator_draft_from_form(values)
    review = build_manual_investigator_preview(draft).occupation_template_review

    assert review.status == "requires_keeper_override"
    assert review.issues == ("职业点投向模板外技能：急救",)
    with pytest.raises(ValueError, match="职业点与原创职业模板不一致"):
        build_manual_investigator_source(draft)


def test_personal_interest_points_outside_template_are_allowed() -> None:
    values = _preset_values()
    values["skills_text"] += "\n急救=30+0+1"
    draft = _build_manual_investigator_draft_from_form(values)

    assert build_manual_investigator_preview(draft).occupation_template_review.status == "verified"


def test_edited_template_definition_requires_override_or_custom_review() -> None:
    values = _preset_values()
    values["occupation_point_formula"] = "education_x2_plus_attribute_x2"
    values["occupation_bonus_attribute"] = "dexterity"
    values["occupation_credit_rating_maximum"] = "80"
    draft = _build_manual_investigator_draft_from_form(values)
    review = build_manual_investigator_preview(draft).occupation_template_review

    assert "职业点公式与所选模板不一致" in review.issues
    assert "信用评级范围与所选模板不一致" in review.issues
    values["occupation_point_formula"] = "education_x4"
    values["occupation_bonus_attribute"] = ""
    draft = _build_manual_investigator_draft_from_form(values)
    with pytest.raises(ValueError, match="职业点与原创职业模板不一致"):
        build_manual_investigator_source(draft)

    values["occupation_template_id"] = ""
    custom = _build_manual_investigator_draft_from_form(values)
    assert build_manual_investigator_preview(custom).occupation_template_review.status == "custom_keeper_review"


def test_keeper_override_records_status_without_reason_text() -> None:
    values = _preset_values()
    values["skills_text"] += "\n急救=30+1+0"
    values["keeper_skill_rule_override_confirmed"] = "confirmed"
    values["keeper_skill_rule_override_reason"] = "Keeper 已核对自定义职业的急救资格。"
    draft = _build_manual_investigator_draft_from_form(values)

    source, preview = build_manual_investigator_source(draft)

    assert preview.occupation_template_review.status == "keeper_override"
    assert source.source_metadata["occupation_template_review_status"] == "keeper_override"
    assert source.character_sheet_extraction is not None
    assert source.character_sheet_extraction.source_metadata["occupation_template_id"] == "archive_researcher"
    assert values["keeper_skill_rule_override_reason"] not in source.model_dump_json()


def test_saved_template_round_trips_for_editing() -> None:
    draft = _build_manual_investigator_draft_from_form(_preset_values())
    source, _ = build_manual_investigator_source(draft)

    rebuilt = manual_investigator_draft_from_source(source)

    assert rebuilt.occupation_template_id == "archive_researcher"
    assert build_manual_investigator_preview(rebuilt).occupation_template_review.status == "verified"


def test_unknown_template_id_fails_closed() -> None:
    values = _preset_values()
    values["occupation_template_id"] = "untrusted-template"
    with pytest.raises(ValueError, match="未知的原创职业模板"):
        _build_manual_investigator_draft_from_form(values)
