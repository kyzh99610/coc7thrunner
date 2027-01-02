"""A D&D table that plays by itself: the local model speaks for the Dungeon Master and for seats without a player.

The model only chooses words and picks from lists. Dice, blows, damage and who stands where belong to the rules; in a fight nobody asks
the model at all, except to put a finished round into words.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any

from pydantic import BaseModel

from coc_runner.application import dnd_auto_words as words
from coc_runner.application.auto_table import LAST_CALL, NOT_ANSWERED, SAID_BEFORE, SAID_NOTHING, WAITING, Kind, Next
from coc_runner.application.auto_table_words import AT_A_COST, ON_THE_WAY, TOGETHER, Aside, PlayerTurns, agreed_to_go, as_a_proposal, as_declaration, by_name, cut, fresh, in_nobodys_mouth, is_crowd, led_astray, left_unanswered, nobody_speaks_for, not_so, nothing_handed_over, nothing_settled, off_the_map, only_a_question, own_way, said_once, same_again, split_up, talks_round, to_all, together, told_by_keeper, where_to, whole, with_his_answer, without_half_of_it, works_on
from coc_runner.application.dnd_auto_words import DndRuling, DndTelling, HeroRuling, Offers, RoundTold, Told, all_ai
from coc_runner.application.local_llm_service import LocalLLMAssistantRequest, LocalLLMService, LocalTurnDraftUnavailable, require_this_computer
from coc_runner.application.npc_voice import runs
from coc_runner.application.own_ideas import own_part, same_prop, why_not, will_do
from coc_runner.application.straight_answers import AMBIENCE, BESIDE_THE_POINT, KEPT_BACK, beside_the_point, dodges, keeps_it_back, lately, no_shrugs, not_twice, says_again, without_old_pictures
from coc_runner.application.what_stands import OUT_OF_TURN, STEADY, UP_TO_HIM, as_he_told_it, besides_the_clue, clash, in_his_own_words, in_order_of_weight, insists, left_to_him, mate_asked, somebody, told_this_round, what_about, without_bystanders
from coc_runner.dnd import tactics
from coc_runner.dnd.cards import ready_made
from coc_runner.dnd.core import check_name
from coc_runner.dnd.models import Deed, Hero, Sitting, Table
from coc_runner.dnd.play import Play
from coc_runner.dnd.rules import SKILLS, Refusal, level_for_xp
from coc_runner.dnd.service import DndService
from coc_runner.domain.auto_seats import ANY_TEMPER, TEMPERS, give_tempers
from coc_runner.domain.company import ALONG

PATIENCE = 3  # rounds without a step forward before the Dungeon Master moves the story on
_TRIES = 2  # how often the story then hangs on one roll before it goes on without it
_LIVELY, _FAIR, _SURE = .6, .2, .0
_ROOM = 1800
_SKILL_KEYS = {name: key for key, (name, _) in SKILLS.items()}
_SEARCHING = {"perception", "investigation"}
_GROWS = {4, 8, 12, 16, 19}
_BEST = {"战士": "str", "野蛮人": "str", "圣武士": "str", "游侠": "dex", "游荡者": "dex", "武僧": "dex", "法师": "int", "牧师": "wis", "德鲁伊": "wis",
         "吟游诗人": "cha", "术士": "cha", "邪术师": "cha"}


def _names(table: Table, heroes: Sequence[str]) -> str:
    return "、".join(hero.name for hero in table.heroes if hero.hero_id in heroes)


def _able(table: Table) -> list[Hero]:
    return [hero for hero in table.heroes if hero.made and hero.fate == "up" and hero.hp]


def _silent(table: Table, hero: Hero) -> bool:
    """Something new has been said since this hero last spoke, and nothing of theirs is waiting for an answer."""
    if any(deed.hero_id == hero.hero_id for deed in table.deeds):
        return False
    for one in reversed(table.log):
        if one.kind == "deed" and one.who == hero.hero_id:
            return False
        if one.kind == "say" and (one.only is None or hero.hero_id in one.only):
            return True
    return True


def _batch(table: Table) -> tuple[Deed, ...]:
    """What was said aloud is settled together, whispers one by one."""
    aloud = tuple(deed for deed in table.deeds if not deed.private)
    return aloud or tuple(table.deeds[:1])


def _untold(table: Table) -> list[str]:
    """Blows that have not been put into words yet."""
    auto = table.auto
    places = [place for place, one in enumerate(table.log) if auto and one.entry_id == auto.told]
    return [one.text for one in table.log[places[-1] + 1 if places else 0:] if one.kind in {"fight", "roll"} and one.only is None and one.text]


def next_step(table: Table, rulings: Mapping[tuple[str, ...], DndRuling] | None = None) -> Next:
    """Who has to do something now. Pure: the same saved game always gives the same answer."""
    auto = table.auto
    if auto is None or not auto.on:
        return Next(Kind.CLOSED, why="没有让 AI 上桌。")
    if table.status != "playing":
        return Next(Kind.CLOSED, why="还没开场。" if table.status == "lobby" else "这场冒险已经结束。")
    seats = [hero.hero_id for hero in table.heroes if hero.hero_id in auto.seats]
    if auto.dm and (asked := words.asked(table)):
        return Next(Kind.ANSWER, item=asked)
    if table.fight:
        if auto.dm and table.fight.round > 1 and table.fight.order and table.fight.at == 0 and len(_untold(table)) >= 3:
            return Next(Kind.TELL, item="round")
        waiting = tactics.waits_for(table, seats, dm=auto.dm)
        if waiting is None:
            return Next(Kind.FIGHT)
        return Next(Kind.PLAYERS, tuple(waiting), why=f"等{_names(table, waiting)}。") if waiting else Next(Kind.KEEPER, why="等主持人。")
    if mine := next((one for one in table.asks if one.hero_id in seats), None):
        return Next(Kind.ROLL, (mine.hero_id,), item=mine.ask_id)
    if table.asks:
        owners = tuple(dict.fromkeys(one.hero_id for one in table.asks))
        return Next(Kind.PLAYERS, owners, why=f"等{_names(table, owners)}掷骰。")
    if any(hero.owed_levels for hero in table.heroes if hero.hero_id in seats) or table.short_rest and any(_may_heal(hero) for hero in table.heroes if hero.hero_id in seats):
        return Next(Kind.TIDY)
    if auto.dm and (table.fight_xp or any(hero.fate in {"dying", "stable"} for hero in table.heroes)):
        return Next(Kind.TIDY)
    able = _able(table)
    if not able:
        return Next(Kind.END, item="") if auto.dm else Next(Kind.KEEPER, why="等主持人。")
    if silent := [hero.hero_id for hero in able if hero.hero_id in seats and _silent(table, hero)]:
        return Next(Kind.DECLARE, tuple(silent))
    if not auto.dm:
        return Next(Kind.KEEPER, why="等主持人。")
    if waiting := [hero.hero_id for hero in able if hero.hero_id not in seats and not any(deed.hero_id == hero.hero_id for deed in table.deeds)]:
        return Next(Kind.PLAYERS, tuple(waiting), why=f"等{_names(table, waiting)}说要做什么。")
    batch = _batch(table)
    if not batch:
        return Next(Kind.KEEPER, why="没有人能行动了，请主持人看一看。")
    decided = (rulings or {}).get(tuple(deed.deed_id for deed in batch))
    return Next(Kind.RULE if decided is None else Kind.TELL, tuple(dict.fromkeys(deed.hero_id for deed in batch)), item=decided)


def _may_heal(hero: Hero) -> bool:
    return hero.fate == "up" and 0 < hero.hp < hero.max_hp * .7 and hero.hit_dice_left > 0


@dataclass(slots=True)
class DndAutoService:
    """One step at a time, so that it can be stopped between any two of them."""

    tables: DndService
    calls: int = 0
    _rulings: dict[str, dict[tuple[str, ...], DndRuling]] = field(default_factory=dict)

    # --- the host's switch -------------------------------------------------------------------------------------------

    def seat(self, table_id: str, *, dm: bool, seats: Sequence[str], tempers: Mapping[str, str] = MappingProxyType({})) -> None:
        def sit(play: Play) -> None:
            table = play.table
            if table.status == "ended":
                raise Refusal("这场冒险已经结束了。")
            if set(seats) - {hero.hero_id for hero in table.heroes} or set(tempers.values()) - {*TEMPERS, ANY_TEMPER}:
                raise Refusal("选的人或性格不对，请重新选。")
            before = table.auto or Sitting()
            taken = [hero.hero_id for hero in table.heroes if hero.hero_id in set(seats)]
            for place, hero in enumerate(table.heroes):
                if hero.hero_id in taken and not hero.made:
                    play.seat_card(hero.hero_id, _somebody(table, place))
            now = before.model_copy(update={"dm": dm, "seats": taken, "tempers": give_tempers(taken, tempers, before.tempers)})
            table.auto = now if now.on else None
        self.tables.change(table_id, sit, label="")
        self._rulings.pop(table_id, None)

    # --- one step ----------------------------------------------------------------------------------------------------

    def look(self, table_id: str) -> Next:
        return next_step(self.tables.table(table_id), self._rulings.get(table_id))

    def advance(self, table_id: str, llm: LocalLLMService, *, still_on: Callable[[], bool] = lambda: True) -> Next:
        """Do the next thing if it is up to the AI. Returns what was done, or whom the table is waiting for."""
        table = self.tables.table(table_id)
        step = next_step(table, self._rulings.get(table_id))
        if step.kind in WAITING:
            return step
        if step.kind in {Kind.DECLARE, Kind.RULE, Kind.TELL, Kind.ANSWER}:
            llm = llm.for_players() if step.kind == Kind.DECLARE else llm
            require_this_computer(llm)
        if step.kind == Kind.DECLARE:
            self._declare(table, step, llm, still_on)
        elif step.kind == Kind.RULE:
            self._rule(table, llm, still_on)
        elif step.kind == Kind.ANSWER:
            self._answer(table, step.item, llm, still_on)
        elif step.kind == Kind.TELL and step.item == "round":
            self._tell_round(table, llm, still_on)
        elif step.kind == Kind.TELL:
            self._tell(table, step.item, llm, still_on)
        else:
            {Kind.FIGHT: self._fight, Kind.ROLL: self._roll, Kind.TIDY: self._tidy, Kind.END: self._end}[step.kind](table, step)
        return step

    def _ask[Answer: BaseModel](
        self, llm: LocalLLMService, key: str, label: str, context: dict[str, Any], schema: dict[str, Any], answer: type[Answer], temperature: float,
    ) -> Answer | None:
        for _ in range(2):
            self.calls += 1
            result = llm.generate_assistant(LocalLLMAssistantRequest(
                workspace_key=key, task_key=key, task_label=label, context=context, answer_schema=schema, temperature=temperature, max_output_tokens=_ROOM), answer)
            if isinstance(result.assistant, answer):
                return result.assistant
            if not result.unusable:
                raise LocalTurnDraftUnavailable(result.error_message or "本地 AI 现在用不了。")
        return None

    # --- without the model -------------------------------------------------------------------------------------------

    def _fight(self, table: Table, step: Next) -> None:
        def act(play: Play) -> None:
            auto = play.table.auto
            if auto is None or not play.table.fight:
                return
            kind = [seat for seat, temper in auto.tempers.items() if temper == "empathetic"]
            tactics.go_on(play, auto.seats, dm=auto.dm, kind=kind)
        try:
            self.tables.change(table.table_id, act, label="战斗")
        except Refusal:  # Something the tactics did not think of: that creature loses its turn, the table does not stop.
            self.tables.change(table.table_id, lambda play: play.next_turn(), label="战斗")

    def _roll(self, table: Table, step: Next) -> None:
        def act(play: Play) -> None:
            if ask := next((one for one in play.table.asks if one.ask_id == step.item), None):
                tactics.answer(play, ask)
        self.tables.change(table.table_id, act, label="掷骰")

    def _tidy(self, table: Table, step: Next) -> None:
        """After a fight: experience, new levels, and nobody is left lying there."""
        def act(play: Play) -> None:
            auto = play.table.auto
            if auto is None:
                return
            if auto.dm and play.table.fight_xp:
                sharing = [hero.hero_id for hero in play.table.heroes if hero.made and hero.fate != "dead"]
                each, play.table.fight_xp = play.table.fight_xp // max(1, len(sharing)), 0
                if each:
                    play.give_xp(sharing, each)
                    risen = [hero.hero_id for hero in play.heroes(sharing) if hero.level + hero.owed_levels < min(20, level_for_xp(hero.xp))]
                    if risen:
                        play.grant_level(risen)
            if auto.dm:
                _wake_everybody(play)
            tactics.patch_up(play, auto.seats)
            if all_ai(play.table) and any(_may_heal(hero) and hero.hp <= hero.max_hp / 2 for hero in play.table.heroes):
                play.rest("short")
            for hero in play.table.heroes:
                if hero.hero_id in auto.seats:
                    while hero.owed_levels and not hero.shape:
                        best = _BEST.get(hero.calling, "con")
                        best = best if hero.scores[best] <= 18 else "con"
                        play.take_level(hero.hero_id, roll=False, raises=[best, best] if hero.level + 1 in _GROWS and hero.scores[best] <= 18 else ())
                    while play.table.short_rest and _may_heal(hero):
                        play.spend_hit_die(hero.hero_id)
                    if hero.shape and hero.owed_levels:
                        play.turn_back(hero.hero_id)
        self.tables.change(table.table_id, act, label="收拾战场")

    def _end(self, table: Table, step: Next) -> None:
        self.tables.change(table.table_id, lambda play: play.finish("倒在路上", "没有人再站得起来。故事先停在这里。"), label="结局")

    # --- the players -------------------------------------------------------------------------------------------------

    def _declare(self, table: Table, step: Next, llm: LocalLLMService, still_on: Callable[[], bool]) -> None:
        # Whoever has been told something in private thinks alone, so it cannot slip into a friend's mouth.
        alone = {hero for hero in step.actors if any(one.only is not None and hero in one.only and one.kind == "say" for one in table.log)}
        groups = [[hero for hero in step.actors if hero not in alone], *([hero] for hero in step.actors if hero in alone)]
        for group in filter(None, groups):
            if not still_on():
                return
            now = self.tables.table(table.table_id)
            heroes = [hero for hero in now.heroes if hero.hero_id in group]
            called = {hero.hero_id: hero.name for hero in now.heroes}
            said = [f"{called[deed.hero_id]}：{cut(deed.text, 120)}" for deed in now.deeds if not deed.private]
            taken: list[str] = []
            objections: dict[str, str] = {}
            ways = [] if all_ai(now) else [target.title for one in now.scene.exits if (target := now.adventure.scene(one.to))]
            going = [deed.text for deed in now.deeds if not deed.private]
            # Whoever had nothing of his own to offer thinks once more and is told what was wrong. After that the program has an idea for him.
            for last_try in (False, True):
                thinking = [hero for hero in heroes if not last_try or hero.hero_id in objections]
                if not thinking:
                    break
                context, schema = words.player_context(now, thinking, said)
                for one, hero in zip(context["you_play"], thinking, strict=True):
                    one |= {"not_that": objections[hero.hero_id]} if last_try else {}
                turns = self._ask(llm, "dnd_player", "说出这一轮要做的事", context, schema, PlayerTurns, _LIVELY)
                for hero in thinking:
                    turn = turns.root.get(hero.name) if turns else None
                    before = [one.text for one in now.log if one.kind == "deed" and one.who == hero.hero_id][-8:]
                    text = own_part(as_a_proposal(as_declaration(turn, before, asks=not all_ai(now)) if turn else "", ways, going), [*going, *taken])
                    objection = why_not(text, me=hero.name, taken=[*going, *taken], players=called.values(), here=now.scene.title,
                                        places=[one.title for one in now.adventure.scenes], again=same_again(text, [*before[-6:], *taken]),
                                        earlier=(deeds := [one.text for one in now.log if one.kind == "deed"])[-30:], lately=deeds[-len(now.heroes):],
                                        prop=same_prop(text, before))
                    if objection and turns and not last_try:
                        objections[hero.hero_id] = objection
                        continue
                    if objection and not will_do(objection):
                        text = with_his_answer(as_a_proposal(words.spare_deed(now, hero, taken), ways, going), turn, context["you_play"], hero.name)
                    taken.append(text)
                    said.append(f"{hero.name}：{cut(text, 120)}")
                    if not still_on():
                        return
                    self.tables.change(table.table_id, lambda play, hero=hero, text=text: _speak(play, hero.hero_id, text), label="玩家的打算")  # type: ignore[misc]

    # --- the Dungeon Master ------------------------------------------------------------------------------------------

    def _answer(self, table: Table, asked: Sequence[Entry], llm: LocalLLMService, still_on: Callable[[], bool]) -> None:
        """A short word across the table. Nobody's turn is used up, and nothing in the story moves."""
        context, schema = words.answer_context(table, asked)
        answer = self._ask(llm, "dnd_answer", "回答玩家在桌边问的话", context, schema, Aside, _FAIR)
        if not still_on():
            return
        text = cut(words.withhold(table, whole(answer.answer), allowed=[one.text for one in asked]), 200) if answer else ""

        def act(play: Play) -> None:
            if play.table.auto:
                play.table.auto.heard = asked[-1].entry_id
            if text:
                play.aside(text, only=asked[0].only or ())
        self.tables.change(table.table_id, act, label="")

    def _rule(self, table: Table, llm: LocalLLMService, still_on: Callable[[], bool]) -> None:
        batch = words.as_tried(table, _batch(table))
        offered = words.offers(table, said="".join(deed.text for deed in batch))
        context, schema = words.ruling_context(table, batch, offered, pace=_pace(table, offered))
        claims = words.empty_claims(table, batch)
        if {hero.name for hero in table.heroes if any(deed.hero_id == hero.hero_id for deed in batch)} <= claims.keys():
            ruling = DndRuling(rulings={})  # Nobody has done anything yet, so there is nothing for the model to rule on.
        else:
            ruling = self._ask(llm, "dnd_ruling", "裁定这一轮", context, schema, DndRuling, _FAIR) or words.guess_ruling(table, batch, offered)
        if not still_on():
            return
        ruling = _sound(table, batch, offered, ruling, claims)
        called = {hero.name: hero.hero_id for hero in table.heroes}

        def act(play: Play) -> None:
            if not {deed.deed_id for deed in batch} <= {deed.deed_id for deed in play.table.deeds}:
                raise Refusal("刚才说的话变了。")
            for name, one in ruling.rulings.items():
                check = offered.checks.get(one.finds)
                if one.roll != words.NO_ROLL or check and not check.sure:
                    play.ask([called[name]], what=check.what if check else _SKILL_KEYS[one.roll], dc=check.dc if check else words.HARD[one.hard], check_id=check.check_id if check else "")
        self.tables.change(table.table_id, act, label="AI 主持人要检定")
        self._rulings.setdefault(table.table_id, {})[tuple(deed.deed_id for deed in batch)] = ruling

    def _tell(self, table: Table, ruling: DndRuling, llm: LocalLLMService, still_on: Callable[[], bool]) -> None:
        batch = words.as_tried(table, _batch(table))
        offered = words.offers(table, said="".join(deed.text for deed in batch))
        told, found = [], []
        for hero in table.heroes:
            mine = [deed for deed in batch if deed.hero_id == hero.hero_id]
            if not mine or hero.name in ruling.claims:
                continue
            one = ruling.rulings.get(hero.name) or HeroRuling()
            check = offered.checks.get(one.finds)
            result = next((each for each in reversed(table.results) if each.hero_id == hero.hero_id), None) if check and not check.sure or one.roll != words.NO_ROLL else None
            good = check is not None and check.sure or result is not None and bool(result.good)
            if check and good:
                found.append(check)
            told.append(Told(hero.hero_id, hero.name, " ".join(deed.text for deed in mine),
                             {"what": result.what, "total": result.total, "passed": good} if result else None,
                             check.passed if check and good else "", (check.failed if check and not any(check.failed in one.text for one in table.log[-20:] if one.kind == "say") else "") if result and not good else None, one.finds if check else ""))
        scene, auto = offered.ways.get(ruling.goes_to), table.auto or Sitting()
        fighting, reward = ruling.fight == words.YES and offered.fight, offered.rewards.get(ruling.gives)
        ending = next((one for one in table.adventure.endings if one.title == ruling.ending and one.title in offered.endings), None)
        last_call = ending is not None and not all_ai(table) and not _last_called(table)
        if last_call:
            ending = None  # People get a word first: somebody always wants to look into the chest.
        then = {**({"goes_to": scene.title} if scene else {}), **{key: text for key, text in (("stays", ruling.stays), ("together", ruling.together)) if text}, **({"fight": "、".join(words._foes(table, offered))} if fighting else {"stirs": "、".join(words._foes(table, offered))} if _stirring(table, offered) and not scene else {}),
                **({"finds_things": "、".join([*reward.items, *([f"{reward.gold} 金币"] if reward.gold else [])])} if reward else {}),
                **({"rest": ruling.rest} if words.RESTS.get(ruling.rest) else {}), **({"ending": ending.title} if ending else {})}
        if scene and any(works_on(one.does, [scene.title]) for one in told):
            then["first"] = ON_THE_WAY.format(scene.title)
        if scene and (slipped := [one.name for one in told if one.missed is not None]):
            then["cost"] = AT_A_COST.format("、".join(slipped), scene.title)
        walking = words.company(table, [one.does for one in told])
        if newly := [name for name in walking if name not in auto.along]:
            then["along"] = ALONG.format("、".join(newly))
        answer: DndTelling | None = DndTelling(results=ruling.results, after=ruling.after)
        players = [hero.name for hero in table.heroes]

        def news(answer: DndTelling | None) -> dict[str, str]:
            return {one.name: _news(table, one, answer.results) if answer else "" for one in told}

        def mute(texts: Mapping[str, str]) -> list[str]:
            return [one.name for one in told if texts[one.name] and left_unanswered(one.does, f"{texts[one.name]}{answer.after if answer else ''}", players)]
        says = words.answers(table, told)

        asked_for = {one.name: one.does for one in told}
        asked = {one.name: words.asks_somebody(table, one.does) for one in told}

        def evasive(texts: Mapping[str, str]) -> list[str]:
            return [name for name, lines in says.items() if texts.get(name) and dodges(texts[name], [*lines, *words.mentioned(table, asked_for[name])])]

        def beside(texts: Mapping[str, str]) -> list[str]:
            return [one.name for one in told if words.talks_to(table, one.does) and not one.learns and not one.failed and beside_the_point(one.does, texts.get(one.name, ""))]

        def hidden(texts: Mapping[str, str]) -> list[str]:
            return [one.name for one in told if not one.learns and not one.failed and not words.talks_to(table, one.does) and keeps_it_back(one.does, texts.get(one.name, ""))]
        texts, tries = news(answer), [answer]
        context, schema = words.telling_context(table, told, then=then)
        if {"stirs", "along"} & set(then) or any(one.roll for one in told) or not all(texts.values()) or mute(texts) or evasive(texts) or beside(texts) or hidden(texts):
            answer = self._ask(llm, "dnd_telling", "把结果讲给玩家听", context, schema, DndTelling, _LIVELY)
            texts = news(answer)
            tries.append(answer)
            jumped = {one.name: words.talks_to(table, one.does) for one in told if answer and answer.results.get(one.name) and not texts[one.name] and _heard(table, one, answer.results)}
            stale = [one.name for one in told if answer and answer.results.get(one.name) and not texts[one.name] and one.name not in jumped]
            silent = mute(texts)
            vague = [name for name in evasive(texts) if name not in silent]
            missed, secret = [name for name in beside(texts) if name not in {*silent, *vague}], hidden(texts)
            if (stale or silent or vague or missed or secret or jumped) and still_on():
                reminders = [line.format("、".join(names)) for line, names in ((SAID_BEFORE, stale), (NOT_ANSWERED, silent), (SAID_NOTHING, vague), (BESIDE_THE_POINT, missed), (KEPT_BACK, secret)) if names]
                reminders += [OUT_OF_TURN.format(name, who) for name, who in jumped.items()]
                again = self._ask(llm, "dnd_telling", "换个说法再讲一次", {**context, "reminders": reminders}, schema, DndTelling, _LIVELY)
                tries.append(again)
                better = {name: again.results[name] for name, text in news(again).items() if again and text and name in {*stale, *silent, *vague, *missed, *secret, *jumped}}
                answer = DndTelling(results={**(answer.results if answer else {}), **better}, after=answer.after if answer else again.after if again else "")
            if answer and (nothing := evasive(news(answer))):  # Twice nothing: then the adventure speaks for them.
                answer = DndTelling(results={name: text for name, text in answer.results.items() if name not in nothing}, after=answer.after)

        def unsteady(texts: Mapping[str, str]) -> dict[str, str]:
            """By hero: the line of the record that this cannot be true along with. Whoever has been talked round may change his story."""
            said = {one.name: besides_the_clue(text, f"{one.learns}{one.missed or ''}") if one.learns else text for one in told if (text := texts.get(one.name, ""))}
            return {one.name: line for one in told if said.get(one.name) and not (one.roll and not one.failed and talks_round(one.does))
                    and (line := self._clashes(llm, table, batch, said[one.name], one.does, asked[one.name], so_far=told_this_round(list(texts.items()), one.name, words.cast(table), players, texts[one.name])))}
        insisted = {one.name: text for each in tries if each for one in told if (who := asked[one.name]) and says_again(one.does, text := _news(table, one, each.results, again=True), who)}
        if answer and still_on() and (odd := unsteady(news(answer))):
            again = self._ask(llm, "dnd_telling", "换个说法再讲一次", {**context, "reminders": [STEADY.format(name, line) for name, line in odd.items()]}, schema, DndTelling, _LIVELY)
            better = {name: text for name, text in news(again).items() if name in odd}
            still = unsteady(better)
            insisted = {name: text for name, text in insisted.items() if name not in odd} | {name: line for name in still if (line := insists(still[name], asked[name], asked_for[name], [each.text for each in table.log]))}
            fine = {name: again.results[name] for name, text in better.items() if again and text and name not in {*still, *evasive(better)}}
            answer = DndTelling(results={**{name: text for name, text in answer.results.items() if name not in odd}, **fine}, after=answer.after)
        insisted = {one.name: line for one in told if (who := asked[one.name]) and (line := as_he_told_it(words.answered_before(table, [deed.hero_id for deed in batch], one.does), who, [each.text for each in table.log]))} | insisted
        if answer and answer.after and self._clashes(llm, table, batch, answer.after, "".join(asked_for.values())):
            answer = DndTelling(results=answer.results, after="")
        if not still_on():
            return
        text = "\n".join([*(f"{name}，{said}" for name, said in ruling.claims.items()), *filter(None, [_spoken(table, told, answer, then, [deed.text for deed in batch for hero in table.heroes if hero.hero_id == deed.hero_id and hero.name in ruling.claims], insisted)])])
        listeners = [deed.hero_id for deed in batch] if batch[0].private else []
        moved = bool(found or fighting or reward or ending or scene and scene.scene_id not in table.visited)

        def act(play: Play) -> None:
            now = play.table
            if not {deed.deed_id for deed in batch} <= {deed.deed_id for deed in now.deeds}:
                raise Refusal("刚才说的话变了。")
            now.done_checks += [one.check_id for one in found if one.check_id not in now.done_checks]
            now.auto = (now.auto or auto).model_copy(update={"quiet": 0 if moved else auto.quiet + 1, "along": walking})
            play.narrate(text, only=listeners, answers=[deed.deed_id for deed in batch])
            if reward:
                about = runs(reward.where, *reward.items, size=2)
                finder = max(batch, key=lambda deed: len(runs(deed.text, size=2) & about))
                play.give_reward(reward.reward_id, "", first=finder.hero_id or "")
            if last_call and not fighting and not scene:
                play.narrate(LAST_CALL)
            if ending:
                play.finish(ending.title, ending.text)
                return
            if words.RESTS.get(ruling.rest) and not fighting:
                play.rest(words.RESTS[ruling.rest])
            if scene and not fighting:
                play.go_to(scene.scene_id, "" if scene.scene_id in now.visited else scene.read_aloud)
                while behind := play.not_ready_for(scene):
                    play.grant_level([hero.hero_id for hero in behind])
            elif fighting:
                _begin_fight(play)
            now.auto.told = now.log[-1].entry_id
        self.tables.change(table.table_id, act, label="AI 主持人讲述")
        self._rulings.pop(table.table_id, None)

    def _clashes(self, llm: LocalLLMService, table: Table, batch: Sequence[Deed], text: str, does: str, who: str = "", so_far: Sequence[str] = ()) -> str:
        """What the heroes have been told that cannot be true if this is. The model is asked, and only if there is something to compare."""
        return clash(lambda key, context, schema, shape: self._ask(llm, key, "核对一句话", context, schema, shape, _SURE),
                     text, does, [*so_far, *in_order_of_weight(words.answered_before(table, [deed.hero_id for deed in batch], does), words.own_lines(table, text, who), who),
                                  *words.stands(table, [deed.hero_id for deed in batch], what_about(does, text, who, words.cast(table)), who)], words.here(table))

    def _tell_round(self, table: Table, llm: LocalLLMService, still_on: Callable[[], bool]) -> None:
        context, schema = words.round_context(table, _untold(table))
        answer = self._ask(llm, "dnd_round", "把这一轮打斗讲出来", context, schema, RoundTold, _LIVELY)
        if not still_on():
            return
        text = cut(words.withhold(table, whole(answer.words), allowed=[*_untold(table), table.scene.read_aloud]), 260) if answer else ""

        def act(play: Play) -> None:
            if text:
                play.narrate_kept(text)
            if play.table.auto:
                play.table.auto.told = play.table.log[-1].entry_id
        self.tables.change(table.table_id, act, label="AI 主持人讲述")


