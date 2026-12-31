"""A handful of dice within reach, for the Keeper and for every player."""
from __future__ import annotations

from collections.abc import Mapping
from html import escape
from uuid import uuid4

from coc_runner.domain.table_dice import TableDiceRequest

_QUICK = ("1d100", "1d20", "1d10", "1d8", "1d6", "1d4", "1d3", "2d6")


def read_table_dice(form: Mapping[str, str], actor_id: str) -> TableDiceRequest:
    return TableDiceRequest(
        actor_id=actor_id, expression=form.get("die") or form.get("expression") or "", reason=form.get("reason") or "",
        audience="keeper" if form.get("hidden") == "true" else "table", throw_key=form.get("throw_key") or "")


def render_dice_tray(action: str, *, keeper: bool, hidden_html: str = "") -> str:
    # The typed throw comes first in the form, so Enter throws what was typed.
    quick = "".join(f'<button class="button-button secondary" type="submit" name="die" value="{die}">'
                    f"{die.removeprefix('1').upper()}</button>" for die in _QUICK)
    return f"""<details id="dice-tray"><summary>随手掷几颗骰子</summary><form class="form-stack dice-tray" method="post" action="{escape(action, quote=True)}">{hidden_html}
      <input type="hidden" name="throw_key" value="{uuid4().hex}">
      <label>掷什么<input name="expression" value="1d100" maxlength="40" required
          autocomplete="off" placeholder="例如 2d6+1"></label>
        <label>掷来做什么（可以不写）<input name="reason" maxlength="120" autocomplete="off"
          placeholder="{'例如：灯灭之前还有几分钟' if keeper else '例如：口袋里有几枚硬币'}"></label>
      <label class="checkbox-row"><input type="checkbox" name="hidden" value="true"{" checked" if keeper else ""}>
        {"只有我看得到" if keeper else "只给主持人看"}</label>
      <div class="toolbar"><button class="button-button" type="submit">掷骰</button></div>
      <div class="toolbar" role="group" aria-label="直接掷">{quick}</div></form></details>"""
