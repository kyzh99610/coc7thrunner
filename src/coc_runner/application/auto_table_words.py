"""What the local model is shown when it plays at a table, the shape its answer must have, and what is never let through."""
from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from functools import cache
import json
from pathlib import Path
import re
from typing import Any

from pydantic import BaseModel, Field, RootModel

from coc_runner.application.npc_voice import plain_text, runs, voices_here
from coc_runner.domain import auto_table
from coc_runner.domain.character_creation import effective_investigator_skill_scores
from coc_runner.domain.check_suggestions import suggested_checks
from coc_runner.domain.investigator_location import investigator_scene
from coc_runner.domain.models import (
    KEEPER_SAN_CHECK_PROMPT_ACTION_TYPE, AuthoritativeAction, EventType, InvestigatorView, ScenarioClue, ScenarioNPC, ScenarioScene, SessionEvent, SessionState,
)
from coc_runner.domain.scene_knowledge import is_scene_known_to_investigator
from coc_runner.domain.secrets import is_clue_known_to_investigator
from coc_runner.domain.turn_evidence import CHECK_CALL, CHECK_CALL_CANCEL, CHECK_CANCEL, CHECK_PROMPT

NO_ROLL = "不用掷"
DIFFICULTIES = {"普通": "regular", "困难": "hard"}
_ATTRIBUTES = {"strength": "力量", "dexterity": "敏捷", "constitution": "体质", "power": "意志", "intelligence": "灵感",
               "education": "知识", "appearance": "外貌", "luck": "幸运"}
_USUAL = ("skill:侦查", "skill:聆听", "skill:图书馆使用", "skill:心理学", "skill:话术", "skill:说服", "skill:潜行", "skill:急救",
          "attribute:intelligence", "attribute:dexterity", "attribute:luck")
# Talking is acted out. It only goes to the dice for somebody who is any good at it.
_TALK = {"skill:话术", "skill:说服", "skill:魅惑", "skill:恐吓", "skill:心理学"}
_PRESENTABLE = 20
# Looking about where there is nothing left to find is not worth a roll: a success would have to be paid out in made-up evidence.
_SEARCHING = {"skill:侦查", "skill:聆听", "skill:图书馆使用", "skill:追踪", "attribute:intelligence", "attribute:education"}
_ENDS = "。！？!?…"
_HANGS = re.compile("(?:写着|刻着|印着|听见|听到|看见|看到|像是|那句|[说念喊问叫是])$")
# Large models slip into Vietnamese, Thai, Arabic or plain English for a single word now and then.
_STRAY = re.compile(r"\s*[A-Za-z\u00c0-\u024f]*[\u0600-\u06ff\u0e00-\u0e7f\u1e00-\u1eff][A-Za-z\u00c0-\u024f\u0600-\u06ff\u0e00-\u0e7f\u1e00-\u1eff]*\s*"
                    r"|(?<=[\u4e00-\u9fff])\s*[a-z]{4,}\s*(?=[\u4e00-\u9fff])")
NO_CHANGE = "照着做了，眼前暂时没有别的变化。"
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


class PlayerTurns(RootModel[dict[str, PlayerTurn]]):
    pass


class ActionRuling(BaseModel):
    finds: str = ""
    roll: str = NO_ROLL
    difficulty: str = "普通"


class Ruling(BaseModel):
    rulings: dict[str, ActionRuling]
    goes_to: str = ""
    decision: str = ""
    enters: str = ""
    fright: str = "不用"
    wraps_up: str = "否"
    results: dict[str, str] = Field(default_factory=dict)
    after: str = ""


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
    """What a declaration could sensibly be rolled on, by the label the model sees."""
    own = scores(session, source.actor_id)
    keys = [key for key in dict.fromkeys([*suggested_checks(source.text, own), *(key for key in _USUAL if key in own)])
            if (key not in _TALK or own[key] >= _PRESENTABLE) and (searching or key not in _SEARCHING)]
    return {_ATTRIBUTES.get(name, name) if kind == "attribute" else name: key
            for key in keys for kind, _, name in (key.partition(":"),)}


