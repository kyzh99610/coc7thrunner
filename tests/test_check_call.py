"""The Keeper can call for a roll nobody asked for: a Listen for the whole table, or Luck."""
from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.check_call import pending_check_calls
from coc_runner.application.luck_spend_workflow import luck_spend_opportunities
from coc_runner.application.player_turn_resolution import build_player_turn_token, inspect_player_turn
from coc_runner.domain.models import SessionState, VisibilityScope
from tests.helpers import part, pushable_rule_check_receipts
from tests.table import Page
from tests.test_keeper_supervised_combined_skill_check import RecordingDiceBackend
from tests.test_keeper_supervised_clue_discovery_resolution import KEEPER_ID, _start_session

ONE, TWO = "investigator-1", "investigator-2"


def _state(client: TestClient, sid: str) -> SessionState:
    return client.app.state.session_service.repository.get(sid)


def _call(client: TestClient, sid: str, check: str = "skill:聆听", *actors: str, **extra: str):
    return client.post(f"/app/sessions/{sid}/keeper/check-calls", follow_redirects=False, data={
        "operator_id": KEEPER_ID, "expected_state_version": _state(client, sid).state_version, "check_selection": check,
        **{f"call_actor__{actor}": "true" for actor in actors or (ONE, TWO)}, **extra})


def _answer(client: TestClient, sid: str, actor: str, action_id: str | None = None):
    path = f"/app/sessions/{sid}/investigator/{actor}"
    if action_id is None:
        action_id = re.search(r'name="check_call_action_id" value="([^"]+)"', client.get(path).text)[1]
    return client.post(path + "/requested-check", data={"check_call_action_id": action_id}, follow_redirects=False)


def _dice(client: TestClient, *totals: int) -> RecordingDiceBackend:
    backend = client.app.state.session_service.dice_execution_backend = RecordingDiceBackend(*totals)
    return backend


def _declare(client: TestClient, sid: str, actor: str, text: str = "我去看看窗外。", **extra: str):
    return client.post(f"/app/sessions/{sid}/investigator/{actor}/action", follow_redirects=False, data={
        "action_text": text, "expected_state_version": _state(client, sid).state_version, **extra})


def test_everyone_rolls_a_called_listen_and_one_narration_closes_it(client: TestClient) -> None:
    sid = _start_session(client)
    backend = _dice(client, 12, 88)
    page = part(client.get(f"/app/sessions/{sid}/keeper").text, "keeper-check-requests")
    assert "让大家掷一次骰" in page and "幸运" in page
    assert _call(client, sid, reason="楼上传来一声闷响。").status_code == 303
    assert not backend.requests, "asking never rolls"
    calls = pending_check_calls(_state(client, sid))
    assert [call.structured_action["target_actor_id"] for call in calls] == [ONE, TWO]

    mine = part(client.get(f"/app/sessions/{sid}/investigator/{ONE}").text, "investigator-requested-checks")
    assert "主持人要你掷聆听" in mine and "楼上传来一声闷响。" in mine
    # Both press at the same moment: the second page is a few changes behind and still counts.
    assert _answer(client, sid, ONE).status_code == 303
    assert _answer(client, sid, TWO, calls[1].action_id).status_code == 303
    assert len(backend.requests) == 2 and not pending_check_calls(_state(client, sid))

    batch = inspect_player_turn(_state(client, sid))
    assert {action.actor_id for action in batch.source_actions} == {ONE, TWO}
    assert len(batch.rule_check_receipts) == 2
    told = client.post(f"/app/sessions/{sid}/keeper/narration", follow_redirects=False, data={
        "operator_id": KEEPER_ID, "expected_state_version": _state(client, sid).state_version,
        "narration_text": "你们听见楼板吱呀作响。", "narration_confirmed": "true", "visibility_scope": "public",
        **{f"resolve_player_action__{action.action_id}": "true" for action in batch.source_actions}})
    assert told.status_code == 303
    assert not inspect_player_turn(_state(client, sid)).source_actions


