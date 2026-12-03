from __future__ import annotations

from html import escape
from typing import Any

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.clue_discovery import ClueDiscoveryOutcomeKind
from coc_runner.domain.investigator_location import clue_discovery_audience
from coc_runner.domain.models import AuthoritativeAction, InvestigatorSkillCheckRequest
from coc_runner.main import create_app
from tests import test_keeper_supervised_clue_discovery_resolution as clues
from tests.test_private_investigator_declarations import _declare, _visible
from tests.test_split_party_action_audience import _move


SIDE_SCENE = "scene.group-clue-lobby"
GROUP_OUTCOME = "shared_with_original_group"
GROUP_LABEL = "完整发现，仅原行动小组可见"
RESULT = "你们共同核对出了午夜后被抹去的巡查记录。"


def _split_session(client: TestClient, **scenario_options: Any) -> str:
    scenario = clues._scenario(**scenario_options)
    scenario["scenes"].append({
        "scene_id": SIDE_SCENE, "title": "楼下大厅", "summary": "与档案室隔开的大厅。",
        "phase": "investigation", "revealed": True,
    })
    sid = clues._start_session(client, participant_count=4, scenario=scenario)
    _move(client, sid, ["investigator-2", "investigator-4"], SIDE_SCENE,
          operator_id=clues.KEEPER_ID)
    return sid


def _resolve(
    client: TestClient, sid: str, source: dict[str, Any], receipt: dict[str, Any],
    **overrides: Any,
) -> Any:
    return clues._resolve(
        client, sid, source_action_id=source["action_id"],
        receipt_action_id=receipt["action_id"], outcome=GROUP_OUTCOME,
        **{"narration": RESULT, **overrides},
    )


def _investigate(
    client: TestClient, sid: str, *, roll: int = 20, private: bool = False,
) -> tuple[dict[str, Any], dict[str, Any]]:
    declared = _declare(
        client, sid, "investigator-1", private_action="true" if private else "false",
        action_text="我和同地队友按页码核对夜班登记簿。",
    )
    assert declared.status_code == 303, declared.text
    service = client.app.state.session_service
    source = inspect_player_turn(service.repository.get(sid)).source_actions[0]
    clues._use_rolls(client, [roll])
    checked = service.perform_investigator_skill_check(sid, InvestigatorSkillCheckRequest(
        actor_id="investigator-1", skill_name="侦查", source_player_action_id=source.action_id,
        expected_state_version=service.repository.get(sid).state_version,
    ))
    return source.model_dump(mode="json"), checked.authoritative_action.model_dump(mode="json")


def _assert_group_only(client: TestClient, sid: str, text: str) -> None:
    for actor in ("investigator-1", "investigator-3"):
        assert text in _visible(client, sid, actor)
        assert clues.CORE_CLUE_TEXT in _visible(client, sid, actor)
    for actor in ("investigator-2", "investigator-4"):
        assert text not in _visible(client, sid, actor)
        for suffix in ("", "/live", "/recap"):
            page = client.get(f"/app/sessions/{sid}/investigator/{actor}{suffix}")
            assert page.status_code == 200
            assert text not in page.text
            assert clues.CORE_CLUE_TEXT not in page.text
            assert clues.CORE_CLUE_TITLE not in page.text
    overview = client.get(f"/app/sessions/{sid}").text
    assert text not in overview
    assert clues.CORE_CLUE_TEXT not in overview


