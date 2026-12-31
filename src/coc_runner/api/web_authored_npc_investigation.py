from __future__ import annotations

from html import escape
from urllib.parse import quote

from coc_runner.api.web_npc_investigation import render_npc_investigation_plan
from coc_runner.domain.models import ScenarioScaffold


def render_npc_investigation_run_sheet(scenario: ScenarioScaffold, *, session_id: str | None) -> str:
    if not scenario.npc_investigation_plans:
        return ""
    people = {npc.npc_id: npc.name for npc in scenario.npcs}
    places = {scene.scene_id: scene.title for scene in scenario.scenes}
    clues = {clue.clue_id: clue.title for clue in scenario.clues}
    titles = {plan.plan_id: plan.title for plan in scenario.npc_investigation_plans}
    cards = "".join(
        f'<article class="list-card"><h4>{escape(plan.title)}</h4>'
        + render_npc_investigation_plan(plan, npcs=people, place=places[plan.scene_id],
                                        clue=clues.get(plan.clue_id) if plan.clue_id else None,
                                        clue_titles=clues,
                                        titles=titles) + '</article>'
        for plan in scenario.npc_investigation_plans
    )
    link = (f'<p><a href="/app/sessions/{quote(session_id, safe="")}/keeper#keeper-npc-investigation">去主持台看查访</a></p>'
            if session_id else "")
    return (f'<h3>托人查访</h3><p class="helper">人物要在那个地点，你确认后才开始计时。</p>{link}<div class="card-list">{cards}</div>')
