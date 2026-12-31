"""The three-step "start a new campaign" form."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from html import escape
from typing import Any

from coc_runner.api.setup_scenarios import SETUP_SCENARIOS
from coc_runner.api.web_app_layout import local_time
from coc_runner.api.web_auto_table import render_setup_choice
from coc_runner.api.web_seats import options, render_seat
from coc_runner.api.web_campaign_settings import WIDE_LABEL, investigation_rule_label
from coc_runner.domain.campaign_settings import CampaignEra
from coc_runner.domain.dice import InvestigationRule
from coc_runner.domain.investigator_finances import (
    INVESTIGATOR_FINANCIAL_ERA_LABELS,
    InvestigatorFinancialEra,
)
from coc_runner.domain.scenario_workcopy import SavedScenarioWorkCopy

AUTO = "auto"
DRAFT_PREFIX = "draft:"
SEATS = range(1, 5)
SAMPLE_NAMES = ("林晚", "周叙", "", "")
_ERA_CHOICES = {
    AUTO: "按剧本设定（推荐）",
    CampaignEra.NINETEEN_TWENTIES.value: "1920 年代",
    CampaignEra.NINETEEN_EIGHTIES.value: "1980 年代",
    CampaignEra.MODERN.value: "现代",
}


def resolve_campaign_choices(
    values: Mapping[str, Any], *, scenario_era: CampaignEra | None,
) -> dict[str, Any]:
    """Turn the form's "按剧本设定" choices into the explicit values that get saved."""
    resolved = dict(values)
    if resolved.get("campaign_era") == AUTO:
        resolved["campaign_era"] = (scenario_era or CampaignEra.NINETEEN_EIGHTIES).value
    if resolved.get("financial_reference") == AUTO:
        twenties = resolved.get("campaign_era") == CampaignEra.NINETEEN_TWENTIES.value
        resolved["financial_reference"] = (
            InvestigatorFinancialEra.NINETEEN_TWENTIES if twenties else InvestigatorFinancialEra.MODERN
        ).value
    return resolved


def _choice(template_id: str, title: str, pitch: str, note: str, *, chosen: bool) -> str:
    return f"""<label class="scenario-choice">
          <input type="radio" name="scenario_template" value="{escape(template_id, quote=True)}" required{" checked" if chosen else ""} />
          <strong>{escape(title)}</strong>
          <span>{escape(pitch)}</span>
          <span class="meta-line">{note}</span>
        </label>"""


def _scenario_step(selected: str, own: Sequence[SavedScenarioWorkCopy]) -> str:
    cards = "".join(
        _choice(item.template_id, item.title, item.pitch, f"{escape(item.era_label)} · {escape(item.length)}", chosen=item.template_id == selected)
        for item in SETUP_SCENARIOS
    )
    mine = "".join(
        _choice(f"{DRAFT_PREFIX}{item.draft_id}", item.title, str(item.content.fields.get("hook") or "")[:60],
                f"我写的 · {local_time(item.updated_at.isoformat())}", chosen=selected == f"{DRAFT_PREFIX}{item.draft_id}")
        for item in own
    )
    return f"""
      <section class="surface setup-step" id="setup-scenario">
        <h2>选一个剧本</h2>
        <p class="helper">都是原创剧本，1–4 名调查员可玩，自带主持手册。想自己写？去<a href="/app/scenarios/workcopies">我的剧本</a>。</p>
        <div class="scenario-grid" style="margin-top:14px">{mine}{cards}</div>
      </section>"""


def _seat(
    index: int, values: Mapping[str, Any], profiles: Sequence[Mapping[str, Any]],
    cards: Sequence[Mapping[str, Any]],
) -> str:
    keys = {"name": "investigator_names", "profile": "investigator_profiles", "source_id": "investigator_source_ids",
            "luck": "investigator_luck", "inventory": "investigator_inventory", "weapon_profile": "investigator_weapon_profiles"}

    def value(field: str) -> str:
        rows = list(values.get(keys[field]) or [])
        return str(rows[index - 1] or "") if index <= len(rows) else ""

    return render_seat("investigator", index, value, title=f"第 {index} 位调查员", optional=index > 1, profiles=profiles, cards=cards)


