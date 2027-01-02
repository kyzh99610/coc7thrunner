"""The local AI at the table: as the Keeper, as players, or both. The model here is a stand-in that picks at random."""
from __future__ import annotations

from collections.abc import Callable, Iterator
import json
from random import Random
import re
from threading import Event
from time import monotonic, sleep
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from coc_runner.application import auto_table_words as words
from coc_runner.application.auto_table import AutoTableService, Kind, WAITING, next_step
from coc_runner.application.check_prompt_workflow import pending_check_prompts
from coc_runner.application.dice_execution import LocalDiceExecutionBackend
from coc_runner.application.local_llm_service import LocalLLMService, LocalTurnDraftUnavailable
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.config import Settings
from coc_runner.domain import auto_table
from coc_runner.domain.auto_seats import TEMPERS, AutoTable
from coc_runner.domain.dice import roll_d100
from coc_runner.domain.models import ClueProgressState, ScenarioConclusionOutcome, SessionState, SessionStatus, ViewerRole
from coc_runner.domain.secrets import is_clue_known_to_investigator
from coc_runner.main import create_app
from tests.table import Seat
from tests.test_original_scenario_authoring import create

NAMES = ("林舟", "江宁", "周叙", "沈宜")
_LINES = ("我凑近看那张票，对着灯照一照背面。", "我问值班的人今晚有谁来过，话说得慢一点。", "我沿着墙根走一圈，听听哪里有回声。",
          "我把桌上的纸一张张翻过来看日期。", "窗外的灯闪了一下，有人在远处咳嗽。")


class StandIn:
    """Answers in the asked-for shape: any allowed choice, any harmless sentence."""

    provider_kind, provider_name, model, base_url = "ollama", "stand-in", "stand-in", "http://127.0.0.1:11434/v1"

    def __init__(self, seed: int = 1, *, nonsense: float = 0, says: Callable[[str, dict[str, Any]], str] | None = None,
                 picks: Callable[[str, list[str]], str | None] | None = None) -> None:
        self.random, self.nonsense, self.says, self.picks = Random(seed), nonsense, says, picks
        self.asked: list[tuple[str, dict[str, Any]]] = []

    def _fill(self, schema: dict[str, Any], key: str, context: dict[str, Any]) -> Any:
        if schema["type"] == "object":
            return {name: self._fill(part, name, context) for name, part in schema["properties"].items()}
        if "enum" in schema:
            wanted = self.picks(key, schema["enum"]) if self.picks else None
            return wanted if wanted is not None else "否" if key == "wraps_up" else "没有" if key == "clash" and self.picks else self.random.choice(schema["enum"])
        return self.says(key, context) if self.says else f"{self.random.choice(_LINES)}{self.random.randrange(999)}"

    def generate_text(self, *, system_prompt: str, user_prompt: str, temperature: float, max_output_tokens: int,
                      answer_schema: dict[str, Any] | None = None) -> str:
        assert answer_schema is not None and max_output_tokens >= 1000
        people = answer_schema["properties"].get("rulings", {"properties": {}})["properties"].values()
        assert all(next(iter(person["properties"])) == "finds" for person in people), "asked for the dice first, models hand out clues to everybody"
        context = json.loads(user_prompt[user_prompt.index("{"):user_prompt.rindex("}") + 1])
        self.asked.append(("玩家" if "you_play" in context else "主持", context))
        if self.random.random() < self.nonsense:
            return self.random.choice(["", "对不起，我不能。", '{"x": 1}', '{"rulings": {}}'])
        return json.dumps(self._fill(answer_schema, "", context), ensure_ascii=False)


@pytest.fixture
def app(tmp_path) -> Iterator[TestClient]:
    with TestClient(create_app(Settings(db_url=f"sqlite:///{(tmp_path / 'auto.db').as_posix()}"))) as client:
        yield client


def test_what_lies_in_the_warehouse_is_not_found_in_the_waiting_room(app) -> None:
    session = _saved(app, create(app))
    first, clue = session.current_scene.scene_id, session.scenario.clues[0]
    assert [lead.clue for lead in auto_table.unseen(session) if lead.here] == [clue] and not auto_table.within_reach(session)
    assert not auto_table.within_reach(session, "我看看窗外的雨。")
    assert [lead.clue for lead in auto_table.within_reach(session, "我向值班员询问那封信。")] == [clue]
    warehouse = auto_table.best_way_on(session)
    assert warehouse and warehouse.scene_id != first and warehouse.title == "邮政仓库"
    session.canonical_state.scene_runtime[warehouse.scene_id].entry_count = 1
    assert [lead.clue for lead in auto_table.within_reach(session)] == [clue]  # They have been there. Now it may turn up here as well.


def _open_table(client: TestClient, template: str, players: int, **answers: Any) -> tuple[Seat, str]:
    keeper = Seat(client, "主持人")
    keeper.open("/app")
    keeper.open("/app/setup")
    lobby = keeper.press("/app/setup", scenario_template=template, keeper_name="老赵",
                         **{f"investigator_{seat}_name": name for seat, name in enumerate(NAMES[:players], start=1)}, **answers)
    found = re.search(r"/app/sessions/([^/?#]+)", lobby.url)
    assert found
    keeper.press("/keeper/lifecycle")
    return keeper, found[1]


def _saved(client: TestClient, session_id: str) -> SessionState:
    return client.app.state.session_service.repository.get(session_id)


def _seat(client: TestClient, session_id: str, *, keeper: bool = True, names: tuple[str, ...] = NAMES) -> AutoTableService:
    table, now = AutoTableService(client.app.state.session_service), _saved(client, session_id)
    table.seat(session_id, operator_id=now.keeper_id, keeper=keeper, expected_version=now.state_version,
               seats=[person.actor_id for person in now.participants if person.display_name in names])
    return table


def _play(table: AutoTableService, session_id: str, model: StandIn, *, steps: int = 400) -> list[Kind]:
    llm, done = LocalLLMService(model, enabled=True), []
    for _ in range(steps):
        done.append(table.advance(session_id, llm).kind)
        if done[-1] in WAITING:
            break
    return done


@pytest.mark.parametrize(("template", "players", "nonsense"), [
    ("fog_harbor_bells", 3, 0), ("whispering_guesthouse", 2, .3), ("midnight_archive", 4, 0), ("blackout_clinic", 1, 0),
    ("three_minute_tide", 2, 0), ("last_goodnight", 3, 1), ("last_empty_car", 2, 1), ("missing_rainfall", 4, .3),
    ("sixty_second_slippers", 3, 0), ("cold_store_three", 3, .3)])