def _somebody(table: Table, place: int) -> Hero:
    """A finished hero for a seat without a player, and none that already sits at this table."""
    names = {hero.name for hero in table.heroes}
    ready = [ready_made(place + more, level=table.heroes[place].level, edition=table.edition) for more in range(4)]
    return next((one for one in ready if one.name not in names), ready[0].model_copy(update={"name": f"{ready[0].name}二世"}))


def _speak(play: Play, hero_id: str, text: str) -> None:
    auto = play.table.auto
    if auto and hero_id in auto.seats and not any(deed.hero_id == hero_id for deed in play.table.deeds) and not play.table.fight:
        play.declare(hero_id, text)


def _begin_fight(play: Play) -> None:
    table = play.table
    if table.auto and table.scene_id not in table.auto.met and table.scene.foes:
        play.bring_scene()
        table.auto.met = [*table.auto.met, table.scene_id]
    for foe in table.foes:
        if foe.fights and foe.hidden:
            play.reveal(foe.foe_id)
    play.start_fight()


def _wake_everybody(play: Play) -> None:
    table = play.table
    down = [hero for hero in table.heroes if hero.fate in {"dying", "stable"}]
    if not down:
        return
    beaten = not _able(table)
    for hero in down:
        if hero.fate == "dying":
            play.steady(hero.hero_id)
        play.adjust(hero.hero_id, "heal", "1")
    if beaten:  # Beaten is not the end of the story: they wake up later, without the foes.
        for foe in [one for one in table.foes if one.fights]:
            play.remove_foe(foe.foe_id)
        play.narrate_kept("你们一个接一个倒下。再睁开眼时，不知道过了多久，对手已经不见了，身上哪里都疼。你们还活着。")
    else:
        play.narrate_kept(f"战斗一停，同伴赶紧把{'、'.join(hero.name for hero in down)}扶起来，包好了伤口。")