def _advanced(values: Mapping[str, Any]) -> str:
    era = str(values.get("campaign_era") or AUTO)
    finance = str(values.get("financial_reference") or AUTO)
    wide = values.get("confirmed_investigation_rule") == InvestigationRule.WIDE.value
    changed = era != AUTO or finance != AUTO or wide or bool(values.get("playtest_group"))
    references = {AUTO: "随故事时代自动选择（推荐）"}
    references.update({key.value: f"{label}的美国物价" for key, label in INVESTIGATOR_FINANCIAL_ERA_LABELS.items()})
    return f"""
      <details{" open" if changed else ""} id="setup-advanced"><summary>时代、物价和团名</summary>
        <div class="field-grid">
          <label>故事时代<select name="campaign_era">{options(_ERA_CHOICES, era)}</select></label>
          <label>现金和物价<select name="financial_reference">{options(references, finance)}</select></label>
          <label>归到哪个团（可以不写）
            <input type="text" name="playtest_group" maxlength="120" value="{escape(str(values.get('playtest_group') or ''), quote=True)}" placeholder="例如：周五晚上的团" /></label>
        </div>
        <p class="helper" style="margin-top:8px">物价只影响开局有多少钱。改了时代，看看剧本、职业和装备还合不合适。</p>
        <label class="checkbox-line"><input type="checkbox" name="confirmed_investigation_rule"
          value="{InvestigationRule.WIDE.value}"{" checked" if wide else ""} />
          <span>用宽松的：{WIDE_LABEL}。不勾就按规则书：{investigation_rule_label(InvestigationRule.STANDARD)}</span></label>
      </details>"""


def render_sample_start(*, start_request_id: str) -> str:
    """Everything is chosen already: one press and the table is there."""
    values = {"start_request_id": start_request_id, "campaign_settings_version": "1", "campaign_era_review_confirmed": "true",
              "starting_inventory_confirmed": "true", "scenario_template": SETUP_SCENARIOS[0].template_id, "keeper_name": "主持人",
              "campaign_era": AUTO, "financial_reference": AUTO}
    values |= {f"investigator_{index}_name": name for index, name in enumerate(SAMPLE_NAMES, 1) if name}
    hidden = "".join(f'<input type="hidden" name="{name}" value="{escape(value, quote=True)}" />' for name, value in values.items())
    players = "和".join(name for name in SAMPLE_NAMES if name)
    return f"""
      <section class="surface">
        <h2>《{escape(SETUP_SCENARIOS[0].title)}》</h2>
        <p>{escape(SETUP_SCENARIOS[0].pitch)}</p>
        <p>调查员是{players}，你同时当主持人和玩家。开始后先到准备页，那里有进玩家页的链接。</p>
        <form method="post" action="/app/setup">{hidden}
          <div class="toolbar"><button class="button-button large" type="submit">开始试玩</button>
            <a class="button-link ghost" href="/app/setup">自己挑剧本和人物</a></div>
          <p class="helper">玩完可以在“我的团”里删掉。</p></form>
      </section>"""


def render_setup_form(
    values: Mapping[str, Any], *, start_request_id: str, profiles: Sequence[Mapping[str, Any]],
    imported_cards: Sequence[Mapping[str, Any]], own_scenarios: Sequence[SavedScenarioWorkCopy] = (),
    local_ai_ready: bool = False,
) -> str:
    seats = "".join(_seat(index, values, profiles, imported_cards) for index in SEATS)
    return f"""
      <form method="post" action="/app/setup" class="setup-form" id="setup-form">
        <input type="hidden" name="start_request_id" value="{escape(start_request_id, quote=True)}" />
        <input type="hidden" name="campaign_settings_version" value="1" />
        <input type="hidden" name="campaign_era_review_confirmed" value="true" />
        <input type="hidden" name="starting_inventory_confirmed" value="true" />
        {_scenario_step(str(values.get("scenario_template") or ""), own_scenarios)}
        <section class="surface setup-step" id="setup-players">
          <h2>谁来玩</h2>
          <p class="helper">写上名字、选好擅长什么，就有一张现成的人物卡。想用自己的卡：
            <a href="/app/investigators/new">做一张</a>，或者<a href="/app/knowledge#knowledge-character-sheet-upload">导入 Excel 卡</a>。</p>
          <label style="max-width:340px;margin-top:14px">主持人
            <input type="text" name="keeper_name" maxlength="80" value="{escape(str(values.get('keeper_name') or '主持人'), quote=True)}" required />
          </label>
          <div class="seat-grid" style="margin-top:14px">{seats}</div>
          {render_setup_choice(ready=local_ai_ready, keeper=bool(values.get("ai_keeper")), seats=values.get("ai_seats") or [])}
        </section>
        <section class="surface setup-step" id="setup-confirm">
          <h2>确认并创建</h2>
          {_advanced(values)}
          <p class="helper" style="margin:14px 0">创建后先到准备页：把加入链接发给玩家、翻一遍主持手册，再开场。</p>
          <button class="button-button large" type="submit">创建这个团</button>
        </section>
      </form>"""