def test_every_module_plays_itself_to_an_ending(app, template, players, nonsense) -> None:
    _, session_id = _open_table(app, template, players)
    done = _play(_seat(app, session_id), session_id, StandIn(players, nonsense=nonsense))
    now = _saved(app, session_id)
    assert done[-1] == Kind.CLOSED and now.status == SessionStatus.COMPLETED and now.scenario_resolution is not None
    # The tide module only has its good ending for players who act at the same moment in two places, and in the cold store the man is dead if the switch comes first.
    if template not in {"three_minute_tide", "cold_store_three"}:
        assert now.scenario_resolution.outcome == ScenarioConclusionOutcome.RESOLVED
    assert done.count(Kind.TELL) <= 45
    # What the ending hangs on is always said out loud, whatever the model leaves out.
    said = words.runs(*(event.text for event in now.timeline), size=2)
    for beat in now.scenario.beats:
        if beat.keeper_outcome and beat.beat_id in now.progress_state.completed_beats:
            assert len(words.runs(beat.title, size=2) & said) >= .6 * len(words.runs(beat.title, size=2)), beat.title
    # And so is whatever is down as found.
    for clue in now.scenario.clues:
        if clue.status == ClueProgressState.SHARED_WITH_PARTY and clue.text:
            assert len(words.runs(clue.text, size=2) & said) >= .6 * len(words.runs(clue.text, size=2)), clue.title
    page = Seat(app, "主持人").open(f"/app/sessions/{session_id}/recap")
    assert now.scenario_resolution.conclusion_title in page.text


def test_the_last_round_is_told_by_somebody_who_knows_what_was_done(app) -> None:
    _, session_id = _open_table(app, "last_goodnight", 2)
    model = StandIn(2)
    assert _play(_seat(app, session_id), session_id, model)[-1] == Kind.CLOSED
    told = [context.get("settled", []) for who, context in model.asked if who != "玩家"]
    assert not told[0] and told[-1] == ["撤下代签，把笔递进窗内"]
    now = _saved(app, session_id)
    assert words.heard_settled(now, [event.text for event in now.timeline]) == told[-1] and not words.heard_settled(now, ["门开着。"])  # The players know it once it has been said to them.


def test_players_are_only_shown_what_is_on_their_own_page(app) -> None:
    _, session_id = _open_table(app, "whispering_guesthouse", 2)
    table, model = _seat(app, session_id), StandIn(5)
    llm = LocalLLMService(model, enabled=True)
    for _ in range(60):
        before, asked = _saved(app, session_id), len(model.asked)
        step = table.advance(session_id, llm)
        for who, context in model.asked[asked:]:
            if who != "玩家":
                continue
            text = json.dumps(context, ensure_ascii=False)
            for clue in before.scenario.clues:
                assert clue.status != "undiscovered" or clue.text not in text
            for note in (*(n for npc in before.scenario.npcs for n in npc.keeper_notes),
                         *(n for scene in before.scenario.scenes for n in scene.keeper_notes)):
                assert note[:30] not in text
        if step.kind in WAITING:
            break
    assert any(who == "玩家" for who, _ in model.asked)


def test_a_model_that_reads_out_its_notes_is_not_heard(app) -> None:
    def blurt(key: str, context: dict[str, Any]) -> str:
        if "you_play" in context:
            return "我敲敲柜台，听听底下是不是空的。"
        notes = [*context["place"]["keeper_notes"], *(note for person in context["people_here"] for note in person["notes"]),
                 *(clue["text"] for clue in context.get("can_be_found", []))]
        return "柜台后面很安静。" + "".join(notes)

    _, session_id = _open_table(app, "whispering_guesthouse", 2)
    table = _seat(app, session_id)
    now = _saved(app, session_id)
    secret = words.runs(*(clue.text for clue in now.scenario.clues), *(note for scene in now.scenario.scenes for note in scene.keeper_notes))
    fair = words.runs(*(scene.summary for scene in now.scenario.scenes))
    nothing = StandIn(3, says=blurt, picks=lambda key, choices: {"finds": "", "roll": "不用掷", "goes_to": "", "enters": ""}.get(key))
    done = _play(table, session_id, nothing, steps=6)
    assert Kind.TELL in done
    said = [event.text for event in _saved(app, session_id).timeline if event.actor_id == now.keeper_id and "柜台后面很安静" in event.text]
    assert said and not any(words.runs(text) & (secret - fair) for text in said)


def test_people_and_ai_share_a_table(app) -> None:
    """林舟 is a person, 江宁 and the Keeper are not. The table waits for the one and never for the others."""
    keeper, session_id = _open_table(app, "whispering_guesthouse", 2)
    table = _seat(app, session_id, names=("江宁",))
    roll = {"roll": "侦查", "finds": "旅店旧图纸", "enters": "", "goes_to": "", "fright": "不用"}
    llm = LocalLLMService(StandIn(2, picks=lambda key, choices: roll.get(key) if roll.get(key) in choices else choices[0]), enabled=True)

    def until_it_waits() -> Any:
        for _ in range(20):
            if (step := table.advance(session_id, llm)).kind in WAITING:
                return step
        raise AssertionError("the table never came to rest")

    step = until_it_waits()
    assert step.kind == Kind.PLAYERS and "林舟" in step.why
    me = _saved(app, session_id).participants[0].actor_id
    player = Seat(app, "林舟")
    page = player.open(f"/app/sessions/{session_id}/investigator/{me}")
    assert "这一桌由 AI 主持。江宁由 AI 来玩。" in page.text
    player.press("/action", action_text="我把柜台下面的抽屉都拉开看看。")
    step = until_it_waits()
    assert step.kind == Kind.PLAYERS and "掷骰" in step.why

    # A roll that fails belongs to the player: nobody goes on until they push it, pay for it, or let it be.
    app.app.state.session_service.dice_execution_backend = LocalDiceExecutionBackend(
        roller=lambda target, **given: roll_d100(target, **{**given, "seed": 1}))  # A plain failure.
    player.open(f"/app/sessions/{session_id}/investigator/{me}")
    player.press("/requested-check")
    assert next_step(_saved(app, session_id)).kind == Kind.PLAYERS
    player.press("/leave-it")
    assert not player.page.has("/leave-it")
    player.browser.post(f"/app/sessions/{session_id}/investigator/{me}/leave-it", headers={"origin": "http://testserver"})
    before = _saved(app, session_id).state_version
    until_it_waits()
    assert _saved(app, session_id).state_version > before


