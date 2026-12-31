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
                history.append('<li>有一条旧记录读不出来。</li>')
        form = '<p class="helper">开场以后、战斗或追逐结束时才能改。</p>'
        if enabled:
            survival = (
                '<label class="checkline"><input type="checkbox" name="survival_confirmed" value="true" />'
                '他还活着，而且能重新行动了。</label>' if hp == 0 else ""
            )
            options = ''.join(f'<option value="{key}">{escape(label)}</option>' for key, label in KIND_LABELS.items())
            form = f'''<form class="form-stack" method="post" action="/app/sessions/{escape(session_id)}/keeper/npcs/{escape(npc_id)}/health">
              <input type="hidden" name="operator_id" value="{escape(str(snapshot['keeper_id']), quote=True)}" />
              <input type="hidden" name="expected_state_version" value="{int(snapshot['state_version'])}" />
              <label>怎么变的<select name="kind">{options}</select></label>
              <label>现在的生命值<input type="number" name="hit_points" min="0" max="{maximum}" value="{hp}" required /></label>
              <label>原因（只给主持人）<textarea name="reason" minlength="5" maxlength="300" required
                placeholder="例如：同伴替他包扎了伤口。"></textarea></label>
              {survival}
              <input type="hidden" name="ruling_confirmed" value="true" />
              <button type="submit" class="button-button secondary">保存</button>
            </form>'''
        cards.append(f'''<details class="list-card keeper-npc-health-card" {"open" if hp < maximum else ""}>
          <summary>{escape(str(npc['name']))} · 生命值 {hp} / {maximum} · {escape(STATUS_LABELS.get(runtime.combat_status, '等你看'))}</summary>
          {form}{f'<ul class="meta-list">{"".join(history[-5:])}</ul>' if history else ''}
        </details>''')
    return ('''<article id="keeper-npc-health">
      <p class="helper">直接填最后的生命值，不会掷骰，玩家也看不到。</p>'''
      + (''.join(cards) or '<p class="helper">还没有带战斗资料的人物。</p>') + '</article>')
