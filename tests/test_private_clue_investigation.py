from __future__ import annotations

import json
import re
from html import escape
from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.clue_discovery import clue_discovery_available
from coc_runner.domain.models import AuthoritativeAction, InvestigatorSkillCheckRequest
from coc_runner.main import create_app
from tests import test_keeper_supervised_clue_discovery_resolution as clues
from tests.test_private_investigator_declarations import _declare, _visible
from tests.test_split_party_action_audience import _move


PRIVATE_FINDING = "我私下核对家族账页，不向同伴透露自己的身份。"
PRIVATE_RESULT = "你私下确认了登记簿中的异常巡查记录。"


def _investigate(
    client: TestClient, sid: str, *, private: bool = True, roll: int = 20,
    action_text: str = PRIVATE_FINDING,
) -> tuple[AuthoritativeAction, AuthoritativeAction]:
    assert _declare(client, sid, "investigator-1", action_text=action_text,
                    private_action="true" if private else "false").status_code == 303
    service = client.app.state.session_service
    source = inspect_player_turn(service.repository.get(sid)).source_actions[0]
    clues._use_rolls(client, [roll])
    receipt = service.perform_investigator_skill_check(sid, InvestigatorSkillCheckRequest(
        actor_id="investigator-1", skill_name="侦查", source_player_action_id=source.action_id,
        expected_state_version=service.repository.get(sid).state_version,
    )).authoritative_action
    assert receipt is not None
    return source, receipt


def _resolve(
    client: TestClient, sid: str, source: AuthoritativeAction, receipt: AuthoritativeAction,
    *, outcome: str = "private_to_investigator", web: bool = False, **extra: Any,
) -> Response:
    payload = {
        "operator_id": clues.KEEPER_ID,
        "expected_state_version": clues._snapshot(client, sid)["state_version"],
        "source_player_action_id": source.action_id,
        "rule_check_receipt_action_id": receipt.action_id,
        "outcome": outcome, "result_narration": PRIVATE_RESULT, "resolution_confirmed": True,
        **extra,
    }
    path = f"/sessions/{sid}/keeper/clues/{clues.CORE_CLUE_ID}/discovery-resolution"
    if web:
        data = {key: str(value).lower() if isinstance(value, bool) else str(value)
                for key, value in payload.items()}
        return client.post("/app" + path, data=data)
    return client.post(path, json=payload)


@pytest.mark.parametrize("players", [1, 2, 3, 4])
def test_private_investigation_grants_private_clue_and_survives_restart(
    client: TestClient, players: int,
) -> None:
    sid = clues._start_session(client, participant_count=players)
    source, receipt = _investigate(client, sid)
    before = clues._snapshot(client, sid)
    page = client.get(f"/app/sessions/{sid}/keeper").text
    card = page.split(f'data-source-action-id="{source.action_id}"', 1)[1]
    assert 'name="audience_expansion_confirmed"' in card
    response = _resolve(client, sid, source, receipt, web=True)
    assert response.status_code == 200, response.text
    after = clues._snapshot(client, sid)
    clue = clues._clue(after, clues.CORE_CLUE_ID)
    assert clue["visible_to"] == ["investigator-1"]
    assert clue["owner_actor_ids"] == ["investigator-1"]
    assert clue["visibility_scope"] == "investigator_private"
    assert clue["status"] == "private_to_actor"
    assert source.action_id not in clues._pending_action_ids(client, sid)
    expected_characters = {
        actor: {
            **state,
            "clue_ids": [*state["clue_ids"], clues.CORE_CLUE_ID],
            "last_updated_at": after["character_states"][actor]["last_updated_at"],
        }
        if actor == "investigator-1" else state
        for actor, state in before["character_states"].items()
    }
    assert after["character_states"] == expected_characters
    assert after["character_states"]["investigator-1"]["last_updated_at"] >= before["character_states"]["investigator-1"]["last_updated_at"]
    assert after["current_scene"] == before["current_scene"]
    assert after["canonical_state"]["world_time_state"] == before["canonical_state"]["world_time_state"]
    assert PRIVATE_RESULT in _visible(client, sid, "investigator-1")
    for actor in (f"investigator-{index}" for index in range(2, players + 1)):
        for suffix in ("", "/live", "/recap"):
            text = client.get(f"/app/sessions/{sid}/investigator/{actor}{suffix}").text
            assert PRIVATE_RESULT not in text and clues.CORE_CLUE_TEXT not in text
            assert PRIVATE_FINDING not in text and clues.CORE_CLUE_TITLE not in text
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert clues._snapshot(resumed, sid) == after
        assert clues.CORE_CLUE_TEXT in _visible(resumed, sid, "investigator-1")
        for index in range(2, players + 1):
            assert clues.CORE_CLUE_TEXT not in _visible(resumed, sid, f"investigator-{index}")


