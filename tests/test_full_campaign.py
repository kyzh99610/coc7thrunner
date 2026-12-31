"""Whole evenings, from the front page to the ending, played with the buttons on the pages and nothing else."""
from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
import random
import re

from fastapi.testclient import TestClient
import pytest

from coc_runner.api.setup_scenarios import SETUP_SCENARIOS
from coc_runner.config import Settings
from coc_runner.domain import dice
from coc_runner.domain.models import ScenarioConclusion, SessionState, SessionStatus
from coc_runner.main import create_app
from tests.table import Form, Page, Seat
from tests.test_web_session_role_access import _network_client

NAMES = ("林舟", "江宁", "周叙", "沈宜")
#: The ending a party works towards when it is not the first one, and what else has to happen on the way.
GOALS = {"last_goodnight": 1, "three_minute_tide": 4}
ALSO = {"fog_harbor_bells": {"beat.fog_harbor_rescue"}}


class _SeededDice:
    """The same evening every time: dice without a seed of their own take the next one from here."""

    def __init__(self, seed: str) -> None:
        self.source = random.Random(seed)

    def Random(self, seed: int | None = None) -> random.Random:
        return random.Random(self.source.random() if seed is None else seed)


class Campaign:
    def __init__(self, settings: Settings, template: str, players: int) -> None:
        self.settings, self.luck = settings, random.Random(template)
        self.seats: dict[str, Seat] = {}
        self.app = create_app(settings)
        self.keeper = Seat(TestClient(self.app).__enter__(), "主持人")
        self.keeper.open("/app")
        self.keeper.open("/app/setup")
        self._sit_down(self.keeper.press("/app/setup", scenario_template=template, keeper_name="老赵", **{
            f"investigator_{index}_name": name for index, name in enumerate(NAMES[:players], 1)}))

    def _sit_down(self, lobby: Page) -> None:
        """Everybody opens the link they were sent and types in their own code."""
        self.base = re.search(r"/app/sessions/[^/?#]+", lobby.url)[0]
        codes = [line for line in lobby.lines if re.fullmatch("[0-9a-f]{64}", line)]
        people = [person for person in self.state().participants if person.kind == "human"]
        for person, code in zip(people, codes, strict=True):
            seat = self.seats.get(person.actor_id) or Seat(_network_client(self.app).__enter__(), person.display_name)
            seat.open(f"{self.base}/join")
            assert code not in seat.press("/join", code=code).html
            self.seats[person.actor_id] = seat

    def leave(self) -> None:
        for seat in (self.keeper, *self.seats.values()):
            seat.browser.__exit__(None, None, None)

    def restart(self) -> None:
        """The program is closed and opened again; the browsers keep their cookies."""
        self.leave()
        self.app = create_app(self.settings)
        for seat, browser in [(self.keeper, TestClient(self.app)), *((seat, _network_client(self.app)) for seat in self.seats.values())]:
            browser.cookies = seat.browser.cookies
            seat.browser = browser.__enter__()

    def state(self) -> SessionState:
        return self.app.state.session_service.repository.get(self.base.rsplit("/", 1)[1])

    def desk(self) -> Page:
        return self.keeper.open(f"{self.base}/keeper")

    def own_page(self, actor: str) -> Page:
        return self.seats[actor].open(f"{self.base}/investigator/{actor}")

    def _about(self, ending: str, action: str) -> Form:
        """The Keeper's form of this kind that belongs to what this player just did."""
        found = [form for form in self.desk().forms if ending in form.action and any(c.value == action for c in form.controls)]
        assert found, f"no {ending} for {action}"
        return found[0]

    def declare(self, actor: str, text: str) -> str:
        self.own_page(actor)
        self.seats[actor].press("/action", action_text=text)
        return [action for action in self.state().authoritative_actions if action.actor_id == actor][-1].action_id

    def roll(self, actor: str, action: str) -> None:
        form = self._about("/keeper/check-prompts", action)
        skills = next(control.options for control in form.controls if control.name == "check_selection")
        self.keeper.send(form, check_selection=self.luck.choice(skills))
        assert self.own_page(actor).has("/requested-check")
        self.seats[actor].press("/requested-check")

    def give(self, clue: str, action: str) -> None:
        form = self._about(f"/clues/{clue}/", action)
        self.keeper.send(form, outcome="shared_with_party", result_narration="翻过这一页，日期对不上。")

    def narrate(self, text: str, *actions: str, **more: object) -> None:
        self.desk()
        self.keeper.press("/keeper/narration", narration_text=text, **{f"resolve_player_action__{action}": True for action in actions}, **more)

    def travel(self, scene: str) -> None:
        self.desk()
        self.keeper.press("/keeper/scene-transition", target_scene_id=scene, expected=(200, 400, 409))
        if self.keeper.status != 200:
            assert "还没开放" in self.keeper.page.text or "条件" in self.keeper.page.text, self.keeper.page.said
            self.desk()
            self.keeper.press("/keeper/scene-transition", target_scene_id=scene, keeper_override_confirmed=True)
        assert self.state().current_scene.scene_id == scene

    def search_here(self) -> None:
        """Everything the module hides at this place, one player at a time."""
        while True:
            state = self.state()
            here = next(scene for scene in state.scenario.scenes if scene.scene_id == state.current_scene.scene_id)
            hidden = [clue for clue in state.scenario.clues if clue.status == "undiscovered" and clue.clue_id in here.linked_clue_ids]
            if not hidden:
                return
            actor = self.luck.choice(list(self.seats))
            action = self.declare(actor, f"我在{here.title}四处看看，想弄清楚这里发生过什么。")
            assert hidden[0].text not in self.own_page(actor).html, "nobody knows a clue before it is given"
            if self.luck.random() < .6:
                self.roll(actor, action)
            self.give(hidden[0].clue_id, action)
            assert hidden[0].title in self.own_page(self.luck.choice(list(self.seats))).text

    def settle_here(self, wanted: set[str]) -> None:
        """Things that have to happen for the ending, if this is the place for them: the players say it, the Keeper agrees."""
        for beat in self.state().scenario.beats:
            state = self.state()
            here = state.current_scene.scene_id
            if (beat.beat_id not in wanted or beat.beat_id in state.progress_state.completed_beats
                    or beat.keeper_outcome and beat.keeper_outcome.scene_id != here):
                continue
            alone = beat.keeper_outcome and beat.keeper_outcome.requires_player_declaration
            actions = [self.declare(actor, f"我来做这件事：{beat.title}。") for actor in list(self.seats)[:1 if alone else None]]
            offers = {option for control in self.desk().form("/keeper/narration").controls
                      if control.name == "confirmed_beat_id" for option in control.options}
            self.narrate("他们把这件事做完了。" if beat.beat_id in offers else "还差一点，得先弄清别的事。", *actions,
                         **{"confirmed_beat_id": beat.beat_id} if beat.beat_id in offers else {})

    def finish(self, ending: ScenarioConclusion) -> None:
        forms = [form for form in self.desk().forms if form.action.endswith("/keeper/scenario-resolution")]
        chosen = next(form for form in forms if any(control.value == ending.conclusion_id for control in form.controls))
        assert "override_reason" not in chosen.names, "everything this ending asks for has happened"
        self.keeper.send(chosen, keeper_note="下次记得问那张收据。")
        assert self.state().status == SessionStatus.COMPLETED

    def grow(self) -> None:
        """Between two evenings everyone rolls for the skills they used."""
        self.desk()
        self.keeper.press("/keeper/development/open", interval_label="散场以后", luck_recovery_enabled=True)
        for actor, seat in self.seats.items():
            while self.own_page(actor).has("/development/skill"):
                seat.press("/development/skill")
            seat.press("/development/luck")
            assert "你的成长做完了" in self.own_page(actor).text
        self.desk()
        self.keeper.press("/keeper/development/close")

    def next_module(self, template: str) -> None:
        """The same people at the same table, in another place."""
        before = {person.actor_id: person.character for person in self.state().participants if person.kind == "human"}
        self.desk()
        new = re.search(r"/app/sessions/[^/?#]+", self.keeper.press("/keeper/follow-up", scenario_template=template).url)[0]
        for actor, seat in self.seats.items():
            seat.open(next(href for href, words in self.own_page(actor).links if words.startswith("进入第")))
            assert seat.press("/join", button="continue-previous").url.startswith(f"{seat.browser.base_url}{new}/investigator/{actor}")
        self.base = new
        after = {person.actor_id: person.character for person in self.state().participants if person.kind == "human"}
        assert {actor: card.name for actor, card in before.items()} == {actor: card.name for actor, card in after.items()}


