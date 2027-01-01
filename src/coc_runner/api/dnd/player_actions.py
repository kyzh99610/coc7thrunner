"""What a player's buttons do. The names are the last part of the form addresses, and the only ones the players' entrance lets through."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import NamedTuple

from coc_runner.api.dnd.card_actions import CARD_ACTIONS
from coc_runner.api.dnd.forms import Form, amount, line, maybe, number, one_of, picked, ticked, words
from coc_runner.domain.table_talk import only_talk
from coc_runner.dnd.cards import STANDARD_ARRAY, make_hero, ready_made, roll_scores
from coc_runner.dnd.models import Hero
from coc_runner.dnd.play import AT_FOES, AT_FRIENDS, Play
from coc_runner.dnd.rules import ABILITIES, BACKGROUNDS, CALLINGS, MODES, PEOPLES, STYLES, Refusal


class Action(NamedTuple):
    run: Callable[[Play, str, Form], None]
    label: str  # what an undo calls this step when nothing was written in the record; empty: not worth undoing
    then: str = "now"  # the part of the page to come back to


def _mode(form: Form) -> str:
    return one_of(form, "mode", "怎么掷", MODES, "normal")


def _make(play: Play, me: str, form: Form) -> None:
    hero = play.hero(me)
    if hero.made:
        raise Refusal("这张卡已经做好了。")
    how = one_of(form, "scores", "六项属性怎么来", {"array", "roll", "own"}, "array")
    calling, people = one_of(form, "calling", "职业", CALLINGS), one_of(form, "people", "种族", PEOPLES)
    background = one_of(form, "background", "背景", {"", *BACKGROUNDS})
    name = line(form, "name", "名字", limit=40, needed=True)
    if PEOPLES[people].edition not in {"", play.table.edition}:
        raise Refusal(f"这张桌子用的规则里没有{people}。")
    scores: Sequence[int] | Mapping[str, int] = STANDARD_ARRAY
    if how == "own":
        scores = {key: number(form, f"score_{key}", label, 3, 18) for key, label in ABILITIES.items()}
    elif how == "roll":
        scores = roll_scores(play.dice)
    play.seat_card(me, make_hero(name=name, calling=calling, people=people, background=background, level=hero.level, player=hero.player,
                              scores=scores, edition=play.table.edition, hero_id=me, style=one_of(form, "style", "战斗风格", {"", *STYLES}),
                              path=line(form, "path", "子职业", limit=60)))
    if how == "roll":
        play.note("roll", f"{name}掷出的属性：{'、'.join(map(str, scores))}", who=me)


def _ready(play: Play, me: str, form: Form) -> None:
    hero = play.hero(me)
    if hero.made:
        raise Refusal("这张卡已经做好了。")
    play.seat_card(me, ready_made(number(form, "place", "人物", 0, 20), level=hero.level, edition=play.table.edition, hero_id=me, player=hero.player))


def _remake(play: Play, me: str, form: Form) -> None:
    hero = play.hero(me)
    if play.table.status != "lobby":
        raise Refusal("已经开场了，直接在卡上改吧。")
    play.seat_card(me, Hero(hero_id=me, name=hero.player or hero.name, player=hero.player, level=hero.level))


def _talk(play: Play, me: str, form: Form) -> None:
    play.aside(line(form, "text", "桌边说一句", limit=300, needed=True), hero_id=me, only=[me] if ticked(form, "private") else ())


def _act(play: Play, me: str, form: Form) -> None:
    if aside := only_talk(form.get("text", "")):
        play.aside(aside[:300], hero_id=me, only=[me] if ticked(form, "private") else ())
        return
    play.declare(me, words(form, "text", "你做什么", limit=2000, needed=True), private=ticked(form, "private"))


def _roll(play: Play, me: str, form: Form) -> None:
    play.answer(form.get("ask_id", ""), hero_id=me, mode=_mode(form), extra=amount(form, "extra", "再加"), inspired=ticked(form, "inspired"),
                lent=picked(form, "lent_"), choice=form.get("choice", ""))


def _check(play: Play, me: str, form: Form) -> None:
    what = form.get("what", "")
    save = what.startswith("save:")
    play.check(me, what.removeprefix("save:"), mode=_mode(form), extra=amount(form, "extra", "再加"), inspired=ticked(form, "inspired"), save=save,
               lent=picked(form, "lent_"))


def _attack(play: Play, me: str, form: Form) -> None:
    play.attack(me, form.get("attack_id", ""), form.get("target", ""), mode=_mode(form), both_hands=ticked(form, "both_hands"),
                extra_hit=amount(form, "extra_hit", "命中再加"), extra_damage=amount(form, "extra_damage", "伤害再加"),
                bonus_action=ticked(form, "bonus"), inspired=ticked(form, "inspired"), offhand=ticked(form, "offhand"), reckless=ticked(form, "reckless"),
                flank=ticked(form, "flank"), smite=_smite(form), lent=picked(form, "lent_"), anywhere=ticked(form, "anywhere"))


def _smite(form: Form) -> str:
    return one_of(form, "smite", "至圣斩", {"", *(f"{when}{ring}" for when in ("", "c") for ring in range(1, 10))})


def _quick(play: Play, me: str, form: Form) -> None:
    what = form.get("what", "")
    play.quick(me, what, bonus=ticked(form, "bonus"), target=form.get("foe" if what in AT_FOES else "friend" if what in AT_FRIENDS else "", ""),
               words=line(form, "words", "说清楚一点", limit=80))


def _step(play: Play, me: str, form: Form) -> None:
    play.step(me, form.get("spot", ""))


def _cast(play: Play, me: str, form: Form) -> None:
    play.cast(me, form.get("spell_id", ""), ring=number(form, "ring", "用几环的法术位", -1, 9, 0), targets=picked(form, "target_"), mode=_mode(form),
              extra=amount(form, "extra", "命中再加"), ritual=ticked(form, "ritual"), again=ticked(form, "again"), around=form.get("around", ""),
              element=form.get("element", ""), lent=picked(form, "lent_"), inspired=ticked(form, "inspired"))


def _use(play: Play, me: str, form: Form) -> None:
    choice = form.get("choice", "")
    count = {"换法术位": "points", "换点数": "ring"}.get(choice, "count")
    play.use(me, form.get("resource_id", ""), count=number(form, count, "用几点", 1, 200, 1), target=form.get("target", ""), targets=picked(form, "target_"), choice=choice)


def _level(play: Play, me: str, form: Form) -> None:
    play.take_level(me, roll=form.get("how") == "roll", raises=[form.get("raise_1", ""), form.get("raise_2", "")],
                    path=line(form, "path", "子职业", limit=60), style=one_of(form, "style", "战斗风格", {"", *STYLES}))


def _coins(play: Play, me: str, form: Form) -> None:
    hero = play.hero(me)
    hero.gold, hero.silver, hero.copper = (number(form, key, name, 0, 999999, getattr(hero, key))
                                           for key, name in (("gold", "金币"), ("silver", "银币"), ("copper", "铜币")))


def _drop(play: Play, me: str, form: Form) -> None:
    hero = play.hero(me)
    if not any(one.item_id == form.get("item_id") for one in hero.items):
        raise Refusal("背包里已经没有它了。")
    hero.items = [one for one in hero.items if one.item_id != form.get("item_id")]


def _several(form: Form) -> int:
    return number(form, "count", "几个", 1, 9999, 1)


def _shared_money(play: Play, me: str, form: Form) -> None:
    gold, silver, copper = (number(form, key, name, 0, 99999, 0) for key, name in (("gold", "金币"), ("silver", "银币"), ("copper", "铜币")))
    play.share_money(me, gold * 100 + silver * 10 + copper, out=form.get("way") == "out")


def _notes(play: Play, me: str, form: Form) -> None:
    play.hero(me).notes = words(form, "notes", "笔记", limit=6000)


# Which drawer of the card a change belongs to, so that it is open again afterwards.
_CARD_PARTS = {"attack": "attacks", "casting": "magic", "spell": "magic", "slot": "magic", "feature": "features", "resource": "features", "proficiencies": "features"}

PLAYER_ACTIONS: Mapping[str, Action] = {
    "make": Action(_make, "做好了人物卡"),
    "ready": Action(_ready, "选了现成的人物"),
    "remake": Action(_remake, "重新做人物卡"),
    "act": Action(_act, "说了要做什么", "act"),
    "talk": Action(_talk, "说了一句", "table-talk"),
    "think-again": Action(lambda play, me, form: play.think_again(me), "换个做法", "act"),
    "take-back": Action(lambda play, me, form: play.take_back(me, form.get("deed_id", "")), "收回了一句话", "act"),
    "roll": Action(_roll, "掷骰"),
    "check": Action(_check, "掷骰"),
    "dice": Action(lambda play, me, form: play.throw(amount(form, "dice", "骰子", needed=True), hero_id=me), "掷骰"),
    "attack": Action(_attack, "攻击", "fight"),
    "quick": Action(_quick, "做了个动作", "fight"),
    "step": Action(_step, "走动", "fight"),
    "end-turn": Action(lambda play, me, form: play.next_turn(me), "结束了一轮", "fight"),
    "cast": Action(_cast, "施放法术"),
    "let-go": Action(lambda play, me, form: play.let_go(me), "不再专注"),
    "use": Action(_use, "用了一项能力"),
    "turn-back": Action(lambda play, me, form: play.turn_back(me), "变回自己"),
    "hit-die": Action(lambda play, me, form: play.spend_hit_die(me), "花了一颗生命骰"),
    "level": Action(_level, "升级"),
    "item-use": Action(lambda play, me, form: play.use_item(me, form.get("item_id", ""), form.get("target", "")), "用了一样东西", "bag"),
    "item-drop": Action(_drop, "丢掉了一样东西", "bag"),
    "item-give": Action(lambda play, me, form: play.hand_over(me, form.get("item_id", ""), form.get("to", ""), _several(form)),
                        "给了同伴一样东西", "bag"),
    "item-add": Action(lambda play, me, form: play.add_item(me, line(form, "name", "东西", limit=40, needed=True), count=maybe(form, "count", "几个", 1, 9999) or 1,
                                                            note=line(form, "note", "说明")), "背包里加了一样东西", "bag"),
    "item-wear": Action(lambda play, me, form: play.wear(me, form.get("item_id", "")), "穿戴了一样东西", "bag"),
    "take-off": Action(lambda play, me, form: play.take_off(me, form.get("what", "")), "收起了一样东西", "bag"),
    "item-sell": Action(lambda play, me, form: play.sell(me, form.get("item_id", ""), _several(form)), "卖掉了一样东西", "bag"),
    "buy": Action(lambda play, me, form: play.buy(me, form.get("ware", ""), _several(form), together=ticked(form, "together")), "买了东西", "bag"),
    "stash-take": Action(lambda play, me, form: play.take_from_stash(me, form.get("item_id", ""), _several(form)), "从公共行囊里拿了东西", "bag"),
    "stash-money": Action(_shared_money, "动了公共的钱", "bag"),
    "stash-split": Action(lambda play, me, form: play.split_stash(), "分了公共的钱", "bag"),
    "coins": Action(_coins, "改了钱数", "bag"),
    "notes": Action(_notes, "", "notes"),
    **{name: Action(run, label, f"card-{_CARD_PARTS.get(name.split('-')[1], name.split('-')[1])}") for name, (run, label) in CARD_ACTIONS.items()},
}
