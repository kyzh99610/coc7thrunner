from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.clue_discovery import clue_discovery_available
from coc_runner.domain.models import InvestigatorSkillCheckRequest
from coc_runner.main import create_app
from tests import test_keeper_supervised_clue_discovery_resolution as clues
from tests import test_original_group_clue_discovery as groups
from tests.test_private_investigator_declarations import _declare, _visible
from tests.test_split_party_action_audience import _move


FIRST_RESULT = "我们从夹页找到了第一份巡查证据。"
SECOND_RESULT = "我独立比对副本，确认了被抹去的巡查。"


def _investigate(
    client: TestClient, sid: str, actor: str, *, private: bool = True, roll: int = 20,
) -> tuple[dict[str, Any], dict[str, Any]]:
    response = _declare(client, sid, actor, private_action="true" if private else "false",
                        action_text="我重新比对档案副本，独立核对巡查记录。")
    assert response.status_code == 303, response.text
    service = client.app.state.session_service
    source = next(action for action in inspect_player_turn(service.repository.get(sid)).source_actions
                  if action.actor_id == actor)
    clues._use_rolls(client, [roll])
    checked = service.perform_investigator_skill_check(sid, InvestigatorSkillCheckRequest(
        actor_id=actor, skill_name="侦查", source_player_action_id=source.action_id,
        expected_state_version=service.repository.get(sid).state_version,
    ))
    return source.model_dump(mode="json"), checked.authoritative_action.model_dump(mode="json")


def _first_discovery(client: TestClient) -> str:
    sid = groups._split_session(client)
    source, receipt = groups._investigate(client, sid)
    assert groups._resolve(client, sid, source, receipt, narration=FIRST_RESULT).status_code == 201
    _move(client, sid, ["investigator-2"], clues.SCENE_ID, operator_id=clues.KEEPER_ID)
    return sid


def _resolve(client: TestClient, sid: str, source: dict[str, Any], receipt: dict[str, Any], **extra: Any) -> Any:
    return clues._resolve(client, sid, **{
        "source_action_id": source["action_id"], "receipt_action_id": receipt["action_id"],
        "outcome": "private_to_investigator", "narration": SECOND_RESULT, **extra,
    })


def _assert_histories(client: TestClient, sid: str, second_audience: set[str]) -> None:
    for actor in ("investigator-1", "investigator-2", "investigator-3", "investigator-4"):
        visible = _visible(client, sid, actor)
        assert (FIRST_RESULT in visible) == (actor in {"investigator-1", "investigator-3"})
        assert (SECOND_RESULT in visible) == (actor in second_audience)
        assert (clues.CORE_CLUE_TEXT in visible) == (actor != "investigator-4" or actor in second_audience)
        for suffix in ("", "/live", "/recap"):
            page = client.get(f"/app/sessions/{sid}/investigator/{actor}{suffix}")
            assert page.status_code == 200
            if actor not in second_audience:
                assert SECOND_RESULT not in page.text
            if actor not in {"investigator-1", "investigator-3"}:
                assert FIRST_RESULT not in page.text
    public = client.get(f"/app/sessions/{sid}").text
    assert FIRST_RESULT not in public and SECOND_RESULT not in public