def _patience(table: Table) -> int:
    """Nobody at a table of AI is enjoying the view."""
    return PATIENCE - 1 if all_ai(table) else PATIENCE


def _pace(table: Table, offered: Offers) -> str:
    """A nudge for the Dungeon Master when nothing has come of the last few rounds."""
    quiet = table.auto.quiet if table.auto else 0
    if _stirring(table, offered):
        return ""
    if offered.fight and not any(foe.fights for foe in table.foes) and _rounds_here(table) >= (2 if all_ai(table) else 3):
        # A small model likes to describe a raised claw round after round.
        return "foes 已经在旁边看了两轮。keeper_notes 或 fight_note 里写着他们会动手，而且没有人把他们稳住，现在就动手：fight 写“是”。"
    if quiet < _patience(table):
        return ""
    new = words.way_to_something_new(table)
    hints = [*([f"让他们碰上“{next(iter(offered.checks))}”这条路子"] if offered.checks else []), *([f"把他们引向{new}"] if new in offered.ways else []), *(["让敌人现身"] if offered.fight else [])]
    return "已经好几轮没有进展。这一轮要往前走一步：" + "，或者".join(hints or ["让故事收尾"]) + "。"


def _stirring(table: Table, offered: Offers) -> bool:
    """People hear the floor creak one round before the claws come: time to hide, to talk or to run."""
    return offered.fight and not all_ai(table) and not any(foe.fights for foe in table.foes) and _rounds_here(table) == 2