def _spoken(events: Sequence[SessionEvent], most: int, limit: int = 220) -> list[str]:
    told = [event.text for event in events if event.event_type in _SPOKEN and event.is_authoritative
            and event.structured_payload.get("type") not in BUSINESS]
    return [cut(text, limit) for text in told[-most:]]


def _own_words(session: SessionState, actor_id: str, most: int) -> list[str]:
    return [cut(action.text, 120) for action in session.authoritative_actions
            if action.actor_id == actor_id and action.source_type == "human_player"
            and action.structured_action.get("type") == "free_text_action" and action.invalidated_by_rollback_version is None][-most:]


# --- the players -----------------------------------------------------------------------------------------------------

def known_exits(session: SessionState, actor_id: str) -> list[ScenarioScene]:
    return [scene for scene in auto_table.exits(session)
            if auto_table.is_open(session, scene) and is_scene_known_to_investigator(scene, actor_id)]


def _visible_ids(view: InvestigatorView) -> set[str]:
    return {event.event_id for event in view.visible_events}


def knows_more(session: SessionState, actor_id: str, views: Mapping[str, InvestigatorView]) -> bool:
    """True if this investigator has been told something the others at the table have not."""
    own = views[actor_id]
    private = own.own_private_state
    if private and any(private.model_dump().values()):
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
             if all(is_scene_known_to_investigator(scene, actor) for actor in actors)]
    people = [npc for npc in voices_here(session, actors[0]) if _met(session, npc, actors)]
    clues = [clue for clue in session.scenario.clues if all(is_clue_known_to_investigator(clue, actor_id=actor) for actor in actors)]
    playing = []
    for actor in actors:
        person = next(p for p in session.participants if p.actor_id == actor)
        state = session.character_states.get(actor)
        best = sorted(((key.split(":", 1)[1], value) for key, value in scores(session, actor).items() if key.startswith("skill:")),
                      key=lambda pair: -pair[1])
        background = state.background_dossier.current.model_dump() if state and state.background_dossier else {}
        temper = tempers().get(session.auto_table.tempers.get(actor, "") if session.auto_table else "")
        playing.append({
            "name": called[actor], **({"temper": f"{temper['label']}。{temper['plays']}"} if temper else {}), "occupation": person.character.occupation, "age": person.character.age,
            "good_at": [name for name, _ in best if name != "母语"][:6], "carries": (state.inventory if state else [])[:8],
            "nature": [cut(value, 80) for value in background.values() if value][:4],
            "done_before": _own_words(session, actor, 4),
        })
    here = investigator_scene(session, actors[0])
    been = {scene_id for scene_id, runtime in session.canonical_state.scene_runtime.items() if runtime.entry_count} if session.canonical_state else set()
    # Their view hides the parts of a clue only the Keeper sees; the text is the same one printed on their page.
    texts = {clue.clue_id: clue.text for clue in first.scenario.clues}
    context = {
        "you_play": playing,
        "place": {"name": here.title, "looks_like": cut(here.summary, 300)},
        "people_here": [{"name": npc.name, "role": npc.role or ""} for npc in people],
        "can_go_to": [{"name": scene.title, "been_there": scene.scene_id in been} for scene in exits],
        "clues": [{"title": clue.title, "text": cut(texts.get(clue.clue_id, ""), 160)} for clue in clues][-8:],
        "recently": _spoken([event for event in first.visible_events if event.event_id in shared], 7),
        "teammates_now": list(said_now),
    }
    schema = _object({called[actor]: _object({"does": {"type": "string"}, "says": {"type": "string"}, "goes_to": _one_of(["", *(scene.title for scene in exits)])})
                      for actor in actors})
    return context, schema


