from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from coc_runner.domain.dice import InvestigationRule
from coc_runner.domain.investigator_finances import InvestigatorFinancialEra


class CampaignEra(StrEnum):
    NINETEEN_EIGHTIES = "1980s"
    NINETEEN_TWENTIES = "1920s"
    MODERN = "modern"


CAMPAIGN_ERA_LABELS: dict[CampaignEra, str] = {
    CampaignEra.NINETEEN_EIGHTIES: "1980 年代（房规默认）",
    CampaignEra.NINETEEN_TWENTIES: "1920 年代",
    CampaignEra.MODERN: "现代",
}


class CampaignSettings(BaseModel):
    """Public campaign context; financial tables are not historical price conversions."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    era: CampaignEra = CampaignEra.NINETEEN_EIGHTIES
    financial_reference: InvestigatorFinancialEra
    keeper_review_confirmed: Literal[True]
    confirmed_investigation_rule: InvestigationRule = Field(
        default=InvestigationRule.STANDARD, exclude_if=lambda value: value == InvestigationRule.STANDARD,
    )