def test_unknown_investigator_can_independently_discover_without_replacing_prior_knowledge(client: TestClient) -> None:
    sid = _first_discovery(client)
    source, receipt = _investigate(client, sid, "investigator-2")
    before = clues._snapshot(client, sid)
    keeper = client.get(f"/app/sessions/{sid}/keeper").text
    assert "独立查证 · 本人尚未知晓" in keeper
    response = _resolve(client, sid, source, receipt)
    assert response.status_code == 201, response.text
    after = clues._snapshot(client, sid)
    first = clues._clue(before, clues.CORE_CLUE_ID)
    clue = clues._clue(after, clues.CORE_CLUE_ID)
    assert clue["visible_to"] == clue["owner_actor_ids"] == ["investigator-1", "investigator-3", "investigator-2"]
    assert clue["discovered_by"] == ["investigator-1", "investigator-2"]
    assert clue["discovered_via"] == first["discovered_via"]
    assert clue["status"] == "private_to_actor" and clue["visibility_scope"] == "shared_subset"
    assert after["canonical_state"]["world_time_state"] == before["canonical_state"]["world_time_state"]
    for key in ("current_scene", "investigator_scenes", "draft_actions", "reviewed_actions"):
        assert after[key] == before[key]
    for actor, state in after["character_states"].items():
        assert (clues.CORE_CLUE_ID in state["clue_ids"]) == (actor != "investigator-4")
        for stat in ("current_hit_points", "current_sanity", "current_luck"):
            assert state[stat] == before["character_states"][actor][stat]
    _assert_histories(client, sid, {"investigator-2"})


def test_two_pending_groups_can_find_same_clue_without_publishing_either_groups_history(client: TestClient) -> None:
    scenario = clues._scenario()
    scenario["scenes"].append({
        "scene_id": groups.SIDE_SCENE, "title": "副本柜", "summary": "登记簿的另一份副本。",
        "phase": "investigation", "revealed": True, "linked_clue_ids": [clues.CORE_CLUE_ID],
    })
    sid = clues._start_session(client, participant_count=4, scenario=scenario)
    _move(client, sid, ["investigator-2", "investigator-4"], groups.SIDE_SCENE, operator_id=clues.KEEPER_ID)
    first, first_receipt = groups._investigate(client, sid)
    second, second_receipt = _investigate(client, sid, "investigator-2", private=False)
    assert groups._resolve(client, sid, first, first_receipt, narration=FIRST_RESULT).status_code == 201
    assert _resolve(client, sid, second, second_receipt, outcome=groups.GROUP_OUTCOME).status_code == 201
    clue = clues._clue(clues._snapshot(client, sid), clues.CORE_CLUE_ID)
    assert set(clue["visible_to"]) == set(clue["owner_actor_ids"]) == {f"investigator-{n}" for n in range(1, 5)}
    assert clue["visibility_scope"] == "shared_subset"  # All current members is not public to future arrivals.
    _assert_histories(client, sid, {"investigator-2", "investigator-4"})


@pytest.mark.parametrize("outcome,roll", [("partial_fail_forward", 80), ("no_new_information", 20)])
def test_incomplete_rediscovery_does_not_downgrade_or_hide_existing_groups_clue(client: TestClient, outcome: str, roll: int) -> None:
    sid = _first_discovery(client)
    source, receipt = _investigate(client, sid, "investigator-2", roll=roll)
    before = clues._snapshot(client, sid)
    response = _resolve(client, sid, source, receipt, outcome=outcome, narration="我只发现页码顺序异常，需再问柜员。")
    assert response.status_code == 201, response.text
    after = clues._snapshot(client, sid)
    assert clues._clue(after, clues.CORE_CLUE_ID) == clues._clue(before, clues.CORE_CLUE_ID)
    assert after["character_states"] == before["character_states"]
    for actor in ("investigator-1", "investigator-3"):
        assert clues.CORE_CLUE_TEXT in _visible(client, sid, actor)
    for actor in ("investigator-2", "investigator-4"):
        assert clues.CORE_CLUE_TEXT not in _visible(client, sid, actor)
    if outcome == "partial_fail_forward":
        next_source, next_receipt = _investigate(client, sid, "investigator-2")
        assert _resolve(client, sid, next_source, next_receipt).status_code == 201
        _assert_histories(client, sid, {"investigator-2"})


def test_failed_core_rediscovery_cannot_be_permanently_closed_without_alternative(client: TestClient) -> None:
    sid = _first_discovery(client)
    source, receipt = _investigate(client, sid, "investigator-2", roll=80)
    before = clues._snapshot(client, sid)
    assert _resolve(client, sid, source, receipt, outcome="no_new_information").status_code == 400
    assert clues._snapshot(client, sid) == before


