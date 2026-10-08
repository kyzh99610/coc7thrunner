from __future__ import annotations

import json
from html import escape
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.domain.investigation_memory import archive_investigation_findings
from coc_runner.domain.models import (
    ActorType, AuthoritativeActionSource, InvestigatorCaseMemory,
    SessionStatus, UpdateSessionLifecycleRequest, VisibilityScope,
)
from coc_runner.domain.scenario_examples import (
    build_fog_harbor_bells_scenario,
    midnight_archive_payload,
)
from tests import test_keeper_supervised_clue_discovery_resolution as clues
from tests.test_private_clue_investigation import _investigate
from tests.test_private_investigator_declarations import _visible
from tests.test_split_party_action_audience import _move
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client
from tests.helpers import make_participant
from coc_runner.main import create_app


HINT = "你只看出鞋印通往旧仓库，可以去找当晚的巡查副本核实。"
CLUE_ID = "clue.fog_harbor_footprints"


def _source(client: TestClient, players: int = 2, *, split: bool = False) -> str:
    scenario = build_fog_harbor_bells_scenario().model_dump(mode="json")
    if split:
        scenario["scenes"].append({
            "scene_id": "scene.hall", "title": "公共大厅", "summary": "另一处已知地点。",
            "phase": "investigation", "revealed": True,
        })
    return clues._start_session(
        client,
        participant_count=players,
        scenario=scenario,
    )


