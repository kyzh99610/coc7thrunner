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
        return f"{WIDE_LABEL}。对抗时 01 优先于 02–05；大失败不能花幸运或孤注一掷。额外后果由主持人裁定。"
    return "标准：01 大成功；技能或属性低于 50 时 96–100 大失败，否则仅 100 大失败。"


def render_campaign_settings_form(values: dict[str, Any]) -> str:
    era = str(values.get("campaign_era", "1980s"))
    reference = str(values.get("financial_reference", ""))
    eras = "".join(
        f'<option value="{key.value}" {"selected" if key.value == era else ""}>{escape(label)}</option>'
        for key, label in CAMPAIGN_ERA_LABELS.items()
    )
    references = "".join(
        f'<option value="{key.value}" {"selected" if key.value == reference else ""}>{escape(label)}美元参考表</option>'
        for key, label in INVESTIGATOR_FINANCIAL_ERA_LABELS.items()
    )
    checked = "checked" if values.get("campaign_era_review_confirmed") == "true" else ""
    wide = "checked" if values.get("confirmed_investigation_rule") == InvestigationRule.WIDE else ""
    return f"""<fieldset id="campaign-settings"><legend>团背景与财务约定</legend>
      <input type="hidden" name="campaign_settings_version" value="1">
      <div class="field-grid"><label>故事时代
        <select name="campaign_era" required>{eras}</select></label>
      <label>开局财务参考表
        <select name="financial_reference" required><option value="">请由 Keeper 选择</option>{references}</select>
      </label></div>
      <p class="helper">故事默认发生在 1980 年代。规则书提供的是 1920 年代与现代美元表；
      选择参考表仅用于初始现金、资产和消费水平，不是 1980 年代官方物价，也不会换算通胀。
      新团按此表初始化人物财务；连续团保留已保存余额，不会重新发放现金。</p>
      <label class="checkbox-line"><input type="checkbox" name="campaign_era_review_confirmed" value="true" {checked} required>
        我已核对场景、职业、装备与知识背景适合所选时代，并同意本团采用这张财务参考表。
      </label><p class="helper">包含导入的人物卡；跨时代调整须先人工复核，系统不会自动替换装备或改技能。</p>
      <h3>调查检定约定</h3>
      <p class="helper">默认采用{investigation_rule_label(InvestigationRule.STANDARD)}</p>
      <label class="checkbox-line"><input type="checkbox" name="confirmed_investigation_rule"
        value="{InvestigationRule.WIDE.value}" {wide}>
        我确认本团改用模组约定：{WIDE_LABEL}。</label>
      <p class="helper">仅用于普通技能与属性（含孤注一掷）、组合、对抗及 NPC 查访。自然骰优先于难度，
        对抗时 01 优先于 02–05；大失败不能花幸运或孤注一掷。额外奖惩由主持人裁定，不改变理智等专项检定。续场沿用。</p>
    </fieldset>"""


def render_campaign_settings(raw: dict[str, Any] | CampaignSettings | None) -> str:
    if raw is None:
        return '<p class="helper">旧存档未记录团背景时代；沿用已保存的人物状态与财务，不猜测、不重算。</p>'
    settings = raw if isinstance(raw, CampaignSettings) else CampaignSettings.model_validate(raw)
    return f"""<section class="surface" id="campaign-context"><h2>团背景与财务约定</h2>
      <p><strong>故事时代：{escape(CAMPAIGN_ERA_LABELS[settings.era])}</strong>
      · 财务参考表：{escape(INVESTIGATOR_FINANCIAL_ERA_LABELS[settings.financial_reference])}美元参考表</p>
      <p>调查检定约定：{investigation_rule_label(settings.confirmed_investigation_rule)}</p>
      <p class="helper">Keeper 已确认时代适配。财务参考不等于故事年代或历史物价；当前余额以人物卡为准。</p>
    </section>"""
