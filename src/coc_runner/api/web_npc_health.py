from __future__ import annotations

from html import escape
from typing import Any

from pydantic import ValidationError

from coc_runner.domain.canonical_state import NpcRuntimeState
from coc_runner.domain.npc_health import KIND_LABELS, NPC_HEALTH_RULING, STATUS_LABELS, NpcHealthRulingRecord


def render_keeper_npc_health(session_id: str, snapshot: dict[str, Any]) -> str:
    runtimes = (snapshot.get("canonical_state") or {}).get("npc_runtime") or {}
    combat = snapshot.get("combat_context") or {}
    chase = snapshot.get("chase_context") or {}
    enabled = (snapshot.get("status") in {"active", "paused"} and combat.get("status") != "active"
               and chase.get("status") not in {"setup", "active", "awaiting_keeper_resolution"})
    cards: list[str] = []
    for npc in (snapshot.get("scenario") or {}).get("npcs") or []:
        if not npc.get("combat_profile"):
            continue
        npc_id = str(npc["npc_id"])
        try:
            runtime = NpcRuntimeState.model_validate(runtimes.get(npc_id) or {})
        except ValidationError:
            cards.append(f'<p>{escape(str(npc["name"]))}：原始生命值记录缺失，不能猜测补全。</p>')
            continue
        hp, maximum = runtime.current_hit_points, runtime.max_hit_points
        if hp is None or maximum is None:
            cards.append(f'<p>{escape(str(npc["name"]))}：生命值记录不完整，不能猜测补全。</p>')
            continue
        history: list[str] = []
        for event in snapshot.get("timeline") or []:
            payload = event.get("structured_payload") or {}
            if payload.get("control_type") != NPC_HEALTH_RULING or payload.get("npc_id") != npc_id:
                continue
            try:
                record = NpcHealthRulingRecord.model_validate(payload.get("record"))
                history.append(f'<li>{escape(KIND_LABELS[record.kind])}：{record.hp_before} → {record.hp_after}；'
                               f'{escape(record.reason)}</li>')
            except ValidationError:
                history.append('<li>旧裁定记录格式不完整，请查看会话诊断，不猜测其内容。</li>')
        form = '<p class="helper">请在会话开始后、战斗和追逐结算结束时记录本项人工裁定。</p>'
        if enabled:
            survival = (
                '<label class="checkline"><input type="checkbox" name="survival_confirmed" value="true" />'
                '仅在从 0 恢复时勾选：我确认此人仍存活，并已处理恢复行动能力所需条件。</label>' if hp == 0 else ""
            )
            options = ''.join(f'<option value="{key}">{escape(label)}</option>' for key, label in KIND_LABELS.items())
            form = f'''<form class="stack-form" method="post" action="/app/sessions/{escape(session_id)}/keeper/npcs/{escape(npc_id)}/health">
              <input type="hidden" name="operator_id" value="{escape(str(snapshot['keeper_id']), quote=True)}" />
              <input type="hidden" name="expected_state_version" value="{int(snapshot['state_version'])}" />
              <label>裁定类型<select name="kind">{options}</select></label>
              <label>裁定后的生命值<input type="number" name="hit_points" min="0" max="{maximum}" value="{hp}" required /></label>
              <label>裁定依据（仅 Keeper 可见）<textarea name="reason" minlength="5" maxlength="300" required
                placeholder="说明已完成的治疗、休养、伤害或人工修正；不要把这个入口当作自动检定。"></textarea></label>
              {survival}
              <label class="checkline"><input type="checkbox" name="ruling_confirmed" value="true" required />
                我确认这个最终生命值及依据；不修改其他人物、弹药、所在地或知情范围。</label>
              <button type="submit" class="button-button">确认 NPC 生命值裁定</button>
            </form>'''
        cards.append(f'''<details class="list-card keeper-npc-health-card" {"open" if hp < maximum else ""}>
          <summary>{escape(str(npc['name']))} · 生命值 {hp} / {maximum} · {escape(STATUS_LABELS.get(runtime.combat_status, '待核对'))}</summary>
          {form}<h4>本场裁定记录（仅 Keeper）</h4>
          {f'<ul class="meta-list">{"".join(history[-5:])}</ul>' if history else '<p class="helper">本场尚无生命值裁定记录。</p>'}
        </details>''')
    return ('''<article id="keeper-npc-health"><h3>NPC 生命值裁定</h3>
      <p>先按规则完成人工裁定，再录入最终数值。这不是自动急救、医学或休养检定，不推断时间、死亡或治疗效果。</p>
      <p class="helper">记录与理由仅供 Keeper 审计；如需告知调查员，请另行记录公开安全叙事。这个操作不会自动介绍 NPC 或让其登场。</p>'''
      + (''.join(cards) or '<p class="helper">当前没有已登记战斗资料与生命值的 NPC，不会猜测初始数值。</p>') + '</article>')