def _met(session: SessionState, npc: ScenarioNPC, actors: Sequence[str]) -> bool:
    runtime = session.canonical_state.npc_runtime.get(npc.npc_id) if session.canonical_state else None
    return bool(runtime and runtime.known_to_investigators and (not runtime.visible_to or set(actors) <= set(runtime.visible_to)))


def for_model(text: str) -> str:
    """Speech the way the prompts ask for it. Asked for “”, a model writes a plain quotation mark one time in ten, and that ends its answer."""
    return text.replace("“", "「").replace("”", "」")


def tidy(text: str) -> str:
    """Speech in the quotation marks the rest of the table uses, and no sentence that breaks off."""
    text = re.sub(r"[‘'『]([^‘’'『』\n]+)[’'』]", r"“\1”", text.replace("「", "“").replace("」", "”"))
    return _finished(re.sub(r'"([^"\n]+)"', r"“\1”", text).strip())


def whole(text: str) -> str:
    """What a game master says ends with a full stop. Where it does not, the last sentence broke off: “背面用钢笔写着” and nothing after it."""
    text = _STRAY.sub("", tidy(text))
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


def as_declaration(turn: PlayerTurn, before: Sequence[str] = ()) -> str:
    """The deed and what is said with it. ``before``: what this player has done lately, so that no saying becomes a refrain."""
    text = cut(tidy(re.sub(r"\s+", " ", turn.does)), 200)
    speech = cut(re.sub(r"\s+", " ", re.sub(r"[“”\"「」『』]", "", turn.says)).strip(), 120)
    deed, _, aside = text.rpartition("：")
    if deed and speech and same_again(aside, [speech]):
        text = deed  # The model wrote the words into the deed as well.
    if same_again(speech, before):
        speech = ""
    if speech and speech[:-1] not in text:
        text = f"{text.rstrip('。.，,：:')}：“{speech}”" if text else f"我说：“{speech}”"
    place = turn.goes_to.strip()
    if not text:
        return f"我去{place}。" if place else ""
    return f"{text.rstrip('。.')}，然后去{place}。" if place and place not in text else text


def same_again(text: str, before: Iterable[str]) -> bool:
    """A small model likes to repeat itself; most of the same words is the same action."""
    words = runs(text, size=3)
    return bool(words) and any(len(words & runs(old, size=3)) >= .7 * len(words) for old in before)


def spare_action(session: SessionState, actor_id: str, taken: Sequence[str]) -> str:
    """Something sensible to do when the model has nothing usable to offer."""
    before = [*_own_words(session, actor_id, 6), *taken]
    here = investigator_scene(session, actor_id).title
    people = [npc.name for npc in voices_here(session, actor_id) if _met(session, npc, [actor_id])]
    clues = [clue.title for clue in session.scenario.clues if is_clue_known_to_investigator(clue, actor_id=actor_id)]
    ideas = [f"我把{here}从头到尾仔细看一遍，留意不对劲的地方。", *(f"我去问{name}，最近这里有没有什么反常的事。" for name in people),
             *(f"我拿“{title}”和眼前看到的东西对一对。" for title in reversed(clues)),
             *(f"这里看得差不多了，我想去{scene.title}看看。" for scene in known_exits(session, actor_id))]
    return next((idea for idea in ideas if not same_again(idea, before)), ideas[0])


# --- the Keeper ------------------------------------------------------------------------------------------------------

def _person(session: SessionState, npc: ScenarioNPC) -> dict[str, Any]:
    runtime = session.canonical_state.npc_runtime.get(npc.npc_id) if session.canonical_state else None
    return {"name": npc.name, "role": npc.role or "", "attitude": runtime.stance if runtime else npc.initial_attitude,
            "notes": [cut(note, 160) for note in npc.keeper_notes[:3]]}


def _scene(session: SessionState, actor_id: str) -> dict[str, Any]:
    here = investigator_scene(session, actor_id)
    authored = next((scene for scene in session.scenario.scenes if scene.scene_id == here.scene_id), None)
    return {"name": here.title, "looks_like": cut(here.summary, 300),
            "keeper_notes": [cut(note, 260) for note in (authored.keeper_notes if authored else [])[:3]]}


