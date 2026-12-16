from __future__ import annotations

from html import escape
from urllib.parse import quote

from coc_runner.domain.investigator_location import present_investigators_at_scene
from coc_runner.domain.models import SessionState, SessionStatus
from coc_runner.domain.npc_attitude import PriorAttitude, prior_attitude_options
from coc_runner.domain.scenario_runtime import is_npc_known_to_investigator


def _carry_form(session: SessionState, url: str, actor: str, name: str, option: PriorAttitude) -> str:
    return f"""
      <form method="post" action="{url}" class="form-stack keeper-prior-attitude">
        <input type="hidden" name="operator_id" value="{escape(session.keeper_id)}" />
        <input type="hidden" name="expected_state_version" value="{session.state_version}" />
        <input type="hidden" name="source_session_id" value="{escape(option.source_session_id)}" />
        <input type="hidden" name="investigator_id" value="{escape(actor)}" />
        <div><strong>{escape(name)}</strong>
          <p class="helper">《{escape(option.scenario_title)}》结案时</p>
          <p>{escape(option.stance)}</p></div>
        <label class="checkbox-row"><input type="checkbox" name="carry_confirmed" value="true" required />
          我已核对双方身份，只延续这段交情。</label>
        <button class="button-button secondary" type="submit">沿用前案交情 · {escape(name)}</button>
      </form>"""


def keeper_attitude_controls(session: SessionState) -> dict[str, str]:
    """Keep controls beside their NPC. Never prefill another player's text into a form."""
    if session.canonical_state is None:
        return {}
    attitudes = session.personal_npc_attitudes()
    prior = prior_attitude_options(session)
    focus = session.current_scene.scene_id
    present = set(present_investigators_at_scene(session, focus))
    editable = session.status in {SessionStatus.ACTIVE, SessionStatus.PAUSED}
    names = {p.actor_id: f"{index} 席 · {p.display_name}" for index, p in enumerate(session.participants, 1)}
    history: dict[str, list[str]] = {}
    for event in reversed(session.timeline):
        change = event.personal_npc_attitude
        if change is None:
            continue
        history.setdefault(change.npc_id, []).append(
            f'<li>{escape(names[change.investigator_id])} · {escape(change.previous or "一般态度")} → '
            f'{escape(change.stance or "一般态度")}<br>依据：{escape(change.reason)}</li>'
        )
    controls: dict[str, str] = {}
    for npc_id, runtime in session.canonical_state.npc_runtime.items():
        if not runtime.known_to_investigators:
            continue
        current = attitudes.get(npc_id, {})
        rows = []
        options = []
        for actor, name in names.items():
            if not is_npc_known_to_investigator(runtime, actor):
                continue
            onsite = runtime.present_in_scene and runtime.active_scene_id == focus and actor in present
            if actor in current:
                rows.append(f'<li>{escape(name)}：{escape(current[actor])}</li>')
            if onsite or actor in current:
                hint = "" if onsite else "（仅可恢复一般态度）"
                options.append(f'<option value="{escape(actor)}">{escape(name)}{hint}</option>')
        candidates = prior.get(npc_id, {})
        if not history.get(npc_id) and not (editable and options) and not candidates:
            continue
        url = f'/app/sessions/{quote(session.session_id, safe="")}/keeper/npcs/{quote(npc_id, safe="")}/personal-attitude'
        carry = ""
        if candidates:
            carry = (
                '<p class="helper">不选就沿用本案态度。确认不会安排登场；再见面时，仅当事人能看到对自己的态度。</p>'
                + "".join(_carry_form(session, url, actor, names[actor], option) for actor, option in candidates.items())
            )
        past = (
            '<details><summary>交往依据 · 仅主持人</summary><ol>'
            + "".join(history[npc_id]) + '</ol></details>'
        ) if npc_id in history else ""
        form = ""
        if editable and options:
            reset = (
                '<label class="checkbox-row"><input type="checkbox" name="reset_to_general" value="true" />'
                '解除所选调查员的例外，恢复一般态度（上栏留空）</label>'
            ) if current else ""
            form = f"""
              <form method="post" action="{url}" class="form-stack">
                <input type="hidden" name="operator_id" value="{escape(session.keeper_id)}" />
                <input type="hidden" name="expected_state_version" value="{session.state_version}" />
                <label>对哪一位调查员<select name="investigator_id" required>
                  <option value="">请选择当事人</option>{"".join(options)}</select></label>
                <label>对本人的态度（仅本人在场时可见）
                  <input name="stance" maxlength="120" placeholder="例如：肯替你核对日期，但不外借账本" /></label>
                {reset}
                <label>这次改变的依据（仅主持人）<textarea name="reason" rows="2" maxlength="300" required></textarea></label>
                <label class="checkbox-row"><input type="checkbox" name="confirmed" value="true" required />
                  我已核对当事人，不改变其他人的待遇，也不替玩家完成行动。</label>
                <button class="button-button secondary" type="submit">确认个人态度</button>
              </form>"""
        summary = '<ul>' + "".join(rows) + '</ul>' if rows else '<p>目前都沿用一般态度。</p>'
        hint = f" · 可续 {len(candidates)} 段旧交" if candidates else ""
        controls[npc_id] = (
            '<details class="keeper-personal-attitudes" style="overflow-wrap:anywhere">'
            f'<summary>分别对待 · {len(current)} 人有不同态度{hint}</summary>{summary}{past}{carry}{form}</details>'
        )
    return controls
