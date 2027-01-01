"""What the DM's buttons do."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import NamedTuple

from coc_runner.api.dnd.card_actions import split_list
from coc_runner.api.dnd.forms import Form, amount, line, maybe, number, one_of, picked, ticked, words
from coc_runner.dnd.models import (
    MAX_HEROES, Exit, FoeAttack, FoeGroup, FoeKind, Hero, Person, Reward, Scene, SceneCheck,
)
from coc_runner.dnd.play import Play
from coc_runner.dnd.rules import ABILITIES, CONDITIONS, DAMAGE_TYPES, MODES, RATING_XP, SKILLS, Refusal, read_amount


class Action(NamedTuple):
    run: Callable[[Play, Form], object]
    label: str
    then: str = "now"


def _mode(form: Form) -> str:
    return one_of(form, "mode", "怎么掷", MODES, "normal")


def _narrate(play: Play, form: Form) -> None:
    play.narrate(words(form, "text", "你说", limit=6000, needed=True), only=picked(form, "only_"), answers=picked(form, "deed_"))


def _talk(play: Play, form: Form) -> None:
    play.aside(line(form, "text", "桌边说一句", limit=300, needed=True))


def _seen_all(play: Play, form: Form) -> None:
    play.seen(deeds=[one.deed_id for one in play.table.deeds])


def _tell(play: Play, form: Form) -> None:
    only = form.get("only", "")
    play.tell(form.get("check_id", ""), passed=ticked(form, "passed"), text=words(form, "text", "告诉玩家", limit=6000, needed=True), only=[only] if only else [])


def _ask(play: Play, form: Form) -> None:
    what = form.get("quick") or form.get("what", "")
    chosen = [] if ticked(form, "everyone") else picked(form, "hero_")
    if not chosen and (ticked(form, "everyone") or form.get("quick")):
        chosen = [hero.hero_id for hero in play.table.heroes if hero.made and hero.fate != "dead"]
    play.ask(chosen, what=what.removeprefix("save:"), kind="save" if what.startswith("save:") else "check",
             dc=maybe(form, "dc", "难度 DC", 1, 40), mode=_mode(form), tell=not ticked(form, "quiet"), reason=line(form, "reason", "为了什么"),
             check_id=form.get("check_id", ""), dice=amount(form, "dice", "没过会受多少伤害"),
             kind_of_damage=one_of(form, "kind", "伤害类型", {"", *DAMAGE_TYPES}), half=ticked(form, "half"),
             condition=one_of(form, "condition", "没过会陷入", {"", *CONDITIONS}), together=ticked(form, "together"))


def _quiet(play: Play, form: Form) -> None:
    play.going()
    play.quiet_check([hero.hero_id for hero in play.table.heroes if hero.made and hero.fate != "dead"], form.get("what", ""), maybe(form, "dc", "难度 DC", 1, 40))


def _go(play: Play, form: Form) -> None:
    play.go_to(form.get("scene_id", ""), words(form, "text", "念给大家听", limit=6000))


def _finish(play: Play, form: Form) -> None:
    play.finish(line(form, "title", "结局", limit=40, needed=True), words(form, "text", "念给大家听", limit=6000))


def _adjust(play: Play, form: Form) -> None:
    how = one_of(form, "how", "怎么了", {"hurt", "heal", "temp"})
    hurt = how == "hurt"
    play.adjust(form.get("who", ""), how, amount(form, "amount", "多少", needed=True), kind=one_of(form, "kind", "伤害类型", {"", *DAMAGE_TYPES}) if hurt else "",
                factor=one_of(form, "factor", "算多少", {"whole", "half", "double"}, "whole") if hurt else "whole")


def _condition(play: Play, form: Form) -> None:
    play.set_condition(form.get("who", ""), form.get("condition", ""), rounds=maybe(form, "rounds", "几轮", 1, 600), on=ticked(form, "on"), by_hand=True)


def _foe_attack(play: Play, form: Form) -> None:
    play.foe_attack(form.get("foe_id", ""), number(form, "place", "用什么", -1, 20), [form.get("target", ""), *picked(form, "target_")], mode=_mode(form),
                    anywhere=ticked(form, "anywhere"))


def _attack_and_next(play: Play, form: Form) -> None:
    _foe_attack(play, form)
    if play.table.fight and play.table.fight.current == form.get("foe_id"):
        play.next_turn()


def _map(play: Play, form: Form) -> None:
    """One press on a square: somebody walks there, is put there, or the ground changes."""
    what, _, who = form.get("do", "").partition(":")
    spot = form.get("spot", "")
    if what == "step" and play.table.fight:
        play.step(play.table.fight.current, spot)
    elif what == "put":
        play.put(who, spot)
    else:
        play.draw(spot, what)


def _ground(play: Play, form: Form) -> None:
    how = one_of(form, "how", "地图", {"on", "off", "keep"})
    if how == "on":
        play.lay_ground(number(form, "wide", "宽几格", 6, 24, 14), number(form, "high", "高几格", 6, 20, 10))
    elif how == "off":
        play.clear_ground()
    else:
        play.keep_ground()


def _foe_add(play: Play, form: Form) -> None:
    play.bring(form.get("kind", ""), number(form, "count", "几个", 1, 20, 1), friendly=form.get("side") == "friend", hidden=ticked(form, "hidden"))


def _foe_change(play: Play, form: Form) -> None:
    top = number(form, "max_hp", "生命上限", 1, 9999)
    play.change_foe(form.get("foe_id", ""), name=line(form, "name", "名字", limit=40, needed=True), ac=number(form, "ac", "护甲", 1, 40), max_hp=top,
                    hp=number(form, "hp", "现在的生命", 0, 9999, top))


def _kind_blow(form: Form, place: int) -> FoeAttack | None:
    end = f"_{place}"
    name = line(form, f"attack{end}", "攻击", limit=40)
    if not name:
        return None
    save = one_of(form, f"save{end}", "豁免", {"", *ABILITIES})
    return FoeAttack.model_validate({
        "name": name, "hit": 0 if save else number(form, f"hit{end}", "命中加值", -5, 20, 0), "dice": amount(form, f"dice{end}", "伤害"),
        "kind": one_of(form, f"kind{end}", "伤害类型", DAMAGE_TYPES, "钝击"), "save": save, "dc": number(form, f"dc{end}", "豁免 DC", 1, 40, 12), "half": ticked(form, f"half{end}"),
        "ranged": ticked(form, f"ranged{end}"), "reach": line(form, f"reach{end}", "距离", limit=40) or "5 尺", "recharge": number(form, f"recharge{end}", "用过以后", 0, 7, 0)})


def _kind_add(play: Play, form: Form) -> None:
    attacks = [one for place in (1, 2) if (one := _kind_blow(form, place))]
    swings = number(form, "swings", "一轮打几下", 1, 6, 1)
    _into_the_book(play, FoeKind.model_validate({
        "name": line(form, "name", "名字", limit=40, needed=True), "ac": number(form, "ac", "护甲", 1, 40, 12), "hp": number(form, "hp", "生命", 1, 9999, 10),
        "speed": number(form, "speed", "速度", 0, 500, 30), "xp": RATING_XP[one_of(form, "rating", "难度", RATING_XP, "1/8")], "sort": line(form, "sort", "是什么", limit=40),
        "scores": {key: number(form, f"score_{key}", name, 1, 30, 10) for key, name in ABILITIES.items()}, "note": words(form, "note", "别的本事", limit=1000),
        "attacks": attacks, "combo": [attacks[0].name] * swings if attacks and swings > 1 and not attacks[0].save else [], "pack": ticked(form, "pack")}))


def _kind_copy(play: Play, form: Form) -> None:
    """A stronger, weaker or just renamed copy of a creature from the book."""
    like = play.kinds().get(form.get("like", ""))
    if like is None:
        raise Refusal("先选照着谁。")
    better, harm = number(form, "better", "命中、DC 都加", -5, 10, 0), amount(form, "more", "每一下多伤害")
    attacks = [one.model_copy(update={"hit": one.hit + better, "dc": max(1, min(40, one.dc + better)),
                                      "dice": str(read_amount(one.dice).plus(read_amount(harm))) if harm and one.dice else one.dice}) for one in like.attacks]
    name = line(form, "name", "名字", limit=40, needed=True)
    _into_the_book(play, like.model_copy(update={
        "name": name, "hp": maybe(form, "hp", "生命", 1, 9999) or like.hp, "ac": maybe(form, "ac", "护甲", 1, 40) or like.ac, "attacks": attacks}, deep=True))


def _into_the_book(play: Play, kind: FoeKind) -> None:
    story = play.table.adventure
    rows = [one for one in story.foe_kinds if one.name != kind.name]
    if len(rows) >= 60:
        raise Refusal("怪物册满了。")
    story.foe_kinds = [*rows, kind]


def _xp(play: Play, form: Form) -> None:
    play.give_xp(picked(form, "hero_"), number(form, "each", "每人多少", 1, 100000))


def _give(play: Play, form: Form) -> None:
    play.give(form.get("hero", ""), items=split_list(line(form, "items", "东西", limit=400)),
              **{key: number(form, key, name, -9999, 9999, 0) for key, name in (("gold", "金币"), ("silver", "银币"), ("copper", "铜币"))})


def _reward(play: Play, form: Form) -> None:
    play.give_reward(form.get("reward_id", ""), form.get("hero", ""))


def _notes(play: Play, form: Form) -> None:
    play.table.dm_notes = words(form, "notes", "笔记", limit=6000)


def _seat_add(play: Play, form: Form) -> None:
    if len(play.table.heroes) >= MAX_HEROES:
        raise Refusal(f"最多坐 {MAX_HEROES} 位玩家。")
    name = line(form, "player", "玩家", limit=40, needed=True)
    level = max((hero.level for hero in play.table.heroes), default=1)
    play.table.heroes = [*play.table.heroes, Hero(name=name, player=name, level=level)]


# ---------------------------------------------------------------- the adventure
def _story(play: Play, form: Form) -> None:
    story = play.table.adventure
    story.hook, story.notes = words(form, "hook", "开头", limit=6000), words(form, "notes", "真相", limit=6000)


def _person(play: Play, form: Form) -> None:
    story, name = play.table.adventure, line(form, "name", "名字", limit=40, needed=True)
    if len(story.people) >= 30:
        raise Refusal("人物太多了，先去掉几个。")
    says = [part for part in words(form, "tells", "有人问就肯说的话", limit=1600).splitlines() if part.strip()]
    if len(says) > 8 or any(len(part.strip()) > 200 for part in says):
        raise Refusal("“有人问就肯说的话”最多 8 句，一行一句，每句 200 字以内。")
    story.people = [*(one for one in story.people if one.name != name), Person(name=name, about=words(form, "about", "这个人", limit=6000), tells=says)]


def _person_drop(play: Play, form: Form) -> None:
    play.table.adventure.people = [one for one in play.table.adventure.people if one.name != form.get("name")]


def _the_scene(play: Play, form: Form) -> Scene:
    scene = play.table.adventure.scene(form.get("scene_id", ""))
    if scene is None:
        raise Refusal("没有这个场景。")
    return scene


def _scene(play: Play, form: Form) -> None:
    scene = _the_scene(play, form)
    scene.title = line(form, "title", "地点或场面", limit=40, needed=True)
    scene.read_aloud, scene.notes, scene.fight_note = (words(form, key, label, limit=6000) for key, label in (
        ("read_aloud", "念给大家听"), ("notes", "只有你看得到的"), ("fight_note", "打起来的话")))
    scene.meant_for = number(form, "meant_for", "到这里该有几级", 0, 20, 0)


def _scene_add(play: Play, form: Form) -> None:
    story = play.table.adventure
    if len(story.scenes) >= 60:
        raise Refusal("场景太多了。")
    before = story.scene(form.get("from", ""))
    scene = Scene(title=line(form, "title", "地点或场面", limit=40, needed=True), read_aloud=words(form, "read_aloud", "念给大家听", limit=6000),
                  notes=words(form, "notes", "只有你看得到的", limit=6000))
    story.scenes = [*story.scenes, scene]
    if before:
        scene.exits = [Exit(to=before.scene_id, how="原路回去")]
        before.exits = _room(before.exits, Exit(to=scene.scene_id), 12)


def _room(rows: list, one: object, most: int) -> list:
    if len(rows) >= most:
        raise Refusal("这个场景放不下更多了，先去掉一条。")
    return [*rows, one]


def _scene_check(play: Play, form: Form) -> None:
    scene = _the_scene(play, form)
    scene.checks = _room(scene.checks, SceneCheck(
        what=one_of(form, "what", "掷什么", {*SKILLS, *ABILITIES}), dc=number(form, "dc", "难度 DC", 1, 40), when=line(form, "when", "什么时候掷"),
        passed=words(form, "passed", "过了", limit=6000), failed=words(form, "failed", "没过", limit=6000)), 20)


def _scene_foe(play: Play, form: Form) -> None:
    scene, kind = _the_scene(play, form), one_of(form, "kind", "什么", play.kinds())
    base, per_hero = number(form, "base", "固定几个", 0, 40, 0), number(form, "per_hero", "每位玩家再加几个", 0, 10, 0)
    if not base and not per_hero:
        raise Refusal("至少要有一个。")
    scene.foes = _room([one for one in scene.foes if one.kind != kind], FoeGroup(kind=kind, base=base, per_hero=per_hero), 10)


def _scene_reward(play: Play, form: Form) -> None:
    scene, items, gold = _the_scene(play, form), split_list(line(form, "items", "东西", limit=400)), number(form, "gold", "金币", 0, 9999, 0)
    if not items and not gold:
        raise Refusal("先写能拿到什么。")
    scene.rewards = _room(scene.rewards, Reward(where=line(form, "where", "在哪里"), items=items, gold=gold), 12)


def _scene_exit(play: Play, form: Form) -> None:
    scene, to = _the_scene(play, form), form.get("to", "")
    if play.table.adventure.scene(to) is None or to == scene.scene_id:
        raise Refusal("先选通到哪里。")
    scene.exits = _room([one for one in scene.exits if one.to != to], Exit(to=to, how=line(form, "how", "怎么过去")), 12)


def _scene_drop(play: Play, form: Form) -> None:
    rows, key = {"check": ("checks", "check_id"), "foe": ("foes", "kind"), "reward": ("rewards", "reward_id"), "exit": ("exits", "to")}[
        one_of(form, "what", "去掉什么", {"check", "foe", "reward", "exit"})]
    scene = _the_scene(play, form)
    setattr(scene, rows, [one for one in getattr(scene, rows) if getattr(one, key) != form.get("key")])


def _scene_remove(play: Play, form: Form) -> None:
    story, scene = play.table.adventure, _the_scene(play, form)
    if scene.scene_id == play.table.scene.scene_id:
        raise Refusal("大家正在这里。先去别的场景。")
    for one in story.scenes:
        one.exits = [way for way in one.exits if way.to != scene.scene_id]
    story.scenes = [one for one in story.scenes if one.scene_id != scene.scene_id]


DESK_ACTIONS: Mapping[str, Action] = {
    "start": Action(lambda play, form: play.start(), "开场"),
    "narrate": Action(_narrate, "讲了一段", "say"),
    "talk": Action(_talk, "说了一句", "table-talk"),
    "seen": Action(lambda play, form: play.seen(results=[form.get("result_id", "")]), "看过一次检定"),
    "seen-all": Action(_seen_all, "看过大家说的"),
    "tell": Action(_tell, "说了一段"),
    "ask": Action(_ask, "让大家掷骰"),
    "quiet": Action(_quiet, "暗骰"),
    "answer": Action(lambda play, form: play.answer(form.get("ask_id", "")), "替玩家掷骰"),
    "drop-ask": Action(lambda play, form: play.drop_ask(form.get("ask_id", "")), "收回一次检定"),
    "go": Action(_go, "换了场景"),
    "finish": Action(_finish, "写了结局"),
    "reopen": Action(lambda play, form: play.reopen(), "接着玩"),
    "adjust": Action(_adjust, "改了生命"),
    "condition": Action(_condition, "改了状态"),
    "steady": Action(lambda play, form: play.steady(form.get("hero", "")), "让人物稳定下来", "heroes"),
    "death-save": Action(lambda play, form: play.death_save(form.get("hero", "")), "让人物掷死亡豁免"),
    "bring-back": Action(lambda play, form: play.bring_back(form.get("hero", ""), number(form, "hp", "生命", 1, 9999, 1)), "救活了人物", "heroes"),
    "scene-foes": Action(lambda play, form: play.bring_scene(hidden=ticked(form, "hidden")), "放上了敌人", "foes"),
    "foe-add": Action(_foe_add, "放上了敌人", "foes"),
    "foe-show": Action(lambda play, form: play.reveal(form.get("foe_id", ""), hidden=ticked(form, "hidden")), "藏起或亮出敌人", "foes"),
    "foe-change": Action(_foe_change, "改了敌人的数字", "foes"),
    "foe-remove": Action(lambda play, form: play.remove_foe(form.get("foe_id", "")), "拿走了敌人", "foes"),
    "foe-attack": Action(_foe_attack, "敌人攻击"),
    "foe-attack-next": Action(_attack_and_next, "敌人攻击", "fight"),
    "chance": Action(lambda play, form: play.take_chance(form.get("foe_id", ""), form.get("hero_id", ""), number(form, "place", "用什么", 0, 20)), "借机攻击", "fight"),
    "spare": Action(lambda play, form: play.spare(form.get("foe_id", "")), "留了活口", "fight"),
    "kind-add": Action(_kind_add, "写了一种怪物", "foes"),
    "kind-copy": Action(_kind_copy, "写了一种怪物", "foes"),
    "map": Action(_map, "动了地图", "fight"),
    "ground": Action(_ground, "动了地图", "fight"),
    "fight-start": Action(lambda play, form: play.start_fight(surprised=picked(form, "surprised_"), ground=ticked(form, "ground")), "开打", "fight"),
    "fight-rest": Action(lambda play, form: play.roll_for_the_rest(), "替大家掷先攻", "fight"),
    "fight-end": Action(lambda play, form: play.end_fight(), "停手"),
    "next": Action(lambda play, form: play.next_turn(), "轮到下一个", "fight"),
    "xp": Action(_xp, "发了经验", "heroes"),
    "level-up": Action(lambda play, form: play.grant_level(picked(form, "hero_")), "让大家升级", "heroes"),
    "give": Action(_give, "给了东西", "heroes"),
    "reward": Action(_reward, "给了奖励", "here"),
    "inspire": Action(lambda play, form: play.inspire(form.get("hero", ""), ticked(form, "on")), "给了激励", "heroes"),
    "tire": Action(lambda play, form: play.tire(form.get("hero", ""), number(form, "level", "力竭几级", 0, 6)), "改了力竭", "heroes"),
    "rest": Action(lambda play, form: play.rest(form.get("how", "")), "休息"),
    "shop": Action(lambda play, form: play.open_shop(ticked(form, "on"), number(form, "rate", "价钱", 10, 1000, 100)), "开店或者关门", "tools"),
    "idea": Action(lambda play, form: play.idea(form.get("about", "")), "随手抽了一个"),
    "throw": Action(lambda play, form: play.throw(amount(form, "dice", "骰子", needed=True), secret=ticked(form, "secret")), "掷骰"),
    "notes": Action(_notes, "", "tools"),
    "seat-add": Action(_seat_add, "加了座位", ""),
    "story": Action(_story, "改了剧本", "adventure"),
    "person": Action(_person, "改了剧本里的人", "adventure"),
    "person-drop": Action(_person_drop, "改了剧本里的人", "adventure"),
    "scene": Action(_scene, "改了场景", "adventure"),
    "scene-add": Action(_scene_add, "加了场景", "adventure"),
    "scene-check": Action(_scene_check, "加了检定", "adventure"),
    "scene-foe": Action(_scene_foe, "加了敌人", "adventure"),
    "scene-reward": Action(_scene_reward, "加了能拿到的东西", "adventure"),
    "scene-exit": Action(_scene_exit, "加了一条路", "adventure"),
    "scene-drop": Action(_scene_drop, "改了场景", "adventure"),
    "scene-remove": Action(_scene_remove, "去掉了场景", "adventure"),
}
