"""What the local model is shown when it plays at a table, the shape its answer must have, and what is never let through."""
from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from functools import cache
import json
from pathlib import Path
import re
from types import MappingProxyType
from typing import Any

from pydantic import BaseModel, Field, RootModel

from coc_runner.application.npc_voice import plain_text, runs, sentences, voices_here
from coc_runner.application.own_ideas import ONLY_GRABS, far_away, things_in
from coc_runner.application.straight_answers import LEAD, answers_to, everyday, fitting, has_to_do, keeps_quiet, lets_slip, offer, offers_to_all, plain_facts, said_before, spoken_of, straight
from coc_runner.application.who_has_it import beaten, kept, spelt_out, spoken_of as where_they_are
from coc_runner.application.what_stands import Somebody, addressed, as_the_story_goes, asked_by_mates, bearing_on, mate_asked, somebody, statements, turned_to, whoever_it_was
from coc_runner.domain import auto_table
from coc_runner.domain.what_it_takes import brings_about, first_steps
from coc_runner.domain.belongings import burnt_with_it, is_about, only_grabs, out_of_reach_now, taken, undoes, wrests
from coc_runner.domain.blows import Blow, in_hand, nurses, struck
from coc_runner.domain.campaign_settings import CAMPAIGN_ERA_LABELS, CampaignEra
from coc_runner.domain.character_creation import effective_investigator_skill_scores, effective_skill_key
from coc_runner.domain.company import asked_along, sent_away
from coc_runner.domain.check_suggestions import lays_hands_on, leans_on_somebody, suggested_checks
from coc_runner.domain.going_by import first_name, goes_by, other_names
from coc_runner.domain.investigator_activity import active_action_block_reason
from coc_runner.domain.investigator_location import investigator_scene
from coc_runner.domain.models import (
    KEEPER_SAN_CHECK_PROMPT_ACTION_TYPE, ActorType, AuthoritativeAction, EventType, InvestigatorView, ScenarioBeat, ScenarioClue, ScenarioNPC, ScenarioScene, SessionEvent, SessionParticipant, SessionState,
)
from coc_runner.domain.marks import not_on_him
from coc_runner.domain.own_aims import aim_of, stands_against
from coc_runner.domain.scenario_beat_outcome import shown_when_done
from coc_runner.domain.scene_knowledge import is_scene_known_to_investigator
from coc_runner.domain.secrets import is_clue_known_to_investigator
from coc_runner.domain.table_claims import only_tried, out_of_the_book, unfounded, without_claims, without_gifts
from coc_runner.domain.turn_evidence import CHECK_CALL, CHECK_CALL_CANCEL, CHECK_CANCEL, CHECK_PROMPT
from coc_runner.toolbox.finding import find

NO_ROLL = "不用掷"
DIFFICULTIES = {"普通": "regular", "困难": "hard"}
_ATTRIBUTES = {"strength": "力量", "dexterity": "敏捷", "constitution": "体质", "power": "意志", "intelligence": "灵感",
               "education": "知识", "appearance": "外貌", "luck": "幸运"}
_USUAL = ("skill:侦查", "skill:聆听", "skill:图书馆使用", "skill:心理学", "skill:话术", "skill:说服", "skill:潜行", "skill:急救",
          "attribute:intelligence", "attribute:dexterity", "attribute:luck")
# Talking is acted out. It only goes to the dice for somebody who is any good at it.
TALK = {"skill:话术", "skill:说服", "skill:魅惑", "skill:恐吓", "skill:心理学"}
_PRESENTABLE = 20
# Looking about where there is nothing left to find is not worth a roll: a success would have to be paid out in made-up evidence.
_SEARCHING = {"skill:侦查", "skill:聆听", "skill:图书馆使用", "skill:追踪", "attribute:intelligence", "attribute:education"}
# “…，低声对周叙说” with nothing after it.
_WORDLESS = re.compile(r"(?:^|(?<=[，。！？]))[^，。！？“”]{0,12}?(?:(?:对|跟|向|朝)[^，。！？“”]{1,10}|低声|轻声|小声|大声)(?:说|说道|道|喊|喊道|问道|低声道|吼道)[：:。]?\s*$")
# What no Keeper may make up in passing.
_DIES = re.compile("倒在血泊|(?<![没不未装假])死(?:了|去|在|于|状|亡)|尸体|遗体|断了?气|咽气|没了(?:呼吸|气息)|停止了?呼吸|身亡|毙命|丧命|被(?:杀|害)|遇害|解体|四分五裂|化[为成](?:灰|一滩|白骨)")
_SOMEBODY_ELSE = "的?(?:儿子|女儿|孩子|丈夫|妻子|父亲|母亲|爸|妈|哥|弟|姐|妹|朋友|同事|同伴|搭档)"
_HARMS = re.compile("开枪|一枪|射|捅|刺|砍|劈|砸|掐|勒|割|杀|毒|烧|扑倒|推下|撞|打死|弄死|闷死|淹|了结")
_AT_HIM = re.compile("(?<![其吉])[他她它](?!们)|那(?:人|家伙|东西|怪物)|对方|凶手|守卫|老板")
_HANGS = re.compile("(?:写着|刻着|印着|听见|听到|看见|看到|像是|那句|[说念喊问叫是])$")
# Large models slip into Vietnamese, Thai, Arabic or plain English for a single word now and then.
_STRAY = re.compile(r"\s*[A-Za-z\u00c0-\u024f]*[\u0600-\u06ff\u0e00-\u0e7f\u1e00-\u1eff][A-Za-z\u00c0-\u024f\u0600-\u06ff\u0e00-\u0e7f\u1e00-\u1eff]*\s*"
                    r"|(?<=[\u4e00-\u9fff])\s*[a-z]{4,}\s*(?=[\u4e00-\u9fff])")
_STAGE_NOTE = re.compile("(?:结果|写的)跟(?:前面|上一遍)[^。]{0,6}对不上|前面讲的是：|那句算数|照着它重讲|上一遍(?:写|却|没写|那个人)|这次(?:照做成|照 ?blow|只让|让他写出)|can_say|how_it_goes|where_it_is|写出代价|别写他|别写成")  # What the program tells the model, read out to the players.
NO_CHANGE = ("照着做了，眼前暂时没有别的变化。", "忙了一阵，这边还是老样子。", "试了试，没有引出什么动静。", "留神看着，暂时没有新的发现。")
_TELLTALE = 6  # So many characters in a row are no coincidence.
FRIGHTS = {"不用": None, "吓一跳": ("0", "1"), "毛骨悚然": ("1", "1d3")}  # Kept small: madness is the Keeper's own business.
_SPOKEN = {EventType.MANUAL_ACTION, EventType.REVIEWED_ACTION, EventType.PLAYER_ACTION}
BUSINESS = {CHECK_PROMPT, CHECK_CANCEL, CHECK_CALL, CHECK_CALL_CANCEL, KEEPER_SAN_CHECK_PROMPT_ACTION_TYPE}  # Requests to roll, not story.


_TEMPERS = Path(__file__).resolve().parents[1] / "prompts" / "local_llm" / "auto_player_tempers.json"


@cache
def tempers() -> dict[str, dict[str, str]]:
    """Each temper an AI player can have: what it is called, and how such a person plays."""
    return json.loads(_TEMPERS.read_text(encoding="utf-8"))


class PlayerTurn(BaseModel):
    does: str = Field(min_length=2, max_length=400)
    says: str = Field(default="", max_length=400)  # Apart from the deed: models trip over quotation marks inside an answer.
    goes_to: str = ""
    hidden: str = "否"  # Only offered to somebody with a secret of his own.


class PlayerTurns(RootModel[dict[str, PlayerTurn]]):
    pass


class ActionRuling(BaseModel):
    finds: str = ""
    roll: str = NO_ROLL
    difficulty: str = "普通"


class Ruling(BaseModel):
    rulings: dict[str, ActionRuling]
    goes_to: str = ""
    stays: str = ""  # Why nobody goes there after all. Never the model's to say.
    together: str = ""  # Somebody wants to split up, and everybody goes this way first.
    decision: str = ""
    lacking: str = ""  # What has to happen before that, and has not. Never the model's to say.
    enters: str = ""
    fright: str = "不用"
    wraps_up: str = "否"
    claims: dict[str, str] = Field(default_factory=dict)  # What is said to whoever claimed something untrue. Never the model's to say.
    results: dict[str, str] = Field(default_factory=dict)
    after: str = ""


class Aside(BaseModel):
    answer: str = ""


class Telling(BaseModel):
    results: dict[str, str]
    after: str = ""


@dataclass(frozen=True, slots=True)
class Told:
    """One player's action once the dice are down."""

    action: AuthoritativeAction
    name: str
    roll: Mapping[str, Any] | None = None
    learns: str = ""
    missed: bool = False
    blow: Blow | None = None  # One of the players went for another.
    caught: str = ""  # Who has seen what nobody was meant to see.


def _object(properties: dict[str, Any]) -> dict[str, Any]:
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


def _one_of(values: Iterable[str]) -> dict[str, Any]:
    return {"type": "string", "enum": list(dict.fromkeys(values))}


def names(session: SessionState) -> dict[str, str]:
    """Everybody by a name of their own, even when two cards carry the same one."""
    given: dict[str, str] = {}
    for person in session.participants:
        name, number = person.display_name, 2
        while name in given.values():
            name, number = f"{person.display_name}{number}", number + 1
        given[person.actor_id] = name
    return given


def cut(text: str, limit: int) -> str:
    """No more than this, and never half a sentence when a whole one fits."""
    text = text.strip()
    if len(text) <= limit:
        return text
    kept = text[:limit]
    ends = [match.end() for match in re.finditer(r"[。！？!?…](?:[”」』])?", kept)]
    return kept[:ends[-1]] if ends and ends[-1] > limit // 3 else kept[:-1] + "…"


def all_ai(session: SessionState) -> bool:
    return session.auto_table is not None and all(person.actor_id in session.auto_table.seats for person in session.participants)


def on_file(session: SessionState, source: AuthoritativeAction) -> tuple[list[str], list[str]]:
    """What this investigator has and knows, and what the Keeper has told them."""
    person = next(one for one in session.participants if one.actor_id == source.actor_id)
    state = session.character_states.get(source.actor_id)
    background = state.background_dossier.current.model_dump() if state and state.background_dossier else {}
    carries = [*(state.inventory if state else []), *(f"{weapon.name}，枪" for weapon in person.character.weapons), *(weapon.name for weapon in person.character.melee_weapons),
               *(str(value) for value in background.values() if value), *auto_table.settled(session),
               *(f"{clue.title}。{clue.text}" for clue in session.scenario.clues if is_clue_known_to_investigator(clue, actor_id=source.actor_id))]
    return carries, [event.text for event in session.timeline if event.actor_type in {ActorType.KEEPER, ActorType.NPC}
                     and (event.visibility_scope == "public" or source.actor_id in event.visible_to)]


def by_their_names(session: SessionState, text: str) -> str:
    """“老周” is the man whom the module lists as 周守潮, and only one name is his when it is asked who speaks."""
    for called, name in auto_table.known_as(session).items():
        text = text.replace(called, name)
    return text


def as_tried(session: SessionState, sources: Sequence[AuthoritativeAction]) -> tuple[AuthoritativeAction, ...]:
    """The declarations without what they say about how things went. That is not for the players to write, nor for a model to read."""
    def tried(source: AuthoritativeAction) -> AuthoritativeAction:
        carries, told = on_file(session, source)
        if unfounded(source.text, carries=carries, record=told, magic=False):
            return source  # That gets an answer of its own.
        text = by_their_names(session, only_tried(source.text, record=[*carries, *told, session.current_scene.summary]))
        return source.model_copy(update={"text": text}) if re.search(r"\w", text) else source
    return tuple(map(tried, sources))


def empty_claims(session: SessionState, sources: Sequence[AuthoritativeAction]) -> dict[str, str]:
    """By name: what the Keeper says to somebody who has, did or rolled something the record does not know of."""
    called, found = names(session), {}
    for source in sources:
        carries, told = on_file(session, source)
        hidden = [clue.title for clue in session.scenario.clues if not is_clue_known_to_investigator(clue, actor_id=source.actor_id)]
        if thing := ahead_of_its_time(session, _unquoted(source.text)):
            found[called[source.actor_id]] = f"这个年代还没有{thing}。"
        elif claim := unfounded(source.text, carries=carries, record=told, magic=False) or out_of_the_book(source.text, hidden, record=[*carries, *told, session.current_scene.summary]):
            found[called[source.actor_id]] = claim.answer
        elif mark := not_on_him(source.text, [npc.name for npc in session.scenario.npcs], _about_people(session)):
            found[called[source.actor_id]] = "{}身上没有这样的{}。".format(*mark)
        elif thing := not_at_hand(source.text, here=[session.current_scene.title, session.current_scene.summary, *carries, *told[-10:]],
                                  elsewhere=[scene.summary for scene in session.scenario.scenes if scene.scene_id != session.current_scene.scene_id],
                                  places=[scene.title for scene in session.scenario.scenes if scene.scene_id != session.current_scene.scene_id]):
            found[called[source.actor_id]] = f"这里没看见{thing}。要去别处的话，先说去哪。"
    return found


def looked_for_it(session: SessionState, text: str) -> str:
    """The mole they have already looked for on somebody who has none, and now it is the next one's turn to take his shirt off."""
    found = not_on_him(text, [npc.name for npc in session.scenario.npcs], _about_people(session))
    return found[1] if found and any(f"身上没有这样的{found[1]}" in event.text for event in session.timeline if event.actor_type == ActorType.KEEPER) else ""


def _about_people(session: SessionState) -> list[str]:
    """Everything the module says about anybody, a sentence at a time, and what somebody says of himself with his name to it."""
    story = session.scenario
    told = [story.hook, *(scene.summary for scene in story.scenes), *(line for scene in story.scenes for line in scene.keeper_notes), *(clue.text for clue in story.clues)]
    return [*(part for text in told for part in sentences(text)), *(f"{npc.name}：{line}" for npc in story.npcs for line in (npc.role or "", *npc.keeper_notes, *npc.tells))]


def era_of(session: SessionState) -> str:
    """When the story takes place. Left to itself, a model has somebody in 1985 say that he has been here since ninety-eight."""
    if session.campaign_settings:
        return CAMPAIGN_ERA_LABELS[session.campaign_settings.era]
    found = re.search(r"(?<!\d)(1[5-9]\d\d|20\d\d) ?年", "".join([session.scenario.hook, *(scene.summary for scene in session.scenario.scenes)]))
    return f"{found[1]} 年" if found else CAMPAIGN_ERA_LABELS[CampaignEra.NINETEEN_EIGHTIES]


_NOT_YET = re.compile("智能手机|手机|(?<![细轻])微信|发短信|互联网|上网(?=[查搜找])|(?<![渔蛛丝铁])网上(?=[查搜])|搜索引擎|二维码|扫码|无人机|自拍|GPS")


def ahead_of_its_time(session: SessionState, text: str) -> str:
    """Whatever nobody has in their pocket in 1985, and in 1925 even less. A story that has such things in it may have more of them."""
    found, settings = _NOT_YET.search(text), session.campaign_settings
    if not found or settings and settings.era == CampaignEra.MODERN:
        return ""
    story = session.scenario
    told = "".join([story.hook, *(scene.summary for scene in story.scenes), *(clue.text for clue in story.clues), *(line for npc in story.npcs for line in npc.tells)])
    long_ago = settings is not None or re.search(r"1[5-9]\d\d ?年", told)
    return "" if not long_ago or _NOT_YET.search(told) or re.search(r"(?:20\d\d|199[5-9]) ?年", told) else {"上网": "互联网", "网上": "互联网", "扫码": "二维码", "自拍": "手机", "发短信": "手机短信"}.get(found[0], found[0])


_AT_A_THING = re.compile("(?:(?:躲|藏|钻|爬)[在到进上]?|(?:打|撬|推|掀|翻)开|[往朝]|对着)(?:了|那[个座口扇]?)?([一-鿿]{2,5}?)(?:后面?|背后|里面?|下面?|上面?|旁边?|撒|扔|倒|喊|大喊|看看|一看|$|[，。！])")
_ANYWHERE = re.compile("(?:门|窗户?|桌[子上]?|椅子?|柜子?|柜台|抽屉|床|沙发|灯|墙壁?|地[板上面]|楼梯|电话|电脑|冰箱|箱子?|盒子?|书架|镜子|垃圾桶|自己|对方|大家|[他她它]们?)$")


def not_at_hand(text: str, *, here: Iterable[str], elsewhere: Iterable[str], places: Iterable[str] = ()) -> str:
    """Hiding behind the container, when the container is in the warehouse and they are standing in the hall. ``places``: what the other places are called."""
    here, elsewhere, told = "".join(here), list(elsewhere), _unquoted(text)
    for place in places:
        if place not in here and (found := re.search(f"(?:观察|查看|打量|守在|埋伏在|躲在)(?:一下|了)?{re.escape(place)}(?:的?(?:入口|门口|大门|里面?|周围|附近|外面?))", told)) and not _GOES.search(told[:found.start()]):
            return place
    for found in _AT_A_THING.finditer(told):
        if (thing := found[1]) not in here and (thing == "集装箱" or not _ANYWHERE.search(thing)) and any(thing in seen for seen in elsewhere) and not _GOES.search(told[:found.start()]):
            return thing
    return ""


def scores(session: SessionState, actor_id: str) -> dict[str, int]:
    character = next(person.character for person in session.participants if person.actor_id == actor_id)
    state = session.character_states.get(actor_id)
    skills = effective_investigator_skill_scores(
        attributes=character.attributes, listed_skills=character.skills, current_skills=state.skill_baseline if state else {})
    found = {f"skill:{name}": value for name, value in skills.items()}
    found |= {f"attribute:{name}": value for name, value in character.attributes.model_dump().items() if name in _ATTRIBUTES}
    found["attribute:luck"] = state.current_luck if state else character.starting_luck
    return {key: value for key, value in found.items() if isinstance(value, int) and value > 0}