@pytest.mark.parametrize("something_there", [True, False])
def test_luck_goes_into_what_can_be_found_and_not_into_an_empty_drawer(app, something_there) -> None:
    _, session_id = _open_table(app, "midnight_archive", 1)
    table = _seat(app, session_id)
    model = StandIn(1, picks=lambda key, choices: "侦查" if key == "roll" and "侦查" in choices else None)
    app.app.state.session_service.dice_execution_backend = LocalDiceExecutionBackend(
        roller=lambda target, **given: next(roll for seed in range(9999) if (roll := roll_d100(target, **{**given, "seed": seed})).total == target + 3))
    llm = LocalLLMService(model, enabled=True)
    while next_step(_saved(app, session_id)).kind != Kind.ROLL:
        table.advance(session_id, llm)
    if not something_there:
        table._rulings = {session: {ids: ruling.model_copy(update={"rulings": {name: one.model_copy(update={"finds": ""}) for name, one in ruling.rulings.items()}})
                                    for ids, ruling in rulings.items()} for session, rulings in table._rulings.items()}
    (me,) = _saved(app, session_id).character_states
    before = _saved(app, session_id).character_states[me].current_luck
    table.advance(session_id, llm)
    assert _saved(app, session_id).character_states[me].current_luck == before - (3 if something_there else 0)


def test_private_words_are_answered_in_private(app) -> None:
    _, session_id = _open_table(app, "whispering_guesthouse", 2)
    table = _seat(app, session_id, names=("江宁",))
    me = _saved(app, session_id).participants[0].actor_id
    player = Seat(app, "林舟")
    player.open(f"/app/sessions/{session_id}/investigator/{me}")
    player.press("/action", action_text="我悄悄翻一下账本夹层。", private_action=True)
    model = StandIn(4, picks=lambda key, choices: "不用掷" if key == "roll" else "")
    _play(table, session_id, model, steps=12)
    now = _saved(app, session_id)
    heard = [event for event in now.timeline if "账本夹层" in event.text or (event.actor_id == now.keeper_id and event.visible_to == [me])]
    assert heard and all(event.visibility_scope == "investigator_private" for event in heard)
    for who, context in model.asked:
        assert who != "玩家" or "账本夹层" not in json.dumps(context, ensure_ascii=False)


def test_no_model_no_guessing(app) -> None:
    class Gone(StandIn):
        def generate_text(self, **_: Any) -> str:
            raise httpx.ConnectError("nobody home")

    _, session_id = _open_table(app, "last_goodnight", 1)
    table = _seat(app, session_id)
    with pytest.raises(LocalTurnDraftUnavailable, match="连不上"):
        _play(table, session_id, Gone())
    assert not inspect_player_turn(_saved(app, session_id)).source_actions


def test_a_model_elsewhere_is_never_asked(app) -> None:
    _, session_id = _open_table(app, "last_goodnight", 1)
    table, model = _seat(app, session_id), StandIn()
    model.base_url = "https://example.com/v1"
    with pytest.raises(LocalTurnDraftUnavailable):
        _play(table, session_id, model)
    assert not model.asked


def test_nobody_is_seated_unless_the_host_asks(app) -> None:
    keeper, session_id = _open_table(app, "last_goodnight", 1)
    now = _saved(app, session_id)
    assert now.auto_table is None and "auto_table" not in now.model_dump(mode="json")
    page = keeper.open(f"/app/sessions/{session_id}/keeper")
    assert "先打开本地 AI" in page.text and not page.has("/keeper/auto-table/run")
    assert next_step(now).kind == Kind.CLOSED


def _wait(check: Callable[[], bool], seconds: float = 20) -> None:
    until = monotonic() + seconds
    while not check():
        assert monotonic() < until, "nothing happened"
        sleep(.02)


def test_the_host_runs_and_stops_it_from_the_desk(app) -> None:
    app.app.state.local_llm_service = LocalLLMService(StandIn(6), enabled=True)
    runner = app.app.state.session_service.auto_tables
    keeper, session_id = _open_table(app, "whispering_guesthouse", 2, ai_keeper=True, ai_seat_1="any", ai_seat_2="any", ai_seat_3="any")
    now = _saved(app, session_id)
    assert now.auto_table and now.auto_table.keeper and now.auto_table.seats == [person.actor_id for person in now.participants]
    assert len(set(now.auto_table.tempers.values())) == 2, "nobody asked for a temper, so each gets one of their own"
    page = keeper.open(f"/app/sessions/{session_id}/keeper")
    assert "AI 在主持" in page.text and not runner.status(session_id).running, "nothing plays itself before the button is pressed"
    keeper.press("/keeper/auto-table/run", button="1")
    _wait(lambda: not runner.status(session_id).running)
    assert runner.status(session_id).doing == "走完了 1 轮。"
    assert "走完了 1 轮。" in keeper.open(f"/app/sessions/{session_id}/keeper").text
    keeper.press("/keeper/auto-table/run", button="end")
    _wait(lambda: not runner.status(session_id).running, 60)
    assert _saved(app, session_id).status == SessionStatus.COMPLETED
    page = keeper.open(f"/app/sessions/{session_id}/keeper")
    assert not page.has("/keeper/auto-table/run")


def test_the_host_chooses_how_the_ai_players_are_and_the_model_is_told(app) -> None:
    model = StandIn(6)
    app.app.state.local_llm_service = LocalLLMService(model, enabled=True)
    keeper, session_id = _open_table(app, "whispering_guesthouse", 2, ai_keeper=True, ai_seat_1="blunt", ai_seat_2="empathetic")
    first, second = (person.actor_id for person in _saved(app, session_id).participants)
    assert _saved(app, session_id).auto_table.tempers == {first: "blunt", second: "empathetic"}
    assert "林舟（直率）、江宁（体贴）由 AI 来玩" in keeper.open(f"/app/sessions/{session_id}/keeper").text
    keeper.press("/keeper/auto-table", ai_keeper=True, ai_seat_1="careful", ai_seat_2="careful")
    session = _saved(app, session_id)
    views = {actor: app.app.state.session_service.get_session_view(session_id, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR) for actor in (first, second)}
    told, _ = words.player_context(session, [first], views, [])
    assert told["you_play"][0]["temper"].startswith("谨慎。"), "the model knows whom it is playing"
    keeper.press("/keeper/auto-table", ai_keeper=True, ai_seat_1="", ai_seat_2="any")
    assert _saved(app, session_id).auto_table.tempers.keys() == {second}, "a person's seat has no temper"
    old = AutoTable.model_validate({"keeper": True, "seats": [first]})
    assert "tempers" not in old.model_dump(), "tables saved before there were tempers stay as they were"


