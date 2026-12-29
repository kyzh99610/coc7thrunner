from __future__ import annotations

from collections.abc import Mapping
from html import escape
from urllib.parse import quote

from coc_runner.api.web_npc_investigation import BRANCH_LABELS, render_npc_investigation_plan, render_reply_delay
from coc_runner.api.web_npc_midway import midway_field
from coc_runner.domain.models import ScenarioScaffold


def render_npc_investigation_fields(
    values: Mapping[str, str], number: int, *, npc_keys: list[int], scene_keys: list[int], clue_keys: list[int],
    search_keys: list[int],
) -> str:
    prefix = f"search_{number}_"

    def value(name: str, default: str = "") -> str:
        return escape(values.get(prefix + name, default), quote=True)

    def select(name: str, label: str, choices: Mapping[str, str], *, default: str = "") -> str:
        selected = values.get(prefix + name, default)
        if selected and selected not in choices:
            choices = {**choices, selected: f"请重新选择（原值：{selected}）"}
        options = "".join(f'<option value="{escape(key)}" {"selected" if key == selected else ""}>{escape(text)}</option>'
                          for key, text in choices.items())
        return f'<label>{label}<select name="{prefix}{name}">{options}</select></label>'

    people = {str(key): f"NPC {key} · {values.get(f'npc_{key}_name') or '待填写'}" for key in npc_keys}
    places = {str(key): f"场景 {key} · {values.get(f'scene_{key}_title') or '待填写'}" for key in scene_keys}
    clues = {str(key): f"线索 {key} · {values.get(f'clue_{key}_title') or '待填写'}" for key in clue_keys}
    previous = {str(key): f"查访 {key} · {values.get(f'search_{key}_title') or '待填写'}"
                for key in search_keys if key != number}
    window = "".join(
        f'<label>{label}出发（本案第几日）<input type="number" name="{prefix}{bound}_day" min="1" max="9999" '
        f'value="{value(bound + "_day")}" /></label>'
        f'<label>{label}出发时刻<input type="time" name="{prefix}{bound}_time" value="{value(bound + "_time")}" /></label>'
        for bound, label in (("earliest", "最早"), ("latest", "最晚"))
    )
    return (
        f'<label>方案标题<input name="{prefix}title" maxlength="120" value="{value("title")}" /></label>'
        + select("npc", "执行 NPC", {"": "请选择人物", **people})
        + select("partner", "协作人（可选）", {"": "单人查访", **people})
        + '<p class="helper">例如一人查账，一人辨认笔迹。两人都要在场，任一人提前离开就暂停。'
          '约定、出示材料、检定和回报仍由执行人负责。</p>'
        + select("scene", "查访场景", {"": "请选择地点", **places})
        + select("clue", "关联线索（可空，须在查访地点已有路径）", {"": "无关联线索", **clues})
        + '<fieldset><legend>当面交涉（可选）</legend>'
        + select("briefing_clue", "出发前须向此人出示", {"": "无必选材料", **clues})
        + f'<label>另需出示的组合（线索编号）<input name="{prefix}briefing_routes" maxlength="160" value="{value("briefing_routes")}" placeholder="2,3；4" /></label>'
        '<p class="helper">例：上方选 1，这里填 2,3；4，表示要给他看 1、2、3 或 1、4。可以分几次由不同调查员出示，'
        '每次都要由 Keeper 确认。材料齐了不等于答应帮忙。</p>'
        + f'<label>材料不足时怎么说<textarea name="{prefix}guarded_reply" rows="2" maxlength="600">{value("guarded_reply")}</textarea></label>'
        + f'<label>材料齐备时怎么说<textarea name="{prefix}ready_reply" rows="2" maxlength="600">{value("ready_reply")}</textarea></label>'
        '<p class="helper">两句可同时留空。只给 Keeper 作答时参考，不自动对玩家说出。</p></fieldset>'
        + f'<label>仅 Keeper：查访内容与启动条件<textarea name="{prefix}assignment" rows="3" maxlength="600">{value("assignment")}</textarea></label>'
        + select("previous_search", "上一项查访（同一位 NPC）", {"": "独立查访", **previous})
        + select("after_result", "衔接条件", {"": "无前置条件", **BRANCH_LABELS})
        + '<p class="helper">可让两个方案接续同一项，分别处理达标和未达标。按实际检定难度判断，取消不算失败。'
        '后续仍需主持人登记，不会自动出发或回报。</p>'
        + f'<label class="checkbox-row"><input type="checkbox" name="{prefix}requires_witnessed_promise" value="true" '
        f'{"checked" if value("requires_witnessed_promise") == "true" else ""} /> 须当面约定后才能查访</label>'
        '<p class="helper">适用于受托帮忙的 NPC。要先在本场记录本人答应这件事的原话；'
        '如果是人物自己打算做的事，请留空。</p>'
        + '<fieldset><legend>人物主动找人谈（可选，仅 Keeper）</legend>'
        + f'<label>开场白<textarea name="{prefix}approach_line" maxlength="600" rows="2">{value("approach_line")}</textarea></label>'
        + f'<label class="checkbox-row"><input type="checkbox" name="{prefix}approach_requires_kept_pledge" value="true" '
        f'{"checked" if value("approach_requires_kept_pledge") == "true" else ""} /> 只找本案中向此人兑现过私约的调查员</label>'
        + f'<label>条件齐备后等待几分钟<input type="number" min="0" max="10080" name="{prefix}approach_wait_minutes" value="{value("approach_wait_minutes")}" /></label>'
        + f'<label>对本人的特定态度（可空）<input maxlength="120" name="{prefix}approach_personal_stance" value="{value("approach_personal_stance")}" /></label>'
        '<p class="helper">须勾选当面约定，并设置守约或出示材料。两者都选时，守约者也须亲自出示过齐备组合中的材料。'
        '守约邀约要由本人在查访地点引用原话回应，才能另记人物答应帮忙。'
        '如填个人态度，须与主持人登记的个人态度一致。由 Keeper 决定是否开口，不会自动发言或出发。</p></fieldset>'
        + f'<label>技能名称<input name="{prefix}skill" maxlength="80" value="{value("skill")}" /></label>'
        + f'<label>NPC 技能值<input type="number" name="{prefix}skill_value" min="1" max="99" value="{value("skill_value")}" /></label>'
        + select("difficulty", "难度", {"regular": "常规", "hard": "困难", "extreme": "极难"}, default="regular")
        + select("dice_modifier", "净奖惩骰", {"0": "无", "1": "奖励 1", "2": "奖励 2", "-1": "惩罚 1", "-2": "惩罚 2"}, default="0")
        + f'<label>调查耗时（游戏分钟）<input type="number" name="{prefix}duration_minutes" min="1" max="1440" value="{value("duration_minutes", "30")}" /></label>'
        + f'<fieldset><legend>出发与回信（可选）</legend>{window}'
        '<p class="helper">开场当天算第 1 日。可只设一端，日数和时刻成对填写。'
        '最晚时刻仍能出发，已出发的查访可以继续。</p>'
        + render_reply_delay(prefix + "reply_delay_minutes", values.get(prefix + "reply_delay_minutes", ""))
        + midway_field(prefix + "midway_message", values.get(prefix + "midway_message", ""))
        + '</fieldset>'
    )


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
    link = (f'<p><a href="/app/sessions/{quote(session_id, safe="")}/keeper#keeper-npc-investigation">去主持台核对 NPC 查访</a></p>'
            if session_id else "")
    return ('<section class="surface"><h3>模组预备查访 · 仅 Keeper</h3>'
            '<p>NPC 必须实际在指定地点，Keeper 确认后才从当前游戏时刻计时。此处不开始调查、不掷骰、不交付线索。</p>'
            + link + cards + '</section>')
