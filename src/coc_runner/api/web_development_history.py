from __future__ import annotations

from html import escape
from typing import Any, Mapping


def _skill_result_text(record: Mapping[str, Any]) -> str:
    text = f'{record["skill_name"]} {record["skill_before"]} → {record["skill_after"]}'
    if record.get("sanity_recovered"):
        text += f'（首次达到精通，理智 {record["sanity_before"]} → {record["sanity_after"]}）'
    return text


def render_keeper_development_history(snapshot: Mapping[str, Any]) -> str:
    phase = next(
        (p for p in reversed(snapshot.get("development_phase_history") or [])
         if isinstance(p, dict) and p.get("status") == "closed"),
        None,
    )
    if phase is None:
        return ""
    phase_id = phase["phase_id"]
    names = {
        str(p["actor_id"]): str(p.get("display_name") or p["actor_id"])
        for p in snapshot.get("participants") or []
    }
    sheets = snapshot.get("character_states") or {}
    done = set(phase.get("luck_recovery_completed_actor_ids") or [])
    skipped = set(phase.get("unresolved_luck_actor_ids_at_close") or [])
    rows: list[str] = []
    skill_count = 0
    missing_sheets = 0
    for actor in phase.get("eligible_actor_ids") or []:
        if actor not in sheets:
            missing_sheets += 1
            continue
        sheet = sheets.get(actor) or {}
        skills = [
            r for r in sheet.get("skill_development_history") or []
            if r.get("phase_id") == phase_id
        ]
        skill_count += len(skills)
        skill_text = "、".join(_skill_result_text(r) for r in skills) or "本阶段无技能成长结算"
        luck = next(
            (r for r in reversed(sheet.get("luck_recovery_history") or [])
             if r.get("phase_id") == phase_id),
            None,
        )
        if not phase.get("luck_recovery_enabled"):
            luck_text = "本次未启用幸运恢复"
        elif luck is not None:
            luck_text = f'幸运 {luck["luck_before"]} → {luck["luck_after"]}'
        elif actor in skipped:
            luck_text = "幸运未处理并已结束"
        elif actor in done:
            luck_text = "幸运已处理（详细旧记录不在当前人物历史中）"
        else:
            luck_text = "本阶段没有幸运结算记录"
        rows.append(
            f'<li><strong>{escape(names.get(actor, actor))}</strong>：'
            f'{escape(skill_text)}；{escape(luck_text)}</li>'
        )
    closing = (
        f'明确结束未处理项：成长勾 {int(phase.get("unresolved_mark_count_at_close") or 0)} 项、幸运 {len(skipped)} 人。'
        if phase.get("skipped_remaining") else "未放弃待处理项。"
    )
    luck_summary = f"幸运恢复已处理 {len(done)} 人" if phase.get("luck_recovery_enabled") else "本次未启用幸运恢复"
    skill_summary = (
        f"本场保留的技能结算 {skill_count} 次" if missing_sheets else f"技能成长已处理 {skill_count} 次"
    )
    unavailable_html = (
        f'<p class="helper">本阶段另有 {missing_sheets} 位历史调查员的详细人物卡未随队保留；'
        '请在原场存档查看结算，不代表当时未处理，也不会计入新角色的人物卡。</p>'
        if missing_sheets else ""
    )
    return (
        '<section class="development-history" aria-label="已保存的幕间结果">'
        '<h4>上一次幕间已结束</h4>'
        f'<p><strong>{escape(str(phase["interval_label"]))}</strong></p>'
        f'<p>{skill_summary}；{luck_summary}。{closing}</p>'
        f'<ul class="meta-list">{"".join(rows)}</ul>'
        f'{unavailable_html}'
        '<p class="helper">这是当时已保存的结果，用于回看结算过程，不会重新检定；当前数值以人物卡为准。'
        '新的游戏段落结束后，才由 Keeper 明确开启下一次幕间。</p></section>'
    )