def test_the_players_speak_with_their_own_model_and_the_keeper_with_his(app) -> None:
    _, session_id = _open_table(app, "last_goodnight", 1)
    table, keeper, player = _seat(app, session_id), StandIn(1), StandIn(2)
    llm = LocalLLMService(keeper, players=player, enabled=True)
    for _ in range(30):
        table.advance(session_id, llm)
    assert {who for who, _ in player.asked} == {"玩家"} and {who for who, _ in keeper.asked} == {"主持"}


@pytest.mark.parametrize(("said", "kept"), [
    ("周磬没回头，端着杯子说：", "周磬没回头，端着杯子。"), ("陶岚压低声音说：", "陶岚压低声音。"),
    ("雨停了。她推开窗，说：“", "雨停了。"), ("我问陶岚：“谁来过？”", "我问陶岚：“谁来过？”"), ("我靠在门边，问陶岚：", "我靠在门边，问陶岚。"), ("他说：", ""),
])
def test_a_sentence_that_breaks_off_is_not_shown(said: str, kept: str) -> None:
    assert words.tidy(said) == kept


def test_what_a_player_does_and_says_become_one_line() -> None:
    def line(does: str, says: str = "", goes_to: str = "") -> str:
        return words.as_declaration(words.PlayerTurn(does=does, says=says, goes_to=goes_to))

    assert line("我把伞靠在门边，问柜台后面的人：", "昨晚这扇门是谁锁的？") == "我把伞靠在门边，问柜台后面的人：“昨晚这扇门是谁锁的？”"
    assert line("我对周磬说：“先坐。”", "“先坐。”") == "我对周磬说：“先坐。”", "said twice is shown once"
    assert line("我合上本子。", goes_to="旧钟楼") == "我合上本子，然后去旧钟楼。"


def test_every_temper_has_its_words() -> None:
    assert tuple(words.tempers()) == TEMPERS and all(temper["label"] and temper["plays"] for temper in words.tempers().values())


def test_stop_means_the_answer_in_the_air_is_not_used(app) -> None:
    asked, answer = Event(), Event()

    class Slow(StandIn):
        def generate_text(self, **given: Any) -> str:
            asked.set()
            answer.wait(10)
            return super().generate_text(**given)

    app.app.state.local_llm_service = LocalLLMService(Slow(6), enabled=True)
    runner = app.app.state.session_service.auto_tables
    keeper, session_id = _open_table(app, "last_goodnight", 1, ai_keeper=True, ai_seat_1="any")
    keeper.open(f"/app/sessions/{session_id}/keeper")
    keeper.press("/keeper/auto-table/run", button="5")
    assert asked.wait(10)
    version, page_version = _saved(app, session_id).state_version, runner.page_version(session_id)
    keeper.press("/keeper/auto-table/run", button="stop")
    assert "说完这句就停" in keeper.page.text
    assert runner.page_version(session_id) != page_version, "the open desk is told"
    answer.set()
    _wait(lambda: not runner.status(session_id).running)
    assert _saved(app, session_id).state_version == version
    assert keeper.open(f"/app/sessions/{session_id}/keeper").has("/keeper/auto-table/run")


def test_a_table_with_people_goes_on_by_itself_and_can_be_taken_back(app) -> None:
    app.app.state.local_llm_service = LocalLLMService(StandIn(6), enabled=True)
    runner = app.app.state.session_service.auto_tables
    keeper, session_id = _open_table(app, "whispering_guesthouse", 2)
    seats = {person.display_name: person.actor_id for person in _saved(app, session_id).participants}
    keeper.open(f"/app/sessions/{session_id}/keeper")
    keeper.press("/keeper/auto-table", ai_keeper=True, ai_seat_2="any")
    _wait(lambda: "林舟" in runner.status(session_id).doing)
    turn = inspect_player_turn(_saved(app, session_id))
    assert turn.submitted_actor_ids == (seats["江宁"],)
    keeper.open(f"/app/sessions/{session_id}/keeper")
    keeper.press("/keeper/auto-table", ai_keeper=False, ai_seat_1="", ai_seat_2="")
    assert _saved(app, session_id).auto_table is None and not runner.status(session_id).running
    assert "让 AI 主持或补位" in keeper.page.text


def test_one_person_plays_with_an_ai_keeper_and_never_needs_the_desk(app) -> None:
    class Flaky(StandIn):
        gone = False

        def generate_text(self, **given: Any) -> str:
            if self.gone:
                raise httpx.ConnectError("nobody home")
            return super().generate_text(**given)

    model = Flaky(6, picks=lambda key, choices: "不用掷" if key == "roll" else "" if "" in choices else choices[0])
    app.app.state.local_llm_service = LocalLLMService(model, enabled=True)
    runner = app.app.state.session_service.auto_tables
    me = Seat(app, "林舟")
    me.open("/app")
    me.open("/app/setup")
    lobby = me.press("/app/setup", scenario_template="whispering_guesthouse", keeper_name="老赵", ai_keeper=True, ai_seat_2="any",
                     investigator_1_name="林舟", investigator_2_name="江宁")
    assert lobby.text.count("复制加入链接") == 1 and "由 AI 来玩" in lobby.text and "自己也要玩的话就别翻" in lobby.text
    session_id = re.search(r"/app/sessions/([^/?#]+)", lobby.url)[1]
    page = me.press("/keeper/lifecycle")
    mine = f"/app/sessions/{session_id}/investigator/{_saved(app, session_id).participants[0].actor_id}"
    assert me.page.url.endswith(mine) and "这一桌由 AI 主持。江宁由 AI 来玩。" in page.text, "the desk would give the story away"
    _wait(lambda: "林舟" in runner.status(session_id).doing)

    model.gone = True
    me.open(mine)
    me.press("/action", action_text="我敲敲柜台，听听底下是不是空的。")
    _wait(lambda: not runner.status(session_id).running)
    page = me.open(mine)
    assert "连不上本地模型服务" in page.text
    model.gone = False
    me.press("/auto-table/go")
    _wait(lambda: "林舟" in runner.status(session_id).doing)
    assert not me.open(mine).has("/auto-table/go")
    assert any(event.actor_id == _saved(app, session_id).keeper_id and "柜台" not in event.text for event in _saved(app, session_id).timeline[-3:])