def test_private_failed_core_clue_keeps_safe_fail_forward_private(client: TestClient) -> None:
    sid = clues._start_session(client, participant_count=3)
    source, receipt = _investigate(client, sid, roll=80)
    before = clues._snapshot(client, sid)
    assert _resolve(client, sid, source, receipt, outcome="no_new_information").status_code == 400
    assert clues._snapshot(client, sid) == before
    safe_hint = "你没能辨出笔迹，但发现页码被替换，可另找港务处副本。"
    response = _resolve(client, sid, source, receipt, outcome="partial_fail_forward", result_narration=safe_hint)
    assert response.status_code == 201, response.text
    event = response.json()["authoritative_event"]
    assert event["visibility_scope"] == "investigator_private"
    assert event["visible_to"] == ["investigator-1"]
    assert clues.CORE_CLUE_ID not in json.dumps(event["structured_payload"], ensure_ascii=False)
    assert clues.CORE_CLUE_TITLE not in json.dumps(event, ensure_ascii=False)
    after = clues._snapshot(client, sid)
    assert clues.CORE_CLUE_ID in after["progress_state"]["activated_fail_forward_clues"]
    assert clues._clue(after, clues.CORE_CLUE_ID)["visibility_scope"] == "kp_only"
    assert safe_hint in _visible(client, sid, "investigator-1")
    assert clues.CORE_CLUE_TEXT not in _visible(client, sid, "investigator-1")
    for actor in ("investigator-2", "investigator-3"):
        assert safe_hint not in _visible(client, sid, actor)
        assert clues.CORE_CLUE_TEXT not in _visible(client, sid, actor)


@pytest.mark.parametrize("web", [False, True])
@pytest.mark.parametrize("private", [False, True])
def test_widening_local_or_private_clue_requires_separate_keeper_confirmation(
    client: TestClient, web: bool, private: bool,
) -> None:
    scenario = clues._scenario()
    scenario["scenes"].append({"scene_id": "scene.hall", "title": "大厅", "summary": "楼下大厅。",
                               "phase": "investigation", "revealed": True})
    sid = clues._start_session(client, scenario=scenario)
    _move(client, sid, ["investigator-2"], "scene.hall", operator_id=clues.KEEPER_ID)
    source, receipt = _investigate(client, sid, private=private)
    before = clues._snapshot(client, sid)
    for extra in ({}, {"audience_expansion_confirmed": False}):
        rejected = _resolve(client, sid, source, receipt, outcome="shared_with_party", web=web, **extra)
        assert rejected.status_code == 400, rejected.text
        assert "明确确认" in rejected.text
        assert clues._snapshot(client, sid) == before
    accepted = _resolve(client, sid, source, receipt, outcome="shared_with_party", web=web,
                        audience_expansion_confirmed=True)
    assert accepted.status_code == (200 if web else 201), accepted.text
    after = clues._snapshot(client, sid)
    assert clues._clue(after, clues.CORE_CLUE_ID)["visibility_scope"] == "public"
    assert PRIVATE_RESULT in _visible(client, sid, "investigator-2")
    assert PRIVATE_FINDING not in _visible(client, sid, "investigator-2")
    assert receipt.action_id not in json.dumps(clues._view(client, sid, viewer_role="investigator",
                                                         viewer_id="investigator-2")["visible_authoritative_actions"])
    manual = after["authoritative_actions"][-1]
    assert manual["structured_action"]["audience_expansion_confirmed"] is True