def _rounds_here(table: Table) -> int:
    """How often the Dungeon Master has spoken since everybody came in."""
    count = 0
    for one in reversed(table.log):
        if one.kind == "scene":
            break
        count += one.kind == "say" and one.only is None
    return max(0, count - 1)  # The first thing said in a place is what it looks like.


def _knack(hero: Hero, what: str) -> int:
    return hero.skill_bonus(what, SKILLS[what][1]) if what in SKILLS else hero.modifier(what) if what in hero.scores else 0


def _sound(table: Table, batch: Sequence[Deed], offered: Offers, ruling: DndRuling, claims: Mapping[str, str] = MappingProxyType({})) -> DndRuling:
    """Only what was on offer, each thing once, and a step forward when nothing has happened for too long."""
    called = {hero.hero_id: hero.name for hero in table.heroes}
    everybody, batch = batch, [deed for deed in batch if called[deed.hero_id] not in claims]
    if not batch:
        return DndRuling(rulings={called[deed.hero_id]: HeroRuling() for deed in everybody}, claims=dict(claims))
    taken: set[str] = set()
    rulings: dict[str, HeroRuling] = {}
    fighting = ruling.fight == words.YES and offered.fight
    for deed in batch:
        name = called[deed.hero_id]
        if name in rulings:
            continue
        one = ruling.rulings.get(name) or HeroRuling()
        finds = one.finds if one.finds in offered.checks and one.finds not in taken else ""
        if finds and words.only_asks(table, deed.text) and not words.by_talking(table, offered.checks[finds], words.asks_somebody(table, deed.text), deed.text):
            finds = ""  # Whoever asks a question wants an answer, and not a look into the chest.
        taken.add(finds)
        # Nothing left to find: a good roll would have to be paid out in made-up evidence.
        empty = not offered.checks and _SKILL_KEYS.get(one.roll) in _SEARCHING or words.only_asks(table, deed.text)
        roll = one.roll if one.roll in _SKILL_KEYS and not empty and not finds else words.NO_ROLL
        rulings[name] = HeroRuling() if fighting else HeroRuling(finds=finds, roll=roll, hard=one.hard if one.hard in words.HARD else "中等")
    goes_to, stays = ruling.goes_to if ruling.goes_to in offered.ways and not fighting else "", ""
    # Whoever has just been told that it is not so has not agreed to go anywhere.
    people = ["" if called[deed.hero_id] in claims else own_way(deed.text) for deed in everybody if table.auto and deed.hero_id not in table.auto.seats]
    if people and all(only_a_question(deed.text) for deed in everybody if table.auto and deed.hero_id not in table.auto.seats):
        goes_to = ""
    wanted = [where_to([text], offered.ways) or works_on(text, offered.ways) for text in people]
    if not fighting and (wanted and all(wanted) and len(set(wanted)) == 1 or goes_to and any(wanted) and goes_to not in wanted):
        goes_to = next(filter(None, wanted))
    if goes_to and people and not agreed_to_go(people, goes_to):
        goes_to, stays = "", f"有人提议去{goes_to}，还没有都答应。这一轮大家都留在这里，没有人离开。"
    elif goes_to and not any(wanted) and (astray := led_astray(people, goes_to, offered.ways[goes_to].read_aloud)):
        goes_to, stays = "", f"有人想去{astray}，可是眼下还没有找到去那里的路。讲差在哪里：门锁着、有人守着，或者得先问出来在哪。谁也没有离开。"
    elif not fighting and (off := next(filter(None, (off_the_map(text, [f"{one.title}{one.read_aloud}" for one in [table.scene, *offered.ways.values()]]) for text in people)), "")):
        goes_to, stays = "", f"有人想{off}，那里不在这个故事里，这一轮走不成。讲是什么把人留住了：天气、关上的城门，或者这里的人和事。谁也没有离开。"
    parted = any(split_up(deed.text) for deed in everybody if table.auto and deed.hero_id not in table.auto.seats)
    ending = ruling.ending if ruling.ending in offered.endings else ""
    if people and offered.endings and not ending and not fighting and not goes_to and _last_called(table):
        ending = _likeliest(table, offered)
    quiet = table.auto.quiet if table.auto else 0
    late = quiet >= 2 * _patience(table) + _TRIES  # A lock that has held this long is no reason to stay.
    if quiet >= 2 * _patience(table) and not (fighting or goes_to or ending or not late and any(one.finds for one in rulings.values())) and not batch[0].private:
        new = words.way_to_something_new(table)
        # Somebody who is asking a question wants it answered, and not to find his hand in the chest.
        free = {called[deed.hero_id] for deed in batch if not people or not words.only_asks(table, deed.text)}
        if not free:
            pass
        elif offered.checks and (not late or not (new in offered.ways or offered.fight or offered.endings)):
            tried = words.nearest(offered, "".join(deed.text for deed in batch))
            best = max((hero for hero in table.heroes if hero.name in rulings and hero.name in free), key=lambda hero: _knack(hero, offered.checks[tried].what))
            rulings[best.name] = HeroRuling(finds=tried)
        elif new in offered.ways and not people:  # Nobody who is really at the table is dragged along.
            goes_to = new
        elif offered.fight:
            fighting, rulings = True, dict.fromkeys(rulings, HeroRuling())
        elif offered.endings:
            ending = _likeliest(table, offered)
    rulings |= {name: HeroRuling() for name in claims}
    return ruling.model_copy(update={"rulings": rulings, "claims": dict(claims), "goes_to": goes_to, "stays": stays, "together": TOGETHER.format(goes_to) if goes_to and parted else "", "results": {} if stays or parted else ruling.results, "fight": words.YES if fighting else "否",
                                     "gives": ruling.gives if ruling.gives in offered.rewards else "", "rest": ruling.rest if ruling.rest in offered.rests else "不休息", "ending": ending})