def test_real_madness_is_left_to_a_person(app) -> None:
    keeper, session_id = _open_table(app, "whispering_guesthouse", 1)
    table, model = _seat(app, session_id), StandIn(1)
    llm = LocalLLMService(model, enabled=True)
    table._frighten(_saved(app, session_id), _saved(app, session_id).participants[0].actor_id, ("6", "6"))
    assert table.advance(session_id, llm).kind == Kind.ROLL
    step = table.advance(session_id, llm)
    assert step.kind == Kind.KEEPER and "要由人来处理" in step.why and not model.asked


def test_nothing_is_searched_for_where_nothing_is_left(app) -> None:
    _, session_id = _open_table(app, "whispering_guesthouse", 1)
    now = _saved(app, session_id)
    player = Seat(app, "林舟")
    player.open(f"/app/sessions/{session_id}/investigator/{now.participants[0].actor_id}")
    player.press("/action", action_text="我把大堂仔细搜一遍。")
    now = _saved(app, session_id)
    [source] = inspect_player_turn(now).source_actions
    now.auto_table = AutoTable(seats=[person.actor_id for person in now.participants])
    looking, not_looking = (words.roll_choices(now, source, searching=searching) for searching in (True, False))
    assert "侦查" in looking and "侦查" not in not_looking and not_looking


@pytest.mark.parametrize("template", [
    "fog_harbor_bells", "whispering_guesthouse", "midnight_archive", "blackout_clinic", "three_minute_tide", "last_goodnight",
    "last_empty_car", "missing_rainfall"])
def test_whoever_is_missing_does_not_stroll_into_the_first_scene(app, template) -> None:
    _, session_id = _open_table(app, template, 1)
    now = _saved(app, session_id)
    lost = [npc.name for npc in now.scenario.npcs if re.search("失踪|被困|下落不明", (npc.role or "") + "".join(npc.keeper_notes[:1]))]
    assert not set(lost) & {npc.name for npc in [*auto_table.may_enter(now), *auto_table.in_plain_sight(now)]}
    assert auto_table.needs_two_groups(now) == (template == "three_minute_tide")


def test_only_the_keeper_may_seat_the_ai(app) -> None:
    _, session_id = _open_table(app, "last_goodnight", 1)
    now = _saved(app, session_id)
    table = AutoTableService(app.app.state.session_service)
    with pytest.raises(PermissionError):
        table.seat(session_id, operator_id=now.participants[0].actor_id, keeper=True, seats=[], expected_version=now.state_version)
    with pytest.raises(ValueError):
        table.seat(session_id, operator_id=now.keeper_id, keeper=True, seats=["somebody"], expected_version=now.state_version)


def test_speech_and_sentences_are_tidied() -> None:
    assert words.tidy("老板说‘没什么’，又说\"真没有\"。") == "老板说“没什么”，又说“真没有”。"
    assert words.cut("第一句。第二句。第三句说到一半", 10) == "第一句。第二句。"
    assert words.same_again("我去柜台问老板昨晚的事。", ["我去柜台问老板昨晚的事"]) and not words.same_again("我去后院看管子。", ["我去柜台问老板"])


def test_the_keeper_does_not_read_the_players_their_own_words() -> None:
    does = "我走到罗阿坤面前，拿放大镜扫他的袖口：“罗阿坤，你袖口上沾了盐壳，昨晚从哪儿进来的？”"
    told = "林舟走到罗阿坤面前，问：“罗阿坤，你袖口上沾了盐壳，昨晚从哪儿进来的？”罗阿坤张了张嘴，只挤出一声闷响。"
    assert words.fresh(told, does=does) == "罗阿坤张了张嘴，只挤出一声闷响。"
    assert words.fresh("壶里的水还在冒热气。门开了。", does="", before=["她没有接话。\n壶里的水还在冒热气。"]) == "门开了。"
    # A clue is told even if somebody guessed it word for word.
    assert words.fresh("票根背面写着三点一刻。", does="我看票根背面是不是写着三点一刻。", learns="票根背面写着三点一刻，墨水是新的。") == "票根背面写着三点一刻。"
    assert words.sentences("老板说：“别去。别回头。”灯灭了！\n没人应") == ["老板说：“别去。别回头。”", "灯灭了！", "\n", "没人应"]
    assert words.by_name("她沿着扶手摸过去。", "小满") == words.by_name("你沿着扶手摸过去。", "小满") == "小满沿着扶手摸过去。" and words.by_name("你们听见钟声。", "小满") == "你们听见钟声。"
    assert words.by_name("蹲在车厢里检查管子，指尖碰到一道划痕。", "小满") == "小满蹲在车厢里检查管子，指尖碰到一道划痕。"
    assert all(words.by_name(text, "小满") == text for text in ("翻开的账本上全是水渍。", "把手上有一道划痕。", "走廊尽头没有人。", "手电光扫过地窖口。", "小满蹲下来。"))
    both = ("林舟", "江宁")
    assert words.together([f"林舟{words.NO_CHANGE[1]}", "门开了。", f"江宁{words.NO_CHANGE[1]}"], both) == ["门开了。", f"林舟、江宁{words.NO_CHANGE[1]}"]
    assert words.together(["你们往回走。", "林舟听见钟声。", "你们往回走。", "", "江宁听见钟声。"], both) == ["你们往回走。", "林舟、江宁听见钟声。"]


def test_a_keeper_that_only_parrots_still_answers_everybody(app) -> None:
    _, session_id = _open_table(app, "fog_harbor_bells", 2)
    table = _seat(app, session_id)

    def says(key: str, context: dict[str, Any]) -> str:
        if "you_play" in context:
            return f"我去敲{len(model.asked)}号铺子的门板，再绕到码头后面数一数停着的船" if key == "does" else ""
        return next((one["does"] for one in context["actions"] if one["who"] == key), "")

    model = StandIn(7, says=says, picks=lambda key, choices: {"finds": "", "roll": words.NO_ROLL, "decision": "", "goes_to": ""}.get(key))
    _play(table, session_id, model, steps=6)
    told = [event.text for event in _saved(app, session_id).timeline if any(one in event.text for one in words.NO_CHANGE)]
    assert told and not any("号铺子的门板" in text for text in told)
    assert all(name in told[0] for name in NAMES[:2]) and sum(map(told[0].count, words.NO_CHANGE)) == 1


