from __future__ import annotations

import json
from html import escape
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from coc_runner.api.web_case_memory import render_case_memory_cards
from coc_runner.application.scenario_resolution import collect_scenario_resolution_runtime_blockers
from coc_runner.application.session_continuity import build_investigator_case_memory
from coc_runner.domain.models import (
    ClueProgressState, ScenarioClue, SessionStatus, UpdateSessionLifecycleRequest,
    ViewerRole, VisibilityScope,
)
from coc_runner.domain.secrets import filter_session_for_viewer
from coc_runner.main import create_app
from tests import test_keeper_supervised_clue_discovery_resolution as clues
from tests.helpers import make_participant
from tests.test_investigation_findings_continuity import CLUE_ID, _finish, _follow_up, _source
from tests.test_keeper_clue_discovery_without_check import REASON, _declare, _resolve


SHARE_NOTE = "仅供 Keeper 核对的分享理由，不属于线索正文。"


def _discover(client: TestClient, sid: str) -> dict[str, Any]:
    response = _resolve(
        client, sid, _declare(client, sid), clue_id=CLUE_ID,
        outcome="private_to_investigator",
    )
    assert response.status_code == 201, response.text
    return clues._clue(clues._snapshot(client, sid), CLUE_ID)


def _request(client: TestClient, sid: str, source: str, targets: list[str]) -> str:
    response = client.post(f"/sessions/{sid}/investigator/clue-share-requests", json={
        "actor_id": source, "clue_id": CLUE_ID, "target_actor_ids": targets,
        "expected_state_version": clues._snapshot(client, sid)["state_version"],
    })
    assert response.status_code == 201, response.text
    return response.json()["clue_share_request_action_id"]


def _decide(client: TestClient, sid: str, request: str, decision: str = "approve") -> None:
    response = client.post(f"/sessions/{sid}/keeper/clue-share-requests/{request}/decision", json={
        "operator_id": clues.KEEPER_ID, "decision": decision, "keeper_note": SHARE_NOTE,
        "expected_state_version": clues._snapshot(client, sid)["state_version"],
    })
    assert response.status_code == 201, response.text


def _memory(snapshot: dict[str, Any], actor: str) -> list[dict[str, Any]]:
    return snapshot["character_states"][actor]["case_memory_history"][0]["known_clues"]


@pytest.mark.parametrize("players", [2, 3, 4])
def test_approved_recipient_keeps_clue_without_becoming_discoverer(
    client: TestClient, players: int,
) -> None:
    sid = _source(client, players)
    original_clue = _discover(client, sid)
    _decide(client, sid, _request(client, sid, "investigator-1", ["investigator-2"]))
    shared = clues._snapshot(client, sid)
    shared_clue = clues._clue(shared, CLUE_ID)
    assert shared_clue["owner_actor_ids"] == original_clue["owner_actor_ids"] == ["investigator-1"]
    assert shared_clue["discovered_by"] == original_clue["discovered_by"]
    assert shared["character_states"]["investigator-2"]["clue_ids"] == []
    for index in range(1, players + 1):
        view = clues._view(client, sid, viewer_role="investigator", viewer_id=f"investigator-{index}")
        assert SHARE_NOTE not in json.dumps(view, ensure_ascii=False)

    completed = _finish(client, sid)
    child = _follow_up(client, sid, completed)
    assert _follow_up(client, sid, completed) == child
    snapshot = clues._snapshot(client, child)
    archive_ref = _memory(snapshot, "investigator-1")[0]["archive_ref"]
    assert UUID(hex=archive_ref).version == 4
    expected = [{"title": shared_clue["title"], "summary": shared_clue["text"], "full_text": shared_clue["text"],
                 "shared_with_party": False, "status": "private_to_actor", "archive_ref": archive_ref}]
    for index in range(1, players + 1):
        actor = f"investigator-{index}"
        assert _memory(snapshot, actor) == (expected if index <= 2 else [])
        state = snapshot["character_states"][actor]
        assert state["clue_ids"] == []
        view = clues._view(client, child, viewer_role="investigator", viewer_id=actor)
        serialized = json.dumps(view, ensure_ascii=False)
        assert (shared_clue["text"] in serialized) is (index <= 2)
        for secret in (SHARE_NOTE, REASON, CLUE_ID, "第三夜账册缺页"):
            assert secret not in json.dumps(state["case_memory_history"], ensure_ascii=False)
        for suffix in ("", "/recap", "/case-history"):
            page = client.get(f"/app/sessions/{child}/investigator/{actor}{suffix}")
            assert page.status_code == 200
            assert (escape(shared_clue["text"]) in page.text) is (index <= 2)
        archive_search = client.get(
            f"/app/sessions/{child}/investigator/{actor}/case-history",
            params={"q": shared_clue["title"]},
        )
        assert (escape(shared_clue["text"]) in archive_search.text) is (index <= 2)
    assert shared_clue["text"] not in client.get(f"/app/sessions/{child}/recap").text
    assert clues._snapshot(client, sid) == completed
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as restarted:
        assert clues._snapshot(restarted, child) == snapshot
        assert clues._snapshot(restarted, sid) == completed
        assert _memory(clues._snapshot(restarted, child), "investigator-2") == expected


