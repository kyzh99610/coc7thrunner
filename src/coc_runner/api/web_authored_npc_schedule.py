from __future__ import annotations

from html import escape
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from coc_runner.domain.models import ScenarioScaffold


def render_schedule_fields(values: dict[str, str], number: int, *, scene_keys: list[int], npc_keys: list[int]) -> str:
    prefix = f"schedule_{number}_"

    def select(field: str, label: str, choices: dict[str, str]) -> str:
        chosen = values.get(prefix + field, "")
        return f'<label>{label}<select name="{prefix}{field}">' + ''.join(
            f'<option value="{key}" {"selected" if chosen == key else ""}>{escape(text)}</option>'
            for key, text in choices.items()) + '</select></label>'

    scenes = {str(key): f'场景 {key} · {values.get(f"scene_{key}_title", "待填写")}' for key in scene_keys}
    npcs = {str(key): f'NPC {key} · {values.get(f"npc_{key}_name", "待填写")}' for key in npc_keys}
    result = (f'<label>日程标题（仅 Keeper）<input name="{prefix}title" maxlength="120" value="{escape(values.get(prefix + "title", ""), quote=True)}"></label>'
              + select("npc", "涉及的 NPC", {"": "选择已编写的人物", **npcs})
              + select("expected_origin_scene", "届时应在的出发地", {"": "尚未安置在场景", **scenes})
              + select("target_scene", "目的地", {"": "选择已编写的场景", **scenes}))
    for field, label, default, minimum, maximum in (
        ("game_day", "本案第几日", 1, 1, 9999), ("hour", "小时", 8, 0, 23), ("minute", "分钟", 0, 0, 59),
    ):
        result += (f'<label>{label}<input type="number" name="{prefix}{field}" min="{minimum}" max="{maximum}" '
                   f'value="{escape(values.get(prefix + field, str(default)), quote=True)}"></label>')
    return result + (f'<label>仅 Keeper：日程原因与临场调整提示<textarea name="{prefix}keeper_note" maxlength="600" rows="3">'
                     f'{escape(values.get(prefix + "keeper_note", ""))}</textarea></label>')


def render_schedule_run_sheet(scenario: ScenarioScaffold) -> str:
    if not scenario.npc_schedule:
        return ""
    names = {npc.npc_id: npc.name for npc in scenario.npcs}
    scenes = {scene.scene_id: scene.title for scene in scenario.scenes}
    rows = ''.join(
        f'<article class="list-card"><h4>本案第 {plan.game_day} 日 {plan.minute_of_day // 60:02d}:{plan.minute_of_day % 60:02d} · {escape(plan.title)}</h4>'
        f'<p>{escape(names[plan.npc_id])}：{escape(scenes.get(plan.expected_origin_scene_id, "尚未安置在场景"))} → {escape(scenes[plan.target_scene_id])}</p>'
        f'<p>仅 Keeper：{escape(plan.keeper_note)}</p></article>'
        for plan in sorted(scenario.npc_schedule, key=lambda p: (p.game_day, p.minute_of_day, p.plan_id)))
    return ('<section class="surface"><h3>模组 NPC 日程（仅 Keeper 的计划）</h3>'
            '<p>第 1 日指本案首次确认游戏时钟所在的游戏日；连续团沿用时钟时也以本案起始日换算。'
            '计划不表示人物已经移动。到点后核对实际位置、路线与目击范围，再单独执行；位置改变时可取消重排。</p>'
            + rows + '</section>')