def _last_called(table: Table) -> bool:
    """Whether the people here know already that it is about to be over."""
    places = [at for at, one in enumerate(table.log) if one.kind == "scene"]
    return any(one.text == LAST_CALL for one in table.log[places[-1] if places else 0:])


def _likeliest(table: Table, offered: Offers) -> str:
    """The ending that speaks most of what has just been going on."""
    lately = runs(*(one.text for one in table.log[-40:] if one.only is None), size=2)
    return max(offered.endings, key=lambda title: len(lately & runs(*(one.text for one in table.adventure.endings if one.title == title), size=2)))


def _news(table: Table, one: Told, results: Mapping[str, str], *, again: bool = False) -> str:
    people, who = words.cast(table), words.talks_to(table, one.does)
    if who and not is_crowd(who) and all(each.name != who for each in people):
        people.append(somebody(who, ""))
    players = [hero.name for hero in table.heroes]
    text = in_his_own_words(_heard(table, one, results, again=again), who, people, players, keep=f"{one.learns}{one.missed or ''}")
    mate = "" if who else mate_asked(one.does, players, one.name)
    return left_to_him(text, mate) or ("" if one.learns or one.missed else UP_TO_HIM.format(mate)) if mate else text


def _heard(table: Table, one: Told, results: Mapping[str, str], *, again: bool = False) -> str:
    """What the model has written for this hero, without what is not its to write. Bystanders may still be in it."""
    heroes, learns = {hero.hero_id for hero in table.heroes}, f"{one.learns}{one.missed or ''}"
    same = words.same_answers(table, one.does)
    before = [] if again else [each.text for at, each in enumerate(table.log) if each.kind in {"say", "scene"} and str(at) not in same][-6:]
    theirs = [each.text for each in table.log if each.kind == "deed" and each.who in heroes][-8:]
    cast = [each.name for each in table.adventure.people]
    return nobody_speaks_for([hero.name for hero in table.heroes if hero.name != one.name], cast, in_nobodys_mouth(cast, fresh(
        told_by_keeper(whole(results.get(one.name, "")), one.name, cast), does=f"{one.name}{one.does.removeprefix('我')}", before=before, learns=learns, theirs=theirs), one.name, learns=learns))


