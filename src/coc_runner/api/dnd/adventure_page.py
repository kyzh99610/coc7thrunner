"""The adventure as the DM wrote it: read it, and change it while the game goes on."""

from __future__ import annotations

from coc_runner.api.dnd.desk_fight import kind_pick
from coc_runner.api.dnd.parts import Forms, card, count, drawer, e, lines, pick, prose, write
from coc_runner.dnd.models import Scene, Table
from coc_runner.dnd.play import check_name
from coc_runner.dnd.rules import ABILITIES, SKILLS
from coc_runner.table_address import table_path

_CHECKS = tuple([(key, f"{name}（{ABILITIES[ability]}）") for key, (name, ability) in SKILLS.items()] + [(key, f"{name}检定") for key, name in ABILITIES.items()])


def render_adventure_tab(table: Table, forms: Forms) -> str:
    story = table.adventure
    about = (lines(story.notes, "keeper-only")
             + "".join(drawer(one.name, lines(one.about) + (f'<p class="helper">有人问就肯说：{e("".join(f"“{say}”" for say in one.tells))}</p>' if one.tells else "") + forms("person-drop", "", "去掉", hidden={"name": one.name}, look="danger", confirm="再点一次就去掉"))
                       for one in story.people)
             + drawer("加一个人物", forms("person", write("name", "名字", limit=40, needed=True) + prose("about", "想要什么，知道什么，瞒着什么")
                                          + prose("tells", "有人问就肯说的话（一行一句）", rows=3), "加上"))
             + drawer("改真相和开头", forms("story", prose("hook", "开头（玩家开场前就看得到）", story.hook, rows=4) + prose("notes", "真相（只有你看得到）", story.notes, rows=8), "存下")))
    scenes = "".join(_scene(table, one, forms) for one in story.scenes)
    add = drawer("加一个场景", forms("scene-add", write("title", "地点或场面", limit=40, needed=True) + prose("read_aloud", "到了以后念给大家听", rows=4)
                                 + prose("notes", "只有你看得到的", rows=4) + pick("from", "从哪里能过去", [(one.scene_id, one.title) for one in story.scenes], table.scene.scene_id), "加上"))
    own = "、".join(one.name for one in story.foe_kinds)
    save = (f'<p class="helper">改过的剧本跟着这张桌子走。</p><div class="toolbar">'
            f'<a class="button-link ghost" href="/app/dnd/new?again={e(table.table_id)}">用它再开一桌</a>'
            f'<a class="button-link ghost" href="{e(table_path(table.table_id, "adventure.json"))}" download>把剧本存成文件</a></div>')
    return card(story.title, about) + card("场景", scenes + add) + (card("这个剧本自己的怪物", f"<p>{e(own)}</p>") if own else "") + card("", save)


def _scene(table: Table, scene: Scene, forms: Forms) -> str:
    here = scene.scene_id == table.scene_id
    fixed = {"scene_id": scene.scene_id}
    drop = lambda what, key: forms("scene-drop", "", "去掉", hidden={**fixed, "what": what, "key": key}, look="ghost", css="toolbar")  # noqa: E731
    checks = "".join(f"<li>{e(one.when or check_name(one.what))}：{"不用掷" if one.sure else f"{e(check_name(one.what))} DC {one.dc}"}{f'。过了：{e(one.passed)}' if one.passed else ''}{drop('check', one.check_id)}</li>" for one in scene.checks)
    foes = "".join(f"<li>{e(one.kind)}：{one.base} 个，每位玩家再加 {one.per_hero:g} 个{drop('foe', one.kind)}</li>" for one in scene.foes)
    rewards = "".join(f"<li>{e(one.where)}：{e('、'.join(one.items))}{f' {one.gold} 金币' if one.gold else ''}{drop('reward', one.reward_id)}</li>" for one in scene.rewards)
    exits = "".join(f"<li>去{e(target.title)}{f'：{e(one.how)}' if one.how else ''}{drop('exit', one.to)}</li>" for one in scene.exits if (target := table.adventure.scene(one.to)))
    lists = "".join(f'<h4>{title}</h4><ul class="event-list">{rows}</ul>' for title, rows in (("可以掷的", checks), ("敌人", foes), ("能拿到的", rewards), ("能去哪", exits)) if rows)
    others = [(one.scene_id, one.title) for one in table.adventure.scenes if one.scene_id != scene.scene_id]
    ground = '<p class="helper">这里有现成的战斗地图，开打时勾上就铺好。</p>' if scene.ground else ""
    body = (lines(scene.read_aloud, "read-aloud") + lines(scene.notes, "keeper-only") + lists + ground
            + ("" if here or table.status != "playing" else forms("go", prose("text", "到了以后念给大家听", scene.read_aloud, rows=4), "带大家去这里", hidden=fixed))
            + drawer("改这一段", forms("scene", write("title", "地点或场面", scene.title, limit=40, needed=True) + prose("read_aloud", "到了以后念给大家听", scene.read_aloud, rows=6)
                                   + prose("notes", "只有你看得到的", scene.notes, rows=6) + prose("fight_note", "打起来的话", scene.fight_note, rows=3)
                                   + count("meant_for", "到这里大家该有几级（不管就空着）", scene.meant_for or "", low=1, high=20), "存下", hidden=fixed))
            + drawer("加一条检定", forms("scene-check", '<div class="field-grid">' + pick("what", "掷什么", _CHECKS) + count("dc", "难度 DC", 13, low=1, high=40)
                                    + write("when", "什么时候掷", example="例如 翻看钟楼的地板") + "</div>" + prose("passed", "过了告诉玩家什么", rows=2) + prose("failed", "没过呢", rows=2), "加上", hidden=fixed))
            + drawer("加敌人", forms("scene-foe", '<div class="field-grid">' + kind_pick(table) + count("base", "固定几个", 0, high=40)
                                  + count("per_hero", "每位玩家再加几个", 1, high=10) + "</div>", "加上", hidden=fixed))
            + drawer("加能拿到的东西", forms("scene-reward", write("where", "在哪里") + write("items", "东西（用顿号隔开）") + count("gold", "金币", 0), "加上", hidden=fixed))
            + (drawer("加一条路", forms("scene-exit", pick("to", "通到哪里", others) + write("how", "怎么过去"), "加上", hidden=fixed)) if others else "")
            + ("" if here or len(table.adventure.scenes) < 2 else forms("scene-remove", "", "去掉这个场景", hidden=fixed, look="danger", confirm="再点一次就去掉")))
    marks = "现在在这里" if here else "去过了" if scene.scene_id in table.visited else ""
    return drawer(scene.title, body, hint=marks)