def roll_choices(session: SessionState, source: AuthoritativeAction, *, searching: bool = True) -> dict[str, str]:
    """What a declaration could sensibly be rolled on, by the label the model sees.

    Nobody rolls for an empty drawer, except where people play: to them, being asked for a roll would say “there is something here”."""
    own = scores(session, source.actor_id)
    if strikes(session, source):
        sheet = next(person.character for person in session.participants if person.actor_id == source.actor_id)
        return {key[6:]: key for skill in dict.fromkeys((in_hand(source.text, sheet).skill, "斗殴")) for key in own
                if key.startswith("skill:") and effective_skill_key(key[6:]) == effective_skill_key(skill)}
    fitting = suggested_checks(source.text, own)
    keys = [key for key in dict.fromkeys([*fitting, *(key for key in _USUAL if key in own)])
            if (key not in TALK or own[key] >= _PRESENTABLE) and (searching or key not in _SEARCHING or key in fitting and not all_ai(session))]
    return {_ATTRIBUTES.get(name, name) if kind == "attribute" else name: key
            for key in keys for kind, _, name in (key.partition(":"),)}


def _spoken(session: SessionState, events: Sequence[SessionEvent], most: int, limit: int = 220) -> list[str]:
    """Players are quoted with their names, so that “门开了，里面是金库” from one of them never reads like the Keeper's own words."""
    called = names(session)
    told = [(called[event.actor_id] if event.actor_type == ActorType.INVESTIGATOR and event.actor_id in called else "", event.text)
            for event in events if event.event_type in _SPOKEN and event.is_authoritative and event.structured_payload.get("type") not in BUSINESS]
    return [cut(f"{who}：{text}" if who and not text.startswith(who) else text, limit) for who, text in without_claims(told[-3 * most:])[-most:]]


def _own_words(session: SessionState, actor_id: str, most: int) -> list[str]:
    return [cut(action.text, 120) for action in session.authoritative_actions
            if action.actor_id == actor_id and action.source_type == "human_player"
            and action.structured_action.get("type") == "free_text_action" and action.invalidated_by_rollback_version is None][-most:]


# --- the players -----------------------------------------------------------------------------------------------------

def known_exits(session: SessionState, actor_id: str) -> list[ScenarioScene]:
    """Where he has been, and every open place he has heard the name of: “the key is in the changing room” is as good as a signpost."""
    heard = "\n".join([session.scenario.hook, *(clue.text for clue in session.scenario.clues if is_clue_known_to_investigator(clue, actor_id=actor_id)),
                       *(event.text for event in session.timeline if event.actor_type == ActorType.KEEPER
                         and (event.visibility_scope == "public" or actor_id in event.visible_to))])
    return [scene for scene in auto_table.exits(session)
            if auto_table.is_open(session, scene) and (is_scene_known_to_investigator(scene, actor_id) or scene.title in heard)]


def _visible_ids(view: InvestigatorView) -> set[str]:
    return {event.event_id for event in view.visible_events}


def only_his_own(view: InvestigatorView) -> list[str]:
    """What this player alone may know of his own investigator: why he has really come, and what he has been told under his breath."""
    private, tie = view.own_private_state, view.own_case_tie
    return [cut(line, 260) for line in dict.fromkeys(filter(None, (
        *((tie.title, tie.motivation, tie.prior_knowledge) if tie else ()),
        *((*private.personal_goals, *private.private_notes, *private.personal_clues, *private.hidden_flags) if private else ()))))][-8:]


def his_aim(view: InvestigatorView) -> str:
    """What he wants for himself, in his own brief's words."""
    private, tie = view.own_private_state, view.own_case_tie
    return cut(tie.motivation if tie else next(iter([*private.personal_goals, *private.private_notes]), "") if private else "", 200)


SO_IT_IS = "这件事就这样定了：{}。"
CAUGHT = "{}一转头，正看见{}{}"
NOT_UNSEEN = "做成了，只是没瞒住"
FOR_YOURSELF = "这一轮先为自己走一步，别管查案。你真正要的是：{}眼前谁、哪样东西跟这件事有关，就冲着去：藏起来、抢过来、骗过去；队友碍事，就对队友动手。"
_SLY = re.compile("藏|塞|揣|撕|烧|偷|拿走|抽走|顺走|换掉|调包|毁|割|剪|拆|抢|摸走|扔|丢[进到]|涂|改掉|锁上|下药|下毒|投毒|溜")


def _for_yourself(session: SessionState, actor: str, view: InvestigatorView) -> str:
    """A small model takes a secret for scenery unless it is told that now is the time: every third round, and when somebody has been caught."""
    aim, rounds = his_aim(view), len(_own_words(session, actor, 99))
    caught = any("一转头，正看见" in event.text for event in session.timeline[-8:] if event.actor_type == ActorType.KEEPER and event.visibility_scope == "public")
    return FOR_YOURSELF.format(aim if aim.endswith(("。", "！", "？")) else f"{aim}。") if aim and (rounds % 3 == 2 or caught) else ""


def who_might_see(session: SessionState, source: AuthoritativeAction) -> list[str]:
    """The mates beside somebody who does something with his hands that they are not meant to notice."""
    if source.visibility_scope != "investigator_private" or not _SLY.search(_unquoted(source.text)):
        return []
    here = investigator_scene(session, str(source.actor_id)).scene_id
    return [person.display_name for person in session.participants if person.actor_id != source.actor_id
            and investigator_scene(session, person.actor_id).scene_id == here and active_action_block_reason(session, person.actor_id) is None]


def done_to(session: SessionState, actor_id: str) -> list[tuple[str, str]]:
    """(who, what): blows and grabs at this player that he has not answered yet, and what he has caught a mate at."""
    called, mine = names(session), ""
    me, found = called[actor_id], list[tuple[str, str]]()
    for action in reversed(session.authoritative_actions):
        if action.actor_id not in called or action.structured_action.get("type") != "free_text_action" or action.invalidated_by_rollback_version is not None:
            continue
        who = called[action.actor_id]
        if auto_table.rounds_since(session, action.created_at) > 1:
            break
        if who == me:
            mine += action.text
        elif who not in mine and action.visibility_scope == "public" and (struck(plain := spelt_out(session, str(action.actor_id), action.text), who, [me]) or wrests(plain, [me])[0]):
            found.append((who, f"{who}：{cut(action.text, 90)}"))
    for event in session.timeline:
        if event.actor_type == ActorType.KEEPER and event.text.startswith(f"{me}一转头，正看见") and auto_table.rounds_since(session, event.created_at) <= 1:
            who = next((name for name in called.values() if event.text.startswith(f"{me}一转头，正看见{name}")), "")
            if who and who not in mine:
                found.append((who, event.text))
    return found[:2]


def lets_it_pass(session: SessionState, actor_id: str, text: str, goes_to: str) -> str:
    """He has just been hit over the head, and asks who was on duty twelve years ago."""
    done = done_to(session, actor_id)
    return "" if goes_to.strip() or any(who in text for who, _ in done) else next((what for _, what in done), "")


def quick_hands(session: SessionState, actor_id: str) -> tuple[str, str]:
    """What he is best at of the things that keep a hand from being noticed: (label, key)."""
    own = scores(session, actor_id)
    sly = {key for key in own if key.startswith("skill:") and effective_skill_key(key[6:]) in {effective_skill_key("妙手"), effective_skill_key("潜行")}}
    best = max([*sorted(sly), "attribute:dexterity"], key=lambda key: own.get(key, 0))
    return ("敏捷" if best.startswith("attribute") else best[6:]), best


def seen_doing(who: str, name: str, text: str) -> str:
    deed = re.sub("[：:，,]?“[^”]*”?", "", text).strip("，。 ")
    return CAUGHT.format(who, name, f"{re.sub('^我', '', deed).replace('我', '自己')}。")


def goes_for(session: SessionState, source: AuthoritativeAction) -> SessionParticipant | None:
    """The investigator this deed is meant to hurt, if they stand within reach."""
    others = {person.display_name: person for person in session.participants if person.actor_id != source.actor_id}
    mate = others.get(struck(spelt_out(session, str(source.actor_id), source.text), names(session).get(str(source.actor_id), ""), others))
    return mate if mate and _within_reach(session, source, mate) else None


def beaten_out_of_him(session: SessionState, one: Told, text: str) -> str:
    """“Talk!”, and the iron bar comes down on him. If that gets nothing out of him, they can only hit him again."""
    who = one.blow.on if one.blow else ""
    if not who or len("".join(re.findall("“([^”]*)", text))) > 5 or not re.search("逼|交代|说|讲|问|招|吐|[？?]", one.action.text):
        return text
    lines = [line for line in can_say(session, one.action.text, who) if not line.startswith(LEAD[:5])]
    return "\n".join(filter(None, [text, f"{who}疼得直抽气，再也扛不住了：“{lines[0]}”"])) if lines else text


def stays_in_the_room(text: str, does: str, name: str, cast: Iterable[str]) -> str:
    """“林舟 throws the papers down, turns and runs out.” Nobody has said that he does."""
    if re.search("[走跑逃退撤溜冲追]|离开|出去|回去|(?:完|就|后|便|我)去", _unquoted(does)) or name not in text:
        return text
    cast, runs_out = list(cast), re.compile("，?(?:然后|接着|随后|随即|说完)?(?:就|便)?转身(?:就|便|拔腿)?(?:[往向朝][^，。]{0,6})?(?:跑|冲|走|逃|离开)(?:了|出|去|开|掉|向|门|外)*(?=[，。！？\n]|$)")
    return "".join(runs_out.sub("", part) if name in _unquoted(part) and not any(who in _unquoted(part) for who in cast) else part for part in sentences(text))


def does_it_at_last(session: SessionState, decision: str, sources: Sequence[AuthoritativeAction]) -> str:
    """Who it is: nobody who has come to prevent it."""
    who = next((source for source in sources if not stands_against(aim_of(session, str(source.actor_id)), decision)), None)
    return f"{names(session)[str(who.actor_id)]}没有再等，动手{decision}。" if who else ""


def strikes(session: SessionState, source: AuthoritativeAction) -> str:
    """Whom of the people in the story this deed hits. He does not stand there and wait for it, so it is rolled."""
    here = [npc.name for npc in voices_here(session, str(source.actor_id)) if npc.name not in lost(session)]
    return struck(spelt_out(session, str(source.actor_id), source.text), names(session).get(str(source.actor_id), ""), here) if here else ""


def snatches(session: SessionState, source: AuthoritativeAction) -> tuple[SessionParticipant | None, str]:
    """(from whom, what): two hands on the same piece of paper."""
    others = {person.display_name: person for person in session.participants if person.actor_id != source.actor_id}
    whom, thing = wrests(spelt_out(session, str(source.actor_id), source.text), others)
    return (others[whom], thing) if whom and thing and _within_reach(session, source, others[whom]) else (None, "")


def against_himself(session: SessionState, actor_id: str, text: str) -> str:
    """The big thing he is about to do with his own hands, and has come here to prevent."""
    aim = aim_of(session, actor_id)
    return next((beat.title for beat in auto_table.decisions_here(session, text) if stands_against(aim, beat.title) and (settles_it(text, [beat.title]) or made_an_end(session, text, beat.title))), "") if aim and auto_table.rounds_without_a_find(session) < 7 else ""


def not_his_to_take(session: SessionState, actor_id: str, text: str) -> str:
    """Why he cannot pocket or tear up this thing any more, as far as he may know, or why he had better not try it that way a third time."""
    called = names(session)
    me, state = called[actor_id], session.character_states.get(actor_id)
    there = out_of_reach_now(spelt_out(session, actor_id, text), me, kept(session), [name for name in called.values() if name != me], state.inventory if state else ())
    return there.as_known_to(me) if there else ONLY_GRABS if only_grabs(text, _own_words(session, actor_id, 2)) else ""


def noticed(session: SessionState, actor_id: str, text: str) -> bool:
    """What cannot be kept from the others: a blow at one of them, or a word said aloud."""
    called, text = names(session), spelt_out(session, actor_id, text)
    return bool("“" in text or struck(text, called[actor_id], called.values()) or wrests(text, [name for name in called.values() if name != called[actor_id]])[0] or mate_asked(text, called.values(), called[actor_id]))


def looks_after(session: SessionState, source: AuthoritativeAction) -> SessionParticipant | None:
    """The dying friend this player is trying to keep alive."""
    others = {person.display_name: person for person in session.participants if person.actor_id != source.actor_id}
    mate = others.get(nurses(source.text, names(session).get(str(source.actor_id), ""), others))
    return mate if mate and _within_reach(session, source, mate) and session.character_states[mate.actor_id].is_dying else None


def _within_reach(session: SessionState, source: AuthoritativeAction, mate: SessionParticipant) -> bool:
    state = session.character_states.get(mate.actor_id)
    return bool(state and not state.death_confirmed and source.actor_id
                and investigator_scene(session, mate.actor_id).scene_id == investigator_scene(session, source.actor_id).scene_id)


def skill_for(session: SessionState, actor_id: str, *skills: str) -> tuple[str, int]:
    """The name on the sheet and the value, for the first of these skills that is there."""
    own = {effective_skill_key(key.split(":", 1)[1]): (key.split(":", 1)[1], value) for key, value in scores(session, actor_id).items() if key.startswith("skill:")}
    return next((own[effective_skill_key(skill)] for skill in skills if effective_skill_key(skill) in own), ("", 0))


def condition(session: SessionState, actor_id: str) -> str:
    """How somebody is, in words. Nobody has to read hit points to know that he is bleeding."""
    state, person = session.character_states.get(actor_id), next(one for one in session.participants if one.actor_id == actor_id)
    if not state or state.current_hit_points >= person.character.max_hit_points and not state.heavy_wound_active:
        return ""
    return ("死了" if state.death_confirmed else "快死了，再没人急救就活不成" if state.is_dying else "昏迷不醒" if state.is_unconscious
            else "伤得很重" if state.heavy_wound_active or state.current_hit_points * 2 <= person.character.max_hit_points else "受了伤")


def knows_more(session: SessionState, actor_id: str, views: Mapping[str, InvestigatorView]) -> bool:
    """True if this investigator has been told something the others at the table have not."""
    own = views[actor_id]
    if only_his_own(own):
        return True
    others = [_visible_ids(view) for actor, view in views.items() if actor != actor_id]
    if any(event.event_id not in seen and event.event_type in _SPOKEN and event.actor_id == session.keeper_id
           and event.structured_payload.get("type") not in BUSINESS
           for seen in others for event in own.visible_events):
        return True
    return any(is_clue_known_to_investigator(clue, actor_id=actor_id)
               and not all(is_clue_known_to_investigator(clue, actor_id=other) for other in views) for clue in session.scenario.clues)