def _spoken(table: Table, told: Sequence[Told], answer: DndTelling | None, then: Mapping[str, str], denied: Sequence[str] = (), insisted: Mapping[str, str] = MappingProxyType({})) -> str:
    """What the players hear: every result, nothing they have not earned, and all of what they have.

    A player's own guess does not open anything: it is neither confirmed nor denied."""
    open_words = [*(one.learns for one in told), *(one.missed or "" for one in told), *then.values()]
    has = "\n".join([*open_words, *(fact for hero in table.heroes for fact in words.on_file(table, hero)[0])])
    earlier, says, lines = [one.text for one in table.log if one.kind in {"say", "scene"}][-12:], words.answers(table, told), []
    same = {one.name: words.same_answers(table, one.does) for one in told}
    heard = {name: [one.text for at, one in enumerate(table.log) if one.kind in {"say", "scene"} and str(at) not in keys][-12:] for name, keys in same.items()}
    names = [*(hero.name for hero in table.heroes), *(part for each in table.adventure.people for part in dict.fromkeys((each.name, each.name.split("·")[0])))]
    painted = lately(earlier)
    for one in told:
        text = cut(words.withhold(table, nothing_handed_over(_news(table, one, answer.results), has=has), allowed=open_words), 320) if answer else ""
        text = without_old_pictures(not_so(denied, text), used=painted, names=names, does=one.does, keep="".join([one.learns, one.missed or "", *says.get(one.name, [])]), told=heard[one.name])
        if len(table.heroes) > 1:
            text = by_name(text, one.name, hears=words.asks_somebody(table, one.does), keep=one.learns or one.missed or "")
        if one.name in says and dodges(text, [*says[one.name], *words.mentioned(table, one.does)]):
            text = ""  # What was left once the secrets had gone is no answer.
        if one.learns and len(runs(one.learns, size=2) & runs(text, size=2)) < .6 * len(runs(one.learns, size=2)):
            text = f"{without_half_of_it(text, one.learns)}\n{one.learns}".strip()  # The adventure's own words, whenever the model left something out.
        lines.append(text or cut(words.withhold(table, insisted.get(one.name, ""), allowed=open_words), 320) or words.plain_result(one, len(table.log), goes_to=then.get("goes_to", ""), hears=words.asks_somebody(table, one.does), says=says.get(one.name, []), knows=words.mentioned(table, one.does)))
    lines = list(said_once(dict(zip([one.name for one in told], lines, strict=True))).values())
    before = [*(one.text for one in table.log[-12:] if one.kind in {"say", "scene"}), *lines]
    after = fresh(whole(answer.after), does="".join(one.does for one in told), before=before) if answer and not denied else ""
    after = nobody_speaks_for([hero.name for hero in table.heroes], [each.name for each in table.adventure.people], after)
    if len(table.heroes) > 1:
        after = to_all(after)
    if "goes_to" not in then:
        after = nothing_settled(after)
    if not then and any(words.asks_somebody(table, one.does) for one in told):
        after = without_bystanders(after, words.cast(table), [hero.name for hero in table.heroes])
    painted = lately([*earlier, *lines])
    after = without_old_pictures(no_shrugs(words.withhold(table, after, allowed=open_words)), used=painted | (AMBIENCE if painted & AMBIENCE else set()), names=names, keep="".join(then.values()), told=earlier)
    after = cut(after if then else not_twice(after, lines), 160)
    return "\n".join([*together(lines, [one.name for one in told]), *([after] if after else [])])


__all__ = ["DndAutoService", "all_ai", "check_name", "next_step"]
