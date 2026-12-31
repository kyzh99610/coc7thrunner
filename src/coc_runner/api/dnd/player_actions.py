"""What a player's buttons do. The names are the last part of the form addresses, and the only ones the players' entrance lets through."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import NamedTuple

from coc_runner.api.dnd.card_actions import CARD_ACTIONS
from coc_runner.api.dnd.forms import Form, amount, line, maybe, number, one_of, picked, ticked, words
from coc_runner.dnd.cards import STANDARD_ARRAY, make_hero, ready_made, roll_scores
from coc_runner.dnd.models import Hero
from coc_runner.dnd.play import Play
from coc_runner.dnd.rules import ABILITIES, BACKGROUNDS, CALLINGS, MODES, PEOPLES, Refusal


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
    scores: Sequence[int] | Mapping[str, int] = STANDARD_ARRAY
    if how == "own":
        scores = {key: number(form, f"score_{key}", label, 3, 18) for key, label in ABILITIES.items()}
    elif how == "roll":
        scores = roll_scores(play.dice)
    play.seat_card(me, make_hero(name=name, calling=calling, people=people, background=background, level=hero.level, player=hero.player,
                              scores=scores, edition=play.table.edition, hero_id=me))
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


def _act(play: Play, me: str, form: Form) -> None:
    play.declare(me, words(form, "text", "你做什么", limit=2000, needed=True), private=ticked(form, "private"))


def _roll(play: Play, me: str, form: Form) -> None:
    play.answer(form.get("ask_id", ""), hero_id=me, mode=_mode(form), extra=amount(form, "extra", "再加"), inspired=ticked(form, "inspired"))


def _check(play: Play, me: str, form: Form) -> None:
    what = form.get("what", "")
    save = what.startswith("save:")
    play.check(me, what.removeprefix("save:"), mode=_mode(form), extra=amount(form, "extra", "再加"), inspired=ticked(form, "inspired"), save=save)


def _attack(play: Play, me: str, form: Form) -> None:
    play.attack(me, form.get("attack_id", ""), form.get("target", ""), mode=_mode(form), both_hands=ticked(form, "both_hands"),
                extra_hit=amount(form, "extra_hit", "命中再加"), extra_damage=amount(form, "extra_damage", "伤害再加"),
                bonus_action=ticked(form, "bonus"), inspired=ticked(form, "inspired"))


def _cast(play: Play, me: str, form: Form) -> None:
    play.cast(me, form.get("spell_id", ""), ring=number(form, "ring", "用几环的法术位", 0, 9, 0), targets=picked(form, "target_"), mode=_mode(form),
              extra=amount(form, "extra", "命中再加"), ritual=ticked(form, "ritual"))


def _use(play: Play, me: str, form: Form) -> None:
    play.use(me, form.get("resource_id", ""), count=number(form, "count", "用几点", 1, 200, 1), target=form.get("target", ""))


def _level(play: Play, me: str, form: Form) -> None:
    play.take_level(me, roll=form.get("how") == "roll", raises=[form.get("raise_1", ""), form.get("raise_2", "")])


def _coins(play: Play, me: str, form: Form) -> None:
    hero = play.hero(me)
    hero.gold, hero.silver, hero.copper = (number(form, key, name, 0, 999999, getattr(hero, key))
                                           for key, name in (("gold", "金币"), ("silver", "银币"), ("copper", "铜币")))


def _drop(play: Play, me: str, form: Form) -> None:
    hero = play.hero(me)
    if not any(one.item_id == form.get("item_id") for one in hero.items):
        raise Refusal("背包里已经没有它了。")
    hero.items = [one for one in hero.items if one.item_id != form.get("item_id")]


def _notes(play: Play, me: str, form: Form) -> None:
    play.hero(me).notes = words(form, "notes", "笔记", limit=6000)


PLAYER_ACTIONS: Mapping[str, Action] = {
    "make": Action(_make, "做好了人物卡"),
    "ready": Action(_ready, "选了现成的人物"),
    "remake": Action(_remake, "重新做人物卡"),
    "act": Action(_act, "说了要做什么", "act"),
    "take-back": Action(lambda play, me, form: play.take_back(me, form.get("deed_id", "")), "收回了一句话", "act"),
    "roll": Action(_roll, "掷骰"),
    "check": Action(_check, "掷骰"),
    "dice": Action(lambda play, me, form: play.throw(amount(form, "dice", "骰子", needed=True), hero_id=me), "掷骰"),
    "attack": Action(_attack, "攻击", "fight"),
    "quick": Action(lambda play, me, form: play.quick(me, form.get("what", ""), bonus=ticked(form, "bonus")), "做了个动作", "fight"),
    "end-turn": Action(lambda play, me, form: play.next_turn(me), "结束了一轮", "fight"),
    "cast": Action(_cast, "施放法术"),
    "let-go": Action(lambda play, me, form: play.let_go(me), "不再专注"),
    "use": Action(_use, "用了一项能力"),
    "hit-die": Action(lambda play, me, form: play.spend_hit_die(me), "花了一颗生命骰"),
    "level": Action(_level, "升级"),
    "item-use": Action(lambda play, me, form: play.use_item(me, form.get("item_id", "")), "用了一样东西", "bag"),
    "item-drop": Action(_drop, "丢掉了一样东西", "bag"),
    "item-give": Action(lambda play, me, form: play.hand_over(me, form.get("item_id", ""), form.get("to", ""), number(form, "count", "几个", 1, 9999, 1)),
                        "给了同伴一样东西", "bag"),
    "item-add": Action(lambda play, me, form: play.add_item(me, line(form, "name", "东西", limit=40, needed=True), count=maybe(form, "count", "几个", 1, 9999) or 1,
                                                            note=line(form, "note", "说明")), "背包里加了一样东西", "bag"),
    "coins": Action(_coins, "改了钱数", "bag"),
    "notes": Action(_notes, "", "notes"),
    **{name: Action(run, label, "card") for name, (run, label) in CARD_ACTIONS.items()},
}
