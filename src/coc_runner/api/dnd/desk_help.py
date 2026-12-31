"""What the local model can do for the DM, as a drawer on the desk. Every word of it goes through a box the DM can change first."""

from __future__ import annotations

from coc_runner.api.dnd.parts import Forms, drawer, e, pick, prose, tag, write
from coc_runner.application.dnd_help import Help
from coc_runner.dnd.models import Table

ANCHOR = "help"


def render_help(table: Table, forms: Forms, found: Help) -> str:
    names = {hero.hero_id: hero.name for hero in table.heroes}
    ideas = "".join(
        f'<div class="keeper-prompt"><p>{e(one.happens)}</p>'
        + "".join(f'<p class="helper">{e(label)}{e(text)}</p>' for label, text in (("引向：", one.leads_to), ("要掷的话：", one.roll)) if text)
        + drawer("用这一条", forms("narrate", prose("text", "改成你的话", one.happens, needed=True), "说给大家听")) + "</div>"
        for one in found.ideas)
    draft = ""
    if found.words:
        warning = f'<p>{tag("小心", "warn")} 这句话会露出{e("、".join(found.slips))}。</p>' if found.slips else ""
        draft = (f'<div class="keeper-prompt"><h3>{e(found.person)}</h3>{warning}' + (f'<p class="helper">只给你看：{e(found.holding_back)}</p>' if found.holding_back else "")
                 + forms("narrate", prose("text", "改好再说", found.words, needed=True), "说给大家听",
                         hidden={f"deed_{found.deed_id}": 1} if found.deed_id in {one.deed_id for one in table.deeds} else None) + "</div>")
    think = forms("think", "", "再想几件" if found.ideas else "想两三件接下来的事", look="secondary", css="toolbar")
    speak = ""
    if table.adventure.people:
        said = [(one.deed_id, f"{names.get(one.hero_id, '玩家')}：{one.text[:24]}") for one in table.deeds]
        speak = "<h3>替剧本里的人拟一句话</h3>" + forms(
            "speak-for", '<div class="field-grid">' + pick("person", "谁来说", [(one.name, one.name) for one in table.adventure.people], found.person, needed=True)
            + (pick("deed", "回谁的话", said) if said else "") + "</div>" + write("asked", "或者写下对方说了什么" if said else "对方说了什么", needed=not said, example="例如 三天前的晚上你在哪"),
            "拟一句", look="secondary")
    return drawer("请本地 AI 帮忙", f'{draft}{ideas}{think}{speak}<p class="helper">要等几秒到一分钟。这些只有你看得到，你改过、发出去才算数。</p>',
                  hint="只在这台电脑上运行", is_open=bool(found.ideas or found.words), anchor=ANCHOR)