@pytest.mark.parametrize("roll", [20, 80])
def test_group_discovery_grants_knowledge_without_publishing_to_party(
    client: TestClient, roll: int,
) -> None:
    sid = _split_session(client)
    source, receipt = _investigate(client, sid, roll=roll)
    before = clues._snapshot(client, sid)
    response = _resolve(client, sid, source, receipt)
    assert response.status_code == 201, response.text
    event = response.json()["authoritative_event"]
    assert event["visibility_scope"] == "shared_subset"
    assert event["visible_to"] == ["investigator-1", "investigator-3"]
    assert event["structured_payload"]["clue_id"] == clues.CORE_CLUE_ID
    assert event["structured_payload"]["outcome"] == GROUP_OUTCOME
    after = clues._snapshot(client, sid)
    clue = clues._clue(after, clues.CORE_CLUE_ID)
    assert clue["status"] == "private_to_actor"
    assert clue["visibility_scope"] == "shared_subset"
    assert clue["visible_to"] == clue["owner_actor_ids"] == ["investigator-1", "investigator-3"]
    assert clue["discovered_by"] == ["investigator-1"]
    assert source["action_id"] not in clues._pending_action_ids(client, sid)
    for actor, state in after["character_states"].items():
        assert (clues.CORE_CLUE_ID in state["clue_ids"]) == (actor in clue["visible_to"])
        assert state["current_hit_points"] == before["character_states"][actor]["current_hit_points"]
        assert state["current_sanity"] == before["character_states"][actor]["current_sanity"]
    for key in ("current_scene", "investigator_scenes", "draft_actions", "reviewed_actions"):
        assert after[key] == before[key]
    assert after["canonical_state"]["world_time_state"] == before["canonical_state"]["world_time_state"]
    _assert_group_only(client, sid, RESULT)


def test_group_scope_is_frozen_before_members_leave_or_new_witnesses_arrive(client: TestClient) -> None:
    sid = _split_session(client)
    source, receipt = _investigate(client, sid)
    _move(client, sid, ["investigator-3"], SIDE_SCENE, operator_id=clues.KEEPER_ID)
    _move(client, sid, ["investigator-2"], clues.SCENE_ID, operator_id=clues.KEEPER_ID)
    page = client.get(f"/app/sessions/{sid}/keeper").text
    assert "原行动小组：调查员1、调查员3" in page
    assert _resolve(client, sid, source, receipt).status_code == 201
    _assert_group_only(client, sid, RESULT)


@pytest.mark.parametrize("kind", ["public", "private", "singleton"])
def test_group_outcome_cannot_expand_public_private_or_solo_declarations(
    client: TestClient, kind: str,
) -> None:
    sid = clues._start_session(client, participant_count=3) if kind == "public" else _split_session(client)
    if kind == "singleton":
        _move(client, sid, ["investigator-3"], SIDE_SCENE, operator_id=clues.KEEPER_ID)
    source, receipt = _investigate(client, sid, private=kind == "private")
    before = clues._snapshot(client, sid)
    assert GROUP_LABEL not in client.get(f"/app/sessions/{sid}/keeper").text
    rejected = _resolve(client, sid, source, receipt, audience_expansion_confirmed=True)
    assert rejected.status_code == 400, rejected.text
    assert "多人原小组" in rejected.text
    assert clues._snapshot(client, sid) == before


@pytest.mark.parametrize("members", [[], ["investigator-3"], ["investigator-1", "investigator-1"]])
def test_invalid_original_group_fails_closed_without_recomputing_location(
    client: TestClient, members: list[str],
) -> None:
    sid = _split_session(client)
    source, _ = _investigate(client, sid)
    action = AuthoritativeAction.model_validate(source).model_copy(update={"visible_to": members})
    with pytest.raises(ValueError, match="original_group_required"):
        clue_discovery_audience(action, ClueDiscoveryOutcomeKind.SHARED_WITH_ORIGINAL_GROUP)


@pytest.mark.parametrize("change", [
    {"confirmed": False}, {"operator_id": "investigator-1"},
    {"expected_state_version": 2}, {"receipt_action_id": "action-missing"},
])
def test_group_resolution_rejects_unconfirmed_unauthorized_stale_or_wrong_receipt(
    client: TestClient, change: dict[str, Any],
) -> None:
    sid = _split_session(client)
    source, receipt = _investigate(client, sid)
    before = clues._snapshot(client, sid)
    payload = {
        "source_action_id": source["action_id"], "receipt_action_id": receipt["action_id"],
        "outcome": GROUP_OUTCOME, **change,
    }
    rejected = clues._resolve(client, sid, **payload)
    assert rejected.status_code in {400, 403, 409}, rejected.text
    assert clues._snapshot(client, sid) == before