def test_transitive_sharing_survives_two_archives_without_transfer_to_replacement(client: TestClient) -> None:
    sid = _source(client, 4)
    clue = _discover(client, sid)
    _decide(client, sid, _request(client, sid, "investigator-1", ["investigator-2"]))
    _decide(client, sid, _request(client, sid, "investigator-2", ["investigator-3"]))
    completed = _finish(client, sid)
    second = _follow_up(
        client, sid, completed,
        retirements=[{"actor_id": "investigator-1", "keeper_reason": "暂离队伍。"}],
        new_participants=[make_participant("investigator-new", "新同伴")],
        roster_change_confirmed=True,
    )
    service = client.app.state.session_service
    service.update_keeper_session_lifecycle(second, UpdateSessionLifecycleRequest(
        operator_id=clues.KEEPER_ID, target_status=SessionStatus.ACTIVE,
        expected_state_version=clues._snapshot(client, second)["state_version"],
    ))
    # The second case's own conclusion is used, not the first scenario's IDs.
    scenario = clues._snapshot(client, second)["scenario"]
    response = client.post(f"/sessions/{second}/keeper/scenario-resolution", json={
        "operator_id": clues.KEEPER_ID,
        "expected_state_version": clues._snapshot(client, second)["state_version"],
        "conclusion_id": scenario["conclusions"][0]["conclusion_id"],
        "public_epilogue": "队伍核对了新一场的公开记录。",
        "override_reason": "Keeper 在此收束本场，原案线索仅作为旧记忆保留。",
        "resolution_confirmed": True, "override_confirmed": True,
    })
    assert response.status_code == 201, response.text
    second_completed = clues._snapshot(client, second)
    third = _follow_up(client, second, second_completed)
    snapshot = clues._snapshot(client, third)
    for actor in ("investigator-2", "investigator-3"):
        assert _memory(snapshot, actor)[0]["summary"] == clue["text"]
        assert snapshot["character_states"][actor]["case_memory_history"][1]["known_clues"] == []
    for actor in ("investigator-4", "investigator-new"):
        assert clue["text"] not in json.dumps(
            snapshot["character_states"][actor]["case_memory_history"], ensure_ascii=False,
        )
    assert clues._snapshot(client, sid) == completed
    assert clues._snapshot(client, second) == second_completed


def test_rejected_and_rolled_back_shares_do_not_become_known_clues(client: TestClient) -> None:
    sid = _source(client, 3)
    _discover(client, sid)
    request = _request(client, sid, "investigator-1", ["investigator-2"])
    before_approval = clues._snapshot(client, sid)
    pending = client.app.state.session_service.repository.get(sid)
    assert pending is not None
    assert "pending_clue_share_request" in collect_scenario_resolution_runtime_blockers(pending)
    assert not filter_session_for_viewer(
        pending, viewer_id="investigator-2", viewer_role=ViewerRole.INVESTIGATOR,
    ).scenario.clues
    _decide(client, sid, request)
    rollback = client.post(f"/sessions/{sid}/rollback", json={"target_version": before_approval["state_version"]})
    assert rollback.status_code == 200, rollback.text
    assert clues._clue(clues._snapshot(client, sid), CLUE_ID)["visible_to"] == ["investigator-1"]
    _decide(client, sid, request, "reject")
    _decide(client, sid, _request(client, sid, "investigator-1", ["investigator-3"]), "reject")
    child = _follow_up(client, sid, _finish(client, sid))
    snapshot = clues._snapshot(client, child)
    assert len(_memory(snapshot, "investigator-1")) == 1
    assert _memory(snapshot, "investigator-2") == _memory(snapshot, "investigator-3") == []