@pytest.mark.parametrize("private", [False, True])
def test_keeper_clue_candidates_follow_actor_location_not_keeper_focus(
    client: TestClient, private: bool,
) -> None:
    scenario = clues._scenario()
    scenario["scenes"].append({"scene_id": "scene.side", "title": "独立侧室", "summary": "另一处调查地点。",
                               "phase": "investigation", "revealed": True,
                               "linked_clue_ids": [clues.FUTURE_CLUE_ID]})
    sid = clues._start_session(client, scenario=scenario)
    _move(client, sid, ["investigator-1"], "scene.side", operator_id=clues.KEEPER_ID)
    source, receipt = _investigate(client, sid, private=private)
    page = client.get(f"/app/sessions/{sid}/keeper").text
    card = page.split(f'data-source-action-id="{source.action_id}"', 1)[1].split('</article>', 1)[0]
    assert f'/clues/{clues.FUTURE_CLUE_ID}/discovery-resolution' in card
    assert f'/clues/{clues.CORE_CLUE_ID}/discovery-resolution' not in card
    assert "行动者地点：独立侧室" in card
    assert clues._snapshot(client, sid)["current_scene"]["scene_id"] == clues.SCENE_ID
    before = clues._snapshot(client, sid)
    payload = {
        "operator_id": clues.KEEPER_ID, "expected_state_version": before["state_version"],
        "source_player_action_id": source.action_id, "rule_check_receipt_action_id": receipt.action_id,
        "outcome": "private_to_investigator", "result_narration": "你在侧室私下找到了新的绳结痕迹。",
        "resolution_confirmed": True,
    }
    resolved = client.post(f"/sessions/{sid}/keeper/clues/{clues.FUTURE_CLUE_ID}/discovery-resolution", json=payload)
    assert resolved.status_code == 201, resolved.text
    after = clues._snapshot(client, sid)
    assert clues._clue(after, clues.FUTURE_CLUE_ID)["visible_to"] == ["investigator-1"]
    assert after["current_scene"] == before["current_scene"]
    assert after["investigator_scenes"] == before["investigator_scenes"]
    assert clues.FUTURE_CLUE_ID not in _visible(client, sid, "investigator-2")


def test_partial_result_keeps_original_group_witnesses_after_regrouping(client: TestClient) -> None:
    scenario = clues._scenario()
    scenario["scenes"].append({"scene_id": "scene.hall", "title": "大厅", "summary": "楼下大厅。",
                               "phase": "investigation", "revealed": True})
    sid = clues._start_session(client, participant_count=3, scenario=scenario)
    _move(client, sid, ["investigator-3"], "scene.hall", operator_id=clues.KEEPER_ID)
    source, receipt = _investigate(client, sid, private=False, roll=80)
    _move(client, sid, ["investigator-2"], "scene.hall", operator_id=clues.KEEPER_ID)
    _move(client, sid, ["investigator-3"], clues.SCENE_ID, operator_id=clues.KEEPER_ID)
    safe_hint = "页码曾被替换；原本在场的两人可以去找副本。"
    resolved = _resolve(client, sid, source, receipt, outcome="partial_fail_forward",
                        result_narration=safe_hint, audience_expansion_confirmed=True)
    assert resolved.status_code == 201, resolved.text
    event = resolved.json()["authoritative_event"]
    assert event["visibility_scope"] == "shared_subset"
    assert set(event["visible_to"]) == {"investigator-1", "investigator-2"}
    for actor in ("investigator-1", "investigator-2"):
        assert safe_hint in _visible(client, sid, actor)
        assert clues.CORE_CLUE_TEXT not in _visible(client, sid, actor)
    assert safe_hint not in _visible(client, sid, "investigator-3")


def test_private_clue_can_be_shared_to_selected_peer_only_after_review(client: TestClient) -> None:
    sid = clues._start_session(client, participant_count=3)
    source, receipt = _investigate(client, sid)
    assert _resolve(client, sid, source, receipt).status_code == 201
    version = clues._snapshot(client, sid)["state_version"]
    requested = client.post(f"/sessions/{sid}/investigator/clue-share-requests", json={
        "actor_id": "investigator-1", "clue_id": clues.CORE_CLUE_ID,
        "target_actor_ids": ["investigator-2"], "expected_state_version": version,
        "share_note": "只把登记簿证据给周岚，不谈我的家族关系。",
    })
    assert requested.status_code == 201, requested.text
    assert clues.CORE_CLUE_TEXT not in _visible(client, sid, "investigator-2")
    request_id = requested.json()["clue_share_request_action_id"]
    approved = client.post(f"/sessions/{sid}/keeper/clue-share-requests/{request_id}/decision", json={
        "operator_id": clues.KEEPER_ID, "decision": "approve", "keeper_note": "确认本次定向交接。",
        "expected_state_version": clues._snapshot(client, sid)["state_version"],
    })
    assert approved.status_code == 201, approved.text
    assert clues.CORE_CLUE_TEXT in _visible(client, sid, "investigator-2")
    assert PRIVATE_FINDING not in _visible(client, sid, "investigator-2")
    assert PRIVATE_RESULT not in _visible(client, sid, "investigator-2")
    assert clues.CORE_CLUE_TEXT not in _visible(client, sid, "investigator-3")