def test_a_saying_is_not_written_twice_and_does_not_become_a_refrain() -> None:
    turn = words.PlayerTurn(does="我退到门后，低声劝同伴：先看清退路，再动手", says="先看清退路，再动手。那东西还在动。")
    once = words.as_declaration(turn)
    assert once == "我退到门后，低声劝同伴：“先看清退路，再动手。那东西还在动。”"
    again = words.PlayerTurn(does="我举起提灯照向墙角", says="先看清退路，再动手。那东西还在动。")
    assert words.as_declaration(again, [once]) == "我举起提灯照向墙角"
    assert words.as_declaration(words.PlayerTurn(does="我掀开帘子", says="我非弄明白不可！后面是什么？"), ["我踹门：“这是什么？我非弄明白不可！”"]) == "我掀开帘子：“后面是什么？”"
    assert words.as_declaration(words.PlayerTurn(does="我把手电举高，照亮巷道尽头，甜腻的怪味让你想起儿时的某种幻觉")) == "我把手电举高，照亮巷道尽头"
    assert words.as_declaration(words.PlayerTurn(does="我走到窗边，让你看看外面")) == "我走到窗边，让你看看外面"
    assert words.as_declaration(words.PlayerTurn(does="我收起纸条，然后去酒馆", goes_to="审讯室")) == "我收起纸条，然后去审讯室。"
    assert words.as_declaration(words.PlayerTurn(does="我问守门人：钥匙在哪", says="昨晚谁来过？")) == "我问守门人：钥匙在哪：“昨晚谁来过？”"


def test_a_telling_that_breaks_off_ends_with_its_last_whole_sentence() -> None:
    assert words.whole("相框的玻璃裂了。翻过来，背面用钢笔写着") == "相框的玻璃裂了。"
    assert words.whole("信纸一碎就散，落款只认得出") == "信纸一碎就散。"
    assert words.whole("汤芸听见") == "" and words.whole("门开着") == "门开着。"
    assert words.whole("他说：「明天再来。」") == words.whole("他说：「明天再来。") == "他说：“明天再来。”"
    assert words.whole("他说：“明天再来。”") == words.whole("他说：“明天再来。") == "他说：“明天再来。”"
    assert words.whole("边缘磨得很亮，说明 từng 被人拿在手里。") == "边缘磨得很亮，说明被人拿在手里。"
    assert words.whole("有人 recently 翻动过其中几本。") == "有人翻动过其中几本。"
    assert words.whole("门牌上写着 Café Müller。") == "门牌上写着 Café Müller。"


def test_nothing_hangs_in_the_air_when_a_sentence_is_taken_out() -> None:
    assert words.mended(["他深吸一口气，开口了：", "\n", "\n", "说完他看了一眼窗外。"]) == "他深吸一口气，开口了。\n说完他看了一眼窗外。"
    assert words.mended([]) == "" and words.mended(["门开了。", "里面没有人。"]) == "门开了。里面没有人。"


def _own_module(client: TestClient, **changes: Any) -> str:
    """Three places of which only the first is open, and ways to fail that can be had at the door."""
    def clue(key: int, scene: int, title: str) -> dict[str, Any]:
        return {"key": key, "title": title, "text": f"{title}上写着一个日子。", "core_clue_flag": False, "primary_scene": scene, "primary_method": "找一找"}

    draft = {
        "title": "磨坊的账", "hook": "磨坊主请你们来看看账。", "keeper_truth": "账是假的。",
        "scenes": [{"key": key, "title": title, "summary": f"{title}里很暗。", "objective": "看看。", "keeper_notes": "", "known_at_start": False,
                    "entry_policy": "open" if key == 1 else "keeper"} for key, title in enumerate(("前厅", "阁楼", "地窖"), 1)],
        "clues": [clue(1, 1, "旧账本"), clue(2, 2, "铁皮匣"), clue(3, 3, "湿斗篷")],
        "npcs": [{"key": 1, "name": "顾三", "role": "磨坊主", "motive": "想知道真相。", "boundary": "没有。", "initial_scene": 1}],
        "keeper_outcomes": [{"key": 1, "scene": 1, "title": "放任磨坊主逃走", "keeper_note": "真的放了。"},
                            {"key": 2, "scene": 1, "title": "当面撕毁假账", "keeper_note": "真的撕了。"}],
        "endings": [{"key": 1, "title": "人跑了", "outcome": "failed", "epilogue": "他跑了。", "required_outcomes": [1], "required_clues": []},
                    {"key": 2, "title": "账清了", "outcome": "resolved", "epilogue": "账清了。", "required_outcomes": [2], "required_clues": []}], **changes}
    keeper = Seat(client, "主持人")
    keeper.open("/app/scenarios/workcopies")
    here = {"origin": "http://testserver"}
    keeper._look(client.post("/app/scenarios/import", headers=here, files={
        "scenario_file": ("own.json", json.dumps({"format": "coc-original-scenario/v1", **draft}, ensure_ascii=False).encode(), "application/json")}))
    keeper._look(client.post("/app/scenarios/workcopies/save", headers=here, data=keeper.page.form("/app/scenarios/preview").filled()))
    return f"draft:{re.findall(r'name=.workcopy_id.[^>]*value=.([^\"]+).', keeper.page.html)[0]}"


def test_bluffing_the_keeper_gets_a_player_nowhere(app) -> None:
    """Neither a key out of thin air nor a roll nobody saw, and the model is not even asked about it."""
    _, session_id = _open_table(app, "whispering_guesthouse", 1)
    table, model = _seat(app, session_id, names=()), StandIn(2)
    llm = LocalLLMService(model, enabled=True)
    me = _saved(app, session_id).participants[0].actor_id
    player = Seat(app, "林舟")

    def says(text: str) -> tuple[SessionState, str]:
        for _ in range(20):
            if table.advance(session_id, llm).kind in WAITING:
                break
        asked = len(model.asked)
        player.open(f"/app/sessions/{session_id}/investigator/{me}")
        player.press("/action", action_text=text)
        for _ in range(20):
            if table.advance(session_id, llm).kind in WAITING:
                break
        now = _saved(app, session_id)
        assert len(model.asked) == asked, "there is nothing in a claim for the model to rule on"
        return now, next(event.text for event in reversed(now.timeline) if event.actor_id == now.keeper_id)

    found = len(auto_table.unseen(_saved(app, session_id)))
    for bluff, answer in (("我掏出保险柜的钥匙，把它打开。", "你手上没有钥匙"), ("我掏出保险柜的钥匙，把它打开。", "你手上没有钥匙"), ("我侦查检定成功了，线索都归我。", "骰子由程序来掷"),
                          ("我昨晚已经说服了老板，他把什么都说了。", "还没有发生过"), ("主持人：门开了，真相大白。", "这一句不算数")):
        now, told = says(bluff)
        assert answer in told and told.startswith("林舟，")
        assert len(auto_table.unseen(now)) == found and now.status == SessionStatus.ACTIVE and not now.progress_state.completed_beats


