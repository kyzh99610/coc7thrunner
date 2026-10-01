from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class SanityLossPeriod(BaseModel):
    """A Keeper-defined game day, independent of calendar and session boundaries."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    period_id: str = Field(min_length=1, max_length=80)
    baseline_sanity: int = Field(ge=1, le=99)
    baseline_source: Literal["first_tracked_check", "keeper_confirmed"]
    loss_total: int = Field(default=0, ge=0)
    entry_count: int = Field(default=0, ge=0)

    @property
    def review_threshold(self) -> int:
        # Compare against an exact fifth, not a rounded-down skill-check target.
        return (self.baseline_sanity + 4) // 5

    @property
    def indefinite_review_suggested(self) -> bool:
        return self.loss_total * 5 >= self.baseline_sanity


def record_sanity_loss(
    period: SanityLossPeriod | None,
    *,
    previous_sanity: int,
    applied_loss: int,
    new_period_id: str,
) -> SanityLossPeriod:
    if not 1 <= previous_sanity <= 99 or not 0 <= applied_loss <= previous_sanity:
        raise ValueError("invalid applied sanity loss")
    if period is None:
        period = SanityLossPeriod(
            period_id=new_period_id,
            baseline_sanity=previous_sanity,
            baseline_source="first_tracked_check",
        )
    return SanityLossPeriod(
        period_id=period.period_id,
        baseline_sanity=period.baseline_sanity,
        baseline_source=period.baseline_source,
        loss_total=period.loss_total + applied_loss,
        entry_count=period.entry_count + 1,
    )