def test_web_group_discovery_refresh_restart_and_rollback_preserve_scope(client: TestClient) -> None:
    sid = _split_session(client)
    source, receipt = _investigate(client, sid)
    version = clues._snapshot(client, sid)["state_version"]
    keeper = client.get(f"/app/sessions/{sid}/keeper")
    assert GROUP_LABEL in keeper.text and "原行动小组：调查员1、调查员3" in keeper.text
    response = client.post(f"/app/sessions/{sid}/keeper/clues/{clues.CORE_CLUE_ID}/discovery-resolution", data={
        "operator_id": clues.KEEPER_ID, "expected_state_version": str(version),
        "source_player_action_id": source["action_id"], "rule_check_receipt_action_id": receipt["action_id"],
        "outcome": GROUP_OUTCOME, "result_narration": RESULT, "resolution_confirmed": "true",
        "visible_to": "investigator-4", "owner_actor_ids": "investigator-4",
    }, follow_redirects=False)
    assert response.status_code == 303, response.text
    after = clues._snapshot(client, sid)
    receipt_url = response.headers["location"]
    for _ in range(2):
        page = client.get(receipt_url)
        assert page.status_code == 200 and GROUP_LABEL in page.text and RESULT in page.text
    assert clues._snapshot(client, sid) == after
    duplicate = _resolve(client, sid, source, receipt)
    assert duplicate.status_code in {400, 409}
    assert clues._snapshot(client, sid) == after
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        resumed.cookies.update(client.cookies)
        assert clues._snapshot(resumed, sid) == after
        _assert_group_only(resumed, sid, RESULT)
        assert GROUP_LABEL in resumed.get(receipt_url).text
        rolled_back = resumed.post(f"/sessions/{sid}/rollback", json={"target_version": version})
        assert rolled_back.status_code == 200, rolled_back.text
        assert clues._clue(clues._snapshot(resumed, sid), clues.CORE_CLUE_ID)["status"] == "undiscovered"
        for actor in ("investigator-1", "investigator-3"):
            assert RESULT not in _visible(resumed, sid, actor)
            assert clues.CORE_CLUE_TEXT not in _visible(resumed, sid, actor)


def test_original_group_member_must_request_keeper_approval_before_sharing_outside(client: TestClient) -> None:
    sid = _split_session(client)
    source, receipt = _investigate(client, sid)
    assert _resolve(client, sid, source, receipt).status_code == 201
    version = clues._snapshot(client, sid)["state_version"]
    requested = client.post(f"/sessions/{sid}/investigator/clue-share-requests", json={
        "actor_id": "investigator-3", "clue_id": clues.CORE_CLUE_ID,
        "target_actor_ids": ["investigator-2"], "expected_state_version": version,
        "share_note": "我把共同找到的巡查记录告诉调查员2。",
    })
    assert requested.status_code == 201, requested.text
    assert clues.CORE_CLUE_TEXT not in _visible(client, sid, "investigator-2")
    request_id = requested.json()["clue_share_request_action_id"]
    approved = client.post(f"/sessions/{sid}/keeper/clue-share-requests/{request_id}/decision", json={
        "operator_id": clues.KEEPER_ID, "decision": "approve",
        "expected_state_version": clues._snapshot(client, sid)["state_version"],
        "remote_contact_channel": "courier", "remote_contact_confirmed": True,
    })
    assert approved.status_code == 201, approved.text
    assert clues.CORE_CLUE_TEXT in _visible(client, sid, "investigator-2")
    assert clues.CORE_CLUE_TEXT not in _visible(client, sid, "investigator-4")
    assert RESULT not in _visible(client, sid, "investigator-2")


def test_group_result_and_clue_html_remain_escaped_and_private(client: TestClient) -> None:
    title = '<img src=x onerror="alert(1)">'
    body = '<script>alert("private-evidence")</script>'
    result = '<b onclick="alert(1)">共同发现</b>'
    sid = _split_session(client, core_title=title, core_text=body)
    source, receipt = _investigate(client, sid)
    assert _resolve(client, sid, source, receipt, narration=result).status_code == 201
    for actor in ("investigator-1", "investigator-3"):
        page = client.get(f"/app/sessions/{sid}/investigator/{actor}").text
        assert title not in page and body not in page and result not in page
        assert escape(title) in page and escape(body) in page and escape(result) in page
    for actor in ("investigator-2", "investigator-4"):
        page = client.get(f"/app/sessions/{sid}/investigator/{actor}").text
        assert "private-evidence" not in page and "共同发现" not in page