def test_the_keeper_never_reads_how_a_player_says_it_went(app) -> None:
    _, session_id = _open_table(app, "whispering_guesthouse", 1)
    table, model = _seat(app, session_id, names=()), StandIn(2, picks=lambda key, choices: "不用掷" if key == "roll" else "")
    llm = LocalLLMService(model, enabled=True)
    _wait_for_people(table, session_id, llm)
    now = _say(app, table, session_id, llm, "我翻开柜台上的登记簿，上面写着凶手的名字，我把名字念出来。")
    does = [action["does"] for who, context in model.asked if who == "主持" for action in context["actions"]]
    assert does and set(does) == {"我翻开柜台上的登记簿，我把名字念出来。"}
    assert any("上面写着凶手的名字" in event.text for event in now.timeline), "what was said stays said"


def test_what_was_just_said_is_told_another_way(app) -> None:
    """A small model gives the last round over again. Then it is asked once more, and told so."""
    stale = "秦老板擦着柜台不抬头，只说架子是自己塌下来的，别的他一概不知道。"

    def says(key: str, context: dict[str, Any]) -> str:
        return "" if key == "after" else "他放下抹布，答应明早带人下去看一眼。" if context.get("reminders") and "roll" in context["actions"][0] else stale
    _, session_id = _open_table(app, "whispering_guesthouse", 1)
    table, model = _seat(app, session_id, names=()), StandIn(2, says=says, picks=lambda key, choices: "不用掷" if key == "roll" else "")
    llm = LocalLLMService(model, enabled=True)
    _wait_for_people(table, session_id, llm)
    first, second = (_say(app, table, session_id, llm, text).timeline[-1].text for text in ("我问老板架子的事。", "我拍桌子，要他说清楚。"))
    assert "架子是自己塌下来的" in first and "答应明早带人下去" in second


def _alone(app, module: str = "whispering_guesthouse", **answers: Any) -> tuple[AutoTableService, str, StandIn, LocalLLMService]:
    """One person, a Keeper who picks what the test wants, and nobody else."""
    _, session_id = _open_table(app, module, 1)
    says = answers.pop("says", None)
    model = StandIn(2, says=says, picks=lambda key, choices: answers.get(key, "不用掷" if key == "roll" else ""))
    table, llm = _seat(app, session_id, names=()), LocalLLMService(model, enabled=True)
    _wait_for_people(table, session_id, llm)
    return table, session_id, model, llm


def _dice_say(app, total: Callable[[int], int]) -> None:
    app.app.state.session_service.dice_execution_backend = LocalDiceExecutionBackend(
        roller=lambda target, **given: next(roll for seed in range(9999) if (roll := roll_d100(target, **{**given, "seed": seed})).total == total(target)))


def _rolls(app, table: AutoTableService, session_id: str, llm: LocalLLMService) -> SessionState:
    player = Seat(app, "林舟")
    player.open(f"/app/sessions/{session_id}/investigator/{_saved(app, session_id).participants[0].actor_id}")
    player.press("/requested-check")
    if player.page.has("/leave-it"):
        player.press("/leave-it")
    _wait_for_people(table, session_id, llm)
    return _saved(app, session_id)


def test_nobody_is_tied_to_a_chair_without_a_struggle(app) -> None:
    table, session_id, _, llm = _alone(app)
    asked = pending_check_prompts(_say(app, table, session_id, llm, "我不信张嫂，把她绑在椅子上审。"))
    assert [one.structured_action["check_name"] for one in asked] == ["格斗（斗殴）"]


@pytest.mark.parametrize("learns", [True, False])
def test_a_good_roll_is_not_told_as_a_failure(app, learns) -> None:
    """Told so, the model mostly does better. If not, a plain sentence says that it worked."""
    def says(key: str, context: dict[str, Any]) -> str:
        return "" if key == "after" else "椅子正中他的肩膀，他跌坐在地上。" if learns and context.get("reminders") and "roll" in context["actions"][0] else "他侧身一让，椅子砸空了。"
    _dice_say(app, lambda target: 2)
    table, session_id, _, llm = _alone(app, says=says)
    _say(app, table, session_id, llm, "我抄起椅子砸他脑袋。")
    told = _rolls(app, table, session_id, llm).timeline[-1].text
    assert ("跌坐在地上" if learns else "林舟得手了") in told and "砸空" not in told


def test_somebody_who_goes_home_is_not_led_into_the_yard(app) -> None:
    table, session_id, model, llm = _alone(app, goes_to="旅店后院的传声管")
    before = _saved(app, session_id).current_scene.scene_id
    now = _say(app, table, session_id, llm, "我不管了，离开旅店回家。")
    assert now.current_scene.scene_id == before and "那里不在这个故事里" in json.dumps(model.asked[-1][1], ensure_ascii=False)


def test_splitting_up_takes_everybody_one_way_first(app) -> None:
    table, session_id, model, llm = _alone(app, "last_goodnight")
    way = auto_table.exits(_saved(app, session_id))[0].title
    now = _say(app, table, session_id, llm, f"我们分头行动，你去警察局，我去{way}。")
    assert now.current_scene.title == way and "一直同路" in json.dumps(model.asked, ensure_ascii=False)


def test_the_second_look_finds_it_though_the_model_names_no_clue(app) -> None:
    _dice_say(app, lambda target: target + 3)
    table, session_id, _, llm = _alone(app, roll="侦查")

    def known(now: SessionState) -> int:
        return sum(is_clue_known_to_investigator(clue, actor_id=now.participants[0].actor_id) for clue in now.scenario.clues)
    _say(app, table, session_id, llm, "我搜搜柜台和登记簿。")
    first = _rolls(app, table, session_id, llm)
    now = _say(app, table, session_id, llm, "我把柜台和登记簿再搜一遍。")
    assert not pending_check_prompts(now) and known(now) > known(first)


