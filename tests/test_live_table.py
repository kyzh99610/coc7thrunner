"""An open page follows the table: who may ask, what the answer holds, and that asking changes nothing."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import ExitStack
from dataclasses import dataclass
from html import unescape
from pathlib import Path
import re
from threading import Timer
from time import monotonic

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from coc_runner.config import Settings
from coc_runner.domain.models import SessionState
from coc_runner.main import create_app
from tests.helpers import prepare_turn_draft
from tests.test_paused_turn_reentry import _role
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


SEATS = ("investigator-1", "investigator-2")
IN_PLACE = {"X-CoC-Table": "1"}


@dataclass
class Table:
    app: FastAPI
    sid: str
    keeper: TestClient
    players: dict[str, TestClient]
    stranger: TestClient

    @property
    def state(self) -> SessionState:
        return self.app.state.session_service.repository.get(self.sid)

    def page(self, seat: str) -> str:
        return f"/app/sessions/{self.sid}/investigator/{seat}"

    def form(self, seat: str) -> dict[str, str]:
        html = self.players[seat].get(self.page(seat)).text
        form = html.split(f'action="{self.page(seat)}/action"', 1)[1].split("</form>", 1)[0]
        return {name: unescape(value) for name, value in re.findall(r'type="hidden" name="([^"]+)" value="([^"]*)"', form)}

    def act(self, seat: str, form: dict[str, str], text: str, **headers: str):
        return self.players[seat].post(
            self.page(seat) + "/action", data=form | {"action_text": text}, headers=headers, follow_redirects=False,
        )

    def lifecycle(self, target: str):
        now = self.state
        return self.keeper.post(f"/app/sessions/{self.sid}/keeper/lifecycle", follow_redirects=False, data={
            "operator_id": now.keeper_id, "expected_state_version": now.state_version, "target_status": target,
        })


@pytest.fixture
def table(tmp_path: Path) -> Iterator[Table]:
    app = create_app(Settings(db_url=f"sqlite:///{(tmp_path / 'table.sqlite').as_posix()}", local_llm_enabled=False))
    with TestClient(app), ExitStack() as clients:
        keeper, *others = [clients.enter_context(_network_client(app)) for _ in range(4)]
        for client in (keeper, *others):
            client.headers["origin"] = LOCAL_ORIGIN
        keeper.get("/app/setup")
        created = keeper.post("/app/setup", follow_redirects=False, data={
            "keeper_name": "主持人", "scenario_template": "whispering_guesthouse",
            "investigator_1_name": "林舟", "investigator_2_name": "周岚",
        })
        assert created.status_code == 303
        sid = created.headers["location"].split("/")[3]
        assert keeper.get(f"/app/sessions/{sid}/keeper").status_code == 200
        ready = Table(app, sid, keeper, dict(zip(SEATS, others[:2], strict=True)), others[2])
        assert ready.lifecycle("active").status_code == 303
        for seat, player in ready.players.items():
            _role(player, sid, seat, app.state.session_role_access.code_for(sid, seat))
        yield ready


def test_asking_answers_with_the_version_and_writes_nothing(table: Table) -> None:
    before = table.state
    for client, path in ((table.keeper, f"/app/sessions/{table.sid}/changes"),
                         (table.players[SEATS[0]], table.page(SEATS[0]) + "/changes")):
        for since in (0, before.state_version):
            answer = client.get(path, params={"since": since})
            assert answer.status_code == 200 and answer.json() == {"version": before.state_version}
            assert answer.headers["cache-control"] == "no-store"
    assert table.state == before


def test_a_waiting_page_hears_about_a_change_at_once(table: Table) -> None:
    form = table.form(SEATS[1])
    since = table.state.state_version
    later = Timer(0.4, table.act, (SEATS[1], form, "我去看看账本。"))
    later.start()
    began = monotonic()
    answer = table.keeper.get(f"/app/sessions/{table.sid}/changes", params={"since": since, "wait": 15})
    later.join()
    assert answer.json()["version"] > since and monotonic() - began < 10


def test_a_quiet_table_answers_when_the_wait_is_over(table: Table) -> None:
    since = table.state.state_version
    began = monotonic()
    answer = table.keeper.get(f"/app/sessions/{table.sid}/changes", params={"since": since, "wait": 0.6})
    assert answer.json() == {"version": since} and monotonic() - began >= 0.6


def test_each_seat_may_only_ask_about_its_own_page(table: Table) -> None:
    first, second = (table.players[seat] for seat in SEATS)
    keeper_changes = f"/app/sessions/{table.sid}/changes"
    assert first.get(table.page(SEATS[0]) + "/changes").status_code == 200
    assert second.get(table.page(SEATS[0]) + "/changes").status_code == 403
    for client in (first, second, table.stranger):
        refused = client.get(keeper_changes)
        assert refused.status_code == 403 and "version" not in refused.text
    assert table.stranger.get(table.page(SEATS[0]) + "/changes").status_code == 403


@pytest.mark.parametrize("query", [{"since": -1}, {"since": "x"}, {"wait": -1}, {"wait": 21}])
def test_impossible_questions_are_refused(table: Table, query: dict[str, object]) -> None:
    assert table.keeper.get(f"/app/sessions/{table.sid}/changes", params=query).status_code in {400, 422}


def test_unknown_table_is_reported_as_missing(client: TestClient) -> None:
    assert client.get("/app/sessions/session-missing/changes").status_code == 404


def test_background_submission_gets_the_address_instead_of_a_redirect(table: Table) -> None:
    plain, in_place = table.form(SEATS[0]), table.form(SEATS[1])
    redirected = table.act(SEATS[0], plain, "我留在前厅。")
    assert redirected.status_code == 303 and "x-coc-location" not in redirected.headers
    answered = table.act(SEATS[1], in_place, "我上楼。", **IN_PLACE)
    assert answered.status_code == 204 and not answered.content and "location" not in answered.headers
    assert answered.headers["x-coc-location"].startswith(table.page(SEATS[1]))
    shown = table.players[SEATS[1]].get(answered.headers["x-coc-location"], headers=IN_PLACE)
    assert shown.status_code == 200 and "我上楼。" in shown.text


def test_a_refused_background_submission_explains_itself_and_changes_nothing(table: Table) -> None:
    form = table.form(SEATS[0])
    before = table.state
    refused = table.act(SEATS[0], form, "  ", **IN_PLACE)
    assert refused.status_code in {400, 422} and "x-coc-location" not in refused.headers
    assert table.state == before


def test_my_open_form_survives_what_others_do(table: Table) -> None:
    forms = {seat: table.form(seat) for seat in SEATS}
    assert table.act(SEATS[0], forms[SEATS[0]], "我检查门锁。").status_code == 303
    assert table.act(SEATS[1], forms[SEATS[1]], "我翻登记簿。").status_code == 303
    saved = table.state
    assert table.act(SEATS[1], forms[SEATS[1]], "我翻登记簿。").status_code == 409
    assert table.state == saved


def test_my_open_form_is_refused_once_the_table_is_paused(table: Table) -> None:
    form = table.form(SEATS[0])
    assert table.lifecycle("paused").status_code == 303
    before = table.state
    refused = table.act(SEATS[0], form, "我检查门锁。")
    assert refused.status_code in {400, 409} and table.state == before


def test_private_words_and_waiting_drafts_stay_off_other_pages(table: Table) -> None:
    secret, draft = "我悄悄把钥匙收进口袋。", "钥匙上刻着一个陌生的房号。"
    first, second = (table.players[seat] for seat in SEATS)
    assert table.act(SEATS[0], table.form(SEATS[0]) | {"private_action": "true"}, secret).status_code == 303
    prepare_turn_draft(table.keeper, table.sid, text=draft, scope="investigator_private", visible_to=[SEATS[0]])
    assert secret in first.get(table.page(SEATS[0])).text
    assert secret not in second.get(table.page(SEATS[1])).text
    keeper = table.keeper.get(f"/app/sessions/{table.sid}/keeper").text
    assert secret in keeper and draft in keeper
    for seat, player in table.players.items():
        assert draft not in player.get(table.page(seat)).text