def test_a_usual_roll_is_one_tap_for_whoever_is_ticked(client: TestClient) -> None:
    sid = _start_session(client)
    page = Page(client.get(f"/app/sessions/{sid}/keeper").text)
    form = page.form("/keeper/check-calls", having=["check_selection", f"call_actor__{ONE}"])
    offered = [button.value for button in form.buttons if button.name == "quick_check"]
    assert "skill:侦查" in offered and "skill:聆听" in offered
    assert not form.buttons[0].name, "Enter sends the chosen skill, not the first one-tap roll"
    assert set(offered) <= set(next(one for one in form.controls if one.name == "check_selection").options)
    # The list below still says "choose one": the button that was pressed decides.
    assert _call(client, sid, "", TWO, quick_check="skill:侦查").status_code == 303
    (call,) = pending_check_calls(_state(client, sid))
    assert (call.structured_action["target_actor_id"], call.structured_action["check_label"]) == (TWO, "侦查")


def test_a_call_is_answered_once_by_its_own_player_only(client: TestClient) -> None:
    sid = _start_session(client)
    backend = _dice(client, 40)
    assert _call(client, sid, "skill:聆听", ONE).status_code == 303
    call = pending_check_calls(_state(client, sid))[0].action_id
    assert _answer(client, sid, TWO, call).status_code == 409 and not backend.requests
    assert call not in client.get(f"/app/sessions/{sid}/investigator/{TWO}").text
    assert _answer(client, sid, ONE, call).status_code == 303
    after = _state(client, sid).model_dump_json()
    again = _answer(client, sid, ONE, call)
    assert again.status_code == 409 and "已经掷过或取消了" in again.text
    assert len(backend.requests) == 1 and _state(client, sid).model_dump_json() == after


def test_luck_rolls_use_current_luck_and_cannot_be_bought_or_pushed(client: TestClient) -> None:
    sid = _start_session(client)
    service = client.app.state.session_service
    saved = _state(client, sid)
    version = saved.state_version
    saved.character_states[ONE].current_luck = 37
    saved.state_version += 1
    service.repository.save(saved, expected_version=version, reason="synthetic_luck")
    backend = _dice(client, 40)
    assert _call(client, sid, "attribute:luck", ONE).status_code == 303
    assert "你的幸运是 37" in client.get(f"/app/sessions/{sid}/investigator/{ONE}").text
    assert _answer(client, sid, ONE).status_code == 303
    assert backend.requests[0].target_value == 37
    actions = _state(client, sid).authoritative_actions
    assert actions[-1].structured_action["check_label"] == "幸运" and not actions[-1].structured_action["success"]
    assert not luck_spend_opportunities(actions) and not pushable_rule_check_receipts(actions)


def test_the_least_lucky_one_rolls_for_the_whole_group(client: TestClient) -> None:
    sid = _start_session(client)
    service = client.app.state.session_service
    saved = _state(client, sid)
    version = saved.state_version
    saved.character_states[ONE].current_luck, saved.character_states[TWO].current_luck = 61, 23
    saved.state_version += 1
    service.repository.save(saved, expected_version=version, reason="synthetic_luck")
    assert "大家碰运气" in client.get(f"/app/sessions/{sid}/keeper").text
    assert _call(client, sid, "", ONE, TWO, shared_luck="true").status_code == 303
    (call,) = pending_check_calls(_state(client, sid))
    asked = call.structured_action
    assert (asked["target_actor_id"], asked["check_name"]) == (TWO, "luck") and "幸运最低" in asked["reason"]


def test_a_failed_called_skill_roll_can_still_be_pushed_or_bought(client: TestClient) -> None:
    sid = _start_session(client)
    _dice(client, 80)
    assert _call(client, sid, "skill:聆听", ONE).status_code == 303
    assert _answer(client, sid, ONE).status_code == 303
    actions = _state(client, sid).authoritative_actions
    assert luck_spend_opportunities(actions) and pushable_rule_check_receipts(actions)