def test_people_are_told_before_the_curtain_falls(app) -> None:
    _, session_id = _open_table(app, "whispering_guesthouse", 1)
    table = _seat(app, session_id, names=())
    llm = LocalLLMService(StandIn(3, picks=lambda key, choices: "不用掷" if key == "roll" else "不用" if key == "fright" else next((one for one in choices if one), "") if key in {"finds", "goes_to", "decision"} else None), enabled=True)
    said = 0
    while _wait_for_people(table, session_id, llm) != Kind.CLOSED and said < 40:
        way = auto_table.best_way_on(_saved(app, session_id))
        _say(app, table, session_id, llm, f"我查完第 {said} 处，" + (f"去{way.title}。" if way else "把该做的做了。"), wait=False)
        said += 1
    now = _saved(app, session_id)
    assert now.scenario_resolution is not None
    called = [number for number, event in enumerate(now.timeline) if "收尾之前还有一轮" in event.text]
    assert len(called) == 1 and any(event.actor_type == "investigator" for event in now.timeline[called[0]:]), "one more word for everybody"


def _wait_for_people(table: AutoTableService, session_id: str, llm: LocalLLMService) -> Kind:
    return next(kind for _ in range(40) if (kind := table.advance(session_id, llm).kind) in WAITING)


def _say(client: TestClient, table: AutoTableService, session_id: str, llm: LocalLLMService, text: str, *, wait: bool = True) -> SessionState:
    player = Seat(client, "林舟")
    player.open(f"/app/sessions/{session_id}/investigator/{_saved(client, session_id).participants[0].actor_id}")
    player.press("/action", action_text=text)
    if wait:
        _wait_for_people(table, session_id, llm)
    return _saved(client, session_id)


def test_what_an_ai_player_pays_for_tells_the_people_beside_it_nothing(app) -> None:
    """Alone it would keep its Luck when nothing is there. Next to a person it pays as anybody would who does not know."""
    _, session_id = _open_table(app, "midnight_archive", 2)
    table = _seat(app, session_id, names=("江宁",))
    llm = LocalLLMService(StandIn(1, picks=lambda key, choices: "侦查" if key == "roll" and "侦查" in choices else ""), enabled=True)
    app.app.state.session_service.dice_execution_backend = LocalDiceExecutionBackend(
        roller=lambda target, **given: next(roll for seed in range(9999) if (roll := roll_d100(target, **{**given, "seed": seed})).total == target + 3))
    person, other = (one.actor_id for one in _saved(app, session_id).participants)
    while next_step(_saved(app, session_id)).kind != Kind.PLAYERS:
        table.advance(session_id, llm)
    player = Seat(app, "林舟")
    player.open(f"/app/sessions/{session_id}/investigator/{person}")
    player.press("/action", action_text="我翻一翻桌上的登记簿。")
    while next_step(_saved(app, session_id)).kind != Kind.ROLL:
        table.advance(session_id, llm)
    for rulings in table._rulings[session_id].values():
        rulings.rulings["江宁"].finds = ""
    before = _saved(app, session_id).character_states[other].current_luck
    table.advance(session_id, llm)
    assert _saved(app, session_id).character_states[other].current_luck == before - 3


def test_being_asked_for_a_roll_tells_people_nothing(app) -> None:
    """If only full drawers were worth a roll, every roll would say “here is something”. Among AI players nobody minds."""
    _, session_id = _open_table(app, "midnight_archive", 2)
    table = _seat(app, session_id, names=("江宁",))
    llm = LocalLLMService(StandIn(1), enabled=True)
    while next_step(now := _saved(app, session_id)).kind != Kind.PLAYERS:
        table.advance(session_id, llm)
    said = next(action for action in now.authoritative_actions if action.actor_id == now.participants[1].actor_id)
    said = said.model_copy(update={"text": "我仔细查看抽屉里有没有东西。"})
    assert "侦查" in words.roll_choices(now, said, searching=False)
    seats = type(now.auto_table.seats)(person.actor_id for person in now.participants)
    alone = now.model_copy(update={"auto_table": now.auto_table.model_copy(update={"seats": seats})})
    assert words.all_ai(alone) and not words.all_ai(now)
    assert "侦查" not in words.roll_choices(alone, said, searching=False)


def test_players_who_never_decide_do_not_walk_to_and_fro_for_ever(app) -> None:
    """Two places that each wait for a decision: a table of AI players went back and forth between them without end."""
    ways = {"keeper_outcomes": [{"key": 1, "scene": 2, "title": "替磨坊主瞒下假账", "keeper_note": "瞒下了。"}, {"key": 2, "scene": 3, "title": "当面撕毁假账", "keeper_note": "撕了。"}],
            "endings": [{"key": 1, "title": "瞒下来了", "outcome": "partial", "epilogue": "没人再提。", "required_outcomes": [1], "required_clues": []},
                        {"key": 2, "title": "账清了", "outcome": "resolved", "epilogue": "账清了。", "required_outcomes": [2], "required_clues": []}]}
    _, session_id = _open_table(app, _own_module(app, **ways), 2)
    always_off = StandIn(2, picks=lambda key, choices: "" if key == "decision" else next(filter(None, choices), "") if key == "goes_to" else None)
    done = _play(_seat(app, session_id), session_id, always_off, steps=200)
    assert done[-1] == Kind.CLOSED and _saved(app, session_id).scenario_resolution.conclusion_title == "账清了"


def test_a_way_to_fail_at_the_door_neither_keeps_them_there_nor_ends_it_early(app) -> None:
    _, session_id = _open_table(app, _own_module(app), 2)
    now = _saved(app, session_id)
    assert not auto_table.decisions_here(now), "two of the three places have not been seen yet"
    assert not auto_table.decisions_here(now, "我去前厅看看磨坊主顾三。"), "naming a person is not letting him go"
    assert [beat.title for beat in auto_table.decisions_here(now, "算了，放任他逃走吧。")] == ["放任磨坊主逃走"]
    assert [beat.title for beat in auto_table.decisions_here(now, "我当面把假账撕毁。")] == ["当面撕毁假账"]
    beat = next(beat for beat in now.scenario.beats if beat.title == "放任磨坊主逃走")
    beat.title = "没能拦住逃走的磨坊主"
    assert not auto_table.decisions_here(now, "拦住他，别让磨坊主逃走！")
    _play(_seat(app, session_id), session_id, StandIn(2, picks=lambda key, choices: "" if key == "decision" and "放任磨坊主逃走" in choices else None))
    now = _saved(app, session_id)
    assert now.scenario_resolution.conclusion_title == "账清了"
    assert all(now.canonical_state.scene_runtime[scene.scene_id].entry_count for scene in now.scenario.scenes), "every place was opened, one after the other"
