"""A table that is played from a group chat.

What somebody writes in the group becomes the same request their own page would send, so rules, rights and secrets are the
same as everywhere else. What happens at the table goes back to the group; what only one investigator may know goes to that
player alone. This file knows nothing about QQ: a connector hands over ``Heard`` and carries ``Said`` away.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
import hmac
import re
import secrets
from threading import RLock
from time import monotonic
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field

from coc_runner.application.auto_table import AutoTableService, rolls_for, take_roll, undecided_failures
from coc_runner.application.luck_spend_workflow import luck_spend_opportunities
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.application.push_check_workflow import pending_push_check_authorizations
from coc_runner.application.session_service import SessionService
from coc_runner.application.table_dice import roll_table_dice
from coc_runner.application.table_talk import say_aside
from coc_runner.domain.errors import ConflictError, StoredSessionUnreadable
from coc_runner.domain.investigator_location import player_declaration_audience
from coc_runner.domain.models import (
    ActorType, EventType, InvestigatorLuckSpendRequest, InvestigatorPushCheckRequest, InvestigatorPushedCheckExecutionRequest,
    PlayerActionRequest, SessionEvent, SessionState, SessionStatus, VisibilityScope,
)
from coc_runner.domain.secrets import is_clue_known_to_investigator
from coc_runner.domain.table_dice import TableDiceRequest
from coc_runner.domain.table_talk import TableTalkRequest, only_talk

CODE_LASTS = 30 * 60
WRONG_CODES = 5  # In one room, before it has to wait for a fresh code.
MAX_ROOMS = 20
LONGEST = 1200  # A declaration on the page has the same limit.
_ROLLING = re.compile(r"_(check_)?prompt$|_call$")
# What players of dice bots have in their fingers: “.ra 侦查”, “。rd6”, “.rh”.
_DICE_BOT = re.compile(r"[.。．/](r(?:a|c|h|d|b|p)?|sc|en|st|log|init|ri|help|jrrp|pc|coc|dnd)(?![a-z])\s*(.*)", re.IGNORECASE)
_TROUBLE = (ValueError, LookupError, PermissionError, ConflictError)
HELP = ("直接说你要做什么，比如“我翻翻柜台后面的登记簿”。\n"
        "（放在括号里）：桌边话，问主持人一句，不算行动。\n"
        "掷：掷主持人要你掷的骰子。写“.ra 侦查”也行；“.r 2d6”随手掷几颗。\n"
        "换个做法：AI 主持要你掷骰，还没掷就改主意。\n"
        "再试 换个什么办法：失败以后拼一次。\n"
        "花幸运：把差一点的失败补成成功。\n"
        "就这样：不再试了，接着往下走。\n"
        "线索：看你手上有什么（只在私聊里说）。\n"
        "离座：把人物让出来。")


class Chair(BaseModel):
    model_config = ConfigDict(extra="forbid")
    person: str = Field(max_length=160)  # Who they are in the group.
    alone: str = Field(default="", max_length=160)  # Who they are when they write to us privately, once that is settled.


class Room(BaseModel):
    """One group and the campaign it plays."""
    model_config = ConfigDict(extra="forbid")
    session_id: str = Field(max_length=80)
    chairs: dict[str, Chair] = Field(default_factory=dict, max_length=8)  # By investigator.
    told: int = Field(default=0, ge=0)  # How much of the timeline has gone out.


class ChatMemory(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rooms: dict[str, Room] = Field(default_factory=dict, max_length=MAX_ROOMS)


class Keeps(Protocol):
    def load(self) -> ChatMemory: ...
    def save(self, memory: ChatMemory) -> None: ...


@dataclass(frozen=True, slots=True)
class Heard:
    person: str
    text: str
    room: str = ""  # Empty: written to us privately.


@dataclass(frozen=True, slots=True)
class Said:
    """To a room, or to one person."""
    text: str
    room: str = ""
    person: str = ""


@dataclass(slots=True)
class ChatTable:
    sessions: SessionService
    keeps: Keeps
    explain: Callable[[BaseException], str] = str  # The sentence the page would show.
    one_name: bool = False  # True where somebody is called the same in a group and in private.
    clock: Callable[[], float] = monotonic
    _codes: dict[str, tuple[str, float]] = field(default_factory=dict)
    _wrong: dict[str, list[float]] = field(default_factory=dict)
    _asking: dict[str, tuple[str, str]] = field(default_factory=dict)  # Private writer -> the seat they say is theirs.
    _own: set[str] = field(default_factory=set)  # Declarations the group has just read from the player's own hand.
    _lock: RLock = field(default_factory=RLock)
    _memory: ChatMemory | None = None

    # --- for the host's page -----------------------------------------------------------------------------------------

    def open_code(self, session_id: str) -> str:
        """Six figures that tie a group to this campaign, good for one group and half an hour."""
        with self._lock:
            code, until = self._codes.get(session_id, ("", 0.0))
            if until <= self.clock():
                code = f"{secrets.randbelow(900000) + 100000}"
                self._codes[session_id] = (code, self.clock() + CODE_LASTS)
            return code

    def room_of(self, session_id: str) -> tuple[str, Room] | None:
        return next(((name, room) for name, room in self._remembered().rooms.items() if room.session_id == session_id), None)

    def leave(self, session_id: str) -> None:
        with self._lock:
            memory = self._remembered()
            memory.rooms = {name: room for name, room in memory.rooms.items() if room.session_id != session_id}
            self._codes.pop(session_id, None)
            self.keeps.save(memory)

    def _remembered(self) -> ChatMemory:
        if self._memory is None:
            self._memory = self.keeps.load()
        return self._memory

    # --- what people write -------------------------------------------------------------------------------------------

    def hear(self, heard: Heard) -> list[Said]:
        text = re.sub(r"\s+", " ", heard.text).strip()
        if not text or not heard.person:
            return []
        with self._lock:
            return self._in_private(heard.person, text) if not heard.room else self._in_the_room(heard.room, heard.person, text)

    def _in_the_room(self, name: str, person: str, text: str) -> list[Said]:
        say = lambda line: [Said(line, room=name)]  # noqa: E731
        memory, code = self._remembered(), re.fullmatch(r"开桌\s*(\d{6})", text)
        room = memory.rooms.get(name)
        if code:
            return say(self._open(name, code[1]))
        session = self._session(room)
        if room is None or session is None:
            return say("这个群还没有接上哪一桌。请主持人在跑团桌里拿六位开桌码，发到群里：开桌 123456")
        if text in {"帮助", "怎么玩", "help"}:
            return say(HELP)
        if wanted := re.fullmatch(r"我来\s*(.{1,40})", text):
            return say(self._sit(room, session, person, wanted[1].strip()))
        actor = next((actor for actor, chair in room.chairs.items() if chair.person == person), None)
        if text == "是我" and (claim := next((c for c in self._asking.items() if c[1] == (name, actor)), None)):
            room.chairs[actor].alone = claim[0]
            self._asking.pop(claim[0])
            self.keeps.save(memory)
            return [Said("好，以后只给你看的内容我私聊你。", room=name), Said("接上了。只有你能看的内容，我会发在这里。", person=claim[0])]
        if text == "是我":
            return []
        if actor is None:
            free = self._free(room, session)
            return say(f"你还没有人物。发“我来 {free[0]}”就能坐下。" if free else "人物都有人了，你可以先看着。")
        if text == "离座":
            del room.chairs[actor]
            self.keeps.save(memory)
            return say(f"{_called(session)[actor]}空出来了。")
        if text == "线索":
            return say("线索我只在私聊里说，私聊我发“线索”就行。")
        return [Said(line, room=name) for line in self._act(session, actor, text, private=False) if line]

    def _in_private(self, person: str, text: str) -> list[Said]:
        say = lambda line: [Said(line, person=person)]  # noqa: E731
        memory = self._remembered()
        seat = next(((name, room, actor) for name, room in memory.rooms.items() for actor, chair in room.chairs.items()
                     if person in {chair.alone, chair.person if self.one_name else ""}), None)
        if wanted := re.fullmatch(r"我来\s*(.{1,40})", text):
            return self._claim_alone(person, wanted[1].strip())
        if seat is None:
            return say("我还不知道你是谁。先在群里坐下，再来这里发“我来 人物名”。")
        name, room, actor = seat
        if (session := self._session(room)) is None:
            return say("这一桌已经打不开了。")
        if text in {"帮助", "怎么玩", "help"}:
            return say(HELP + "\n在这里写的行动，只有主持人看得到。")
        if text == "线索":
            return say(self._clues(session, actor))
        return [Said(line, person=person) for line in self._act(session, actor, text, private=True) if line]

    def _session(self, room: Room | None) -> SessionState | None:
        if room is None:
            return None
        try:
            return self.sessions.repository.get(room.session_id)
        except StoredSessionUnreadable:
            return None

    def _open(self, name: str, code: str) -> str:
        now = self.clock()
        tries = self._wrong[name] = [when for when in self._wrong.get(name, []) if now - when < CODE_LASTS]
        if len(tries) >= WRONG_CODES:
            return "试错太多次了，过半小时再来。"
        session_id = next((sid for sid, (right, until) in self._codes.items() if until > now and hmac.compare_digest(right, code)), None)
        session = self.sessions.repository.get(session_id) if session_id else None
        if session is None:
            tries.append(now)
            return "开桌码不对，或者过期了。请主持人看看页面上现在的那个。"
        memory = self._remembered()
        memory.rooms = {at: room for at, room in memory.rooms.items() if room.session_id != session_id and at != name}
        if len(memory.rooms) >= MAX_ROOMS:
            return "接上的群太多了，请主持人先断开一个。"
        room = memory.rooms[name] = Room(session_id=session.session_id, told=len(session.timeline))
        self._codes.pop(session.session_id, None)
        self.keeps.save(memory)
        free = self._free(room, session)
        return (f"接上了：{session.scenario.title}。"
                + (f"\n还空着的人物：{'、'.join(free)}。发“我来 {free[0]}”就能坐下。" if free else "") + "\n发“帮助”看怎么玩。")

    def _free(self, room: Room, session: SessionState) -> list[str]:
        ai = set(session.auto_table.seats) if session.auto_table else set()
        return [person.display_name for person in session.participants if person.actor_id not in ai and person.actor_id not in room.chairs]

    def _sit(self, room: Room, session: SessionState, person: str, wanted: str) -> str:
        called = _called(session)
        actor = next((actor for actor, name in called.items() if name == wanted), None)
        if actor is None:
            return f"没有叫这个名字的人物。这一桌有：{'、'.join(called.values())}。"
        if actor in room.chairs:
            return f"{wanted}已经是你的了。" if room.chairs[actor].person == person else f"{wanted}有人了。"
        if session.auto_table and actor in session.auto_table.seats:
            return f"{wanted}现在由 AI 来玩。想换人，请主持人在桌上改。"
        if mine := next((a for a, chair in room.chairs.items() if chair.person == person), None):
            return f"你已经是{called[mine]}了。想换，先发“离座”。"
        room.chairs[actor] = Chair(person=person)
        self.keeps.save(self._remembered())
        more = "只有你能看的内容，我会私聊你。" if self.one_name else f"想私下收线索，就私聊我发“我来 {wanted}”。"
        return f"好，你是{wanted}。{more}"

    def _claim_alone(self, person: str, wanted: str) -> list[Said]:
        """A private writer says who they are. The one who sits in that chair has to agree in the group."""
        for name, room in self._remembered().rooms.items():
            session = self._session(room)
            actor = next((a for a, called in _called(session).items() if called == wanted), None) if session else None
            if actor and actor in room.chairs:
                if self.one_name:
                    return [Said("你已经接上了。" if room.chairs[actor].person == person else "这个人物是别人的。", person=person)]
                if len(self._asking) >= 50:
                    self._asking.clear()
                self._asking[person] = (name, actor)
                return [Said("好，请回群里发“是我”，我才知道真的是你。", person=person),
                        Said(f"有人私聊我，说自己是{wanted}。{wanted}的玩家，是你的话请发“是我”；不是就别理。", room=name)]
        return [Said("没找到这个人物，或者还没有人在群里坐下。", person=person)]

    # --- the same things the player's page can do --------------------------------------------------------------------

    def _act(self, session: SessionState, actor: str, text: str, *, private: bool) -> list[str]:
        if session.status != SessionStatus.ACTIVE:
            return [{SessionStatus.PLANNED: "还没开场，等主持人。", SessionStatus.PAUSED: "这一桌暂停着。"}.get(session.status, "这局已经讲完了。")]
        try:
            if aside := only_talk(text):
                return [self._aside(session, actor, aside, private=private)]
            if typed := _DICE_BOT.fullmatch(text):
                return [self._typed_dice(session, actor, typed[1].lower(), typed[2], private=private)]
            if text in {"掷", "骰", "掷骰", "roll"}:
                return [self._roll(session, actor)]
            if text == "换个做法":
                AutoTableService(self.sessions).rethink(session.session_id, actor)
                return ["好，那你要怎么做？"]
            if pushed := re.fullmatch(r"再试\s*(.*)", text):
                return [self._push(session, actor, pushed[1].strip())]
            if text == "花幸运":
                return [self._pay(session, actor)]
            if text == "就这样":
                AutoTableService(self.sessions).settle(session.session_id, actor)
                return ["好，接着往下走。"]
            return [self._declare(session, actor, text, private=private)]
        except _TROUBLE as exc:
            return [_plainly(self.explain(exc))]

    def _declare(self, session: SessionState, actor: str, text: str, *, private: bool) -> str:
        if rolls_for(session, [actor]):
            return "先把骰子掷了：发“掷”。"
        if actor not in inspect_player_turn(session).waiting_actor_ids:
            # In a group people write five short lines instead of one long one. The rest is heard, and the turn is taken already.
            self._aside(session, actor, text, private=private)
            return "刚才没成。想再拼一次就写“再试 换个什么办法”，认了就发“就这样”，故事接着走。" if undecided_failures(session, [actor]) else ""
        answer = self.sessions.submit_player_action(session.session_id, PlayerActionRequest(
            actor_id=actor, action_text=text[:LONGEST], expected_state_version=session.state_version,
            structured_action={"type": "free_text_action"}, **player_declaration_audience(session, actor, private_to_keeper=private),
        ), authenticated_investigator_id=actor)
        self._own.add(answer.authoritative_event.event_id)
        return "记下了，只有主持人看得到。" if private else ""

    def _aside(self, session: SessionState, actor: str, text: str, *, private: bool) -> str:
        said = say_aside(self.sessions, session.session_id, TableTalkRequest(actor_id=actor, text=text[:300], private=private))
        self._own.add(said.event_id)
        return ""

    def _typed_dice(self, session: SessionState, actor: str, what: str, rest: str, *, private: bool) -> str:
        if what in {"ra", "rc", "rb", "rp", "sc"}:
            return self._roll(session, actor) if rolls_for(session, [actor]) else "主持人还没要你掷。先说你要做什么，要掷的话他会叫你。"
        if what not in {"r", "rd", "rh"}:
            return "这个指令我不认得。发“帮助”看怎么玩；人物卡在自己的页面上改。"
        if not rest.strip() and what != "rh" and rolls_for(session, [actor]):
            return self._roll(session, actor)
        wanted = re.match(r"\s*([0-9dD+\-＋－]*)\s*(.*)", rest)
        dice = (f"1d{wanted[1]}" if what == "rd" and wanted[1][:1].isdigit() else wanted[1]) or "1d100"
        roll_table_dice(self.sessions, session.session_id, TableDiceRequest(
            actor_id=actor, expression=dice, reason=wanted[2][:120], audience="keeper" if private or what == "rh" else "table",
            throw_key=secrets.token_hex(16)), keeper=False)
        return ""

    def _roll(self, session: SessionState, actor: str) -> str:
        if step := rolls_for(session, [actor]):
            take_roll(self.sessions, session, step)
            return ""
        ready = next((action for action in pending_push_check_authorizations(session.authoritative_actions)
                      if action.structured_action["target_actor_id"] == actor), None)
        if ready is None:
            return "现在没有要你掷的骰子。"
        self.sessions.perform_investigator_pushed_check(session.session_id, InvestigatorPushedCheckExecutionRequest(
            actor_id=actor, push_authorization_action_id=ready.action_id, expected_state_version=session.state_version))
        return ""

    def _push(self, session: SessionState, actor: str, how: str) -> str:
        if not (failed := undecided_failures(session, [actor])):
            return "没有能再试的掷骰。"
        if not how:
            return "说说换什么办法，比如：再试 用撬棍别住门缝。"
        self.sessions.request_investigator_pushed_check(session.session_id, InvestigatorPushCheckRequest(
            actor_id=actor, rule_check_receipt_action_id=failed[-1].action_id, justification=how[:300],
            expected_state_version=session.state_version))
        return "告诉主持人了。他点头以后，发“掷”。"

    def _pay(self, session: SessionState, actor: str) -> str:
        if not (chances := luck_spend_opportunities(session.authoritative_actions, actor_id=actor)):
            return "现在没有能用幸运补的掷骰。"
        self.sessions.spend_investigator_luck(session.session_id, InvestigatorLuckSpendRequest(
            actor_id=actor, rule_check_receipt_action_id=chances[-1].receipt.action_id, expected_state_version=session.state_version))
        return ""

    def _clues(self, session: SessionState, actor: str) -> str:
        known = known_clues(session, actor)
        return "\n".join(f"【{title}】{text}" for title, text in known.items()) or "你手上还没有线索。"

    # --- what goes back ----------------------------------------------------------------------------------------------

    def news(self) -> list[Said]:
        """Everything that happened since the last look, in order, each to those who may hear it."""
        with self._lock:
            out: list[Said] = []
            memory, changed = self._remembered(), False
            for name, room in memory.rooms.items():
                if (session := self._session(room)) is None:
                    continue
                if room.told > len(session.timeline):  # An earlier save was brought back.
                    room.told, changed = len(session.timeline), True
                    out.append(Said("主持人把桌面退回到了前面的一刻，我们从那里接着来。", room=name))
                fresh, room.told = session.timeline[room.told:], len(session.timeline)
                if fresh:
                    changed = True
                    out += self._tell(name, room, session, fresh)
            if changed:
                self.keeps.save(memory)
            return out

    def _tell(self, name: str, room: Room, session: SessionState, fresh: list[SessionEvent]) -> list[Said]:
        called, everybody = _called(session), {person.actor_id for person in session.participants}
        aloud: list[str] = []
        alone: dict[str, list[str]] = {}
        to_roll: list[str] = []
        known = {actor: known_clues(session, actor) for actor in everybody}
        for event in fresh:
            payload = event.structured_payload
            kind = str(payload.get("type") or "")
            if event.visibility_scope == VisibilityScope.KP_ONLY or not event.is_authoritative or payload.get("check_call_action_id"):
                continue
            if event.event_id in self._own and event.visibility_scope != VisibilityScope.INVESTIGATOR_PRIVATE:
                self._own.discard(event.event_id)
                continue
            line = _line(event, called)
            title = str(payload.get("clue_title") or "") if kind.endswith("clue_discovery_resolution") else ""
            if event.visibility_scope == VisibilityScope.PUBLIC or set(event.visible_to) >= everybody:
                aloud.append(line + _with_clue(title, known, everybody))
                continue
            for actor in event.visible_to:
                if event.event_id not in self._own or actor != event.actor_id:
                    alone.setdefault(actor, []).append(line + _with_clue(title, known, {actor}))
                if _ROLLING.search(kind):
                    to_roll.append(actor)
            self._own.discard(event.event_id)
        out = []
        unread = []
        for actor, lines in alone.items():
            chair = room.chairs.get(actor)
            if chair and (reach := chair.person if self.one_name else chair.alone):
                out.append(Said("\n".join(lines), person=reach))
            elif chair and (actor not in to_roll or len(lines) > to_roll.count(actor)):
                unread.append(called[actor])
        if unread:
            aloud.append(f"{'、'.join(unread)}有只给自己看的内容。在自己的页面上看，或者私聊我发“我来 {unread[0]}”。")
        # The call itself may give something away, so the group only learns whose turn it is.
        if waiting := [called[actor] for actor in dict.fromkeys(to_roll) if actor in room.chairs and rolls_for(session, [actor])]:
            aloud.append(f"{'、'.join(waiting)}，请掷骰：发“掷”。")
        return ([Said("\n\n".join(aloud), room=name)] if aloud else []) + out


def _called(session: SessionState) -> dict[str, str]:
    return {person.actor_id: person.display_name for person in session.participants}


def _line(event: SessionEvent, called: Mapping[str, str]) -> str:
    who = called.get(event.actor_id or "", "") if event.event_type == EventType.PLAYER_ACTION or event.actor_type == ActorType.INVESTIGATOR else ""
    return f"{who}：{event.text}" if who and not event.text.startswith(who) else event.text


def known_clues(session: SessionState, actor: str) -> dict[str, str]:
    return {clue.title: clue.text for clue in session.scenario.clues if is_clue_known_to_investigator(clue, actor_id=actor)}


def _with_clue(title: str, known: Mapping[str, Mapping[str, str]], readers: set[str]) -> str:
    """The clue itself, if every reader of this line holds it."""
    texts = {known[actor].get(title, "") for actor in readers}
    return f"\n【{title}】{texts.pop()}" if title and len(texts) == 1 and all(texts) else ""


def _plainly(text: str) -> str:
    """Never a code name."""
    text = str(text).strip("'\"")
    return text if re.search(r"[一-鿿]", text) and len(text) < 200 else "这次没有成功，可能桌面刚刚变了。再发一次试试。"