def _settled(session: SessionState) -> dict[str, list[str]]:
    return {"settled": done} if (done := auto_table.settled(session)) else {}


def told_lately(session: SessionState, sources: Sequence[AuthoritativeAction], most: int) -> list[str]:
    """What these players have been told, without what they are asking for now."""
    now = {source.canonical_event_id for source in sources}
    seen = [event for event in session.timeline if event.event_id not in now and all(
        event.visibility_scope == "public" or source.actor_id in event.visible_to for source in sources)]
    return [for_model(text) for text in _spoken(seen, most)]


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


def offers(
    session: SessionState, sources: Sequence[AuthoritativeAction], *, rolled: Iterable[str], refused: Iterable[str], public: bool,
    frights: Iterable[str] = (),
) -> Offers:
    called, done = names(session), set(rolled)
    actors = {source.actor_id for source in sources}
    clues = {lead.clue.title: lead.clue for lead in auto_table.unseen(session) if actors & set(lead.here)}
    return Offers(
        clues=clues,
        ways={scene.title: scene for scene in auto_table.exits(session)} if public else {},
        decisions={beat.title: beat.beat_id for beat in auto_table.decisions_here(session, "".join(source.text for source in sources)) if beat.beat_id not in refused},
        entering={npc.name: npc for npc in auto_table.may_enter(session)} if public else {},
        rolls={called[source.actor_id]: {} if source.action_id in done else roll_choices(session, source, searching=bool(clues)) for source in sources},
        frights=tuple(frights),
    )


