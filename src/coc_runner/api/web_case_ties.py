from __future__ import annotations

from collections.abc import Mapping
from html import escape
from typing import Any

from coc_runner.domain.case_ties import CaseTieBrief, CaseTieChoice, CaseTieDistribution, ScenarioCaseTie
from coc_runner.domain.scenario_authoring import AUTHORING_TAG, ScenarioAuthoringDraft


def parse_opening_ties(form: Mapping[str, str]) -> CaseTieDistribution | None:
    choices = []
    for field, value in form.items():
        if not field.startswith("case_tie__"):
            continue
        if value != "skip" and not (value.isascii() and value.isdecimal() and len(value) <= 2):
            raise ValueError("请为每位调查员选择开场关系，或选只听公开委托。")
        choices.append(CaseTieChoice(
            actor_id=field.removeprefix("case_tie__"), tie_key=None if value == "skip" else int(value),
        ))
    if not choices and "case_ties_confirmed" not in form:
        return None
    if not choices or form.get("case_ties_confirmed") != "true":
        raise ValueError("请先确认开场关系分别给谁，再开始。")
    return CaseTieDistribution(choices=choices, confirmed=True)


def _brief_content(brief: CaseTieBrief) -> str:
    content = f'<p style="white-space:pre-line"><strong>为何而来</strong> · {escape(brief.motivation)}</p>'
    if brief.prior_knowledge:
        content += f'<p style="white-space:pre-line"><strong>事先知道</strong> · {escape(brief.prior_knowledge)}</p>'
    return content


def render_investigator_opening(view: Mapping[str, Any]) -> str:
    scenario = view.get("scenario") or {}
    if AUTHORING_TAG not in (scenario.get("tags") or []) and not view.get("own_case_tie"):
        return ""
    private = ""
    if view.get("own_case_tie"):
        brief = CaseTieBrief.model_validate(view["own_case_tie"])
        private = (
            '<article id="investigator-case-tie" class="list-card">'
            '<span class="tag">只有你知道</span>'
            f'<h3>{escape(brief.title)}</h3>{_brief_content(brief)}'
            '</article>'
        )
    return (
        '<section class="surface" id="investigator-case-opening" style="overflow-wrap:anywhere">'
        '<h2>事情是这样开始的</h2>'
        f'<p style="white-space:pre-line">{escape(scenario["hook"])}</p>{private}</section>'
    )


def _initial(tie: ScenarioCaseTie, draft: ScenarioAuthoringDraft) -> str:
    if tie.track_key is None:
        return ""
    spec = next(track for track in draft.investigator_tracks if track.key == tie.track_key)
    return f' · {escape(spec.title)} <span style="white-space:nowrap">起始 {tie.initial} / {spec.maximum}</span>'


def _keeper_card(tie: ScenarioCaseTie, draft: ScenarioAuthoringDraft, *, name: str = "") -> str:
    caption = f"{name} · " if name else f"{tie.key}. "
    limit = "可以多人选" if tie.repeatable else "限一人"
    private = f'<p class="helper">只给主持人看：{escape(tie.keeper_note)}</p>' if tie.keeper_note else ""
    return (
        '<details class="list-card" style="overflow-wrap:anywhere">'
        f'<summary>{escape(caption + tie.title)} · {limit}{_initial(tie, draft)}</summary>'
        f'{_brief_content(tie)}{private}</details>'
    )


def render_case_tie_options(draft: ScenarioAuthoringDraft) -> str:
    return "".join(_keeper_card(tie, draft) for tie in draft.case_ties)


def render_keeper_ties(snapshot: Mapping[str, Any]) -> str:
    source = (snapshot.get("scenario") or {}).get("authoring_source")
    if not source or not source.get("case_ties"):
        return ""
    people = [actor for actor in snapshot["participants"] if actor["kind"] == "human"]
    if not people:
        return ""
    draft = ScenarioAuthoringDraft.model_validate(source)
    if snapshot["status"] != "planned":
        assignments = snapshot.get("case_tie_keys") or {}
        options = {tie.key: tie for tie in draft.case_ties}
        rows = "".join(
            _keeper_card(options[assignments[p["actor_id"]]], draft, name=f'{index} 席 · {p["display_name"]}')
            if p["actor_id"] in assignments else f'<p>{index} 席 · {escape(p["display_name"])} · 只听公开委托</p>'
            for index, p in enumerate(people, 1)
        )
        return f'<details id="keeper-case-ties"><summary>开场关系 · 已发给谁</summary>{rows}</details>'
    seats = (snapshot.get("auto_table") or {}).get("seats") or []
    alone = iter([tie.key for tie in draft.case_ties if not tie.repeatable])  # An AI player takes what it is given, each one something else.
    given = {p["actor_id"]: next(alone, None) for p in reversed(people) if p["actor_id"] in seats}

    def choices(actor: str) -> str:
        return "".join(
            f'<option value="{tie.key}"{" selected" if given.get(actor) == tie.key else ""}>'
            f'{tie.key}. {escape(tie.title)}{" · 可以多人选" if tie.repeatable else ""}</option>'
            for tie in draft.case_ties
        )
    controls = "".join(
        f'<label>{index} 席 · {escape(p["display_name"])}'
        f'<select name="case_tie__{escape(p["actor_id"], quote=True)}" required>'
        '<option value="">请选择商定的关系</option><option value="skip">只听公开委托</option>'
        f'{choices(p["actor_id"])}</select></label>'
        for index, p in enumerate(people, 1)
    )
    return (
        '<fieldset id="keeper-case-ties" class="form-stack" style="min-width:0"><legend>开场关系</legend>'
        '<p>每人选一个。只有写着“可以多人选”的才能重复选。</p>'
        f'{render_case_tie_options(draft)}{controls}'
        '<input type="hidden" name="case_ties_confirmed" value="true" /></fieldset>'
    )