@pytest.fixture
def evening(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest) -> Iterator[Campaign]:
    template, players = request.param
    monkeypatch.setattr(dice, "random", _SeededDice(f"{template}-{players}"))
    campaign = Campaign(Settings(db_url=f"sqlite:///{(tmp_path / 'evening.db').as_posix()}"), template, players)
    yield campaign
    campaign.leave()


def play_through(evening: Campaign, name: str) -> None:
    module = evening.state().scenario
    goal = module.conclusions[GOALS.get(name, 0)]
    wanted = {*goal.required_completed_beat_ids, *next(iter(goal.alternative_keeper_outcome_routes), []), *ALSO.get(name, ())}
    evening.keeper.press("/keeper/lifecycle")
    for round_ in range(2):
        for index, scene in enumerate(module.scenes):
            if round_ and wanted <= set(evening.state().progress_state.completed_beats):
                break
            if scene.scene_id != evening.state().current_scene.scene_id:
                evening.travel(scene.scene_id)
            evening.search_here()
            evening.settle_here(wanted)
            if index == 1 and not round_:
                evening.restart()
    evening.finish(goal)


@pytest.mark.parametrize("evening", [
    (scenario.template_id, 1 + index % 4) for index, scenario in enumerate(SETUP_SCENARIOS)
], indirect=True, ids=lambda param: f"{param[0]}-{param[1]}")
def test_every_module_can_be_played_to_a_good_ending(evening: Campaign, request: pytest.FixtureRequest) -> None:
    play_through(evening, request.node.callspec.params["evening"][0])


@pytest.mark.parametrize("evening", [("whispering_guesthouse", 2)], indirect=True)
def test_the_same_people_play_a_second_module(evening: Campaign) -> None:
    play_through(evening, "whispering_guesthouse")
    first = evening.base
    evening.grow()
    evening.next_module("fog_harbor_bells")
    assert evening.base != first
    evening.keeper.press("/keeper/lifecycle")
    evening.search_here()
    for actor, seat in evening.seats.items():
        seat.open(f"{evening.base}/investigator/{actor}/case-history")
        assert "雾港旅店的低语" in seat.page.text