def player_context(
    session: SessionState, actors: Sequence[str], views: Mapping[str, InvestigatorView], said_now: Sequence[str],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Only what every one of these investigators can see on their own page."""
    called, first = names(session), views[actors[0]]
    shared = set.intersection(*(_visible_ids(views[actor]) for actor in actors))
    exits = [scene for scene in known_exits(session, actors[0])
             if all(scene in known_exits(session, actor) for actor in actors[1:])]
    people, gone = [npc for npc in voices_here(session, actors[0]) if _met(session, npc, actors)], lost(session)
    clues = [clue for clue in session.scenario.clues if all(is_clue_known_to_investigator(clue, actor_id=actor) for actor in actors)]
    playing, bruised = [], beaten(session)
    for actor in actors:
        person = next(p for p in session.participants if p.actor_id == actor)
        state = session.character_states.get(actor)
        best = sorted(((key.split(":", 1)[1], value) for key, value in scores(session, actor).items() if key.startswith("skill:")),
                      key=lambda pair: -pair[1])
        background = state.background_dossier.current.model_dump() if state and state.background_dossier else {}
        temper = tempers().get(session.auto_table.tempers.get(actor, "") if session.auto_table else "")
        playing.append({
            "name": called[actor], **({"temper": one_side(temper, len(_own_words(session, actor, 99)))} if temper else {}), "occupation": person.character.occupation, "age": person.character.age,
            "good_at": [name for name, _ in best if name != "母语"][:6], "carries": (state.inventory if state else [])[:8],
            "nature": [cut(value, 80) for value in background.values() if value][:4],
            "done_before": _own_words(session, actor, 4),
            **({"only_you_know": secrets} if len(actors) == 1 and (secrets := only_his_own(first)) else {}),
            **({"hurt": how} if (how := condition(session, actor)) else {}),
            **({"done_to_you": [what for _, what in done]} if len(actors) == 1 and (done := done_to(session, actor)) else {}),
            **({"asked_you": asked} if (asked := asked_by_mates([*((called[event.actor_id], event.text) for event in first.visible_events if event.event_id in shared and event.actor_type == ActorType.INVESTIGATOR and event.actor_id in called and event.event_type in _SPOKEN),
                                                                 *((line.partition("：")[0], line.partition("：")[2]) for line in said_now)], called[actor], list(called.values()))) else {}),
        })
    here = investigator_scene(session, actors[0])
    been = {scene_id for scene_id, runtime in session.canonical_state.scene_runtime.items() if runtime.entry_count} if session.canonical_state else set()
    # Their view hides the parts of a clue only the Keeper sees; the text is the same one printed on their page.
    texts = {clue.clue_id: clue.text for clue in first.scenario.clues}
    context = {
        "you_play": playing,
        "era": era_of(session),
        "why_you_came": cut(session.scenario.hook, 260),
        "place": {"name": here.title, "looks_like": cut(here.summary, 300)},
        "people_here": [{"name": npc.name, "role": npc.role or "", **({"state": "已经不在了"} if npc.name in gone else {"state": f"{bruised[npc.name][0]}打伤了他，他记着"} if npc.name in bruised else {})} for npc in people],
        "can_go_to": [{"name": scene.title, "been_there": scene.scene_id in been} for scene in exits],
        "clues": [{"title": clue.title, "text": cut(texts.get(clue.clue_id, ""), 160)} for clue in clues][-8:],
        "recently": _spoken(session, [event for event in first.visible_events if event.event_id in shared], 7),
        "teammates_now": list(said_now),
        **({"who_has_what": held} if (held := [one.as_known_to(called[actors[0]]) for one in kept(session) if all(one.known(called[actor]) for actor in actors)][-6:]) else {}),
        **({"teammates_hurt": hurt} if (hurt := {called[person.actor_id]: how for person in session.participants if person.actor_id not in actors and (how := condition(session, person.actor_id))}) else {}),
        **({"settled": done} if (done := heard_settled(session, [event.text for event in first.visible_events if event.event_id in shared and event.actor_type == ActorType.KEEPER])) else {}),
        **({"for_yourself": now} if len(actors) == 1 and (now := _for_yourself(session, actors[0], first)) else {}),
        **({"stuck": (IN_THE_WAY.format(title) if (title := to_be_done(session)) and len(actors) == 1 and stands_against(aim_of(session, actors[0]), title) else
                      FOR_HIMSELF if len(actors) == 1 and aim_of(session, actors[0]) and not title else
                      ENOUGH_KNOWN + (f"眼下就差这一件，这一轮由一个人去做成它，别人在旁边搭把手，做点别的：{title}{_and_first(session, title, actors)}" if title else ""))} if auto_table.decisions_here(session) and auto_table.best_way_on(session) is None else {"stuck": f"已经 {waited} 轮没有进展了。别再做差不多的事：换个人、换样东西、换个地方，或者干脆动手。"}
           if (waited := auto_table.rounds_without_a_find(session)) >= 2 else {}),
    }
    secretly = {"hidden": _one_of(["否", "是"])} if any("only_you_know" in one for one in playing) else {}
    schema = _object({called[actor]: _object({"does": {"type": "string"}, "says": {"type": "string"}, "goes_to": _one_of(["", *(scene.title for scene in exits)]), **secretly})
                      for actor in actors})
    return context, schema


def heard_settled(session: SessionState, told: Sequence[str]) -> list[str]:
    """What has been settled and said so in front of these players."""
    return [title for title in auto_table.settled(session) if any(len(runs(title, size=2) & runs(line, size=2)) >= .6 * len(runs(title, size=2)) for line in told)]


def to_be_done(session: SessionState) -> str:
    """With nobody at the table who would like to find out for himself, the players are told what it all hangs on."""
    best, here = auto_table.next_decision(session), {beat.beat_id for beat in auto_table.decisions_here(session)}
    return f"{best.title}。" if best and best.beat_id in here and all_ai(session) else ""


def _and_first(session: SessionState, title: str, actors: Sequence[str]) -> str:
    step, answer = first_he_needs(session, title, actors)
    return f"可是还差一步：{step}。" + (f"答案你们早就知道了：{answer}把它当面说出来。" if answer else "去打听，问人，或者回头翻你们找到的东西。") if step else ""


def one_side(temper: Mapping[str, str], turn: int) -> str:
    """All of somebody's temper the first time, one side of it from then on. Read out whole every round, each habit in it becomes a tic."""
    sides = [part for part in re.split("(?<=[。；])", temper["plays"]) if part.strip()]
    return f"{temper['label']}。{temper['plays'] if not turn else sides[turn % len(sides)]}"


def _met(session: SessionState, npc: ScenarioNPC, actors: Sequence[str]) -> bool:
    runtime = session.canonical_state.npc_runtime.get(npc.npc_id) if session.canonical_state else None
    return bool(runtime and runtime.known_to_investigators and (not runtime.visible_to or set(actors) <= set(runtime.visible_to)))


def for_model(text: str) -> str:
    """Speech the way the prompts ask for it. Asked for “”, a model writes a plain quotation mark one time in ten, and that ends its answer.

    Players of chat games put a # before what they do; to a model it looks like a heading."""
    return re.sub(r"(?:^|(?<=[\s”」。！？]))[#＃]+\s*", "", text).replace("“", "「").replace("”", "」")


def tidy(text: str) -> str:
    """Speech in the quotation marks the rest of the table uses, and no sentence that breaks off."""
    text = re.sub("「[^「」\n]*」", lambda found: f"「{re.sub('[“”‘’『』]', '', found[0][1:-1])}」", text)  # 「他叫“老周”，我认得」 is one speech.
    text = re.sub(r"[‘'『]([^‘’'『』\n]+)[’'』]", r"“\1”", text.replace("「", "“").replace("」", "”"))
    text = re.sub("“([^“”\n]*[。！？!?…])([^“”。！？!?…\n]{0,40}[说道答问喊着：，])“", r"“\1”\2“", text)  # Somebody goes on speaking after a gesture, and the first half was never closed.
    return _finished(re.sub(r'"([^"\n]+)"', r"“\1”", text).strip())


def whole(text: str) -> str:
    """What a game master says ends with a full stop. Where it does not, the last sentence broke off: “背面用钢笔写着” and nothing after it."""
    text = _STRAY.sub("", tidy(text))
    text = re.sub("[^。！？，：\n“”]{1,6}这一(?:下|动手|手)没(?:做|办)好，(?:可是?|但是?|不过)?人还是到了[^。：，]{2,14}[：，]", "", text)  # The first half of AT_A_COST.
    if _STAGE_NOTE.search(text):
        text = mended(part for part in sentences(text) if not _STAGE_NOTE.search(part))
    if re.search(r"“[^”]*[。！？!?…]$", text):
        return f"{text}”"
    if not text or re.search(r"[。！？!?…”）)~—]$", text):
        return text
    ends = [match.end() for match in re.finditer(r"[。！？!?…]”?", text)]
    if ends:
        return text[:ends[-1]]
    kept, comma, _ = text.rpartition("，")
    return f"{kept}。" if comma else "" if _HANGS.search(text) else f"{text}。"


def _finished(text: str) -> str:
    """A model that opens a plain quotation mark closes its own answer: “她压低声音说：” and nothing after it."""
    if not re.search(r"[：:，、“—（(]$", text):
        return text
    ends = [match.end() for match in re.finditer(r"[。！？!?…]”?", text)]
    if ends:
        return text[:ends[-1]]
    rest = re.sub(r"[，、]?(?:开口|接着|轻声|低声|小声)?(?:说道|问道|答道|说|道)?[：:，、“—（(]+$", "", text)
    return f"{rest}。" if len(rest) >= 4 else ""


_NOT_HIS_FATHER = re.compile("(?:^|(?<=[“「]))(?:阿?爹|爸爸?|阿?娘|妈妈?|公公|儿子|媳妇)[，,！!]")  # Overheard from somebody whose father he is.
FOR_HIMSELF = "要紧的都打听到了，别再查零碎东西，也别再问。去办 only_you_know 里写的那件事：该去哪里就去，该拿的拿，该毁的毁，谁碍事就对谁动手。"
IN_THE_WAY = "队友这就要去办这件事：{}only_you_know 里写着你为什么不能让它成。这一轮就拦：挡在前面、夺他手里的东西，或者动手。你要办的那件事已经办成了，就不用再拦。"
ENOUGH_KNOWN = "要紧的都打听到了，别再查零碎东西。想想 why_you_came：那件事谁能办，就当面跟他说，或者自己动手办了它。"


def as_declaration(turn: PlayerTurn, before: Sequence[str] = (), *, asks: bool = False) -> str:
    """The deed and what is said with it. ``before``: what this player has done lately, so that no saying becomes a refrain.

    ``asks``: there are people at the table, so wanting to go somewhere is a proposal and not yet a fact."""
    text = _without_refrain(cut(tidy(re.sub(r"\s+", " ", turn.does)), 200), before)
    text = re.sub("(?<=.)[，；。][^，；。“”：]*让(?:你|人)(?!们?(?:看|去|来|说|走))[^，；。“”：]*(?=[，；。：]|$)", "", text)  # The Keeper's own sentence, copied into what they do.
    text = re.sub("(?:，|。)?(?:然后|说完)就?去[^，。]{1,16}[。.]?$", "", text) if turn.goes_to.strip() and turn.goes_to.strip() not in text else text  # One place at a time.
    speech = cut(re.sub(r"\s+", " ", re.sub(r"[“”\"「」『』]", "", turn.says)).strip(), 120)
    often = {plain_text(part) for old in before for part in sentences("".join(re.findall("“([^”]+)”?", old)))}
    speech = _NOT_HIS_FATHER.sub("", speech)
    speech = "".join(part for part in sentences(speech) if len(plain_text(part)) < 5 or plain_text(part) not in often).strip()  # “我非弄明白不可！” for the sixth time.
    text = _NOT_HIS_FATHER.sub("", text)
    deed, _, aside = text.rpartition("：")
    if deed and speech and same_again(aside, [speech]):
        text = deed  # The model wrote the words into the deed as well.
    if same_again(speech, before) or re.search(r"“[^”]{4,}”", text):
        speech = ""  # Said before, or the deed has words of its own already.
    if not speech and _WORDLESS.search(turn.does):
        text = cut(tidy(re.sub(r"\s+", " ", _WORDLESS.sub("", turn.does)).rstrip("，、 ")), 200)
    if speech and speech[:-1] not in text:
        text = f"{text.rstrip('。.，,：:')}：“{speech}”" if text else f"我说：“{speech}”"
    place = turn.goes_to.strip()
    if not text:
        return (f"要不我们去{place}？" if asks else f"我去{place}。") if place else ""
    if not place or place in text:
        return text
    text = text.rstrip("。.")
    if asks:
        return f"{text}{'' if text.endswith('”') else '。'}这里弄完，要不要一起去{place}？"
    return f"{text}说完就去{place}。" if text.endswith("”") else f"{text}，然后去{place}。"


def with_his_answer(deed: str, turn: PlayerTurn | None, playing: Iterable[Mapping[str, Any]], name: str) -> str:
    """Somebody at the table has asked him something. That answer is not lost because he had nothing new to do."""
    speech = cut(re.sub("[“”\"「」『』]", "", turn.says).strip(), 120) if turn else ""
    asked = any(one["name"] == name and one.get("asked_you") for one in playing)
    return f"{deed.rstrip('。')}：“{speech}”" if asked and speech and "“" not in deed else deed


def as_a_proposal(text: str, ways: Iterable[str], said: Sequence[str] = ()) -> str:
    """An AI player who wants to be off says so and waits. Nobody who is real is left behind in the hall while a friend rummages through the shed.

    ``said``: what the others are doing. Whoever joins somebody already on the way simply goes."""
    ways = list(ways)
    place = where_to([own_way(_unquoted(text))], ways)
    return text if not place or "一起去" in text or where_to([_unquoted(one) for one in said], ways) == place else f"要不要一起去{place}？"


def _without_refrain(text: str, before: Sequence[str]) -> str:
    """Somebody who dabs at the bolt with a handkerchief every single round has a tic, not a character."""
    def parts(of: str) -> list[str]:
        return re.findall("(?:“[^”]*”?|[^，。；])+[，。；]?", of)
    def pairs(of: str) -> set[str]:
        return runs(plain_text(of).removeprefix("我"), size=2)
    old = [[pairs(part) for part in parts(re.sub("“[^”]*”?", "", one)) if len(plain_text(part)) >= 4] for one in before]

    def worn(part: str) -> bool:
        mine = pairs(part)
        return sum(any(len(mine & one) >= .55 * len(mine) for one in each) for each in old) >= 2 or bool(old) and len(mine) >= 5 and any(
            len(mine & one) >= .8 * len(mine) for one in old[-1])
    kept = [part for part in parts(text) if "“" in part or len(plain_text(part)) < 4 or not worn(part)]
    if len(kept) == len(parts(text)):
        return text
    left = "".join(kept).strip("，。； ")
    return "" if len(plain_text(left)) < 4 else left if left.startswith(("我", "“")) else f"我{left}"


def same_again(text: str, before: Iterable[str]) -> bool:
    """A small model likes to repeat itself; most of the same words is the same action, whatever is said along with it."""
    before, words, deed = list(before), runs(text, size=3), runs(_unquoted(text), size=3)
    if len(deed) >= 5 and any(len(deed & runs(_unquoted(old), size=3)) >= .8 * len(deed) for old in before):
        return True
    return bool(words) and any(len(words & runs(old, size=3)) >= .7 * len(words) for old in before)


def spare_action(session: SessionState, actor_id: str, taken: Sequence[str]) -> str:
    """Something sensible to do when the model has nothing usable to offer."""
    before = [*(one for person in session.participants if person.actor_id != actor_id for one in _own_words(session, person.actor_id, 12)), *_own_words(session, actor_id, 12), *taken]
    if (title := to_be_done(session)) and (answer := first_he_needs(session, title, [actor_id])[1]) and not any(answer[:20] in old for old in before):
        who = next((npc.name for npc in voices_here(session, actor_id) if any(name in title for name in names_for(session, npc.name))), "")
        return f"我{f'对{who}' if who else '当众'}说：“{answer.replace('“', '').replace('”', '')}”"
    if title and not first_he_needs(session, title, [actor_id])[0]:  # Nobody is sent to do the very thing he has come to prevent, unless the story stands still for good.
        if not any(title.removesuffix("。") in old for old in before) and (not stands_against(aim_of(session, actor_id), title) or auto_table.rounds_without_a_find(session) >= 7):
            return f"我这就去办：{title}"
    place = investigator_scene(session, actor_id)
    here, gone = place.title, lost(session)
    people = [npc.name for npc in voices_here(session, actor_id) if _met(session, npc, [actor_id]) and npc.name not in gone]
    clues = [clue.title for clue in session.scenario.clues if is_clue_known_to_investigator(clue, actor_id=actor_id)]
    ideas = [*(f"我凑近看看{thing}，有没有哪里不对。" for thing in things_in(place.summary)), f"我把{here}从头到尾仔细看一遍，留意不对劲的地方。", *(f"我去问{name}，最近这里有没有什么反常的事。" for name in people),
             f"我蹲下来看{here}的地面和墙角，有没有新的脚印和刮痕。", *(f"我跟{name}聊聊家常，顺便打听这里平时都有谁来。" for name in people),
             *(f"我拿“{title}”和眼前看到的东西对一对。" for title in reversed(clues)),
             *(f"这里看得差不多了，我想去{scene.title}看看。" for scene in known_exits(session, actor_id)),
             "我退到一边，把刚才听到的从头理一遍，看哪句话对不上。", "我守着门口，留意谁进来、谁想走。", "我把刚才看到的记在本子上，画一张这里的草图。"]

    def last_used(idea: str) -> int:
        return max((place for place, old in enumerate(before) if idea == old or same_again(idea, [old])), default=-1)
    return re.sub("(?<=[一-鿿])(?=[A-Za-z])", " ", min(ideas, key=last_used))  # “我把 Ray 的公寓”


# --- the Keeper ------------------------------------------------------------------------------------------------------

def how_to_do(line: str, done: Iterable[str]) -> bool:
    """“If you have to cut, then below the ribs, and quickly”: he says so before he has been cut loose, not after."""
    return any(found[1] in title for found in re.finditer("(?:要|想|真|真要|要是|如果)([割切砍烧拉锯砸拔锁埋装搬炸毁停])[^，。]{0,4}(?:就|，|得|先)", line) for title in done)


def can_say(session: SessionState, asked: str, name: str) -> list[str]:
    """What somebody has to offer whoever asks them: what the module lets them say, or who else might know."""
    npc = next((npc for npc in session.scenario.npcs if npc.name == name), None)
    told = [event.text for event in session.timeline if event.actor_type == ActorType.KEEPER]
    done = auto_table.settled(session)
    lines = fitting([line for line in npc.tells if not how_to_do(line, done)], asked, told=told) if npc else []
    called = names_for(session, npc.name) if npc else (name,)
    if lines and has_to_do(asked, lines[0], but=called):
        return lines
    open_places = {scene.title for scene in auto_table.exits(session)} - {session.current_scene.title}
    score, place = max(((has_to_do(asked, lead.clue.title, lead.clue.text, but=called), place) for lead in auto_table.unseen(session) if not lead.here
                        for place in lead.places if place in open_places), default=(0, ""))
    return [*([LEAD.format(place)] if score >= 2 and not any(f"去{place}看看" in one for one in told[-12:]) else []), *lines]


def asks_somebody(session: SessionState, text: str) -> str:
    """Whom a question is for, or whoever is being talked round: somebody by name, or “the people in the bar”."""
    if lays_hands_on(text) or not speaks_up(text):
        return ""
    who, crowd = listener(session, text), "" if not_here(session, text) else some_people(text)
    by_name = any(npc.name == who and (called_by(npc, text) or crowd and crowd in (npc.role or "")) for npc in session.scenario.npcs)
    return who if by_name or not crowd else crowd  # “The guests” are not the landlord, even when nobody else here has a name.


_BEGS = re.compile("说服|劝[他她说动一]|恳?求(?!证|助|救)|讨好|打动|商量|贿")
_TALKS_ROUND = re.compile(f"{_BEGS.pattern}|劝|[换交]出|交给|给我|威胁|吓|骗|套|诈|哄|逼|保证|答应|塞[给钱]|撒谎|说谎|实话|真话|神[色情]|表情|反应|观察|盯着|悄悄|偷偷")
_KINDS_OF_PEOPLE = "(?:人们?|客们?|客人们?|伙计|街坊|邻居|村民|工人|工友|居民|老人|水手|渔民|店员|护士|学生|警员|巡警|仆人)们?"
_SOME_PEOPLE = re.compile(f"(?:问|打听|请教)(?:了|问|一下|一圈)?([^，。：:“”？?、我你他她]{{0,10}}?{_KINDS_OF_PEOPLE})[，：:“]")


def speaks_up(text: str) -> bool:
    """Words that somebody in the story is expected to answer."""
    return bool(_ASKED.search(text) or _BEGS.search(text)) or leans_on_somebody(text)


def talks_round(text: str) -> bool:
    """More than a civil question: a lie, a threat, a favour, or a close look at somebody's face."""
    return bool(_TALKS_ROUND.search(text))


def is_crowd(name: str) -> bool:
    """“The guests”: any of them may answer."""
    return bool(re.search(f"{_KINDS_OF_PEOPLE}$", name))


def some_people(text: str) -> str:
    return found[1] if (found := _SOME_PEOPLE.search(text)) else ""


def by_talking(session: SessionState, clue: ScenarioClue, text: str) -> bool:
    """Something the one who is asked may come out with. Nobody finds a briefcase by asking how old somebody is."""
    who = asks_somebody(session, text)
    called = names_for(session, who) if who else ()
    about = "\n".join([clue.title, clue.text, *clue.alternate_paths])
    return not everyday(text) and any(word in about for word in called if word) or has_to_do(text, clue.title, clue.text, but=called) >= 2


def only_asks(session: SessionState, text: str) -> bool:
    """A civil question to somebody who bears them no grudge. Nobody rolls dice to be told the time."""
    name = asks_somebody(session, text)
    runtime = next((session.canonical_state.npc_runtime.get(npc.npc_id) for npc in session.scenario.npcs if npc.name == name), None) if name and session.canonical_state else None
    return bool(name) and not talks_round(text) and not taken(text) and not (runtime and _WONT_COME.search(runtime.stance))


def _person(session: SessionState, npc: ScenarioNPC, says: Mapping[str, Any] = MappingProxyType({})) -> dict[str, Any]:
    runtime = session.canonical_state.npc_runtime.get(npc.npc_id) if session.canonical_state else None
    if how := lost(session).get(npc.name):
        return {"name": npc.name, "role": npc.role or "", "state": f"已经不在了，不会再说话和走动：{how}"}
    if became := what_became(session).get(npc.name):
        return {"name": npc.name, "role": npc.role or "", "state": f"故事到头了，他刚刚成了这样，照这个样子接着写，别让他回到从前：{became}"}
    return {"name": npc.name, "role": npc.role or "", "attitude": runtime.stance if runtime else npc.initial_attitude,
            **({"hurt_by": f"{hit[0]}冲他动过手：{cut(hit[1], 80)}"} if (hit := beaten(session).get(npc.name)) else {}),
            **({"walks_with_them": "是"} if session.auto_table and npc.npc_id in session.auto_table.along else {}),
            "notes": [cut(note, 160) for note in npc.keeper_notes[:3]], **says}


def _scene(session: SessionState, actor_id: str) -> dict[str, Any]:
    here = investigator_scene(session, actor_id)
    authored = next((scene for scene in session.scenario.scenes if scene.scene_id == here.scene_id), None)
    return {"name": here.title, "looks_like": cut(here.summary, 300),
            "keeper_notes": [cut(note, 260) for note in (authored.keeper_notes if authored else [])[:3]]}


def cast(session: SessionState) -> list[Somebody]:
    return [somebody(npc.name, npc.role or "", first_name(npc.name), *other_names(npc.name)) for npc in session.scenario.npcs]


def talks_to(session: SessionState, text: str) -> str:
    """Whom these words are for, even somebody the module has no entry for. Nobody else answers them."""
    return asks_somebody(session, text) or ("" if not speaks_up(text) or not_here(session, text) or mate_asked(text, names(session).values(), "") else turned_to(text, all_names(session)))


def stands(session: SessionState, sources: Sequence[AuthoritativeAction], text: str, who: str = "") -> list[str]:
    """What these players have been told that bears on this, by anybody."""
    now = {source.canonical_event_id for source in sources}
    told = [event.text for event in session.timeline if event.event_id not in now and event.actor_type == ActorType.KEEPER and event.is_authoritative
            and event.structured_payload.get("type") not in BUSINESS and all(event.visibility_scope == "public" or source.actor_id in event.visible_to for source in sources)]
    people = cast(session)
    return bearing_on(text, statements(told[-90:], people, list(names(session).values())), who=who, cast=people)


def own_lines(session: SessionState, text: str, who: str) -> list[str]:
    """What the module lets this person say about it, and then everybody else: that is true before anybody has heard it."""
    return as_the_story_goes(text, who, [(one.name, one.tells) for one in session.scenario.npcs], cast(session))


def answered_before(session: SessionState, sources: Sequence[AuthoritativeAction], asked: str) -> list[tuple[str, str]]:
    """(who, the words): what these players were told when this very question was asked before, in whatever words it was answered."""
    if not asks_somebody(session, asked):
        return []
    now = {source.canonical_event_id for source in sources}
    then = answers_to(asked, [(event.event_id, event.text, event.actor_type == ActorType.INVESTIGATOR) for event in session.timeline if event.event_id not in now], all_names(session))
    told = [event.text for event in session.timeline if event.event_id in then and event.actor_type == ActorType.KEEPER
            and all(event.visibility_scope == "public" or source.actor_id in event.visible_to for source in sources)]
    return whoever_it_was(statements(told, cast(session), list(names(session).values())), asks_somebody(session, asked))


def _on_record(session: SessionState, sources: Sequence[AuthoritativeAction]) -> dict[str, list[str]]:
    """For whoever is asked now: what has been said about it, so that the answer fits."""
    lines = [line for source in sources if (name := asks_somebody(session, source.text))
             for line in [*(line for _, line in answered_before(session, sources, source.text)[-2:]), *stands(session, sources, source.text, name)]]
    return {"stands": list(dict.fromkeys(lines))[:7]} if lines else {}


def _settled(session: SessionState) -> dict[str, list[str]]:
    return {"settled": done} if (done := auto_table.settled(session)) else {}


def told_lately(session: SessionState, sources: Sequence[AuthoritativeAction], most: int, *, but: str = "") -> list[str]:
    """What these players have been told, without what they are asking for now. ``but``: and without the answers to this very question."""
    now = {source.canonical_event_id for source in sources}
    if but:
        now |= answers_to(but, [(event.event_id, event.text, event.actor_type == ActorType.INVESTIGATOR) for event in session.timeline], all_names(session))
    seen = [event for event in session.timeline if event.event_id not in now and all(
        event.visibility_scope == "public" or source.actor_id in event.visible_to for source in sources)]
    return [for_model(text) for text in _spoken(session, seen, most)]


def _known(session: SessionState, sources: Sequence[AuthoritativeAction]) -> list[ScenarioClue]:
    return [clue for clue in session.scenario.clues
            if all(is_clue_known_to_investigator(clue, actor_id=source.actor_id) for source in sources)]


@dataclass(frozen=True, slots=True)
class Offers:
    """Everything the Keeper may choose from this turn, by the words the model uses for it."""

    clues: dict[str, ScenarioClue]
    ways: dict[str, ScenarioScene]
    decisions: dict[str, str]
    entering: dict[str, ScenarioNPC]
    rolls: dict[str, dict[str, str]]  # by player name: label -> check
    frights: tuple[str, ...] = ()
    claims: Mapping[str, str] = field(default_factory=dict)  # by player name: the answer to something that is not so


def offers(
    session: SessionState, sources: Sequence[AuthoritativeAction], *, rolled: Iterable[str], refused: Iterable[str], public: bool,
    frights: Iterable[str] = (),
) -> Offers:
    called, done = names(session), set(rolled)
    actors = {source.actor_id for source in sources}
    clues = {lead.clue.title: lead.clue for lead in auto_table.within_reach(session, "".join(source.text for source in sources), by=actors) if actors & set(lead.here)}
    if clues and (held := kept(session)):  # What was written in a book that has been burnt is lost, unless the whole case hangs on it.
        clues = {title: clue for title, clue in clues.items() if clue.core_clue_flag or not burnt_with_it(clue.alternate_paths, held)}
    claims = empty_claims(session, sources)
    honest, spoken = "".join(source.text for source in sources if called[source.actor_id] not in claims), [source.text for source in sources]
    return Offers(
        clues=clues,
        ways={scene.title: scene for scene in [*auto_table.exits(session), *(
            scene for scene in auto_table.shut(session) if easily_found(spoken, scene.title) or serves_as(spoken, scene) or heard_of(session, spoken, scene.title))]} if public else {},
        decisions={beat.title: beat.beat_id for beat in auto_table.decisions_here(session, honest) if beat.beat_id not in refused and not far_from_him(session, beat)},
        entering={npc.name: npc for npc in auto_table.may_enter(session)} if public else {},
        rolls={called[source.actor_id]: {} if source.action_id in done else roll_choices(session, source, searching=bool(clues)) for source in sources},
        frights=tuple(frights), claims=claims,
    )


def mentioned(session: SessionState, *said: str) -> dict[str, str]:
    return spoken_of("".join(text for text in said if asks_somebody(session, text)), ((npc.name, npc.role or "") for npc in session.scenario.npcs))


def ruling_context(
    session: SessionState, sources: Sequence[AuthoritativeAction], offered: Offers, *, pace: str, reminders: Sequence[str] = (),
) -> tuple[dict[str, Any], dict[str, Any]]:
    called = names(session)
    own = {source.actor_id: scores(session, source.actor_id) for source in sources}
    says = offers_to_all((name, offer(can_say(session, source.text, name), source.text, name)) for source in sources if (name := asks_somebody(session, source.text)))
    context = {
        "era": era_of(session),
        "place": _scene(session, sources[0].actor_id),
        "people_here": [_person(session, npc, says.get(npc.name, {})) for npc in sorted(voices_here(session, sources[0].actor_id), key=lambda npc: npc.name not in says)[:4]], **({"spoken_of": found} if (found := mentioned(session, *(source.text for source in sources))) else {}),
        "can_be_found": [{"title": title, "text": cut(clue.text, 200), "other_ways": clue.alternate_paths[:3]}
                         for title, clue in offered.clues.items()][:5],
        "ways": list(offered.ways),
        "decisions": list(offered.decisions),
        "may_enter": [_person(session, npc) for npc in offered.entering.values()][:3],
        "known": [{"title": clue.title, "text": cut(clue.text, 120)} for clue in _known(session, sources)][-8:],
        "recently": plain_facts(told_lately(session, sources, 6)),
        "actions": [{"who": called[source.actor_id], "does": for_model(cut(source.text, 300)),
                     "can_roll": {label: own[source.actor_id].get(key, 0) for label, key in offered.rolls[called[source.actor_id]].items()},
                     **({"speaks_to": name} if (name := talks_to(session, source.text)) else {}),
                     **({"not_here": far} if (far := out_of_reach(session, source.text)) else {})}
                    for source in sources],
        **_on_record(session, sources), **_settled(session), **({"reminders": [cut(text, 160) for text in reminders]} if reminders else {}),
        **({"pace": pace} if pace else {}),
    }
    people = [called[source.actor_id] for source in sources]
    # What was found comes before the dice: asked the other way round, every model hands out clues to people who did not look for any.
    schema = _object({
        "rulings": _object({name: _object({
            "finds": _one_of(["", *offered.clues]), "roll": _one_of([NO_ROLL, *offered.rolls[name]]),
            "difficulty": _one_of(DIFFICULTIES)}) for name in people}),
        **({"goes_to": _one_of(["", *offered.ways])} if offered.ways else {}),
        **({"decision": _one_of(["", *offered.decisions])} if offered.decisions else {}),
        **({"enters": _one_of(["", *offered.entering])} if offered.entering else {}),
        **({"fright": _one_of(offered.frights)} if offered.frights else {}),
        "wraps_up": _one_of(["否", "是"]),
        "results": _object({name: {"type": "string"} for name in people}), "after": {"type": "string"},
    })
    return context, schema


def seen_when_done(session: SessionState, decision: str) -> str:
    """Only what the module marks as meant for everybody's eyes: the rest of that note are the Keeper's conditions."""
    return next((shown_when_done(beat.keeper_outcome.keeper_note) for beat in session.scenario.beats if decision and beat.title == decision and beat.keeper_outcome), "")


def with_all_of_it(seen: str, texts: Sequence[str], after: str) -> tuple[list[str], str, bool]:
    """(what each of them hears, what everybody sees, whether the module's own words had to be added). A model tells the first line of how it looks,
    and the worst of it never reaches the table."""
    missing = [part for part in sentences(seen) if len(own := runs(part, size=2)) >= 4 and len(own & runs(after, *texts, size=2)) < .5 * len(own)]
    if not missing:
        return list(texts), after, False
    kept = without_half_of_it(after, seen)
    return [left for text in texts if (left := without_half_of_it(text, seen, most=.4)) and not any(line in text for line in NO_CHANGE)], "\n".join(filter(None, (kept, seen))), True


def only_his_own_deed(text: str, does: str, name: str) -> bool:
    """“林舟照着罗世安的左肩。” One sentence, and it is what he has just said he does."""
    return "“" not in text and len(sentences(text)) == 1 and not set(re.sub(r"\W", "", text.removeprefix(name))) - set(f"{_unquoted(does)}的了着过在上下他她")


def how_it_goes(session: SessionState, decision: str) -> str:
    """What the module says it looks like once it is done. That stands at the end, after all the conditions."""
    if seen := seen_when_done(session, decision):
        return cut(by_their_names(session, seen), 260)
    beat = next((beat for beat in session.scenario.beats if decision and beat.title == decision), None)
    notes = [part for part in re.split("\\n+", beat.keeper_outcome.keeper_note) if part.strip()] if beat and beat.keeper_outcome else []
    return cut(by_their_names(session, "".join(notes[-2:]) if len("".join(notes[-2:])) <= 260 else notes[-1]), 260) if notes else ""


def what_became(session: SessionState) -> dict[str, str]:
    """When it is all over: what the module says has just happened to people. In the last round nobody goes back to what he always used to say."""
    last = auto_table.finale(session)
    if last is None or not last.satisfying:
        return {}
    seen = [how_it_goes(session, title) for title in auto_table.settled(session)]
    return {npc.name: text for npc in session.scenario.npcs for text in seen if any(name in text for name in names_for(session, npc.name))}


def telling_context(
    session: SessionState, told: Sequence[Told], *, then: Mapping[str, str],
) -> tuple[dict[str, Any], dict[str, Any]]:
    sources = [one.action for one in told]
    hears = {one.name: name for one in told if (name := asks_somebody(session, one.action.text))}
    says = offers_to_all((name, offer(can_say(session, one.action.text, name), one.action.text, name)) for one in told if (name := hears.get(one.name)) and not one.missed)
    held = kept(session)
    context = {
        "era": era_of(session),
        "place": _scene(session, sources[0].actor_id),
        "people_here": [_person(session, npc, says.get(npc.name, {})) for npc in sorted(voices_here(session, sources[0].actor_id), key=lambda npc: npc.name not in hears.values())[:4]], **({"spoken_of": found} if (found := mentioned(session, *(source.text for source in sources))) else {}),
        "known": [clue.title for clue in _known(session, sources)][-8:],
        "recently": plain_facts(told_lately(session, sources, 5)),
        "actions": [{"who": one.name, "does": for_model(cut(one.action.text, 300)), "roll": one.roll, **({"where_it_is": there} if (there := where_they_are(held, one.action.text, one.name)) else {}),
                     "learns": cut(one.learns, 300), **({"blow": one.blow.told()} if one.blow else {}), **({"caught": f"{one.caught}看见了"} if one.caught else {}), **({"speaks_to": hears[one.name]} if one.name in hears else {}),
                     **({"not_here": gone} if one.name not in hears and (gone := missing_here(session, one.action.text, then.get("goes_to", ""))[1] or out_of_reach(session, one.action.text, then.get("goes_to", ""))) else {})} for one in told],
        **_on_record(session, sources), **_settled(session), **({"then": dict(then)} if then else {}),
    }
    return context, _object({"results": _object({one.name: {"type": "string"} for one in told}), "after": {"type": "string"}})


def answer_context(session: SessionState, asked: Sequence[SessionEvent]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Only what the one who asks may know: the answer is read by nobody before the players do."""
    called, actor = names(session), str(asked[0].actor_id)
    audience = asked[0].visible_to or [person.actor_id for person in session.participants]
    here = investigator_scene(session, actor)
    seen = [event for event in session.timeline if event not in asked and (
        event.visibility_scope == "public" or set(audience) <= set(event.visible_to))]
    questions = [str(event.structured_payload.get("said") or "") for event in asked]
    state, card = session.character_states.get(actor), scores(session, actor)
    character = next(person.character for person in session.participants if person.actor_id == actor)
    context = {
        "asked": [{"who": called[str(event.actor_id)], "says": for_model(said)} for event, said in zip(asked, questions, strict=True)],
        "place": {"name": here.title, "looks_like": cut(here.summary, 300)},
        "people_here": [{"name": npc.name, "role": npc.role or ""} for npc in voices_here(session, actor) if _met(session, npc, audience)][:4],
        "can_go_to": [scene.title for scene in known_exits(session, actor)],
        "known": [{"title": clue.title, "text": cut(clue.text, 120)} for clue in session.scenario.clues
                  if all(is_clue_known_to_investigator(clue, actor_id=one) for one in audience)][-8:],
        "recently": [for_model(text) for text in _spoken(session, seen, 8)],
        "card": {"name": called[actor], "occupation": character.occupation, "carries": (state.inventory if state else [])[:12],
                 "numbers": {_ATTRIBUTES.get(name, name): value for key, value in card.items() for name in (key.split(":", 1)[1],) if name in "".join(questions)
                             or _ATTRIBUTES.get(name, name) in "".join(questions)}},
        "rules": [cut(said, 200) for question in questions for _, said in find(question, rules="coc7", chair="player", limit=2)][:3],
    }
    return context, _object({"answer": {"type": "string"}})


_GOES = re.compile(r"走(?![神到近过])|(?<![过拿看死失除])去(?![问找看拿帮跟和把敲开翻查摸检按扶给试哪])|进(?![行展攻])|出去|出门|出发|上楼|下楼|下到|上到"
                   r"|跟(?:[上着去]|过)|离开|换个?地方|别处|别的地方|回到|回去|追|过去(?!的)|赶[去过到]|逃|跑|动身|^[“（]?(?:好|行|可以|同意|那就|嗯+[，。！,.!]*$|[oO][kK])")
_STAYS = re.compile(r"(?<!要)不(?:想|要|能|愿意?|肯|打算|准备)?(?:过|一起|再)?(?:去|走|跟|进|离开|动)|别(?:去|走|进|动|急)|先(?:别|不)|留(?:下|在)|待在|等(?:一下|等|会)|原地|拦住|拉住")


# “老板昨晚把东西埋在后院了” speaks of the yard. It is not on the way there.
_NOT_NOW = re.compile("昨|前[天晚]|之前|先前|当时|那[天晚]|曾经|看[见到]|听[见到说]|据说|[埋藏放丢扔落躲住]在|去过|来过|谁|(?<![跟随和同找带着])[他她它](?!们?[^，。]{0,4}[一]起)[^，。]{0,4}(?:跑|逃|走|追|进|出去|离开)")


_OFF_THE_MAP = re.compile("回家|回城|回国|回酒店|回宿舍|(?:去|回|到|上|找|往)[^，。！？；“”我你他她]{0,4}?(警察局|警局|警署|派出所|医院|报社|图书馆|教堂|火车站|车站|码头|机场|大使馆|市政厅|法院|银行|酒吧|酒馆|咖啡馆|餐厅|书店|商店|药店|市场|集市|公园|博物馆|邮局|城里|镇上|市区|隔壁镇)")


# A room has a name of its own. “Inside”, “over there” and “the door” could be anywhere.
_A_PLACE = re.compile("^(?![看找问拿买吃玩做帮查]|[布结大]局)[^，。！？；“”的我你他她]{1,5}?(?:(?<=[酒网])吧|室|房|楼|院|馆|店|库|窖|塔|堂|园|洞|舍|厅|台|站|街|桥|林|河|湖|岸|船|村|镇|城|墓|井|矿|所|局|家|坊|铺|寺|庙|宫|祠|滩|宅|厂|校|寓|崖|谷|岛|港|山)")
_ALIKE = ("医院诊所卫生院病房", "警察局派出所警局治安所", "墓地坟场墓园公墓", "公寓住处宿舍别墅家宅", "旅馆旅店酒店客栈", "酒馆酒吧酒店", "书店书屋书铺")


def led_astray(said: Iterable[str], place: str, about: str = "") -> str:
    """Where they said they are going, when ``place`` is somewhere else altogether. “To the cellar” does not end in the abbess's parlour."""
    meant = [found[0] for part in _bound_for(said) if (found := _A_PLACE.match(part))]

    def alike(one: str) -> bool:
        return bool(set(one) & set(place) - {*"大小中里上下老旧"}) or one[:2] in about or any(one[-2:] in group and any(place[at:at + 2] in group for at in range(len(place) - 1)) for group in _ALIKE)
    return "" if not meant or any(map(alike, meant)) else meant[0]


_SPLITS = re.compile("分头|兵分[两二三]路|分开(?:走|行动|查|找)")
_YOU_GO = re.compile("(?:让|要不)?[你您](?:们)?(?:俩|几个)?(?:就|先|也)*(?:去|到|上|回)(?!过)[^，。！？；“”]{2,14}[，。！？；]?")


_THEY_STAY = re.compile("(?:让|叫|请|留)(?!我)[^，。！？；“”]{1,10}?(?:留在?|待在|等在|等着|守[着在]|盯[着住]|看[着住])[^，。！？；“”]{0,12}[，。；]?")


_A_QUESTION = re.compile("(问[^，。：:“”？?！!]{0,14}[：:，])[^。！“”]*[？?]")


def only_a_question(text: str) -> bool:
    """“I ask the mason: what are you going over there for?” Nobody has set out because of that."""
    return bool(_A_QUESTION.search(text)) and len(_A_QUESTION.sub("", text).strip("。 ")) < 6


def own_way(text: str) -> str:
    """“You take the hospital, I'll take the bookshop”: where the one who speaks is going. What he asks somebody is no plan."""
    text = _A_QUESTION.sub(r"\1", text)
    rest = _THEY_STAY.sub("", _YOU_GO.sub("", text))
    return rest if rest != text and re.search("我(?:们)?(?:自己|一个人|则|就|先)*(?:去|到|上|回)", rest) else text


def split_up(text: str) -> bool:
    text = _A_QUESTION.sub(r"\1", text)
    return bool(_SPLITS.search(text)) or bool(_YOU_GO.search(text)) and own_way(text) != text


def shop_for(text: str, ways: Mapping[str, ScenarioScene], *, here: str) -> str:
    """“First some salt and candles” is a walk to the shop, if there is one shop that has them."""
    found = re.search("(?<![不没别])买(?!通|账|单)[点些几]?([^，。！？；“”]{1,14})", _from_here_on(_unquoted(text)))
    wares = [one for one in re.split("[和跟与、及]|[一两几三][包盒根把瓶袋个张]", found[1]) if one] if found else []
    if not wares or any(one in here for one in wares):
        return ""
    shops = [title for title, scene in ways.items() if re.search("铺|店(?!长)|市场|集市|超市|商", title) and any(one in scene.summary for one in wares)]
    return shops[0] if len(shops) == 1 else ""


AT_A_COST = "{}这一下没做好，可人还是到了{}：写出代价，被人看见、弄出了声响或者耽误了工夫，别写他被拦住。"
TOGETHER = "有人提议分头走。这张桌子的人一直同路：写大家商量了几句，先一起去{}，别处回头再去。"


def off_the_map(text: str, places: Iterable[str]) -> str:
    """Where somebody is off to that this story has no place for. ``places``: what is written about here and wherever one can go."""
    text = re.sub("“[^”]*”?|「[^」]*」?", "", text)
    found = _OFF_THE_MAP.search(_from_here_on(text))
    return "" if not found or any((found[1] or found[0][1:])[:2] in place for place in places) or _STAYS.search(text) or re.search("吗|？|电话|哪|怎么走", text) else found[0]


def _from_here_on(text: str) -> str:
    return "".join(part for part in re.findall("[^，。！？；]+[，。！？；]*", text)
                   if not _NOT_NOW.search(part) or re.match("(?:那|走)?(?:我们?|咱们?)?(?:就|要|想|先|再|也|一起|直接)*(?:去(?!过)|回|到|进|上|下|往|走)", part))


def agreed_to_go(said: Sequence[str], place: str) -> bool:
    """Somebody who is really at the table wants to leave, and nobody who is holds back."""
    said = [_from_here_on(text) for text in said]
    return not any(_STAYS.search(text) for text in said) and any(
        _GOES.search(text) or runs(text, size=2) & runs(place, size=2) and not re.search("(?:[？?]|吗|么|呢)[。~～… ]*$", text) for text in said)


_TO = re.compile("(?:去|到|回|进|往|奔|上|下)(?:到|了|进|向|趟)?([^，。！？；“”]{2,16})")


def where_to(said: Sequence[str], ways: Iterable[str]) -> str:
    """The one place they name when they set out, in their own words. A model that leads them somewhere else has not listened."""
    if any(_STAYS.search(text) for text in said):
        return ""
    meant = _bound_for(said)
    if whole_name := [way for way in ways if any(way in part for part in meant)]:
        return whole_name[0] if len(whole_name) == 1 else ""
    told = [(len(runs(way, size=2) & runs(*meant, size=2)), way) for way in ways]
    best = [way for count, way in told if count and count == max(count for count, _ in told)]
    return best[0] if len(best) == 1 else ""


_ANYBODY_FINDS = re.compile("墓地|公墓|墓园|坟场|医院|诊所|警察局|警局|警署|派出所|图书馆|档案馆|报社|教堂|学校|大学|码头|港口|车站|旅馆|旅店|酒店|宾馆|餐厅|饭店|酒吧|酒馆|咖啡馆|书店|剧院|戏院|电影院|杂货铺|商店|药店|市场|邮局|银行|公园|博物馆|法院|市政厅")


def _bound_for(said: Iterable[str]) -> list[str]:
    return [part for text in said for part in _TO.findall(_from_here_on(text))]


def easily_found(said: Iterable[str], place: str) -> bool:
    """Nobody needs a clue to walk to the cemetery. The old hospital nobody speaks of is another matter."""
    there = [] if re.search("废|秘密|地下|荒|旧", place) else _ANYBODY_FINDS.findall(place)
    return bool(there) and any(word in part for part in _bound_for(said) for word in there)


def serves_as(said: Iterable[str], place: ScenarioScene) -> bool:
    """“Is there a bar?”: in the city there is."""
    there = _ANYBODY_FINDS.findall(place.summary) if not re.search("废|秘密|地下|荒|旧|据点", place.title) else []
    return any(word in part for part in _bound_for(said) for word in there)


def _place_words(said: Iterable[str]) -> list[str]:
    """“去八云家把他打一顿”: “八云家”."""
    return [words for part in _bound_for(said) if len(words := re.split("把|找|问|看|搜|查|拿|打|抓|救|睡|吃|买|见|等|吧|了|一[趟下]|的时候|那[边里儿]", re.split("去|到|回", part)[-1])[0]) >= 2]


def names_one_of(said: Iterable[str], places: Iterable[str], *, here: str = "") -> str:
    """A place of the module that nobody at the table has found yet, in the words they used for it. Its real name may say too much."""
    places = list(places)
    return next((words for words in _place_words(said) if words not in here and any(words in place or words[:2] == place[:2] or place in words for place in places)), "")


def heard_of(session: SessionState, said: Iterable[str], place: str) -> bool:
    """Whoever has been told of the workshop down by the river may go there: “a place I do not know” is no answer to somebody who does."""
    wanted = [words for words in _place_words(said) if len(words) >= 3 and words in place]
    if not wanted or re.search("秘密|地下|密室|暗", place):
        return False
    known = [clue for clue in session.scenario.clues if all(is_clue_known_to_investigator(clue, actor_id=person.actor_id) for person in session.participants)]
    told = "\n".join([session.scenario.hook, *(clue.text for clue in known), *(scene.summary for scene in session.scenario.scenes if scene.revealed),
                      *(event.text for event in session.timeline if event.actor_type == ActorType.KEEPER and event.visibility_scope == "public")])
    return any(words in told for words in wanted)


_TO_BED = re.compile("回(?:旅馆|旅店|酒店|宾馆|客栈|住处|房间|公寓|宿舍)|回家(?=[^，。]{0,3}(?:睡|休息|歇))|(?:回去|去|想|先)(?:好好)?(?:睡觉|睡一觉|休息|歇一?晚)")


NIGHT = "大家想歇一夜。讲他们回去睡了一觉，夜里没有出事，第二天一早又回到{}，接着查。"  # Where the story has no inn, they still sleep.


def wants_a_bed(text: str) -> bool:
    return bool(_TO_BED.search(_from_here_on(_unquoted(text))))


def to_bed(text: str, ways: Iterable[str]) -> str:
    """“That's enough for today, back to the inn”: to wherever this story has given them a bed."""
    beds = [way for way in ways if re.search("住处|旅馆|旅店|酒店|宾馆|客栈|客房|宿舍", way)]
    return beds[0] if len(beds) == 1 and wants_a_bed(text) else ""


def just_walks(session: SessionState, source: AuthoritativeAction, offered: Offers, name: str, roll: str) -> bool:
    """“走，去更衣间” does not call for a pair of sharp eyes."""
    return is_search(offered, name, roll) and bool(_GOES.search(source.text)) and offered.rolls[name][roll] not in suggested_checks(source.text, scores(session, source.actor_id))


_PERSUADES = ("skill:恐吓", "skill:话术", "skill:说服", "skill:取悦", "skill:魅惑")


_TRADES = re.compile("[院校馆社所局镇村族船队警店会]长|姐姐|妹妹|哥哥|弟弟|母亲|父亲|警察|巡查|婆婆|爷爷|奶奶|老板娘?|店主|掌柜|医生|大夫|护士|神父|牧师|修女|管家|司机|警[察官探]|保镖|侦探|记者|秘书|经理|园丁|厨[师子]|护工|保安|灵媒|房东|服务员|酒保|教授|老师|守卫|门卫")


def called_by(npc: Any, text: str) -> str:
    """What this person is called in what somebody says: their name, or their trade."""
    role = npc.role or ""
    return next((word for word in (npc.name, first_name(npc.name), *other_names(npc.name), *_TRADES.findall(text)) if word in text and word in f"{npc.name}，{role}"), "")


def listener(session: SessionState, text: str) -> str:
    """Whom somebody is speaking to: a person they have met, who is standing right here."""
    runtimes = session.canonical_state.npc_runtime if session.canonical_state else {}
    there = [npc for npc in session.scenario.npcs if (one := runtimes.get(npc.npc_id)) and one.present_in_scene and one.active_scene_id == session.current_scene.scene_id]
    here, to = [npc for npc in there if runtimes[npc.npc_id].known_to_investigators], turned_to(text, all_names(session))
    if by_name := next((npc.name for everybody in (session.scenario.npcs, there) for npc in there if any(word in to for word in goes_by(npc.name, [one.name for one in everybody]))), ""):
        return by_name  # Even if nobody has pointed him out yet.
    if mate_asked(text, names(session).values(), ""):
        return ""  # That was for somebody at the table, and the landlord, alone in the room, keeps out of it.
    if named := [(text.index(word), npc.name) for npc in here if (word := called_by(npc, to or text))]:
        return min(named)[1]
    if to and (to in "".join(event.text for event in session.timeline if event.actor_type != ActorType.INVESTIGATOR) or any(word in to for word in all_names(session))):
        return ""  # Somebody the story knows, who is not one of these.
    return here[0].name if len(here) == 1 and re.search("[他她]|对方|“|问|说", text) else ""


_WONT_COME = re.compile("敌对|敌视|仇|憎恨|hostile")
_HELD = re.compile("绑|捆|铐|制服|昏[迷倒过]|打晕|五花大绑")


def company(session: SessionState, said: Iterable[str]) -> list[str]:
    """Who walks with the players from here on: whoever was with them, whoever they ask along, and nobody they tell to stay."""
    text, gone = "\n".join(said), lost(session)
    runtimes, before = session.canonical_state.npc_runtime if session.canonical_state else {}, session.auto_table.along if session.auto_table else []
    held = bool(_HELD.search(text + "".join(event.text for event in session.timeline[-12:])))

    def comes(npc: ScenarioNPC) -> bool:
        one, word = runtimes.get(npc.npc_id), called_by(npc, text)
        if not one or not (one.present_in_scene and one.known_to_investigators and one.active_scene_id == session.current_scene.scene_id) or npc.name in gone:
            return False
        if word and sent_away(text, word):
            return False
        return npc.npc_id in before or bool(word) and asked_along(text, word) and (held or not _WONT_COME.search(one.stance))
    return [npc.npc_id for npc in session.scenario.npcs if comes(npc)][:8]


def out_of_reach(session: SessionState, text: str, goes_to: str = "") -> str:
    """“I leaf through the papers in the office”, said in the shed."""
    place = far_away(text, session.current_scene.title, [scene.title for scene in session.scenario.scenes])
    place = place or lies_elsewhere(session, text)
    return f"{place}不在这里，那边的东西眼下看不到也碰不到：讲他得先过去，别讲成他已经在那边了。" if place and place != goes_to else ""


_FIXED = re.compile("[墙灶碗桌柱桩门窗床井柜炉碑牌痕印]|地板|台阶|尸体")
_HANDS_ON = "[看照摸翻数指闻掀敲量刮擦撬拆](?:了|着|开|过|一下)?[^，。：问]{0,10}?"


def lies_elsewhere(session: SessionState, text: str) -> str:
    """“I count the marks on the kitchen wall”, and he is in the shop: the place where they are."""
    here, deed = next((scene for scene in session.scenario.scenes if scene.scene_id == session.current_scene.scene_id), None), re.sub("[“「][^”」]*[”」]?", "", text)
    if here is None or heads_for(session, text, {scene.title: scene for scene in auto_table.exits(session)}):
        return ""
    around = f"{here.title}{here.summary}{''.join(here.keeper_notes)}{''.join(clue.title + clue.text for clue in session.scenario.clues if clue.clue_id in here.linked_clue_ids)}"
    for scene in session.scenario.scenes:
        for clue in (clue for clue in session.scenario.clues if scene.scene_id != here.scene_id and clue.clue_id in scene.linked_clue_ids and clue.clue_id not in here.linked_clue_ids):
            if _FIXED.search(clue.title) and auto_table.been_in(session, scene) and any(
                    _FIXED.search(pair) and re.search(_HANDS_ON + re.escape(pair), deed) for pair in runs(clue.title, size=2) if pair not in around):
                return scene.title
    here_too = {npc.npc_id for npc in voices_here(session, session.participants[0].actor_id)}
    for npc in (npc for npc in session.scenario.npcs if npc.npc_id not in here_too and "一直跟着" not in (npc.role or "")):
        # The gong is in the hands of a man who stands on the shore.
        if (place := whereabouts(session, npc)) and any(thing[-2:] not in around and re.search(f"(?:{_HANDS_ON}|[握端抢抓接举提抱][住过起]?[^，。：问]{{0,8}}?){re.escape(thing[-2:])}", deed) for thing in things_in(npc.role or "")):
            return place
    return ""


def not_here(session: SessionState, text: str) -> tuple[ScenarioNPC, str] | None:
    """“I ask the constable”, and the constable is down at the harbour. Nobody else plays him meanwhile."""
    here = {npc.npc_id for npc in voices_here(session, session.participants[0].actor_id)}
    told = _unquoted(text)
    if (to := turned_to(text, all_names(session))) and any(npc.npc_id in here and called_by(npc, to) for npc in session.scenario.npcs):
        return None

    def sought(npc: ScenarioNPC) -> str:
        word = re.escape(called_by(npc, told))
        return word if word and re.search(f"(?:问|找|给|跟|和|向|对|劝|骗|诈|求|喊|威胁|拦住|抓住|揪住|叫[住上]?|喊上|带[上着]|拉[上着住]|约上?|走到|走向|凑[到近]|靠近|看着|盯着|拍拍|(?<=^我)看|挡在|抓起|拽[住过着起]?|揪[住着]?|扯[住过着]|按[住倒着]?|拖[住过着]?|抱[起住着]|扶[起住着]|砸|打|踢|砍|割|捅|剁|劈|刺|扎|捶|踹|掐|勒|绑|捆|推[开倒]?)(?:了|着|一下)?{word}(?!神?像|雕|画|照|的(?:照片|画像|尸|房|家|书|桌))|(?:剁|砍|割|劈|打|砸|扯)(?:下|断|掉|烂|碎|开)了?{word}的?[^，。]{{0,3}}(?:手|脚|头|腿|胳膊|脖|指|耳|舌|眼|脸|肚)|^{word}(?:小姐|先生|太太|夫人|女士|医生|警官|老板|老师|教授|神父)?[，,：:]", told) else ""
    wanted = [(npc, word) for npc in session.scenario.npcs if (word := sought(npc))]
    return None if not wanted or any(npc.npc_id in here for npc, _ in wanted) else wanted[0]


def missing_here(session: SessionState, text: str, goes_to: str = "") -> tuple[str, str]:
    """What the one they turn to is called, and where he is, unless that is where they are going."""
    gone = not_here(session, text)
    where = where_to_find(session, *gone) if gone else ""
    runtime = session.canonical_state.npc_runtime.get(gone[0].npc_id) if gone and session.canonical_state else None
    if goes_to and runtime and any(scene.title == goes_to and scene.scene_id == runtime.active_scene_id for scene in session.scenario.scenes):
        return "", ""
    there = next((f"{scene.title}{scene.summary}" for scene in session.scenario.scenes if scene.title == goes_to), "") if goes_to else ""
    return (gone[1], where) if gone and not (there and (where.endswith(f"在{goes_to}") or first_name(gone[0].name) in there)) else ("", "")


def within(text: str, ways: Mapping[str, ScenarioScene], *, here: str) -> str:
    """“I go and ask around in a bar”: there is a street with bars in it."""
    wanted = {word for part in _bound_for([text]) for word in _ANYBODY_FINDS.findall(part) if word not in here}
    there = [title for title, scene in ways.items() if any(word in scene.summary for word in wanted)]
    return there[0] if len(there) == 1 else ""


def to_find(session: SessionState, text: str, ways: Iterable[str]) -> str:
    """“I go and see the old fortune-teller” is a walk to wherever they know her to be."""
    told = _from_here_on(_unquoted(text))
    there = {place for npc in session.scenario.npcs if (word := re.escape(called_by(npc, told))) and re.search(f"去(?:找|见|问问?|拜访|看看?|请)(?:一?下)?{word}(?!的)", told)
             and (place := whereabouts(session, npc)) in ways}
    return there.pop() if len(there) == 1 else ""


def heads_for(session: SessionState, text: str, ways: Mapping[str, ScenarioScene]) -> str:
    """Where somebody is off to, however they put it: the place, what they mean to do there, what they need, or whom."""
    here = f"{session.current_scene.title}{session.current_scene.summary}"
    return (where_to([text], ways) or works_on(text, ways) or to_bed(text, ways) or shop_for(text, ways, here=session.current_scene.summary)
            or within(text, ways, here=here) or to_find(session, text, ways))


def already_here(text: str, here: str, ways: Iterable[str]) -> bool:
    """“Come along to the hotel!”, said in the lobby of the hotel."""
    return not where_to([text], ways) and any(re.split("去|到|回", part)[-1][:2] in here for part in _bound_for([text]))


def no_way_yet(stays: str, told: str) -> str:
    """They asked for a place nobody has found. If the telling does not say so, the table does."""
    place = re.match("有人想去(.+?)，可是", stays)
    return f"去{place[1]}的路，眼下还没有着落。" if place and place[1] not in told and place[1][-2:] not in told else ""


def meets_them(session: SessionState, text: str, goes_to: str) -> str:
    """“She is not in the shop”, and there she stands when everybody walks in."""
    there = next((scene.scene_id for scene in session.scenario.scenes if scene.title == goes_to), "")
    runtimes = session.canonical_state.npc_runtime if session.canonical_state else {}
    who = [word for npc in session.scenario.npcs if (one := runtimes.get(npc.npc_id)) and one.active_scene_id == there and there for word in names_for(session, npc.name)]
    return mended(part for part in sentences(text) if not (who and re.search(f"(?:{'|'.join(map(re.escape, who))})[^，。“”]{{0,6}}不在|(?:没有?|不见)[^，。“”]{{0,4}}(?:{'|'.join(map(re.escape, who))})", _unquoted(part)))) if who else text


def standing_by(session: SessionState, actor_id: str) -> list[str]:
    """Who else of the players is in the same place."""
    here = investigator_scene(session, actor_id).scene_id
    return [person.actor_id for person in session.participants if person.actor_id != actor_id and investigator_scene(session, person.actor_id).scene_id == here]


def nobody_is_missing(session: SessionState, text: str) -> str:
    """“He is not here, he will be at the harbour”, of a player who stands next to them."""
    here = [person.display_name for person in session.participants if len(standing_by(session, person.actor_id)) == len(session.participants) - 1]
    who = "|".join(map(re.escape, here))
    return mended(part for part in sentences(text) if not re.search(f"(?:{who})(?:不在(?![乎意])|多半在|(?:就|正|还)?在里[头面](?:，|。|$))", part)) if here and re.search(who, text) else text


def without_old_wounds(session: SessionState, text: str) -> str:
    """“The wound in his shoulder is bleeding in the rain”, and nobody has laid a hand on him all evening."""
    whole_skins = "|".join(re.escape(person.display_name) for person in session.participants
                           if (one := session.character_states.get(person.actor_id)) and one.current_hit_points >= person.character.max_hit_points)
    return mended(part for part in sentences(text) if not re.search(f"(?:{whole_skins})(?:身上|头上|脸上|手上|肩膀上|胳膊上|腿上|背上|腰上|[^，。“”]{{0,3}})的?(?:旧)?伤口", part)) if whole_skins and "伤口" in text else text


def stays_put(session: SessionState, text: str) -> str:
    """“He hurries off to the shop”, when nobody has gone anywhere: the next round begins right here."""
    here = session.current_scene
    others = {word for scene in session.scenario.scenes if scene.scene_id != here.scene_id for word in (scene.title, *_ANYBODY_FINDS.findall(scene.title))
              if word not in f"{here.title}{here.summary}"}
    others |= {word for word in _ANYBODY_FINDS.pattern.split("|") if word not in f"{here.title}{here.summary}"}
    leaves = re.compile(f"(?:离开|走出)了?(?:这里|这儿|{re.escape(here.title)}|{re.escape(here.title[-2:])})")
    arrives = re.compile(f"(?:走到|来到|到了|转身去|赶到|走进|回到|跑到|赶往|前往|去了|[跟随]着[^，。“”]{{1,6}}[来去到]|[往朝向])[^，。“”]{{0,6}}(?:{'|'.join(map(re.escape, others))})")
    return mended(part for part in sentences(text) if not ((found := arrives.search(open_part := _unquoted(part)) or leaves.search(open_part))
                  and not re.search("想|要|打算|准备|提议|商量|[没不别]|等|再|能", re.split("[，。]", open_part[:found.start()])[-1])))


def not_so(denied: Iterable[str], text: str) -> str:
    """Somebody has just been told that they have no such spell. Then nobody sees the book float down to them either."""
    denied = list(denied)
    claimed = runs(*denied, size=3)
    armed = any("枪" in one for one in denied)
    return mended(part for part in sentences(text) if not (runs(part, size=3) & claimed or armed and re.search("枪声|开枪|枪口|子弹", part))) if denied else text


def has_to_do_with(clue: ScenarioClue, npc: ScenarioNPC, called: str) -> bool:
    return any(word in text for word in (first_name(npc.name), called) for text in (clue.text, *clue.alternate_paths))


def asked_for(said: Iterable[str], waiting: Iterable[ScenarioNPC]) -> str:
    """Somebody the players speak to who is about, and has not been introduced yet."""
    waiting = list(waiting)
    return next((npc.name for text in said for npc in waiting if called_by(npc, addressed(text))
                 or (word := re.escape(called_by(npc, text))) and re.search(f"(?:问|找|喊|叫|跟|对|向|给|骗|诈|唬|吓唬?|威胁|劝|求)(?:了|着)?{word}|^{word}[，,：:]", text)), "")


def whereabouts(session: SessionState, npc: ScenarioNPC) -> str:
    runtime = session.canonical_state.npc_runtime.get(npc.npc_id) if session.canonical_state else None
    return next((scene.title for scene in auto_table.exits(session) if runtime and runtime.present_in_scene and scene.scene_id == runtime.active_scene_id), "")


def where_to_find(session: SessionState, npc: ScenarioNPC, called: str) -> str:
    """What can be said about it: nobody knows more than the way to an open place."""
    place = whereabouts(session, npc)
    return f"{called}不在这里" + (f"，多半在{place}" if place else "")


def works_on(text: str, ways: Iterable[str]) -> str:
    """“I light the lighthouse”, said on the beach: first somebody has to walk there."""
    told = _from_here_on(_unquoted(text))
    does = "点[亮燃着]|打开|关[上掉]|修[好理]?|拆|砸|烧|炸|搜|翻|检查|锁"
    return next((way for way in ways if re.search(f"(?:把|将){re.escape(way)}[^，。]{{0,4}}(?:{does}|点|关)|(?:{does})(?:一?下|一遍|掉)?{re.escape(way)}", told)), "")


ON_THE_WAY = "这一轮只写动身。要在{}动手的事，到了那里再做，别写已经做成了。"


def what_fits(session: SessionState, source: AuthoritativeAction, choices: Mapping[str, str], roll: str) -> str:
    """Nobody is tied to a chair without a struggle, and a door is smashed with one's arms, not with one's quick feet."""
    if not choices:
        return roll
    fitting = [label for key in suggested_checks(source.text, scores(session, source.actor_id)) for label, one in choices.items() if one == key]
    if roll == NO_ROLL and leans_on_somebody(source.text) and (listener(session, source.text) or asked_for([source.text], auto_table.may_enter(session))):
        return next((label for label in [*fitting, *choices] if choices[label] in _PERSUADES), roll)
    if fitting and (roll == NO_ROLL and lays_hands_on(source.text) or roll != NO_ROLL and roll not in fitting and choices[roll].startswith("attribute:") and choices[roll] != "attribute:luck"):
        return fitting[0]
    if choices.get(roll) == "skill:急救" and not _DOCTORS.search(source.text):
        return fitting[0] if fitting else NO_ROLL  # To hack at somebody's hand with a knife is no first aid.
    return roll


_DOCTORS = re.compile("包扎|止血|急救|救[他她它活人醒]|抢救|伤口|伤势|听诊|脉搏|把脉|心跳|呼吸|瞳孔|缝[合上]|绷带|消毒|体温|尸|死因|昏|晕|症|药|[烧烫冻]伤|吐")


def only_looks(label: str) -> bool:
    return any(label == _ATTRIBUTES.get(name, name) for name in (key.partition(":")[2] for key in _SEARCHING))


def is_search(offered: Offers, name: str, roll: str) -> bool:
    return offered.rolls[name].get(roll) in _SEARCHING


_ONLY_TALK = re.compile("[吗？?]|如果|要是|要不要|能不能|可不可以|商量|建议|提议|打听|怎么|试|别|不(?!动|省)|没|等.{0,6}再")


def may_be_settled(session: SessionState, sources: Iterable[AuthoritativeAction], refused: Iterable[str] = ()) -> dict[str, str]:
    """What could be settled by these deeds, here and now."""
    refused = set(refused)
    return {beat.title: beat.beat_id for beat in auto_table.decisions_here(session, "".join(source.text for source in sources)) if beat.beat_id not in refused and not far_from_him(session, beat)}


def has_to_be_won(note: str) -> str:
    """“He has it under his arm, get it off him first: 格斗 or 妙手”: that sentence of the module, or nothing."""
    note = note.split("做成以后")[0]
    return next((part for part in re.split("[。！？\n]", note) if re.search("格斗|妙手|力量|敏捷", part) and re.search("抢|夺|弄到手|拿到手|夹|攥|不放|拦", note)), "")


def far_from_him(session: SessionState, beat: ScenarioBeat) -> bool:
    """Nobody smashes the bell in the office while an old man has it under his arm down in the yard. Once one of the players has it, he may be wherever he likes."""
    note = beat.keeper_outcome.keeper_note if beat.keeper_outcome else ""
    if not has_to_be_won(note):
        return False
    here = {npc.npc_id for npc in voices_here(session, str(session.participants[0].actor_id))}
    holders = [npc for npc in session.scenario.npcs if any(name in has_to_be_won(note) for name in names_for(session, npc.name))]
    return bool(holders) and not any(npc.npc_id in here for npc in holders) and not any(is_about(beat.title, one.thing) and not one.gone for one in kept(session))


def undone_by(session: SessionState, text: str, decisions: Mapping[str, str]) -> str:
    """The big thing that has happened because this deed has made an end of something."""
    notes = {beat.beat_id: beat.keeper_outcome.keeper_note for beat in session.scenario.beats if beat.keeper_outcome}
    return next((title for title, beat_id in decisions.items() if undoes(text, title, notes.get(beat_id, ""), names(session).values())), "")


def made_an_end(session: SessionState, text: str, decision: str) -> bool:
    return bool(decision) and bool(undone_by(session, text, {beat.title: beat.beat_id for beat in session.scenario.beats if beat.title == decision}))


def falls_short(session: SessionState, decision: str, deeds: Iterable[str]) -> bool:
    """“Only to cut the wire does not count”, says the module, and to cut the wire is all anybody has done."""
    note = next((beat.keeper_outcome.keeper_note for beat in session.scenario.beats if beat.title == decision and beat.keeper_outcome), "")
    short = "".join(part for part in re.split("[。！？\n]", note) if re.search("不算|不是", part))
    told = _unquoted("，".join(deeds))
    done = [clause[-2:] for part in re.split("[，。；！？\n]", told) if len(clause := re.sub("(?:下来|起来|[了掉吧着])+$", "", part.strip())) > 2]
    return bool(short) and any(each in short and each not in decision for each in done) and not re.search(re.escape(decision[-1]) + "(?![的上旁边])", told)


def settles_it(text: str, titles: Iterable[str]) -> str:
    """“I cut the old tank open and bring him out” is the very thing the ending hangs on, also when the model has not noticed."""
    done = "，".join(part for part in re.split("[，。！；\n“”]", text) if not _ONLY_TALK.search(part))
    # “I hold his hand and make him strike the bell” has most of the words of “cutting off his hand to strike the bell”, and no knife in it.
    common = {title: len(runs(title, size=2) & runs(done, size=2)) for title in titles if brings_about(done, title)}
    best = max(common, key=lambda title: common[title], default="")
    return best if best and common[best] >= max(3, .5 * len(runs(best, size=2))) else ""


def talks_into_it(session: SessionState, text: str, decisions: Mapping[str, str]) -> str:
    """“Ring it three times, and let him go”, said to the man who has to do it, is how the module wants it settled."""
    said = runs("，".join(part for part in re.split("[，。！；\n“”]", text) if not _ONLY_TALK.search(part)), size=2)
    to = talks_to(session, text)
    for title, beat_id in decisions.items():
        note = next((beat.keeper_outcome.keeper_note for beat in session.scenario.beats if beat.beat_id == beat_id and beat.keeper_outcome), "")
        if to and re.match("劝|说服|[请求让叫]", title) and re.search("|".join(map(re.escape, (first_name(to), *other_names(to)))), by_their_names(session, title)) and len(said & runs(note, title, size=2)) >= 6:
            return title
    return ""


_LOOKS_ABOUT = re.compile("从头到尾|四处|到处|四周|周围|里里外外|上上下下|不对劲|搜|翻找|有没有|留意|环顾|打量|角落|东西|每一|整个|屋里|房间|检查|找找|看看|看一遍|找线索")


def could_turn_up(text: str, clue: ScenarioClue) -> bool:
    """A good roll turns up something. But nobody hears through a door what the ledger says, or sees in a pile of receipts what hangs on the hook."""
    told, ways = _unquoted(text), "，".join(clue.alternate_paths)
    if re.search("听", told) and not re.search("[看翻查搜找照摸]", told):
        return bool(re.search("听|声|说|喊|响|叫|问", ways + clue.text))
    return bool(_LOOKS_ABOUT.search(told) or any(not set(pair) & set("的了着是在有我你他她它这那一不里上下") for pair in runs(told, size=2) & runs(clue.title, ways, clue.text, size=2)))


def what_it_was(session: SessionState, text: str, picked: str, offered: Offers) -> str:
    """He pulls the booklet out of the drawer, and the model hands him what lies at the bottom of the rice bin: then it is the clue this booklet leads to, or nothing new."""
    told = {pair for pair in runs(_unquoted(text), size=2) if not set(pair) & set("的了着是在有我你他她它这那一不里上下把")}

    def fits(clue: ScenarioClue) -> int:
        return max((len(told & runs(way, size=2)) for way in (clue.title, *clue.alternate_paths)), default=0)
    mine = fits(offered.clues[picked])
    better = max((clue for clue in session.scenario.clues if clue.title != picked), key=fits, default=None)
    if better is None or fits(better) < max(4, 3 * mine):
        return picked
    return better.title if better.title in offered.clues else ""


def nearest(offered: Offers, titles: Iterable[str], said: str) -> str:
    """The clue that has most in common with what somebody is doing."""
    told = runs(said, size=2)
    return max(titles, key=lambda title: len(told & runs(title, offered.clues[title].text, *offered.clues[title].alternate_paths, size=2)), default="")


def guess_ruling(session: SessionState, sources: Sequence[AuthoritativeAction], offered: Offers) -> Ruling:
    """A plain, fair ruling when the model has none to give: the words decide."""
    called, free = names(session), list(offered.clues)
    rulings: dict[str, ActionRuling] = {}
    for source in sources:
        name = called[source.actor_id]
        finds = nearest(offered, free, source.text)
        if finds:
            free.remove(finds)
        fitting = suggested_checks(source.text, scores(session, source.actor_id))
        labels = {key: label for label, key in offered.rolls[name].items()}
        rulings[name] = ActionRuling(finds=finds, roll=next((labels[key] for key in fitting if key in labels), NO_ROLL))
    said = plain_text("".join(source.text for source in sources))
    return Ruling(
        rulings=rulings,
        goes_to=next((title for title in offered.ways if plain_text(title) in said), ""),
        decision=next((title for title in offered.decisions if len(runs(title, size=2) & runs(said, size=2)) >= 3), ""),
    )


def said_once(said: Mapping[str, str]) -> dict[str, str]:
    """Two players ask the same man, and he says the same sentence to both of them. The second time it is enough to say so."""
    told, heard = dict[str, str](), list[set[str]]()
    for name, text in said.items():
        quotes = {part: [runs(one, size=2) for one in _QUOTED.findall(part)] for part in sentences(text)}
        kept = [part for part, theirs in quotes.items() if not theirs or not all(any(len(one & old) >= .8 * len(one) for old in heard) for one in theirs)]
        told[name] = text if len(kept) == len(quotes) else mended(kept) or f"{name}问到的也是这一句。"
        heard += [one for theirs in quotes.values() for one in theirs]
    return told


def plain_result(one: Told, turn: int = 0, *, goes_to: str = "", hears: str = "", gone: str = "", stays: str = "", says: Sequence[str] = (), knows: Mapping[str, str] = MappingProxyType({})) -> str:
    if one.blow:
        return one.blow.told()
    if one.learns:
        return f"{one.name}找到了要紧的东西：{one.learns}"
    if gone:
        return f"{one.name}四下看了看，{gone}。"
    if one.roll and lays_hands_on(one.action.text):
        return f"{one.name}这一下没有得手。" if one.missed else f"{one.name}得手了，对方一时动弹不得。"
    if hears and not lays_hands_on(one.action.text) and speaks_up(one.action.text):
        return straight(hears, says, turn, asked=one.action.text, refuses=one.missed, warmer=bool(one.roll), knows=knows)
    if one.roll and not one.missed:
        return f"{one.name}做得很利落，不过这里没有带出新的东西。"
    if goes_to and not one.roll:
        return f"{one.name}{'' if where_to([one.action.text], [goes_to]) else '放下手上的事，也'}动身往{goes_to}去。"
    if stays.startswith(NIGHT[:6]) and wants_a_bed(one.action.text):
        return f"{one.name}回去睡了一觉，第二天一早又到了这里。"
    if stays.startswith("有人想") and (place := next((words for words in _place_words([one.action.text]) if _A_PLACE.match(words)), "")):
        return f"{one.name}想去{place}，这一会儿还走不成。"
    if not hears and not goes_to and re.search("(?:去|要|想|先)找(?!找|一找|出|到|线索)|^(?:我)?找(?:人|个人)", one.action.text):
        return f"{one.name}四下找了找，没见着要找的人。"
    if re.search("揣|顺走|拿走|塞进|装进|偷|搜刮|值钱", one.action.text) and not hears:
        return f"{one.name}找了一圈，没有什么值得带走的。"
    return f"{one.name}忙了好一阵，没有查出什么新的来。" if one.missed else f"{one.name}{NO_CHANGE[turn % len(NO_CHANGE)]}"


def seen_once(told: Mapping[str, str]) -> dict[str, str]:
    """All three have pushed the pen through the window. It comes back once, not three times over."""
    shown: set[str] = set()
    found: dict[str, str] = {}
    for name, text in told.items():
        parts = sentences(text)
        new = [part for part in parts if len(seen := runs(part.replace(name, ""), size=3)) < 6 or len(seen & shown) < .7 * len(seen)]
        found[name] = text if len(new) == len(parts) else mended(new) or f"{name}也搭了把手。"
        shown |= runs(text, size=3)
    return found


def fresh(text: str, *, does: str, before: Iterable[str] = (), learns: str = "", theirs: Iterable[str] = ()) -> str:
    """Leave out sentences that only give the players their own words back, or say once more what was said a moment ago.

    ``theirs``: what the players have said lately. Nobody needs to hear it again in quotation marks."""
    before = list(before)
    mouths = runs(does, *theirs, size=3)
    own, told, clue = runs(does.replace("自己", "我"), size=3), runs(*before, size=3), runs(learns, size=3)
    spoken = {plain_text(said) for said in _QUOTED.findall("\n".join(before))}

    def nothing_new(part: str) -> bool:
        words = runs(part, size=3)
        if any(plain_text(said) in spoken for said in _QUOTED.findall(part)) or len(words & clue) < .4 * max(len(words), 1) and any(said_before(said, spoken) for said in _QUOTED.findall(part)):
            return True  # The same answer, whatever face goes with it this time.
        if any(len(echo := runs(said, size=3)) >= 3 and len(echo & mouths) >= .6 * len(echo) for said in re.findall("[“「]([^“”「」]{5,})[”」]", part)):
            return True
        if re.search("[？?]$", part) and "“" not in part and len(words) >= 3 and len(words & own) >= .4 * len(words):
            return True  # “林舟分头行动？” answers nobody.
        if len(words) < 4 or len(words & clue) >= .4 * len(words):
            return False
        return len(words & own) >= .7 * len(words) or len(in_their_words := runs(part.replace("自己", "我"), size=3)) >= 8 and len(in_their_words & own) >= .7 * len(in_their_words) or len(words & told) >= (.6 if len(words) >= 12 else .8) * len(words)

    return re.sub(r"\n{2,}", "\n", "".join(part for part in sentences(text) if not nothing_new(part))).strip()


_ON_THE_MOVE = re.compile("赶来|走[来过进]|过来|跟[来着过了]|经过|路过|追[来出上]|出现|回来|不在|远处|那边|等着|昨|今早|早上|从前|当年|以前")


def only_who_is_here(session: SessionState, text: str, *, allowed: Iterable[str], goes_to: str = "", comes: str = "", deeds: Iterable[str] = ()) -> str:
    """The clerk goes on counting while they stand on the quay, a street away: that sentence goes. Nobody dies for the drama of it either."""
    runtimes, here = session.canonical_state.npc_runtime if session.canonical_state else {}, session.current_scene.scene_id
    along = session.auto_table.along if session.auto_table else []
    there = {scene.scene_id for scene in session.scenario.scenes if goes_to and scene.title == goes_to} | {here}
    away = [npc for npc in session.scenario.npcs if (one := runtimes.get(npc.npc_id)) and one.active_scene_id and one.active_scene_id not in there and npc.npc_id not in along and npc.name != comes]
    begins = [re.escape(called) for npc in away for called in names_for(session, npc.name)]
    if begins:
        text = mended(part for part in sentences(text) if not (re.match(f"\\s*(?:{'|'.join(begins)})(?![的家那和跟与])", part) or re.search(f"被(?:{'|'.join(begins)})(?![的家那])", _unquoted(part))) or _ON_THE_MOVE.search(_unquoted(part)))
    return alive(session, text, allowed=allowed, deeds=deeds)


def alive(session: SessionState, text: str, *, allowed: Iterable[str], deeds: Iterable[str] = ()) -> str:
    """Nobody drops dead because a small model wanted some drama: who dies, and when, is up to the module, the dice and the players.

    ``deeds``: what the players have just done and brought off. If that was a knife in somebody's belly, he may die of it."""
    people = {npc.name: names_for(session, npc.name) for npc in session.scenario.npcs}
    given, done = ([one for line in lines for one in sentences(line) if _DIES.search(one) or _HARMS.search(one) or lays_hands_on(one)] for lines in (list(allowed), list(deeds)))
    # “我一刀捅进他肚子里。” Whoever that was, somebody is bleeding.
    somebody = any(_AT_HIM.search(one) and not any(called in one for known in people.values() for called in known) for one in done)

    def dies(part: str) -> bool:
        return bool(_DIES.search(part)) and not somebody and any(
            called in part and not any(called in one for one in [*given, *done]) for known in people.values() for called in known)

    return mended([part for part in sentences(text) if not dies(part)]) if _DIES.search(text) else text


def nothing_handed_over(text: str, *, has: str) -> str:
    """A key the module knows nothing of opens nothing, and the players spend the evening looking for its door."""
    return mended(without_gifts(part, has=has) for part in sentences(text))


def lost(session: SessionState) -> dict[str, str]:
    """Who has died in front of the players, and how it was told. Without this, they sit in their corner again two rounds later."""
    told = [_unquoted(part) for event in session.timeline if event.actor_type == ActorType.KEEPER for part in sentences(event.text)]
    found: dict[str, str] = {}
    for npc in session.scenario.npcs:
        dies = re.compile(rf"(?:{'|'.join(map(re.escape, names_for(session, npc.name)))})(?!{_SOMEBODY_ELSE})[^，。！？说问讲指看告像似没未]{{0,24}}"
                          rf"(?:，(?:[^，。！？]{{0,16}}，)?(?:整个人|整个?身体|身子|随即|接着|当场|他|她)[^，。！？说问讲像似没未]{{0,12}})?(?:{_DIES.pattern})")
        if how := next((part for part in told if dies.search(part)), ""):
            found[npc.name] = cut(how.strip(), 80)
    return found


def known_facts(session: SessionState) -> list[str]:
    """Everything the module itself says about its people, for the Keeper's eyes."""
    return [*(note for npc in session.scenario.npcs for note in (npc.role or "", *npc.keeper_notes)),
            *(note for scene in session.scenario.scenes for note in (scene.summary, *scene.keeper_notes)),
            *(clue.text for clue in session.scenario.clues), *(beat.title for beat in session.scenario.beats)]


def names_for(session: SessionState, name: str) -> tuple[str, ...]:
    """What this one is called, and nobody else in the module."""
    return goes_by(name, [npc.name for npc in session.scenario.npcs])


def all_names(session: SessionState) -> list[str]:
    """Everybody in the module, by every name they go by."""
    return list(dict.fromkeys(word for npc in session.scenario.npcs for word in (npc.name, first_name(npc.name), *other_names(npc.name))))


def nobody_speaks_for(players: Iterable[str], others: Iterable[str], text: str) -> str:
    """The same for everybody else at the table, and for what is told to all of them."""
    others = list(others)
    for name in players:
        if text and name in text:
            text = "\n".join(filter(None, (in_nobodys_mouth(others, line, name, learns="") for line in text.split("\n"))))
    return text


def in_nobodys_mouth(others: Iterable[str], text: str, name: str, *, learns: str) -> str:
    """Whoever runs the game does not speak for the players. What one of them has just found out is told, not recited by them.

    ``others``: everybody in the story who may open their mouth."""
    people = "|".join(map(re.escape, {called for other in others for called in (other, first_name(other))} | {"对方"}))
    name = next((one for one in (name, first_name(name)) if one in text), name)
    speaks = re.compile(rf"^({re.escape(name)}(?![^“”]*(?:(?<![跟对向朝冲和与])(?:{people})|他|她|人|[个的]声音|传来|写|刻|(?<![脚手指])印)[^“”]*“)[^“”。！？]{{0,70}}?)([^“”。！？，]{{0,24}})[：:，]“(.+)”。?$")
    goes_on = re.compile("^([他她])([^“”。！？]{0,40})[：:，]“(.+)”。?$")  # “林舟凑近照片。她指着照片道：“……””
    kept: list[str] = []
    for part in sentences(text):
        so_far = "".join(kept)
        said = speaks.match(part.strip()) or (goes_on.match(part.strip()) if name in so_far and not re.search(people, so_far) else None)
        if not said:
            kept.append(part)
        elif learns and runs(said[3], size=3) & runs(learns, size=3):
            kept.append(f"{name}弄明白了一件事：{said[3]}")
        elif len(before := said[1].rstrip("，")) >= len(name) + 6:  # What they did may stay, what they say about it is theirs.
            kept.append(f"{before}。")
    return "".join(kept).strip()


_QUOTED = re.compile("[“「]([^“”「」]{8,})[”」]")  # What the model is shown has the other kind of marks.
_DECIDED = re.compile("(?:你们|众人|大家|一行人|[两二三四五六几]人|调查员们?)(?:[^，。！？]{0,6}|[^。！？“”]{1,24}，(?:也|都|便|就)?)(?:决定|打算|准备(?!好))")


def _unquoted(text: str) -> str:
    return re.sub("“[^”]*”?", "“”", text)


_DICE_TALK = re.compile(
    "(?:因为?|由于|凭借?|靠着)?(?:这次)?(?:(?:潜行|侦查|聆听|心理学|话术|说服|取悦|恐吓|图书馆使用|锁匠|急救|医学|神秘学|攀爬|跳跃|投掷|闪避|幸运|察觉|隐匿|巧手|洞悉|欺瞒|威吓)(?:技能)?(?:检定)?"
    "|(?:力量|敏捷|体质|意志|智力|教育|感知|魅力|调查|运动|历史|自然)检定)(?:的)?(?:大|困难|极难)?(?:失败|成功|不佳|没过|通过)(?:了|后)?[，,]?")


_SAYS_WITHOUT_MARKS = re.compile("(?:说|问|念|喊|道|讲|答|一句|叹气|脑袋)：(?![“「])[^“”]*我(?!们)")


def told_by_keeper(text: str, name: str, cast: Iterable[str] = ()) -> str:
    """No “林舟：” in front as if it were a play, and no “I” from somebody who is not in the story. ``cast``: some are called 久我, and keep their names."""
    held = {word: f"\ue000{at}\ue001" for at, word in enumerate(sorted({part for one in cast if "我" in one for part in (one, one[:one.index("我") + 1]) if len(part) > 1}, key=len, reverse=True))}
    for word, mark in held.items():
        text = text.replace(word, mark)
    text = re.sub(rf"(?m)^{re.escape(name)}[：:](?!“)", "", text)

    told, quoted, said = re.split("((?:说|问|念|喊|道|讲|答|一句|叹气|脑袋)：(?![“「]))", text, maxsplit=1) if _SAYS_WITHOUT_MARKS.search(text) else (text, "", "")

    def third(part: str) -> str:
        pieces = re.split("(“[^”]*”?)", part)
        for index in range(0, len(pieces), 2):
            pieces[index] = _DICE_TALK.sub("", pieces[index])  # Somebody steps on a twig. Nobody in the story fails a Stealth roll.
            pieces[index] = re.sub("我(?!们)", "自己", re.sub("我(?!们)", name, pieces[index].replace("我们", "大家"), count=1))
        return "".join(pieces)
    text = f"{''.join(map(third, sentences(told)))}{quoted}{said}"  # “He says: I rang the gong” is his gong, quotation marks or not.
    for word, mark in held.items():
        text = text.replace(mark, word)
    return text


_REFUSES = re.compile("别(?:再|来|想)*(?:[跟向找从][我他她这][^，。]{0,3}?)?(?:问|打听|打探|烦|管|套)|无可奉告|(?:与|跟|和)你们?无关|不关你|没(?:有)?什么(?:好|可)说|滚|少管|不(?:能|方便|便|想)(?:多)?说")
_SAYS_NO_WORD = re.compile("没(?:有)?(?:再)?(?:说话|接话|回答|吭声|出声|开口|作声|应声)|一言不发|一声不吭|沉默")
_FAILS = re.compile("纹丝不动|(?:打|推|撞|砸|踹|撬|拉|搬|掰)不[开动]|没(?:能|有)?(?:打|推|撞|砸|踹|撬|拉|搬)(?:开|动)|(?:打|砸|踢|扑|抓|刺|砍|射)(?:了个)?空|没(?:能)?(?:成功|得手|打中|砸中|抓住|按住|绑住)|失了?手|白费|徒劳")


_ASKED = re.compile("问(?!题|号|候|心)|打听|请教|行不行|好不好|(?<!看看)能不能|[“「][^”」]*[？?][^”」]*[”」]|[？?]$")
_ANSWERS = re.compile("[“「]|[回应]答|答[道应]|回应|应声|告诉|说|开口|[摇点]了?[摇点]?头|耸|沉默|不语|没有?理|不理|不肯|不愿|拒绝|没有?人|无人|空无一|不在")


def left_unanswered(does: str, text: str, players: Iterable[str], *, hears: str = "") -> bool:
    """Somebody in the story was asked something, and all the table hears is how the light falls. Or somebody else answers."""
    asked = _ASKED.search(does)
    if text and hears and (asked or leans_on_somebody(does)) and not any(word in text for word in (first_name(hears), *_TRADES.findall(does))):
        return True
    return bool(text and asked and not _ANSWERS.search(text)) and not any(len(name) > 1 and name[:2] in does for name in players)


_STILL_NO = re.compile("(?:我|就是|偏|还是|一直)不(?:动|放|敲|喊|签|开|给|去|走)|(?:没|不)(?:肯|愿|答应|松手|松口|理|接话|答话|吭声|作声|动弹)|只字不|一言不发|摇了?摇?头|(?:攥|握|抓|护|抱)[得住紧]{1,2}[^，。]{0,8}(?:不放|更紧|紧了紧|不松)|又紧了紧|死死(?:护|攥|抓)")


def undone(text: str, decision: str) -> bool:
    """“He does not raise the gong”, when raising the gong is what has just been settled. Or he was to be talked round, and still shakes his head."""
    deed = runs(decision, size=2)
    if re.match("劝|说服|[请求让叫]", decision) and _STILL_NO.search(text):
        return True
    return bool(decision) and (any(found[1] in deed for found in re.finditer("(?:没有?|没能|不肯|不愿意?|拒绝|无法|不再?)(?:再|去|把)?([一-鿿]{2})", _unquoted(text)))
                               or any(_FAILS.search(part) and runs(part, size=2) & deed for part in sentences(_unquoted(text))))  # The handle will not budge, and the switch is off.


def first_he_needs(session: SessionState, title: str, actors: Iterable[str]) -> tuple[str, str]:
    """(what has to happen before the big thing, the sentence in a clue all of them know that does it)."""
    beat = next((beat for beat in session.scenario.beats if beat.keeper_outcome and beat.title == title.removesuffix("。")), None)
    if not beat or not (left := auto_table.still_to_do(session, beat)):
        return "", ""
    actors, wanted = list(actors), next(step.words for step in first_steps(beat.keeper_outcome.first_steps) if step.what == left[0])
    known = [clue for clue in session.scenario.clues if actors and all(is_clue_known_to_investigator(clue, actor_id=actor) for actor in actors)]
    return left[0], next((cut(part.strip(), 80) for clue in known for part in sentences(clue.text) if any(word in part for word in wanted)), "")


def taken_by_dice(session: SessionState, source: AuthoritativeAction, decision: str) -> tuple[str, str] | None:
    """The bell is under somebody's arm, and the module says what it takes to get it: whichever of those he is best at."""
    beat = next((beat for beat in session.scenario.beats if beat.keeper_outcome and beat.title == decision), None)
    if not beat or not made_an_end(session, source.text, decision):
        return None
    note, asked = beat.keeper_outcome.keeper_note.split("做成以后")[0], has_to_be_won(beat.keeper_outcome.keeper_note)
    if not asked or not any(name in note for npc in voices_here(session, str(source.actor_id)) for name in names_for(session, npc.name)):
        return None
    own, named = scores(session, source.actor_id), re.findall("格斗|妙手|力量|敏捷", asked)
    able = [(key, _ATTRIBUTES.get(name, name)) for key in own for name in (key.partition(":")[2],)]
    best = max(((own[key], label, key) for key, label in able if any(label.startswith("斗殴" if skill == "格斗" else skill) or label.startswith(skill) for skill in named)), default=None)
    return (best[1], best[2]) if best else None


NOT_YET = "“{}”这一轮没有做成，还差一步：{}。讲卡在哪里，让人看得出缺的是这一步；别写已经做成了。"
ONE_MORE_STEP = "还差一步：{}。"
JUST_DONE = "“{}”，这一轮做到了。写出那个人身上当场看得见的变化；别写他没反应、想不起来。"
AND_THEN = "接着会念给大家听：{}这几句别抢先讲，也别讲得和它对不上。"
_NOTHING_MOVED = re.compile("想不起来|又没了|记不[得起清]|没(?:有)?(?:反应|接话|理会|抬头|听见)|咽(?:了)?回去|答不上来|还是没(?:动|说|喊)|没说话|没出声")
_COMES = "[^，。；]{0,10}(?:[走跑爬冲][到进出过上下回来]|走了[来过进出]|[上下进出过回]来|赶来|赶到|出现|站在)"


def nothing_moved(text: str) -> bool:
    """“He says nothing and swallows it again”, and he has just been given the very thing he has waited for."""
    return bool(_NOTHING_MOVED.search(text))


def who_comes(session: SessionState, then: str) -> str:
    """“小满从楼上走下来”: from now on he is here, and not at home any more."""
    here = {npc.npc_id for npc in voices_here(session, str(session.participants[0].actor_id))}
    return next((npc.name for npc in session.scenario.npcs if npc.npc_id not in here and npc.name not in lost(session)
                 and any(re.search(re.escape(name) + _COMES, then) for name in names_for(session, npc.name))), "")


def before_its_time(text: str, seen: str, *, most: float = .5) -> str:
    """He is not ready to strike the bell, and the telling lets him strike it all the same. ``most``: how much of a sentence may be found in there."""
    his = runs(seen, size=3)
    return mended(part for part in sentences(text) if "还差一步" not in part and not (len(own := runs(part, size=3)) >= 4 and len(own & his) >= most * len(own)))


def without_undoing(text: str, decision: str) -> str:
    return mended(part for part in sentences(text) if not undone(part, decision)) if undone(text, decision) else text


def takes_it_back(one: Told, text: str) -> bool:
    """The dice said yes, and the telling says no: the door stays shut, or whoever was talked round still says “none of your business”."""
    talked = one.roll and not one.missed and re.search("话术|说服|取悦|恐吓|魅惑|心理学", str(one.roll.get("what")))
    if talked and "“" not in text and _SAYS_NO_WORD.search(text):
        return True
    return bool(one.roll and not one.missed and (_FAILS.search(_unquoted(text)) or talked and _REFUSES.search("".join(re.findall("“[^”]*”", text)))))


def turns_round(session: SessionState, deeds: Iterable[str], goes_to: str) -> str:
    """All of them have said that they go back to the office, and the next thing they see is the shed: then somebody has to say why."""
    ways = {scene.title: scene for scene in auto_table.exits(session)}
    meant = list(filter(None, (heads_for(session, text, ways) for text in deeds)))
    if not meant or goes_to in meant:
        return ""
    return f"{meant[0]}那边已经看过了，大家转去{goes_to}。" if auto_table.been_in(session, ways[meant[0]]) else f"走到半路，大家改了主意，先去{goes_to}。"


def on_the_way(text: str, goes_to: str, others: Iterable[str] = ()) -> str:
    """They are going there, and the next thing they see is the place. “He thinks better of it” cannot stand before that, and neither can any other place they walk to."""
    here = re.escape(goes_to)
    if elsewhere := "|".join(re.escape(title) for title in others if title not in goes_to and goes_to not in title):
        text = re.sub(f"“[^”]*”?|(?<=[往去朝到回了])(?:{elsewhere})", lambda found: found[0] if found[0][0] == "“" else goes_to, text)
    return mended(part for part in sentences(text) if not re.search(f"不(?:去|往|想去)[^，。]{{0,4}}{here}|(?:改变|打消)了?(?:主意|念头)|(?:决定|打算)(?:先|还是)?(?:留|待|[去往](?![^，。]{{0,4}}{here}))", _unquoted(part)))


def without_wishes(text: str) -> str:
    """“Somebody wants to go down there”: what the players want, they have just said themselves."""
    return mended(part for part in sentences(text) if not re.match("\\s*(?:有人|大家)(?:都|也|正)?(?:想|要|打算|提议|建议|准备)", part))


def nothing_settled(text: str) -> str:
    """Where everybody goes next, and what is worth a look, is for the players to say."""
    return mended(part for part in sentences(text) if not ((open_part := _unquoted(part)) and (_DECIDED.search(open_part) or re.search("线索|我(?!们)|有人提议|等人提议|没人动身", open_part))))


_BUSY = re.compile("(?:拍下|确认|伸手|蹲[下在到着]|退[到回]|仔细|检查|翻[开看到出了]|掀[开起]|走[到进近]|凑[近到上]|拿[起出着]|举[起着]|把(?!手[上是已])|将(?![军来近要])|侧[耳身]"
                   "|摸[了到出]|推开|拉开|打开|撬开|低头|抬头|转身|查看|盯着|环顾|对照|比对|顺着|绕[到过])(?![^，。]{0,6}[的声])")


def headless(text: str) -> str:
    """“说完就转身走了”, when what was said has been cut: nobody knows who has gone."""
    return re.sub("^(?:说完|说罢|话音|话没说完|说着)[^。！？“”]*[。！？]?\n?", "", text)


def by_name(text: str, name: str, *, hears: str = "", keep: str = "") -> str:
    """With several people at the table, “你” or “她” is nobody in particular, and neither is “蹲下查看地面”. ``hears``: whom they spoke to.
    ``keep``: the module's own words. The “he” in them is somebody else."""
    if len(keep) > 5 and text.startswith(keep[:6]):
        return text
    if re.match("[他她](?!们)", text) and (name in (first := (sentences(text) or [text])[0]) or re.match("[^。！？“”]*[：:，]“", text) or hears and keeps_quiet(first)):
        text = f"{hears or '对方'}{text[1:]}"  # “她避开江宁的目光”, “她支吾道：“……””, “她不肯多说”: that is not the one who asked.
    if hears and re.match("没再|没有再|也没再|只是|依旧|仍旧", text):
        text = f"{hears}{text}"  # What came before has been cut, and it was not the one who asked who “asked no more”.
    text = re.sub(r"^[你我他她](?!们)", name, text)
    text = re.sub("“[^”]*”?|你(?!们)", lambda found: name if found[0] == "你" else found[0], text)
    text = re.sub(rf"({re.escape(name)}[^。！？“”]{{1,16}}，){re.escape(name)}(?!的)", r"\1", text)
    text = re.sub(rf"^{re.escape(name)}(?=[^，。！？“”]{{0,4}}[看盯望瞪对向朝着][^，。！？“”]{{0,2}}{re.escape(name)})", hears or "对方", text)  # Nobody looks at himself.
    return f"{name}{text}" if _BUSY.match(text) else text


def to_all(text: str) -> str:
    return re.sub("“[^”]*”?|你(?!们)", lambda found: "你们" if found[0] == "你" else found[0], text)


def together(lines: Sequence[str], who: Iterable[str]) -> list[str]:
    """One line for everybody who got the same answer, instead of one each. Those who got nowhere come last."""
    called, shared = sorted(who, key=len, reverse=True), dict[str, list[str]]()
    for line in filter(None, lines):
        name = next((one for one in called if line.startswith(one)), "")
        shared.setdefault(line.removeprefix(name), []).append(name)
    return [f"{'、'.join(filter(None, dict.fromkeys(names)))}{rest}" for rest, names in sorted(shared.items(), key=lambda one: one[0] in NO_CHANGE)]


_KEPT_QUIET = re.compile("((?:并没有?|并未|没有?|不肯|不愿意?|拒绝|未曾?|绝口不)(?:再|当面|直接|主动)?(?:向|跟|对|和|与)?(?:你们?|大家|众人)?(?:告诉|告知|提起|提到|提及|提|说出|透露|说明|坦白|承认|交代)(?:过|给)?(?:你们?|大家|众人)?[，：]?)([^，。；！？“”「」]{6,})")
_WENT_UNSEEN = re.compile("((?:并没有?|并未|没有?|未能?|毫无)(?:注意到|留意到|发现|察觉到?|觉察到?|意识到|看出|看到|听出)|(?<=你)们?(?:还|并)?不知道)([^，。；！？“”「」]{6,})")
_STILL_OPEN = re.compile("什么|为何|为啥|怎么|怎样|如何|哪|谁|多少|几|是否|有没有|是不是|还是|任何|有人|别的|其他|其它|更多|异常|可疑|线索")
_GOING_ON = re.compile("[^的]{2,}?(?:藏着|躲着|埋着|站着|放着|压着|刻着|写着|跟着|盯着|关着|锁着|正在?|已经|早已|早就|其实|此刻|昨晚|曾经?|就是|是|被)[^的]{2,}")


def without_slips(text: str) -> str:
    """“He does not tell you that the king is locked in his room” has just told them. What was kept quiet stays quiet."""
    def kept(found: re.Match[str]) -> str:
        return found[0] if _STILL_OPEN.search(found[2]) or not _GOING_ON.fullmatch(found[2]) else "没有多说"

    def unseen(found: re.Match[str]) -> str:
        return found[0] if _STILL_OPEN.search(found[2]) or not _GOING_ON.fullmatch(found[2]) else "没有发现什么"
    text = re.sub(r"，?[^，。！？“”]{0,12}(?:好感度?|信任度|理智值|SAN ?值)[^，。！？“”]{0,10}(?:上升|提升|提高|增加|下降|降低|减少|[+＋-] ?\d+)[^，。！？“”]{0,4}", "", text)  # Nobody in the story sees a number go up.
    return _WENT_UNSEEN.sub(unseen, _KEPT_QUIET.sub(kept, text))


def without_half_of_it(text: str, learns: str, *, most: float = .6) -> str:
    """Before the module's own words follow, what the model has told of them already goes."""
    theirs = runs(learns, size=2)
    return mended(part for part in sentences(text) if len(own := runs(part, size=2)) < 3 or len(own & theirs) < (.6 if "“" in part else most) * len(own)).strip()


def with_what_they_learn(text: str, learns: str, *, does: str, name: str) -> str:
    """The module's own words, whenever the model has left something out. What is down as found has to have been told.

    ``does``: what he was doing. If that had nothing to do with it, it catches his eye all the same."""
    theirs = runs(learns, size=2)
    if len(theirs & runs(text, size=2)) >= .6 * len(theirs):
        return text
    parts = [part for part in sentences(learns) if part.strip()]
    untold = [len(own := runs(part, size=2)) >= 4 and len(own & runs(text, size=2)) < .5 * len(own) for part in parts]
    if text and not all(untold) and any(untold) and not re.match("[他她它这那]", parts[untold.index(True)]):
        return "\n".join((text, "".join(part for part, missing in zip(parts, untold, strict=True) if missing)))  # Half of it has been told well, and is not read out once more.
    kept = without_half_of_it(text, learns)
    by_the_way = "" if has_to_do(f"{does}{text}", learns) else f"就在这时，{name}又留意到一件事。"
    return "\n".join(filter(None, (kept, f"{by_the_way}{learns}")))


def mended(parts: Iterable[str]) -> str:
    """What is left after taking sentences out. “他开口了：” with nothing behind it gets a full stop."""
    lines = (_finished(line.strip()) for line in "".join(parts).replace("“”", "").split("\n"))
    return "\n".join(line for line in lines if re.search(r"\w", line))


_CONFESSES = re.compile("承认了?(?:这)?一切|(?:全都?|一五一十)[^，。]{0,4}(?:招|承认|交代|说了出来)|我就是(?:真?凶|幕后|那个人)|(?:人)?是我(?:干|杀|做|害)的|(?:摘下|扯下|撕下|卸下)了?[^，。]{0,6}(?:面具|伪装)|(?:我是|也是|就是)[^，。]{1,10}，?(?:也是|就是)[^，。]{2,10}[！!]")


def spoken_without(part: str, tells: Callable[[str], bool]) -> str:
    """One sentence of a speech gives something away. The rest of what he says may still be heard."""
    lead, quote, rest = part.partition("“")
    speech, end, behind = rest.rpartition("”")
    if not tells(part) or not quote or not end or "“" in speech or tells(f"{lead}。{behind}"):
        return part
    left = "".join(one for one in re.split("(?<=[。！？!?；])", speech) if not tells(one))
    return f"{lead}“{left}”{behind}" if len(plain_text(left)) >= 6 and not tells(left) else part


def withhold(session: SessionState, audience: Sequence[str], text: str, *, allowed: Iterable[str]) -> str:
    """Drop every sentence that gives away what these players have not earned. Nobody reads this text before they do."""
    known = [clue for clue in session.scenario.clues if all(is_clue_known_to_investigator(clue, actor_id=actor) for actor in audience)]
    told = [*allowed, session.scenario.hook, *(part for clue in known for part in (clue.title, clue.text)),
            *(event.text for event in session.timeline if event.visibility_scope == "public"),
            *(scene.summary for scene in session.scenario.scenes if scene.revealed), *(scene.title for scene in auto_table.exits(session)),
            *(part for npc in session.scenario.npcs for part in (npc.name + (npc.role or ""), *npc.tells))]
    fair, kept_back = runs(*told, size=_TELLTALE), [note for npc in session.scenario.npcs for note in npc.keeper_notes]
    hidden = [clue for clue in session.scenario.clues if clue not in known]
    secret = runs(*(clue.text for clue in hidden), *kept_back,
                  *(note for scene in session.scenario.scenes for note in scene.keeper_notes), size=_TELLTALE) - fair
    open_words = plain_text("".join(allowed))
    confessed = "".join([*allowed, *(clue.text for clue in known)])  # Called a murderer to his face, nobody takes off the mask for one good roll.
    titles = [title for clue in hidden if len(title := plain_text(clue.title)) >= 4 and title not in open_words]

    def tells(part: str) -> bool:
        return bool(runs(part, size=_TELLTALE) & secret) or bool(_CONFESSES.search(part)) and not _CONFESSES.search(confessed) or any(title in plain_text(part) for title in titles) or lets_slip(part, kept_back, told)
    kept: list[str] = []
    gone = False
    for part in sentences(without_slips(text)):
        part = part if _CONFESSES.search(part) else spoken_without(part, tells)
        gone = not part or tells(part) or gone and bool(re.fullmatch("[^，。“”]{0,8}[说道喊吼][道着]?。", part.strip()))  # What was said has gone, and so does “he says”.
        kept += [] if gone else [part]
    return mended(kept)