def _finding(
    client: TestClient, sid: str, *, private: bool = True, narration: str = HINT,
    outcome: str = "partial_fail_forward", roll: int = 80,
) -> dict[str, Any]:
    source, receipt = _investigate(client, sid, private=private, roll=roll)
    response = client.post(
        f"/sessions/{sid}/keeper/clues/{CLUE_ID}/discovery-resolution",
        json={
            "operator_id": clues.KEEPER_ID,
            "expected_state_version": clues._snapshot(client, sid)["state_version"],
            "source_player_action_id": source.action_id,
            "rule_check_receipt_action_id": receipt.action_id,
            "outcome": outcome,
            "result_narration": narration,
            "resolution_confirmed": True,
            "audience_expansion_confirmed": outcome == "shared_with_party",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _finish(client: TestClient, sid: str) -> dict[str, Any]:
    response = client.post(
        f"/sessions/{sid}/keeper/scenario-resolution",
        json={
            "operator_id": clues.KEEPER_ID,
            "expected_state_version": clues._snapshot(client, sid)["state_version"],
            "conclusion_id": "conclusion.fog_harbor_resolved",
            "public_epilogue": "调查暂告一段落，队伍带着尚未核实的问题继续旅途。",
            "keeper_note": "仅供 Keeper 的未揭示真相，不能进入调查员记忆。",
            "override_reason": "Keeper 确认本场在此收束，未解问题留待后续调查。",
            "resolution_confirmed": True,
            "override_confirmed": True,
        },
    )
    assert response.status_code == 201, response.text
    return clues._snapshot(client, sid)


def _follow_up(
    client: TestClient, sid: str, source: dict[str, Any], **overrides: Any,
) -> str:
    response = client.post(
        f"/sessions/{sid}/keeper/follow-up",
        json={
            "operator_id": clues.KEEPER_ID,
            "expected_state_version": source["state_version"],
            "scenario": midnight_archive_payload(),
            "carryover_confirmed": True,
            **overrides,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["session_id"]


@pytest.mark.parametrize("players", [1, 2, 3, 4])
def test_partial_findings_survive_follow_up_without_revealing_full_clue(
    client: TestClient, players: int,
) -> None:
    sid = _source(client, players)
    finding = _finding(client, sid)
    assert HINT in client.get(f"/app/sessions/{sid}/investigator/investigator-1/recap").text
    completed = _finish(client, sid)
    child = _follow_up(client, sid, completed)
    snapshot = clues._snapshot(client, child)
    memory = snapshot["character_states"]["investigator-1"]["case_memory_history"][0]
    assert memory["investigation_findings"] == [{
        "source_event_id": finding["authoritative_event"]["event_id"],
        "outcome": "partial_fail_forward",
        "summary": HINT,
        "shared_with_party": False,
    }]
    assert memory["known_clues"] == []
    assert snapshot["character_states"]["investigator-1"]["clue_ids"] == []
    own_page = client.get(f"/app/sessions/{child}/investigator/investigator-1/recap").text
    assert HINT in own_page
    assert "已确认的调查记录" in own_page and "部分发现／后续方向" in own_page
    assert "未揭示真相" not in own_page
    for index in range(2, players + 1):
        actor = f"investigator-{index}"
        assert snapshot["character_states"][actor]["case_memory_history"][0].get("investigation_findings", []) == []
        assert HINT not in client.get(f"/app/sessions/{child}/investigator/{actor}/recap").text
    assert clues._snapshot(client, sid) == completed
    assert CLUE_ID not in json.dumps(memory, ensure_ascii=False)


@pytest.mark.parametrize("private", [False, True])
def test_findings_are_scoped_in_api_recap_keeper_and_restart(
    client: TestClient, private: bool,
) -> None:
    sid = _source(client, 4)
    narration = '待核实的 <script>alert("并非脚本")</script> 记录 & 港务副本'
    _finding(client, sid, private=private, narration=narration)
    completed = _finish(client, sid)
    child = _follow_up(client, sid, completed)
    assert _follow_up(client, sid, completed) == child
    snapshot = clues._snapshot(client, child)
    encoded_narration = json.dumps(narration, ensure_ascii=False)[1:-1]
    for actor in ("investigator-1", "investigator-2", "investigator-3", "investigator-4"):
        expected = not private or actor == "investigator-1"
        view = _visible(client, child, actor)
        assert (encoded_narration in view) is expected
        for suffix in ("", "/recap"):
            page = client.get(f"/app/sessions/{child}/investigator/{actor}{suffix}")
            assert page.status_code == 200
            if suffix == "/recap":
                assert page.headers["cache-control"] == "no-store"
            assert (escape(narration) in page.text) is expected
            assert narration not in page.text
    assert escape(narration) in client.get(f"/app/sessions/{child}/keeper").text
    assert narration not in client.get(f"/app/sessions/{child}/recap").text
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert clues._snapshot(resumed, child) == snapshot
        assert clues._snapshot(resumed, sid) == completed
        assert encoded_narration in _visible(resumed, child, "investigator-1")


def test_original_witnesses_keep_partial_memory_after_regrouping(client: TestClient) -> None:
    sid = _source(client, 3, split=True)
    _move(client, sid, ["investigator-3"], "scene.hall", operator_id=clues.KEEPER_ID)
    _finding(client, sid, private=False)
    _move(client, sid, ["investigator-2"], "scene.hall", operator_id=clues.KEEPER_ID)
    _move(client, sid, ["investigator-3"], "scene.fog_harbor_dock", operator_id=clues.KEEPER_ID)
    child = _follow_up(client, sid, _finish(client, sid))
    snapshot = clues._snapshot(client, child)
    for actor in ("investigator-1", "investigator-2"):
        assert HINT in _visible(client, child, actor)
        memory = snapshot["character_states"][actor]["case_memory_history"][0]
        assert memory["investigation_findings"][0]["shared_with_party"] is False
    assert HINT not in _visible(client, child, "investigator-3")


def test_retired_actors_and_replacements_do_not_transfer_private_findings(client: TestClient) -> None:
    sid = _source(client)
    _finding(client, sid)
    completed = _finish(client, sid)
    child = _follow_up(
        client, sid, completed,
        retirements=[{"actor_id": "investigator-1", "keeper_reason": "旧调查员暂离队伍。"}],
        new_participants=[make_participant("investigator-new", "新同伴")],
        roster_change_confirmed=True,
    )
    snapshot = clues._snapshot(client, child)
    assert "investigator-1" not in snapshot["character_states"]
    assert snapshot["character_states"]["investigator-new"]["case_memory_history"] == []
    assert HINT not in json.dumps(snapshot, ensure_ascii=False)
    assert clues._snapshot(client, sid) == completed


def test_findings_accumulate_across_three_cases_without_reinterpreting_them(client: TestClient) -> None:
    sid = _source(client)
    _finding(client, sid)
    first = _finish(client, sid)
    second = _follow_up(client, sid, first, scenario=build_fog_harbor_bells_scenario().model_dump(mode="json"))
    service = client.app.state.session_service
    service.update_keeper_session_lifecycle(second, UpdateSessionLifecycleRequest(
        operator_id=clues.KEEPER_ID, target_status=SessionStatus.ACTIVE,
        expected_state_version=clues._snapshot(client, second)["state_version"],
    ))
    next_hint = "第二场核对后仍缺签收时间，可再访当值守卫。"
    _finding(client, second, private=False, narration=next_hint)
    completed = _finish(client, second)
    third = _follow_up(client, second, completed)
    histories = clues._snapshot(client, third)["character_states"]
    own = histories["investigator-1"]["case_memory_history"]
    peer = histories["investigator-2"]["case_memory_history"]
    assert [m["source_session_id"] for m in own] == [sid, second]
    assert [m["investigation_findings"][0]["summary"] for m in own] == [HINT, next_hint]
    assert peer[0].get("investigation_findings", []) == []
    assert peer[1]["investigation_findings"][0]["summary"] == next_hint
    assert all(m["known_clues"] == [] for m in own)
    assert clues._snapshot(client, sid) == first
    assert clues._snapshot(client, second) == completed


@pytest.mark.parametrize("outcome", ["private_to_investigator", "shared_with_party", "no_new_information"])
def test_full_and_no_information_results_keep_reviewed_narration_only(client: TestClient, outcome: str) -> None:
    sid = _source(client)
    # A successful check may still yield no new information by explicit Keeper ruling.
    _finding(client, sid, outcome=outcome, roll=20)
    session = client.app.state.session_service.repository.get(sid)
    assert session is not None
    own = archive_investigation_findings(session, actor_id="investigator-1")
    assert len(own) == 1 and own[0].outcome == outcome and own[0].summary == HINT
    serialized = json.dumps([item.model_dump(mode="json") for item in own], ensure_ascii=False)
    assert CLUE_ID not in serialized
    assert next(c.text for c in session.scenario.clues if c.clue_id == CLUE_ID) not in serialized
    peer = archive_investigation_findings(session, actor_id="investigator-2")
    assert bool(peer) is (outcome == "shared_with_party")


@pytest.mark.parametrize("tamper", [
    "unlinked_event", "invalidated_action", "draft_source", "non_keeper_action",
    "non_authoritative_event", "hidden_event", "hallucinated_event", "wrong_type",
    "changed_narration", "changed_outcome", "changed_source", "missing_confirmation",
    "duplicate_event", "duplicate_link", "empty_narration", "oversized_narration",
    "unknown_outcome",
    "expanded_audience", "missing_source", "withdrawn_source",
])
def test_unconfirmed_invalidated_or_inconsistent_events_are_not_archived(
    client: TestClient, tamper: str,
) -> None:
    sid = _source(client)
    result = _finding(client, sid)
    session = client.app.state.session_service.repository.get(sid)
    assert session is not None
    event = next(e for e in session.timeline if e.event_id == result["authoritative_event"]["event_id"])
    action = next(a for a in session.authoritative_actions if a.canonical_event_id == event.event_id)
    if tamper == "unlinked_event":
        action.canonical_event_id = None
    elif tamper == "invalidated_action":
        action.invalidated_by_rollback_version = 99
    elif tamper == "draft_source":
        action.source_type = AuthoritativeActionSource.REVIEWED_DRAFT
    elif tamper == "non_keeper_action":
        action.actor_type = ActorType.INVESTIGATOR
    elif tamper == "non_authoritative_event":
        event.is_authoritative = False
    elif tamper == "hidden_event":
        event.visibility_scope = VisibilityScope.KP_ONLY
    elif tamper == "hallucinated_event":
        event.hallucination_flag = True
    elif tamper == "wrong_type":
        event.structured_payload["type"] = "unreviewed_candidate"
    elif tamper == "changed_narration":
        event.structured_payload["result_narration"] = "未确认的新文本"
    elif tamper == "changed_outcome":
        event.structured_payload["outcome"] = "shared_with_party"
    elif tamper == "changed_source":
        event.structured_payload["source_actor_id"] = "investigator-2"
    elif tamper == "missing_confirmation":
        event.structured_payload["keeper_decided"] = False
    elif tamper == "duplicate_event":
        session.timeline.append(event.model_copy(deep=True))
    elif tamper == "duplicate_link":
        session.authoritative_actions.append(action.model_copy(update={"action_id": "action-duplicate"}))
    elif tamper == "expanded_audience":
        event.visibility_scope = VisibilityScope.PUBLIC
        event.visible_to = []
    elif tamper == "missing_source":
        source_id = event.structured_payload["source_player_action_ids"][0]
        session.authoritative_actions = [a for a in session.authoritative_actions if a.action_id != source_id]
    elif tamper == "withdrawn_source":
        source_id = event.structured_payload["source_player_action_ids"][0]
        next(a for a in session.authoritative_actions if a.action_id == source_id).invalidated_by_rollback_version = 99
    else:
        key = "outcome" if tamper == "unknown_outcome" else "result_narration"
        value = "unknown" if tamper == "unknown_outcome" else (" " if tamper == "empty_narration" else "长" * 601)
        event.structured_payload[key] = action.structured_action[key] = value
    assert archive_investigation_findings(session, actor_id="investigator-1") == []


def test_legacy_case_memory_defaults_and_duplicate_provenance(client: TestClient) -> None:
    sid = _source(client)
    _finding(client, sid)
    child = _follow_up(client, sid, _finish(client, sid))
    raw = clues._snapshot(client, child)["character_states"]["investigator-1"]["case_memory_history"][0]
    legacy = {key: value for key, value in raw.items() if key != "investigation_findings"}
    assert InvestigatorCaseMemory.model_validate(legacy).investigation_findings == []
    assert InvestigatorCaseMemory.model_validate(legacy).model_dump(mode="json") == legacy
    with pytest.raises(ValidationError, match="findings must be unique"):
        InvestigatorCaseMemory.model_validate({**raw, "investigation_findings": raw["investigation_findings"] * 2})


def test_separate_role_leases_cannot_read_other_investigator_memory(client: TestClient) -> None:
    sid = _source(client)
    _finding(client, sid)
    child = _follow_up(client, sid, _finish(client, sid))
    with _network_client(client.app) as peer:
        peer.get(f"/app/sessions/{child}/join")
        joined = peer.post(f"/app/sessions/{child}/join", headers={"origin": LOCAL_ORIGIN}, data={
            "code": client.app.state.session_role_access.code_for(child, "investigator-2"),
        })
        assert joined.status_code == 200
        assert HINT not in peer.get(f"/app/sessions/{child}/investigator/investigator-2/recap").text
        blocked = peer.get(f"/app/sessions/{child}/investigator/investigator-1/recap")
        assert blocked.status_code == 403 and HINT not in blocked.text
        blocked_api = peer.get(f"/sessions/{child}/state", params={"viewer_role": "investigator", "viewer_id": "investigator-1"})
        assert blocked_api.status_code == 403 and HINT not in blocked_api.text
