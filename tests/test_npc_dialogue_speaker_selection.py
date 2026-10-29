from __future__ import annotations

from html import unescape
import re

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.models import KeeperNpcStateRequest, PlayerActionRequest
from tests.test_keeper_supervised_npc_conversations import _setup, _snapshot, _record, SOURCE_ID, KEEPER_ID
from tests.test_keeper_supervised_npc_conversation_actions import _question, _session
from tests.test_keeper_supervised_npc_dialogue import _reply
from tests.test_keeper_supervised_npc_registration import _register


CHOICE_LABEL = "请选择实际回应的人物"


def _pair(client: TestClient, count: int = 4, *, second_name: str = "封箱护工") -> tuple[str, str]:
    first = _setup(client, count)
    assert _register(client, SOURCE_ID, expected_state_version=_snapshot(client)["state_version"],
        operator_id=KEEPER_ID, name=second_name, introduce_now=True, introduction_confirmed=True,
    ).status_code == 200
    second = next(npc["npc_id"] for npc in _snapshot(client)["scenario"]["npcs"] if npc["name"] == second_name)
    return first, second


def _ordinary_question(client: TestClient, actor: str = "investigator-2") -> str:
    return client.app.state.session_service.submit_player_action(SOURCE_ID, PlayerActionRequest(
        actor_id=actor, expected_state_version=_snapshot(client)["state_version"],
        action_text="我向封箱护工核对交接编号，不请其他人替他回答。",
    )).authoritative_action.action_id


def _options(html: str, source: str) -> list[tuple[str, bool, str]]:
    card = re.search(rf'<article[^>]*class="[^"]*npc-dialogue-question[^"]*"[^>]*data-source-action-id="{re.escape(source)}"[^>]*>(.*?)</article>', html, re.S)
    assert card
    select = re.search(r'<select name="npc_id"[^>]*>(.*?)</select>', card[1], re.S)
    assert select
    return [(unescape(re.search(r'value="([^"]*)"', attrs)[1]), bool(re.search(r'\bselected\b', attrs)), unescape(label))
            for attrs, label in re.findall(r'<option\b([^>]*)>(.*?)</option>', select[1], re.S)]


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_multiple_possible_speakers_require_a_real_choice_not_list_order(client: TestClient, count: int) -> None:
    first, second = _pair(client, count)
    source = _ordinary_question(client, "investigator-1" if count == 1 else "investigator-2")
    before = _snapshot(client)
    page = client.get(f"/app/sessions/{SOURCE_ID}/keeper")
    options = _options(page.text, source)
    assert options[0] == ("", True, CHOICE_LABEL)
    assert {value for value, _, _ in options[1:]} == {first, second}
    assert not any(selected for _, selected, _ in options[1:])
    assert "不会按列表顺序或台词文字自动代选" in page.text
    assert _snapshot(client) == before


@pytest.mark.parametrize("npc_id", [None, "", " \t"])
def test_omitted_speaker_keeps_answer_as_working_copy_and_does_not_close_question(
    client: TestClient, npc_id: str | None,
) -> None:
    _pair(client)
    source = _ordinary_question(client)
    before = _snapshot(client)
    text = '护工的未提交原话 <img src=x onerror="bad()">'
    data = {"operator_id": KEEPER_ID, "expected_state_version": before["state_version"],
            "source_player_action_id": source, "kind": "statement", "text": text, "dialogue_confirmed": "true"}
    if npc_id is not None:
        data["npc_id"] = npc_id
    response = client.post(f"/app/sessions/{SOURCE_ID}/keeper/npc-dialogue-resolution", data=data)
    assert response.status_code == 400
    assert "请选择实际回应的人物；回答尚未保存。" in response.text
    assert "未提交的 NPC 回答" in response.text and "护工的未提交原话 &lt;img" in response.text
    assert text not in response.text
    assert _options(response.text, source)[0] == ("", True, CHOICE_LABEL)
    assert _snapshot(client) == before
    assert source in inspect_player_turn(_session(client)).source_action_ids


def test_explicit_second_speaker_is_saved_with_correct_name_and_only_once(client: TestClient) -> None:
    first, second = _pair(client)
    source = _ordinary_question(client)
    version = _snapshot(client)["state_version"]
    response = _reply(client, second, source, text="我只搬过封箱，没有打开看里面的材料。")
    assert response.status_code == 200
    saved = _snapshot(client)
    record = saved["npc_conversations"][-1]
    assert record["npc_id"] == second and record["npc_name"] == "封箱护工"
    assert record["npc_id"] != first
    assert saved["authoritative_actions"][-1]["structured_action"]["npc_id"] == second
    assert _reply(client, first, source, expected_state_version=str(version)).status_code == 409
    assert _snapshot(client) == saved


def test_one_unambiguous_speaker_keeps_short_path(client: TestClient) -> None:
    npc = _setup(client, 4)
    source = _ordinary_question(client)
    options = _options(client.get(f"/app/sessions/{SOURCE_ID}/keeper").text, source)
    assert [value for value, _, _ in options] == [npc]


def test_explicit_reference_keeps_its_speaker_selected_even_when_not_first(client: TestClient) -> None:
    _, second = _pair(client)
    assert _record(client, second).status_code == 200
    record = _snapshot(client)["npc_conversations"][-1]
    assert _question(client, record["record_id"]).status_code == 200
    source = inspect_player_turn(_session(client)).source_actions[0].action_id
    options = _options(client.get(f"/app/sessions/{SOURCE_ID}/keeper").text, source)
    assert [(value, selected) for value, selected, _ in options if selected] == [(second, True)]


def test_absent_referenced_speaker_does_not_silently_select_the_other_person(client: TestClient) -> None:
    first, second = _pair(client)
    assert _record(client, first).status_code == 200
    record = _snapshot(client)["npc_conversations"][-1]
    client.app.state.session_service.update_keeper_npc_state(SOURCE_ID, first, KeeperNpcStateRequest(
        operator_id=KEEPER_ID, expected_state_version=_snapshot(client)["state_version"],
        stance="已离场", known_to_investigators=True, present_in_current_scene=False,
        public_note="值班员暂时离开，护工仍在。", update_confirmed=True,
    ))
    assert _question(client, record["record_id"]).status_code == 200
    source = inspect_player_turn(_session(client)).source_actions[0].action_id
    options = _options(client.get(f"/app/sessions/{SOURCE_ID}/keeper").text, source)
    assert options[0] == ("", True, CHOICE_LABEL)
    assert [value for value, _, _ in options[1:]] == [second]


def test_speaker_labels_are_escaped_and_never_inferred_from_free_text(client: TestClient) -> None:
    name = '护工 <img src=x onerror="bad()">'
    first, second = _pair(client, second_name=name)
    source = _ordinary_question(client)
    page = client.get(f"/app/sessions/{SOURCE_ID}/keeper")
    options = _options(page.text, source)
    assert options[0] == ("", True, CHOICE_LABEL)
    assert {value for value, _, _ in options[1:]} == {first, second}
    assert name not in page.text and "护工 &lt;img" in page.text