def test_a_private_call_keeps_the_result_between_the_player_and_the_keeper(client: TestClient) -> None:
    sid = _start_session(client)
    _dice(client, 12)
    assert _declare(client, sid, ONE).status_code == 303
    assert _call(client, sid, "skill:聆听", ONE, private="true").status_code == 303
    # An open declaration was made in front of everyone; a secret roll must not hang on it.
    waiting = client.get(f"/app/sessions/{sid}/investigator/{ONE}").text
    assert "等主持人说完你上一个行动的结果" in waiting
    call = pending_check_calls(_state(client, sid))[0].action_id
    assert _answer(client, sid, ONE, call).status_code == 409
    open_action = inspect_player_turn(_state(client, sid)).source_actions[0]
    client.post(f"/app/sessions/{sid}/keeper/narration", data={
        "operator_id": KEEPER_ID, "expected_state_version": _state(client, sid).state_version,
        "narration_text": "窗外什么也没有。", "narration_confirmed": "true", "visibility_scope": "public",
        f"resolve_player_action__{open_action.action_id}": "true"})
    assert _answer(client, sid, ONE).status_code == 303
    source = inspect_player_turn(_state(client, sid)).source_actions[0]
    receipt = _state(client, sid).authoritative_actions[-1]
    for action in (source, receipt):
        assert action.visibility_scope == VisibilityScope.INVESTIGATOR_PRIVATE and action.visible_to == [ONE]
    assert "按主持人的要求掷聆听" not in client.get(f"/app/sessions/{sid}/investigator/{TWO}").text


def test_a_call_uses_the_action_already_waiting_and_never_disturbs_writing(client: TestClient) -> None:
    sid = _start_session(client)
    _dice(client, 12)
    assert _declare(client, sid, ONE).status_code == 303
    writing = build_player_turn_token(_state(client, sid), actor_id=TWO)
    assert _call(client, sid).status_code == 303
    assert build_player_turn_token(_state(client, sid), actor_id=TWO) == writing
    assert _answer(client, sid, ONE).status_code == 303
    assert build_player_turn_token(_state(client, sid), actor_id=TWO) == writing
    batch = inspect_player_turn(_state(client, sid))
    assert [action.text for action in batch.source_actions] == ["我去看看窗外。"]
    assert batch.rule_check_receipts[0].structured_action["source_player_action_id"] == batch.source_action_ids[0]


def test_the_keeper_can_take_a_call_back(client: TestClient) -> None:
    sid = _start_session(client)
    backend = _dice(client)
    assert _call(client, sid).status_code == 303
    call = pending_check_calls(_state(client, sid))[0]
    assert _call(client, sid, "skill:侦查", ONE).status_code == 409, "one call at a time"
    page = part(client.get(f"/app/sessions/{sid}/keeper").text, "keeper-check-requests")
    assert "不用掷了" in page
    path = f"/app/sessions/{sid}/keeper/check-calls/{call.structured_action['call_id']}/cancel"
    data = {"operator_id": KEEPER_ID, "expected_state_version": _state(client, sid).state_version}
    assert client.post(path, data=data, follow_redirects=False).status_code == 303
    assert not pending_check_calls(_state(client, sid))
    assert _answer(client, sid, ONE, call.action_id).status_code == 409 and not backend.requests


@pytest.mark.parametrize("change,said", [
    ({"check_selection": ""}, "请选要掷哪项"), ({"check_selection": "skill:不存在的技能"}, "没有这项技能"),
    ({f"call_actor__{ONE}": "", f"call_actor__{TWO}": ""}, "请选让谁掷骰"),
    ({"call_actor__nobody": "true"}, "请从名单里选"), ({"operator_id": ONE}, ""),
])
def test_a_refused_call_changes_nothing(client: TestClient, change: dict[str, str], said: str) -> None:
    sid = _start_session(client)
    before = _state(client, sid).model_dump_json()
    refused = client.post(f"/app/sessions/{sid}/keeper/check-calls", follow_redirects=False, data={
        "operator_id": KEEPER_ID, "expected_state_version": _state(client, sid).state_version,
        "check_selection": "skill:聆听", f"call_actor__{ONE}": "true", f"call_actor__{TWO}": "true"} | change)
    assert refused.status_code in {400, 403} and said in refused.text
    assert _state(client, sid).model_dump_json() == before


def test_someone_who_cannot_act_is_left_out(client: TestClient) -> None:
    sid = _start_session(client)
    saved = _state(client, sid)
    version = saved.state_version
    saved.character_states[TWO].is_unconscious = True
    saved.state_version += 1
    client.app.state.session_service.repository.save(saved, expected_version=version, reason="synthetic_knockout")
    page = client.get(f"/app/sessions/{sid}/keeper").text
    assert "现在不能掷骰" in part(page, "keeper-check-call") and re.search(rf'name="call_actor__{TWO}"[^>]*disabled', page)
    assert _call(client, sid).status_code == 409
    assert _call(client, sid, "skill:聆听", ONE).status_code == 303
