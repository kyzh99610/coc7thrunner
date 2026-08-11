from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field


COC7_INVESTIGATOR_FINANCIAL_RULE_REFERENCE = (
    "COC7th核心规则书v1.2.1 第三章 3.5（PDF p36-37 / 印刷页28-29）"
)
COC7_INVESTIGATOR_SHEET_REFERENCE = "COC七版规则空白卡（信用评级与财产栏）"


class InvestigatorFinancialEra(StrEnum):
    NINETEEN_TWENTIES = "1920s"
    MODERN = "modern"


class InvestigatorLivingStandard(StrEnum):
    PENNILESS = "penniless"
    POOR = "poor"
    AVERAGE = "average"
    WEALTHY = "wealthy"
    RICH = "rich"
    SUPER_RICH = "super_rich"


class InvestigatorPurchaseResolutionKind(StrEnum):
    WITHIN_LIVING_STANDARD = "within_living_standard"
    CASH_DEDUCTED = "cash_deducted"
    ASSET_CONVERSION_REQUIRED = "asset_conversion_required"


INVESTIGATOR_FINANCIAL_ERA_LABELS: dict[InvestigatorFinancialEra, str] = {
    InvestigatorFinancialEra.NINETEEN_TWENTIES: "1920 年代",
    InvestigatorFinancialEra.MODERN: "现代",
}

INVESTIGATOR_LIVING_STANDARD_LABELS: dict[InvestigatorLivingStandard, str] = {
    InvestigatorLivingStandard.PENNILESS: "身无分文",
    InvestigatorLivingStandard.POOR: "贫穷",
    InvestigatorLivingStandard.AVERAGE: "标准",
    InvestigatorLivingStandard.WEALTHY: "富裕",
    InvestigatorLivingStandard.RICH: "豪富",
    InvestigatorLivingStandard.SUPER_RICH: "超级富豪",
}


class InvestigatorFinancialProfile(BaseModel):
    era: InvestigatorFinancialEra
    era_label: str
    credit_rating: int = Field(ge=0, le=99)
    living_standard: InvestigatorLivingStandard
    living_standard_label: str
    cash_cents: int = Field(ge=0)
    cash_label: str
    other_assets_cents: int = Field(ge=0)
    other_assets_label: str
    other_assets_open_ended: bool = False
    spending_level_cents: int = Field(ge=0)
    spending_level_label: str


class InvestigatorPurchaseDecision(BaseModel):
    item_name: str = Field(min_length=1, max_length=120)
    price_cents: int = Field(ge=0)
    resolution: InvestigatorPurchaseResolutionKind
    purchase_completed: bool
    cash_before_cents: int = Field(ge=0)
    cash_delta_cents: int = Field(le=0)
    cash_after_cents: int = Field(ge=0)
    message_zh: str = Field(min_length=1)


def format_usd_cents(value: int, *, open_ended: bool = False) -> str:
    if value < 0:
        raise ValueError("金额不能为负数。")
    dollars, cents = divmod(value, 100)
    amount = f"${dollars:,}" if cents == 0 else f"${dollars:,}.{cents:02d}"
    return f"{amount}+" if open_ended else amount


def _living_standard_for_credit_rating(
    credit_rating: int,
) -> InvestigatorLivingStandard:
    if credit_rating == 0:
        return InvestigatorLivingStandard.PENNILESS
    if credit_rating <= 9:
        return InvestigatorLivingStandard.POOR
    if credit_rating <= 49:
        return InvestigatorLivingStandard.AVERAGE
    if credit_rating <= 89:
        return InvestigatorLivingStandard.WEALTHY
    if credit_rating <= 98:
        return InvestigatorLivingStandard.RICH
    return InvestigatorLivingStandard.SUPER_RICH


