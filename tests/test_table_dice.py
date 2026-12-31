"""Dice for their own sake, and the Keeper's rolls behind the screen."""
from __future__ import annotations

from random import Random
import re
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from coc_runner.domain.models import SessionState, ViewerRole
from coc_runner.domain.table_dice import normal_expression, throw_table_dice
from tests.helpers import part
from tests.test_keeper_supervised_clue_discovery_resolution import KEEPER_ID, _start_session
from tests.test_keeper_supervised_firearm_combat import _use_rolls


@pytest.fixture
def table(client: TestClient) -> str:
    return _start_session(client)


def _session(client: TestClient, session_id: str) -> SessionState:
    return client.app.state.session_service.repository.get(session_id)


def _seen_by(client: TestClient, session_id: str, actor_id: str | None = None) -> str:
    return client.app.state.session_service.get_session_view(
        session_id, viewer_role=ViewerRole.INVESTIGATOR if actor_id else ViewerRole.KEEPER, viewer_id=actor_id,
    ).model_dump_json()


def _throw(client: TestClient, session_id: str, who: str, *, status: int = 200, **fields: str) -> str:
    keeper = who == KEEPER_ID
    page = f"/app/sessions/{session_id}/" + ("keeper" if keeper else f"investigator/{who}")
    answer = client.post(f"{page}/dice", data={
        "throw_key": uuid4().hex, **({"operator_id": who} if keeper else {}), **fields})
    assert answer.status_code == status, answer.text
    return answer.text


@pytest.mark.parametrize(("written", "meant"), [
    ("1D6", "1d6"), (" d100 ", "1d100"), ("２Ｄ６＋１", "2d6+1"), ("3d6-1d4 + 2", "3d6-1d4+2")])
def test_a_throw_may_be_written_as_people_write_it(written: str, meant: str) -> None:
    assert normal_expression(written) == meant


@pytest.mark.parametrize("written", ["", "5", "很多", "0d6", "1d1", "21d6", "1d6*2", "1d6+", "1d99999", "1d6+1d6+1d6+1d6+1d6+1d6+1d6"])
def test_what_is_not_a_throw_is_said_so(written: str) -> None:
    with pytest.raises(ValueError, match="骰子"):
        normal_expression(written)


def test_a_throw_adds_up() -> None:
    for seed in range(200):
        thrown = throw_table_dice("2d6-1d4+3", Random(seed))
        first, second, third = thrown.faces
        assert 1 <= first <= 6 and 1 <= second <= 6 and 1 <= third <= 4
        assert thrown.total == first + second - third + 3
        assert thrown.working == f"{first}＋{second}－{third}＋3"


def test_the_keeper_throws_in_secret_or_for_all(client: TestClient, table: str) -> None:
    before = _session(client, table).state_version
    page = _throw(client, table, KEEPER_ID, expression="1d6", reason="离涨潮还有几小时", hidden="true")
    assert "离涨潮还有几小时" in page and "只有主持人看得到" in page
    assert _session(client, table).state_version == before + 1
    assert "离涨潮还有几小时" in _seen_by(client, table)
    assert "离涨潮还有几小时" not in _seen_by(client, table, "investigator-1")
    _throw(client, table, KEEPER_ID, die="1d3", expression="1d100", reason="谁先被看见")
    event = _session(client, table).timeline[-1]
    assert re.fullmatch(r"主持人掷 1d3（谁先被看见）：[123]。", event.text)
    assert "谁先被看见" in _seen_by(client, table, "investigator-2")


def test_a_player_throws_for_the_table_or_for_the_keeper(client: TestClient, table: str) -> None:
    page = _throw(client, table, "investigator-1", expression="2d6+1", reason="口袋里的硬币")
    assert "口袋里的硬币" in part(page, "investigator-recent-visible-events")
    assert "口袋里的硬币" in _seen_by(client, table, "investigator-2")
    _throw(client, table, "investigator-1", expression="1d100", reason="我在说谎", hidden="true")
    assert "我在说谎" in _seen_by(client, table) and "我在说谎" in _seen_by(client, table, "investigator-1")
    assert "我在说谎" not in _seen_by(client, table, "investigator-2")


def test_pressing_twice_throws_once(client: TestClient, table: str) -> None:
    key = uuid4().hex
    first = _throw(client, table, "investigator-1", expression="1d1000", throw_key=key)
    second = _throw(client, table, "investigator-1", expression="1d1000", throw_key=key)
    thrown = [e for e in _session(client, table).timeline if e.structured_payload.get("throw_key") == key]
    assert len(thrown) == 1
    assert all(f"掷出 {thrown[0].structured_payload['total']}" in page for page in (first, second))


def test_a_bad_throw_changes_nothing(client: TestClient, table: str) -> None:
    before = _session(client, table)
    assert "骰子要写成 1d6" in _throw(client, table, "investigator-1", status=400, expression="一把")
    _throw(client, table, "investigator-9", status=400, expression="1d6")
    client.post(f"/app/sessions/{table}/keeper/dice", data={
        "operator_id": "investigator-1", "throw_key": uuid4().hex, "expression": "1d6"})
    assert _session(client, table) == before


def test_the_keeper_rolls_for_them_without_telling(client: TestClient, table: str) -> None:
    keeper = f"/app/sessions/{table}/keeper"
    assert "我来暗骰" in client.get(keeper).text
    asked = {"operator_id": KEEPER_ID, "check_selection": "attribute:intelligence", "difficulty": "hard",
             "dice_modifier": "normal", "reason": "他看出来了吗"}
    value = _session(client, table).participants[0].character.attributes.intelligence
    _use_rolls(client, value, 1)
    answer = client.post(f"{keeper}/hidden-checks", data={
        **asked, "call_actor__investigator-1": "true", "call_actor__investigator-2": "true",
        "expected_state_version": str(_session(client, table).state_version)})
    assert answer.status_code == 200, answer.text
    assert "没到要求的难度" in answer.text and "玩家看不到这次暗骰" in answer.text
    session = _session(client, table)
    rolls = session.timeline[-1].structured_payload["rolls"]
    assert [(one["success"], one["outcome"]) for one in rolls] == [(False, "success"), (True, "critical_success")]
    for actor in ("investigator-1", "investigator-2"):
        assert "他看出来了吗" not in _seen_by(client, table, actor)
        assert "他看出来了吗" not in client.get(f"/app/sessions/{table}/investigator/{actor}").text
    stale = client.post(f"{keeper}/hidden-checks", data={
        **asked, "call_actor__investigator-1": "true", "expected_state_version": str(session.state_version - 1)})
    assert stale.status_code == 409