@pytest.mark.parametrize("actor", ["investigator-1", "investigator-3"])
def test_already_informed_author_or_witness_cannot_repeat_discovery(client: TestClient, actor: str) -> None:
    sid = _first_discovery(client)
    source, receipt = _investigate(client, sid, actor)
    before = clues._snapshot(client, sid)
    assert _resolve(client, sid, source, receipt).status_code == 400
    assert clues._snapshot(client, sid) == before


@pytest.mark.parametrize("extra", [{"confirmed": False}, {"expected_state_version": 1},
                                  {"receipt_action_id": "missing"}, {"operator_id": "investigator-2"}])
def test_rediscovery_still_requires_current_receipt_version_and_keeper_confirmation(client: TestClient, extra: dict[str, Any]) -> None:
    sid = _first_discovery(client)
    source, receipt = _investigate(client, sid, "investigator-2")
    before = clues._snapshot(client, sid)
    assert _resolve(client, sid, source, receipt, **extra).status_code in {400, 403, 409}
    assert clues._snapshot(client, sid) == before


def test_web_rediscovery_is_refresh_restart_and_rollback_safe(client: TestClient) -> None:
    sid = _first_discovery(client)
    source, receipt = _investigate(client, sid, "investigator-2")
    version = clues._snapshot(client, sid)["state_version"]
    response = client.post(f"/app/sessions/{sid}/keeper/clues/{clues.CORE_CLUE_ID}/discovery-resolution", data={
        "operator_id": clues.KEEPER_ID, "expected_state_version": str(version),
        "source_player_action_id": source["action_id"], "rule_check_receipt_action_id": receipt["action_id"],
        "outcome": "private_to_investigator", "result_narration": SECOND_RESULT, "resolution_confirmed": "true",
        "visible_to": "investigator-4", "owner_actor_ids": "investigator-4",
    }, follow_redirects=False)
    assert response.status_code == 303, response.text
    after = clues._snapshot(client, sid)
    for _ in range(2):
        assert SECOND_RESULT in client.get(response.headers["location"]).text
    assert _resolve(client, sid, source, receipt).status_code in {400, 409}
    assert clues._snapshot(client, sid) == after
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        resumed.cookies.update(client.cookies)
        assert clues._snapshot(resumed, sid) == after
        _assert_histories(resumed, sid, {"investigator-2"})
        rollback = resumed.post(f"/sessions/{sid}/rollback", json={"target_version": version})
        assert rollback.status_code == 200, rollback.text
        rolled = clues._snapshot(resumed, sid)
        assert clues._clue(rolled, clues.CORE_CLUE_ID)["visible_to"] == ["investigator-1", "investigator-3"]
        assert clues.CORE_CLUE_TEXT not in _visible(resumed, sid, "investigator-2")
        assert SECOND_RESULT not in _visible(resumed, sid, "investigator-2")


@pytest.mark.parametrize("status,scope,actor,members,available", [
    ("undiscovered", "kp_only", "a", [], True),
    ("partially_understood", "kp_only", "a", [], True),
    ("private_to_actor", "investigator_private", "b", ["a"], True),
    ("private_to_actor", "shared_subset", "c", ["a", "b"], True),
    ("private_to_actor", "shared_subset", "b", ["a", "b"], False),
    ("private_to_actor", "public", "b", [], False),
    ("private_to_actor", "kp_only", "b", ["a"], False),
    ("private_to_actor", "system_internal", "b", [], False),
    ("private_to_actor", "shared_subset", None, ["a"], False),
    ("shared_with_party", "public", "b", [], False),
    ("discovered", "public", "b", [], False),
    ("unknown", "shared_subset", "b", [], False),
])
def test_actor_aware_availability_fails_closed_for_unknown_or_public_states(
    status: str, scope: str, actor: str | None, members: list[str], available: bool,
) -> None:
    assert clue_discovery_available(status, actor_id=actor, visibility_scope=scope, visible_to=members) is available


