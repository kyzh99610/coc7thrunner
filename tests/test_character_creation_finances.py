from __future__ import annotations

import pytest

from coc_runner.domain.character_creation import (
    CreditRatingIssueKind,
    CreditRatingReviewStatus,
    InvestigatorFinancialEra,
    InvestigatorLivingStandard,
    InvestigatorSkillAllocation,
    calculate_investigator_financial_profile,
    review_investigator_credit_rating,
)


@pytest.mark.parametrize(
    ("credit_rating", "cash_cents", "assets_cents", "spending_cents"),
    [
        (0, 50, 0, 50),
        (1, 100, 1_000, 200),
        (9, 900, 9_000, 200),
        (10, 2_000, 50_000, 1_000),
        (49, 9_800, 245_000, 1_000),
        (50, 25_000, 2_500_000, 5_000),
        (89, 44_500, 4_450_000, 5_000),
        (90, 180_000, 18_000_000, 25_000),
        (98, 196_000, 19_600_000, 25_000),
        (99, 5_000_000, 500_000_000, 500_000),
    ],
)
def test_1920s_credit_rating_table_matches_core_rulebook(
    credit_rating: int,
    cash_cents: int,
    assets_cents: int,
    spending_cents: int,
) -> None:
    profile = calculate_investigator_financial_profile(
        credit_rating=credit_rating,
        era=InvestigatorFinancialEra.NINETEEN_TWENTIES,
    )

    assert profile.cash_cents == cash_cents
    assert profile.other_assets_cents == assets_cents
    assert profile.spending_level_cents == spending_cents
    assert profile.other_assets_open_ended is (credit_rating == 99)


@pytest.mark.parametrize(
    ("credit_rating", "cash_cents", "assets_cents", "spending_cents"),
    [
        (0, 1_000, 0, 1_000),
        (1, 2_000, 20_000, 4_000),
        (9, 18_000, 180_000, 4_000),
        (10, 40_000, 1_000_000, 20_000),
        (49, 196_000, 4_900_000, 20_000),
        (50, 500_000, 50_000_000, 100_000),
        (89, 890_000, 89_000_000, 100_000),
        (90, 3_600_000, 360_000_000, 500_000),
        (98, 3_920_000, 392_000_000, 500_000),
        (99, 100_000_000, 10_000_000_000, 10_000_000),
    ],
)
def test_modern_credit_rating_table_matches_core_rulebook(
    credit_rating: int,
    cash_cents: int,
    assets_cents: int,
    spending_cents: int,
) -> None:
    profile = calculate_investigator_financial_profile(
        credit_rating=credit_rating,
        era=InvestigatorFinancialEra.MODERN,
    )

    assert profile.cash_cents == cash_cents
    assert profile.other_assets_cents == assets_cents
    assert profile.spending_level_cents == spending_cents
    assert profile.other_assets_open_ended is (credit_rating == 99)


@pytest.mark.parametrize(
    ("credit_rating", "expected"),
    [
        (0, InvestigatorLivingStandard.PENNILESS),
        (1, InvestigatorLivingStandard.POOR),
        (10, InvestigatorLivingStandard.AVERAGE),
        (50, InvestigatorLivingStandard.WEALTHY),
        (90, InvestigatorLivingStandard.RICH),
        (99, InvestigatorLivingStandard.SUPER_RICH),
    ],
)
def test_credit_rating_maps_to_living_standard(
    credit_rating: int,
    expected: InvestigatorLivingStandard,
) -> None:
    profile = calculate_investigator_financial_profile(
        credit_rating=credit_rating,
        era=InvestigatorFinancialEra.NINETEEN_TWENTIES,
    )

    assert profile.living_standard == expected
    assert profile.living_standard_label


@pytest.mark.parametrize("credit_rating", [-1, 100])
def test_financial_profile_rejects_invalid_credit_rating(credit_rating: int) -> None:
    with pytest.raises(ValueError, match="0 到 99"):
        calculate_investigator_financial_profile(
            credit_rating=credit_rating,
            era=InvestigatorFinancialEra.NINETEEN_TWENTIES,
        )


def _credit_allocation(
    *,
    occupation_points: int,
    personal_interest_points: int = 0,
) -> InvestigatorSkillAllocation:
    return InvestigatorSkillAllocation(
        skill_name="信用评级",
        base_value=0,
        occupation_points=occupation_points,
        personal_interest_points=personal_interest_points,
    )


def test_credit_rating_review_accepts_range_boundaries() -> None:
    for credit_rating in (9, 30):
        review = review_investigator_credit_rating(
            allocations=[_credit_allocation(occupation_points=credit_rating)],
            occupation_minimum=9,
            occupation_maximum=30,
        )

        assert review.status == CreditRatingReviewStatus.VERIFIED
        assert review.credit_rating == credit_rating
        assert review.save_allowed is True
        assert review.issues == []


@pytest.mark.parametrize(
    ("occupation_points", "interest_points", "issue_kind"),
    [
        (8, 0, CreditRatingIssueKind.BELOW_OCCUPATION_MINIMUM),
        (31, 0, CreditRatingIssueKind.ABOVE_OCCUPATION_MAXIMUM),
        (
            8,
            12,
            CreditRatingIssueKind.MINIMUM_NOT_PAID_WITH_OCCUPATION_POINTS,
        ),
    ],
)
def test_credit_rating_review_fails_closed_on_range_or_point_order(
    occupation_points: int,
    interest_points: int,
    issue_kind: CreditRatingIssueKind,
) -> None:
    review = review_investigator_credit_rating(
        allocations=[
            _credit_allocation(
                occupation_points=occupation_points,
                personal_interest_points=interest_points,
            )
        ],
        occupation_minimum=9,
        occupation_maximum=30,
    )

    assert review.status == CreditRatingReviewStatus.REQUIRES_KEEPER_OVERRIDE
    assert issue_kind in {issue.issue_kind for issue in review.issues}
    assert review.save_allowed is False


def test_keeper_can_override_a_present_credit_rating_but_not_a_missing_one() -> None:
    out_of_range = review_investigator_credit_rating(
        allocations=[_credit_allocation(occupation_points=35)],
        occupation_minimum=9,
        occupation_maximum=30,
        keeper_override_used=True,
    )
    missing = review_investigator_credit_rating(
        allocations=[],
        occupation_minimum=9,
        occupation_maximum=30,
        keeper_override_used=True,
    )

    assert out_of_range.status == CreditRatingReviewStatus.KEEPER_OVERRIDE
    assert out_of_range.save_allowed is True
    assert missing.status == CreditRatingReviewStatus.REQUIRES_KEEPER_OVERRIDE
    assert missing.save_allowed is False
    assert missing.issues[0].issue_kind == CreditRatingIssueKind.MISSING


def test_credit_rating_review_rejects_duplicate_and_invalid_ranges() -> None:
    duplicate = review_investigator_credit_rating(
        allocations=[
            _credit_allocation(occupation_points=20),
            InvestigatorSkillAllocation(
                skill_name=" 信用评级 ",
                base_value=0,
                occupation_points=20,
                personal_interest_points=0,
            ),
        ],
        occupation_minimum=9,
        occupation_maximum=30,
    )

    assert duplicate.issues[0].issue_kind == CreditRatingIssueKind.DUPLICATE
    assert duplicate.save_allowed is False
    with pytest.raises(ValueError, match="下限"):
        review_investigator_credit_rating(
            allocations=[],
            occupation_minimum=31,
            occupation_maximum=30,
        )
