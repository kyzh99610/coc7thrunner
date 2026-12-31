from __future__ import annotations

from html import escape
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from coc_runner.domain.models import ScenarioScaffold


def render_schedule_run_sheet(scenario: ScenarioScaffold) -> str:
    if not scenario.npc_schedule:
        return ""
    names = {npc.npc_id: npc.name for npc in scenario.npcs}
    scenes = {scene.scene_id: scene.title for scene in scenario.scenes}
    rows = "".join(
        f"<li>第 {plan.game_day} 天 {plan.minute_of_day // 60:02d}:{plan.minute_of_day % 60:02d} · <strong>{escape(plan.title)}</strong>："
        f"{escape(names[plan.npc_id])}从{escape(scenes.get(plan.expected_origin_scene_id, '别处'))}去{escape(scenes[plan.target_scene_id])}"
        f'<p class="keeper-only">{escape(plan.keeper_note)}</p></li>'
        for plan in sorted(scenario.npc_schedule, key=lambda p: (p.game_day, p.minute_of_day, p.plan_id)))
    return f'<h3>人物行程</h3><p class="helper">到点会提醒你，人物不会自己动。</p><ul>{rows}</ul>'