def test_private_resolution_stale_duplicate_and_forged_recipient_are_safe(client: TestClient) -> None:
    sid = clues._start_session(client)
    source, receipt = _investigate(client, sid)
    before = clues._snapshot(client, sid)
    rejected = _resolve(client, sid, source, receipt, expected_state_version=before["state_version"] - 1)
    assert rejected.status_code == 409
    assert clues._snapshot(client, sid) == before
    accepted = _resolve(client, sid, source, receipt, recipient_actor_id="investigator-2",
                        visible_to=["investigator-2"])
    assert accepted.status_code == 201, accepted.text
    after = clues._snapshot(client, sid)
    assert clues._clue(after, clues.CORE_CLUE_ID)["visible_to"] == ["investigator-1"]
    assert _resolve(client, sid, source, receipt).status_code == 409
    assert clues._snapshot(client, sid) == after
    repeat, repeat_receipt = _investigate(client, sid, action_text="我再次查看已经完整核对的同一份登记副本。")
    repeat_before = clues._snapshot(client, sid)
    assert _resolve(client, sid, repeat, repeat_receipt).status_code == 400
    assert clues._snapshot(client, sid) == repeat_before


@pytest.mark.parametrize("status,available", [
    ("undiscovered", True), ("partially_understood", True),
    ("discovered", False), ("private_to_actor", False),
    ("shared_with_party", False), ("unknown", False),
])
def test_only_incomplete_clue_states_can_be_investigated(status: str, available: bool) -> None:
    assert clue_discovery_available(status) is available


@pytest.mark.parametrize("stale", [False, True])
def test_failed_private_clue_form_keeps_copy_but_never_reuses_confirmation(
    client: TestClient, stale: bool,
) -> None:
    sid = clues._start_session(client)
    source, receipt = _investigate(client, sid)
    before = clues._snapshot(client, sid)
    copy = '未应用私语：</textarea><script>throw new Error("unsafe")</script>'
    rejected = _resolve(
        client, sid, source, receipt, web=True, outcome="shared_with_party",
        result_narration=copy, audience_expansion_confirmed=stale,
        expected_state_version=before["state_version"] - int(stale),
    )
    assert rejected.status_code == (409 if stale else 400)
    assert clues._snapshot(client, sid) == before
    form = re.search(
        rf'<form[^>]*action="/app/sessions/{sid}/keeper/clues/{clues.CORE_CLUE_ID}/discovery-resolution"[^>]*>(.*?)</form>',
        rejected.text, re.DOTALL,
    )
    assert form is not None
    assert escape(copy) in form.group(1)
    assert copy not in rejected.text
    assert '<option value="shared_with_party" selected>' in form.group(1)
    assert "上次提交未应用；已保留叙事与结果选择" in form.group(1)
    assert not re.search(r'<input[^>]*type="checkbox"[^>]*\bchecked\b', form.group(1))
    assert "未应用私语" not in _visible(client, sid, "investigator-1")
    assert "未应用私语" not in _visible(client, sid, "investigator-2")
    assert "未应用私语" not in client.get(f"/app/sessions/{sid}/keeper").text


@pytest.mark.parametrize("outcome", ["private_to_investigator", "shared_with_party"])
def test_new_private_investigation_can_complete_partial_core_clue(
    client: TestClient, outcome: str,
) -> None:
    sid = clues._start_session(client, participant_count=3)
    first, first_receipt = _investigate(client, sid, roll=80)
    partial = _resolve(client, sid, first, first_receipt, outcome="partial_fail_forward",
                       result_narration="笔迹不清，但可以另查寄存的登记副本。")
    assert partial.status_code == 201, partial.text
    assert clues._clue(clues._snapshot(client, sid), clues.CORE_CLUE_ID)["status"] == "partially_understood"
    source, receipt = _investigate(client, sid, action_text="我换一种方法，私下逐页核对寄存的登记副本。")
    before = clues._snapshot(client, sid)
    assert _resolve(client, sid, first, first_receipt).status_code == 409
    assert clues._snapshot(client, sid) == before
    page = client.get(f"/app/sessions/{sid}/keeper").text
    assert f'/clues/{clues.CORE_CLUE_ID}/discovery-resolution' in page
    completed = _resolve(client, sid, source, receipt, web=True, outcome=outcome,
                         audience_expansion_confirmed=outcome == "shared_with_party")
    assert completed.status_code == 200, completed.text
    after = clues._snapshot(client, sid)
    assert clues._clue(after, clues.CORE_CLUE_ID)["status"] == (
        "private_to_actor" if outcome == "private_to_investigator" else "shared_with_party"
    )
    assert clues.CORE_CLUE_TEXT in _visible(client, sid, "investigator-1")
    for actor in ("investigator-2", "investigator-3"):
        assert (clues.CORE_CLUE_TEXT in _visible(client, sid, actor)) == (outcome == "shared_with_party")
        assert PRIVATE_FINDING not in _visible(client, sid, actor)
        assert "笔迹不清，但可以另查" not in _visible(client, sid, actor)
    assert _resolve(client, sid, source, receipt).status_code == 409
    assert clues._snapshot(client, sid) == after