@pytest.mark.parametrize("scope,visible_to,status,expected", [
    (VisibilityScope.PUBLIC, [], ClueProgressState.DISCOVERED, True),
    (VisibilityScope.PUBLIC, [], ClueProgressState.UNDISCOVERED, False),
    (VisibilityScope.SHARED_CLUE, ["investigator-2"], ClueProgressState.SHARED_WITH_PARTY, True),
    (VisibilityScope.SHARED_CLUE, ["investigator-1"], ClueProgressState.SHARED_WITH_PARTY, False),
    (VisibilityScope.SHARED_SUBSET, ["investigator-2"], ClueProgressState.PRIVATE_TO_ACTOR, True),
    (VisibilityScope.SHARED_SUBSET, ["investigator-1"], ClueProgressState.PRIVATE_TO_ACTOR, False),
    (VisibilityScope.INVESTIGATOR_PRIVATE, ["investigator-2"], ClueProgressState.DISCOVERED, True),
    (VisibilityScope.KP_ONLY, [], ClueProgressState.PARTIALLY_UNDERSTOOD, False),
    (VisibilityScope.KP_ONLY, ["investigator-2"], ClueProgressState.DISCOVERED, False),
    (VisibilityScope.SYSTEM_INTERNAL, ["investigator-2"], ClueProgressState.DISCOVERED, False),
])
def test_case_archive_matches_visible_clue_knowledge_not_ownership(
    client: TestClient, scope: VisibilityScope, visible_to: list[str],
    status: ClueProgressState, expected: bool,
) -> None:
    sid = _source(client)
    _finish(client, sid)
    session = client.app.state.session_service.repository.get(sid)
    assert session is not None
    clue = ScenarioClue(
        clue_id="clue.test-archive", title="已获知的旧案记录",
        text="只归档调查员已经能阅读的正文。", status=status,
        visibility_scope=scope, visible_to=visible_to,
        owner_actor_ids=["investigator-1"], discovered_by=["investigator-1"],
    )
    session.scenario.clues = [clue]
    before = session.model_dump(mode="json")
    view = filter_session_for_viewer(session, viewer_id="investigator-2", viewer_role=ViewerRole.INVESTIGATOR)
    memory = build_investigator_case_memory(session, actor_id="investigator-2")
    assert bool(view.scenario.clues) is expected
    assert bool(memory.known_clues) is expected
    assert session.model_dump(mode="json") == before


def test_shared_memory_escapes_text_and_archives_no_keeper_metadata(client: TestClient) -> None:
    sid = _source(client)
    _finish(client, sid)
    session = client.app.state.session_service.repository.get(sid)
    assert session is not None
    text = '<script>alert("旧案")</script> & ' + "公开字迹" * 180
    session.scenario.clues = [ScenarioClue(
        title='<img src=x onerror="alert(1)">', text=text,
        status=ClueProgressState.PRIVATE_TO_ACTOR,
        visibility_scope=VisibilityScope.SHARED_SUBSET, visible_to=["investigator-2"],
        core_clue_flag=True, alternate_paths=["Keeper 未公开的获取路径"],
        fail_forward_text="未获知的局部提示", discovered_via="仅供 Keeper 的来源",
    )]
    memory = build_investigator_case_memory(session, actor_id="investigator-2")
    assert len(memory.known_clues[0].summary) <= 600
    serialized = json.dumps(memory.model_dump(mode="json"), ensure_ascii=False)
    for secret in ("获取路径", "局部提示", "discovered_via", "core_clue_flag", "clue_id"):
        assert secret not in serialized
    rendered = render_case_memory_cards([memory.model_dump(mode="json")], limit=1, include_source_recap_link=False)
    assert escape(memory.known_clues[0].summary[:100]) in rendered
    assert "<script>" not in rendered and "<img " not in rendered