def calculate_investigator_financial_profile(
    *,
    credit_rating: int,
    era: InvestigatorFinancialEra,
) -> InvestigatorFinancialProfile:
    if not 0 <= credit_rating <= 99:
        raise ValueError("信用评级必须在 0 到 99 之间。")

    if era == InvestigatorFinancialEra.NINETEEN_TWENTIES:
        if credit_rating == 0:
            cash_cents, assets_cents, spending_cents = 50, 0, 50
        elif credit_rating <= 9:
            cash_cents = credit_rating * 100
            assets_cents = credit_rating * 1_000
            spending_cents = 200
        elif credit_rating <= 49:
            cash_cents = credit_rating * 200
            assets_cents = credit_rating * 5_000
            spending_cents = 1_000
        elif credit_rating <= 89:
            cash_cents = credit_rating * 500
            assets_cents = credit_rating * 50_000
            spending_cents = 5_000
        elif credit_rating <= 98:
            cash_cents = credit_rating * 2_000
            assets_cents = credit_rating * 200_000
            spending_cents = 25_000
        else:
            cash_cents, assets_cents, spending_cents = (
                5_000_000,
                500_000_000,
                500_000,
            )
    else:
        if credit_rating == 0:
            cash_cents, assets_cents, spending_cents = 1_000, 0, 1_000
        elif credit_rating <= 9:
            cash_cents = credit_rating * 2_000
            assets_cents = credit_rating * 20_000
            spending_cents = 4_000
        elif credit_rating <= 49:
            cash_cents = credit_rating * 4_000
            assets_cents = credit_rating * 100_000
            spending_cents = 20_000
        elif credit_rating <= 89:
            cash_cents = credit_rating * 10_000
            assets_cents = credit_rating * 1_000_000
            spending_cents = 100_000
        elif credit_rating <= 98:
            cash_cents = credit_rating * 40_000
            assets_cents = credit_rating * 4_000_000
            spending_cents = 500_000
        else:
            cash_cents, assets_cents, spending_cents = (
                100_000_000,
                10_000_000_000,
                10_000_000,
            )

    living_standard = _living_standard_for_credit_rating(credit_rating)
    assets_open_ended = credit_rating == 99
    return InvestigatorFinancialProfile(
        era=era,
        era_label=INVESTIGATOR_FINANCIAL_ERA_LABELS[era],
        credit_rating=credit_rating,
        living_standard=living_standard,
        living_standard_label=INVESTIGATOR_LIVING_STANDARD_LABELS[living_standard],
        cash_cents=cash_cents,
        cash_label=format_usd_cents(cash_cents),
        other_assets_cents=assets_cents,
        other_assets_label=format_usd_cents(
            assets_cents,
            open_ended=assets_open_ended,
        ),
        other_assets_open_ended=assets_open_ended,
        spending_level_cents=spending_cents,
        spending_level_label=format_usd_cents(spending_cents),
    )


def resolve_keeper_supervised_purchase(
    *,
    item_name: str,
    price_cents: int,
    current_cash_cents: int,
    spending_level_cents: int,
    consistent_with_living_standard: bool,
) -> InvestigatorPurchaseDecision:
    normalized_item = item_name.strip()
    if not normalized_item:
        raise ValueError("购买项目不能为空。")
    if len(normalized_item) > 120:
        raise ValueError("购买项目不能超过 120 个字符。")
    if price_cents < 0:
        raise ValueError("购买价格不能为负数。")
    if current_cash_cents < 0 or spending_level_cents < 0:
        raise ValueError("调查员财务状态不能包含负数。")

    if consistent_with_living_standard and price_cents <= spending_level_cents:
        return InvestigatorPurchaseDecision(
            item_name=normalized_item,
            price_cents=price_cents,
            resolution=InvestigatorPurchaseResolutionKind.WITHIN_LIVING_STANDARD,
            purchase_completed=True,
            cash_before_cents=current_cash_cents,
            cash_delta_cents=0,
            cash_after_cents=current_cash_cents,
            message_zh=(
                "Keeper 已确认该项目符合当前生活水平且不超过消费水平，"
                "本次不扣除现金。"
            ),
        )

    if price_cents <= current_cash_cents:
        return InvestigatorPurchaseDecision(
            item_name=normalized_item,
            price_cents=price_cents,
            resolution=InvestigatorPurchaseResolutionKind.CASH_DEDUCTED,
            purchase_completed=True,
            cash_before_cents=current_cash_cents,
            cash_delta_cents=-price_cents,
            cash_after_cents=current_cash_cents - price_cents,
            message_zh=f"Keeper 已确认购买，并从现金中扣除 {format_usd_cents(price_cents)}。",
        )

    return InvestigatorPurchaseDecision(
        item_name=normalized_item,
        price_cents=price_cents,
        resolution=InvestigatorPurchaseResolutionKind.ASSET_CONVERSION_REQUIRED,
        purchase_completed=False,
        cash_before_cents=current_cash_cents,
        cash_delta_cents=0,
        cash_after_cents=current_cash_cents,
        message_zh=(
            "现金不足；如需变卖其他资产，必须由 Keeper 另行裁定所需时间，"
            "本次不自动购买也不修改资产。"
        ),
    )