def ruling_context(
    session: SessionState, sources: Sequence[AuthoritativeAction], offered: Offers, *, pace: str, reminders: Sequence[str] = (),
) -> tuple[dict[str, Any], dict[str, Any]]:
    called = names(session)
    own = {source.actor_id: scores(session, source.actor_id) for source in sources}
    context = {
        "place": _scene(session, sources[0].actor_id),
        "people_here": [_person(session, npc) for npc in voices_here(session, sources[0].actor_id)[:4]],
        "can_be_found": [{"title": title, "text": cut(clue.text, 200), "other_ways": clue.alternate_paths[:3]}
                         for title, clue in offered.clues.items()][:5],
        "ways": list(offered.ways),
        "decisions": list(offered.decisions),
        "may_enter": [_person(session, npc) for npc in offered.entering.values()][:3],
        "known": [{"title": clue.title, "text": cut(clue.text, 120)} for clue in _known(session, sources)][-8:],
        "recently": told_lately(session, sources, 6),
        "actions": [{"who": called[source.actor_id], "does": for_model(cut(source.text, 300)),
                     "can_roll": {label: own[source.actor_id].get(key, 0) for label, key in offered.rolls[called[source.actor_id]].items()}}
                    for source in sources],
        **_settled(session), **({"reminders": [cut(text, 160) for text in reminders]} if reminders else {}),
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


def telling_context(
    session: SessionState, told: Sequence[Told], *, then: Mapping[str, str],
) -> tuple[dict[str, Any], dict[str, Any]]:
    sources = [one.action for one in told]
    context = {
        "place": _scene(session, sources[0].actor_id),
        "people_here": [_person(session, npc) for npc in voices_here(session, sources[0].actor_id)[:4]],
        "known": [clue.title for clue in _known(session, sources)][-8:],
        "recently": told_lately(session, sources, 5),
        "actions": [{"who": one.name, "does": for_model(cut(one.action.text, 300)), "roll": one.roll,
                     "learns": cut(one.learns, 300)} for one in told],
        **_settled(session), **({"then": dict(then)} if then else {}),
    }
    return context, _object({"results": _object({one.name: {"type": "string"} for one in told}), "after": {"type": "string"}})


def is_search(offered: Offers, name: str, roll: str) -> bool:
    return offered.rolls[name].get(roll) in _SEARCHING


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


def plain_result(one: Told) -> str:
    if one.learns:
        return f"{one.name}找到了要紧的东西：{one.learns}"
    return f"{one.name}忙了好一阵，没有查出什么新的来。" if one.missed else f"{one.name}{NO_CHANGE}"


def sentences(text: str) -> list[str]:
    """Whole sentences with their ends. What stands between quotation marks is never torn apart."""
    parts, start, quoted = [], 0, False
    for index, sign in enumerate(text):
        after = text[index + 1:index + 2]
        if sign == "\n":
            parts += [text[start:index], sign]
            start, quoted = index + 1, False
            continue
        if sign in "“”":
            quoted = sign == "“"
        ends = sign in _ENDS and not quoted and after not in _ENDS or sign == "”" and text[index - 1:index] in _ENDS
        if ends and after != "”":
            parts.append(text[start:index + 1])
            start = index + 1
    return [part for part in [*parts, text[start:]] if part]


def fresh(text: str, *, does: str, before: Iterable[str] = (), learns: str = "") -> str:
    """Leave out sentences that only give the players their own words back, or say once more what was said a moment ago."""
    own, told, clue = runs(does, size=3), runs(*before, size=3), runs(learns, size=3)

    def nothing_new(part: str) -> bool:
        words = runs(part, size=3)
        if len(words) < 4 or len(words & clue) >= .4 * len(words):
            return False
        return len(words & own) >= .7 * len(words) or len(words & told) >= .8 * len(words)

    return re.sub(r"\n{2,}", "\n", "".join(part for part in sentences(text) if not nothing_new(part))).strip()


def by_name(text: str, name: str) -> str:
    """With several people at the table, “你” or “她” is nobody in particular."""
    return re.sub(r"^[你我他她](?!们)", name, text)


def together(lines: Sequence[str], who: Iterable[str]) -> list[str]:
    """One line for everybody who got the same answer, instead of one each. Those who got nowhere come last."""
    called, shared = sorted(who, key=len, reverse=True), dict[str, list[str]]()
    for line in filter(None, lines):
        name = next((one for one in called if line.startswith(one)), "")
        shared.setdefault(line.removeprefix(name), []).append(name)
    return [f"{'、'.join(filter(None, names))}{rest}" for rest, names in sorted(shared.items(), key=lambda one: one[0] == NO_CHANGE)]


def mended(parts: Iterable[str]) -> str:
    """What is left after taking sentences out. “他开口了：” with nothing behind it gets a full stop."""
    return "\n".join(filter(None, (_finished(line.strip()) for line in "".join(parts).split("\n"))))


def withhold(session: SessionState, audience: Sequence[str], text: str, *, allowed: Iterable[str]) -> str:
    """Drop every sentence that gives away what these players have not earned. Nobody reads this text before they do."""
    known = [clue for clue in session.scenario.clues if all(is_clue_known_to_investigator(clue, actor_id=actor) for actor in audience)]
    fair = runs(*allowed, session.scenario.hook, *(part for clue in known for part in (clue.title, clue.text)),
                *(event.text for event in session.timeline if event.visibility_scope == "public"),
                *(scene.summary for scene in session.scenario.scenes if scene.revealed),
                *(npc.name + (npc.role or "") for npc in session.scenario.npcs), size=_TELLTALE)
    hidden = [clue for clue in session.scenario.clues if clue not in known]
    secret = runs(*(clue.text for clue in hidden), *(note for npc in session.scenario.npcs for note in npc.keeper_notes),
                  *(note for scene in session.scenario.scenes for note in scene.keeper_notes), size=_TELLTALE) - fair
    open_words = plain_text("".join(allowed))
    titles = [title for clue in hidden if len(title := plain_text(clue.title)) >= 4 and title not in open_words]
    return mended([part for part in sentences(text) if not (runs(part, size=_TELLTALE) & secret or any(title in plain_text(part) for title in titles))])
