from __future__ import annotations

from html import escape
from typing import Any

from coc_runner.domain.campaign_settings import CAMPAIGN_ERA_LABELS, CampaignSettings
from coc_runner.domain.dice import InvestigationRule
from coc_runner.domain.investigator_finances import INVESTIGATOR_FINANCIAL_ERA_LABELS


CAMPAIGN_FORM_FIELDS = (
    "campaign_settings_version", "campaign_era", "financial_reference", "campaign_era_review_confirmed",
    "confirmed_investigation_rule",
)
WIDE_LABEL = "自然 01–05 大成功，96–100 大失败"


def investigation_rule_label(rule: InvestigationRule) -> str:
    if rule == InvestigationRule.WIDE:
        return f"{WIDE_LABEL}。对抗时 01 比 02–05 更好。大失败不能花幸运或孤注一掷。"
    return "标准：01 大成功；技能或属性低于 50 时 96–100 大失败，否则只有 100 大失败。"


def render_campaign_settings(raw: dict[str, Any] | CampaignSettings | None) -> str:
    if raw is None:
        return '<p class="helper">没有记录时代，照人物卡上的财务来。</p>'
    settings = raw if isinstance(raw, CampaignSettings) else CampaignSettings.model_validate(raw)
    return f"""<section class="surface" id="campaign-context"><h2>开团时的约定</h2>
      <p><strong>故事时代：{escape(CAMPAIGN_ERA_LABELS[settings.era])}</strong>
      · 财务参考表：{escape(INVESTIGATOR_FINANCIAL_ERA_LABELS[settings.financial_reference])}美元参考表</p>
      <p>大成功和大失败：{investigation_rule_label(settings.confirmed_investigation_rule)}</p>
      <p class="helper">参考表只用来定开局的现金和消费水平。</p>
    </section>"""