def test_informed_share_recipient_cannot_farm_a_new_discovery(client: TestClient) -> None:
    sid = _first_discovery(client)
    requested = client.post(f"/sessions/{sid}/investigator/clue-share-requests", json={
        "actor_id": "investigator-3", "clue_id": clues.CORE_CLUE_ID,
        "target_actor_ids": ["investigator-2"], "expected_state_version": clues._snapshot(client, sid)["state_version"],
    })
    assert requested.status_code == 201, requested.text
    approved = client.post(f"/sessions/{sid}/keeper/clue-share-requests/{requested.json()['clue_share_request_action_id']}/decision", json={
        "operator_id": clues.KEEPER_ID, "decision": "approve",
        "expected_state_version": clues._snapshot(client, sid)["state_version"],
    })
    assert approved.status_code == 201, approved.text
    source, receipt = _investigate(client, sid, "investigator-2")
    before = clues._snapshot(client, sid)
    assert "investigator-2" not in clues._clue(before, clues.CORE_CLUE_ID)["owner_actor_ids"]
    assert _resolve(client, sid, source, receipt).status_code == 400
    assert clues._snapshot(client, sid) == before


def test_independent_discovery_does_not_implicitly_publish_but_can_be_explicitly_shared(client: TestClient) -> None:
    sid = _first_discovery(client)
    source, receipt = _investigate(client, sid, "investigator-2")
    before = clues._snapshot(client, sid)
    assert _resolve(client, sid, source, receipt, outcome="shared_with_party").status_code == 400
    assert clues._snapshot(client, sid) == before
    published = _resolve(client, sid, source, receipt, outcome="shared_with_party", audience_expansion_confirmed=True)
    assert published.status_code == 201, published.text
    for actor in ("investigator-1", "investigator-2", "investigator-3", "investigator-4"):
        assert clues.CORE_CLUE_TEXT in _visible(client, sid, actor)
    assert FIRST_RESULT not in _visible(client, sid, "investigator-4")
    assert FIRST_RESULT not in _visible(client, sid, "investigator-2")


def test_single_owner_and_non_owner_share_recipient_remain_informed_after_rediscovery(client: TestClient) -> None:
    sid = groups._split_session(client)
    first, first_receipt = groups._investigate(client, sid, private=True)
    assert _resolve(client, sid, first, first_receipt, narration=FIRST_RESULT).status_code == 201
    requested = client.post(f"/sessions/{sid}/investigator/clue-share-requests", json={
        "actor_id": "investigator-1", "clue_id": clues.CORE_CLUE_ID,
        "target_actor_ids": ["investigator-3"], "expected_state_version": clues._snapshot(client, sid)["state_version"],
    })
    assert requested.status_code == 201, requested.text
    approved = client.post(f"/sessions/{sid}/keeper/clue-share-requests/{requested.json()['clue_share_request_action_id']}/decision", json={
        "operator_id": clues.KEEPER_ID, "decision": "approve",
        "expected_state_version": clues._snapshot(client, sid)["state_version"],
    })
    assert approved.status_code == 201, approved.text
    _move(client, sid, ["investigator-2"], clues.SCENE_ID, operator_id=clues.KEEPER_ID)
    second, second_receipt = _investigate(client, sid, "investigator-2")
    assert _resolve(client, sid, second, second_receipt).status_code == 201
    clue = clues._clue(clues._snapshot(client, sid), clues.CORE_CLUE_ID)
    assert clue["visible_to"] == ["investigator-1", "investigator-3", "investigator-2"]
    assert clue["owner_actor_ids"] == ["investigator-1", "investigator-2"]
    assert clues.CORE_CLUE_TEXT in _visible(client, sid, "investigator-3")
    assert FIRST_RESULT not in _visible(client, sid, "investigator-3")
    assert SECOND_RESULT not in _visible(client, sid, "investigator-3")
    assert clues.CORE_CLUE_TEXT not in _visible(client, sid, "investigator-4")
