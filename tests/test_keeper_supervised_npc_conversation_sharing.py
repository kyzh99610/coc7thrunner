from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.application.ai_provider_contracts import AiTableRole
from coc_runner.application.ai_turn_context import AiTurnContextBuilder
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.application.scenario_resolution import collect_scenario_resolution_runtime_blockers
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    InvestigatorNpcConversationShareRequest, KeeperNpcConversationShareDecisionRequest,
    KeeperParticipantAttendanceRequest, ParticipantKind,
)
from coc_runner.domain.npc_conversation import NpcConversationRecord
from coc_runner.main import create_app
from tests.test_keeper_supervised_campaign_world_memory import _follow_up, _resolve
from tests.test_keeper_supervised_npc_conversation_actions import _question, _session
from tests.test_keeper_supervised_npc_conversations import (
    KEEPER_ID, SOURCE_ID, SECRET, STATEMENT, _follow, _move, _record, _setup, _snapshot,
)
from tests.test_keeper_supervised_npc_state import _investigator_state
from tests.test_keeper_supervised_returning_npc_reentry import _activate, _returning_scenario
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


def _prepare(client: TestClient, count: int = 4) -> str:
    npc_id = _setup(client, count)
    assert _record(client, npc_id).status_code == 200
    record_id = _snapshot(client)["npc_conversations"][0]["record_id"]
    if count > 1:
        _move(client, "investigator-1", "scene.fog_harbor_dock")
    return record_id


def _share(client: TestClient, record_id: str, *, actor: str = "investigator-2",
           targets: tuple[str, ...] = ("investigator-1",), session_id: str = SOURCE_ID, **overrides):
    data = {"expected_state_version": str(_snapshot(client, session_id)["state_version"]),
            "share_confirmed": "true", **{f"share_target__{target}": "true" for target in targets}}
    data.update(overrides)
    return client.post(f"/app/sessions/{session_id}/investigator/{actor}/npc-conversations/{record_id}/share", data=data)


def _decide(client: TestClient, record_id: str, *, session_id: str = SOURCE_ID, share_id: str | None = None, **overrides):
    if share_id is None:
        record = next(item for item in _snapshot(client, session_id)["npc_conversations"] if item["record_id"] == record_id)
        share_id = record["shares"][-1]["share_id"]
    data = {"operator_id": KEEPER_ID, "expected_state_version": str(_snapshot(client, session_id)["state_version"]),
            "decision": "approve", "decision_confirmed": "true"}
    data.update(overrides)
    return client.post(f"/app/sessions/{session_id}/keeper/npc-conversations/{record_id}/shares/{share_id}/decision", data=data)


def _known(client: TestClient, actor: str = "investigator-1", session_id: str = SOURCE_ID) -> dict:
    return _investigator_state(client, session_id, actor)


@pytest.mark.parametrize("count", [2, 3, 4])
def test_keeper_approval_shares_frozen_secondhand_copy_not_original_witnesses_or_world(client: TestClient, count: int) -> None:
    record_id = _prepare(client, count)
    before = _snapshot(client)
    player = client.get(f"/app/sessions/{SOURCE_ID}/investigator/investigator-2")
    assert "向队友转述这段对话" in player.text
    assert _share(client, record_id).status_code == 200
    pending = _snapshot(client)
    assert not _known(client).get("visible_npc_conversations")
    assert STATEMENT not in json.dumps(_known(client), ensure_ascii=False)
    assert "pending_npc_conversation_share" in collect_scenario_resolution_runtime_blockers(_session(client))
    assert inspect_player_turn(_session(client)).source_actions == ()
    assert "批准转述" in client.get(f"/app/sessions/{SOURCE_ID}/keeper").text
    assert _decide(client, record_id).status_code == 200
    after = _snapshot(client)
    assert after["state_version"] == before["state_version"] + 2
    assert after["npc_conversations"][0]["heard_by_actor_ids"] == before["npc_conversations"][0]["heard_by_actor_ids"]
    assert after["npc_conversations"][0]["shares"][0]["decision"] == "approved"
    known = _known(client)["visible_npc_conversations"][0]
    assert known["text"] == STATEMENT and known["status"] == "open" and known["relayed_by"]
    assert not any(key in known for key in ("operator_id", "heard_by_actor_ids", "shares", "source_scene_id"))
    assert "非亲耳证言" in client.get(f"/app/sessions/{SOURCE_ID}/investigator/investigator-1").text
    assert "上方已知记录范围" in client.get(f"/app/sessions/{SOURCE_ID}/investigator/investigator-1").text
    assert "pending_npc_conversation_share" not in collect_scenario_resolution_runtime_blockers(_session(client))
    for key in ("scenario", "canonical_state", "character_states", "progress_state", "behavior_memory", "draft_actions", "reviewed_actions", "authoritative_actions"):
        assert after[key] == before[key], key
    assert pending["timeline"][-1]["visible_to"] == ["investigator-2"]
    assert after["timeline"][-1]["visible_to"] == ["investigator-2", "investigator-1"]
    context = AiTurnContextBuilder(client.app.state.session_service).build_context(SOURCE_ID, role=AiTableRole.PLAYER, actor_id="investigator-1")
    assert "非亲耳证言" in context.to_stable_json() and STATEMENT in context.to_stable_json()


def test_rejection_and_other_original_witnesses_do_not_receive_request(client: TestClient) -> None:
    record_id = _prepare(client)
    npc_id = _snapshot(client)["npc_conversations"][0]["npc_id"]
    assert _record(client, npc_id, publish_to_witnesses="false", text=SECRET).status_code == 200
    assert _share(client, record_id).status_code == 200
    share_id = _snapshot(client)["npc_conversations"][0]["shares"][0]["share_id"]
    assert share_id not in json.dumps(_known(client, "investigator-3"), ensure_ascii=False)
    assert _decide(client, record_id, decision="reject").status_code == 200
    assert STATEMENT not in json.dumps(_known(client), ensure_ascii=False)
    assert SECRET not in json.dumps(_known(client, "investigator-2"), ensure_ascii=False)
    after = _snapshot(client)
    assert _decide(client, record_id).status_code == 400
    assert _snapshot(client) == after
    assert _share(client, record_id).status_code == 200


def test_approval_never_swaps_submitted_snapshot_for_newer_followup_and_can_explicitly_refresh(client: TestClient) -> None:
    record_id = _prepare(client)
    assert _follow(client, record_id, note="申请前公开核验。", status="disputed").status_code == 200
    assert _share(client, record_id).status_code == 200
    assert _follow(client, record_id, note="申请之后仅原听众获知的新证据。", status="corroborated").status_code == 200
    assert _decide(client, record_id).status_code == 200
    known = _known(client)["visible_npc_conversations"][0]
    assert known["status"] == "disputed" and known["follow_up_notes"] == ["申请前公开核验。"]
    assert "申请之后" not in json.dumps(_known(client), ensure_ascii=False)
    assert _question(client, record_id, actor_id="investigator-1").status_code == 200
    reference = inspect_player_turn(_session(client)).source_actions[-1].structured_action["npc_conversation_reference"]
    assert reference["status"] == "disputed" and reference["relayed_by"]
    assert _share(client, record_id).status_code == 200
    assert _decide(client, record_id).status_code == 200
    assert _known(client)["visible_npc_conversations"][0]["status"] == "corroborated"


def test_secondhand_resharing_cannot_acquire_newer_original_followups_or_unknown_private_records(client: TestClient) -> None:
    _prepare(client)
    # The new quote has two firsthand listeners and two late-arriving recipients.
    _move(client, "investigator-4", "scene.fog_harbor_inn")
    _move(client, "investigator-1", "scene.fog_harbor_inn")
    npc_id = _snapshot(client)["npc_conversations"][0]["npc_id"]
    assert _record(client, npc_id, text="蓝箱子里只有旧地图。").status_code == 200
    record_id = _snapshot(client)["npc_conversations"][-1]["record_id"]
    _move(client, "investigator-1", "scene.fog_harbor_dock")
    _move(client, "investigator-4", "scene.fog_harbor_dock")
    assert _share(client, record_id).status_code == 200
    assert _decide(client, record_id).status_code == 200
    assert _follow(client, record_id, note="原听众之后才发现地图上的笔迹。", status="disputed").status_code == 200
    assert _share(client, record_id, actor="investigator-1", targets=("investigator-4",)).status_code == 200
    assert _decide(client, record_id).status_code == 200
    fourth = _known(client, "investigator-4")["visible_npc_conversations"][-1]
    assert fourth["status"] == "open" and fourth["follow_up_notes"] == []
    assert "原听众之后" not in json.dumps(_known(client, "investigator-4"), ensure_ascii=False)
    assert _question(client, record_id).status_code == 200
    declaration = inspect_player_turn(_session(client)).source_actions[0]
    assert "investigator-1" not in declaration.visible_to and "investigator-4" not in declaration.visible_to


def test_multi_target_approval_is_scoped_and_pending_request_prevents_discarding_session(client: TestClient) -> None:
    _prepare(client)
    _move(client, "investigator-1", "scene.fog_harbor_inn")
    _move(client, "investigator-4", "scene.fog_harbor_inn")
    npc_id = _snapshot(client)["npc_conversations"][0]["npc_id"]
    quote = "请你们帮我寻找失踪的邮差。"
    assert _record(client, npc_id, text=quote, kind="promise").status_code == 200
    record_id = _snapshot(client)["npc_conversations"][-1]["record_id"]
    _move(client, "investigator-1", "scene.fog_harbor_dock")
    _move(client, "investigator-4", "scene.fog_harbor_dock")
    assert _share(client, record_id, targets=("investigator-1", "investigator-4")).status_code == 200
    before = _snapshot(client)
    response = client.post(f"/sessions/{SOURCE_ID}/keeper/scenario-resolution", json={
        "operator_id": KEEPER_ID, "expected_state_version": before["state_version"],
        "conclusion_id": "conclusion.fog_harbor_resolved", "public_epilogue": "调查结束",
        "keeper_note": "不能丢弃待审转述", "override_reason": "测试待审请求收束限制",
        "resolution_confirmed": True, "override_confirmed": True,
    })
    assert response.status_code == 409 and "pending_npc_conversation_share" in response.text
    assert _snapshot(client) == before
    assert _decide(client, record_id).status_code == 200
    after = _snapshot(client)
    event_id = after["timeline"][-1]["event_id"]
    for target in ("investigator-1", "investigator-4"):
        assert _known(client, target)["visible_npc_conversations"][-1]["text"] == quote
    assert event_id not in json.dumps(_known(client, "investigator-3"))
    assert after["npc_conversations"][-1]["heard_by_actor_ids"] == ["investigator-2", "investigator-3"]


@pytest.mark.parametrize("overrides", [
    {"share_confirmed": "false"}, {"targets": ()}, {"targets": ("missing",)},
    {"targets": ("investigator-2",)}, {"targets": ("investigator-3",)}, {"actor": "missing"},
])
def test_invalid_share_requests_do_not_change_state(client: TestClient, overrides: dict) -> None:
    record_id = _prepare(client)
    before = _snapshot(client)
    assert _share(client, record_id, **overrides).status_code in {400, 404}
    assert _snapshot(client) == before


def test_guessed_private_and_unknown_record_errors_are_indistinguishable(client: TestClient) -> None:
    _prepare(client)
    npc_id = _snapshot(client)["npc_conversations"][0]["npc_id"]
    assert _record(client, npc_id, publish_to_witnesses="false", text=SECRET).status_code == 200
    private_id = _snapshot(client)["npc_conversations"][-1]["record_id"]
    before = _snapshot(client)
    for record_id in (private_id, "unknown-record"):
        response = _share(client, record_id)
        assert response.status_code == 400 and "无法转述未获知" in response.text
        assert SECRET not in response.text and private_id not in response.text
        assert _snapshot(client) == before


def test_split_party_and_missing_attendees_fail_closed_and_rejection_remains_possible(client: TestClient) -> None:
    record_id = _prepare(client)
    _move(client, "investigator-1", "scene.fog_harbor_inn")
    before = _snapshot(client)
    assert _share(client, record_id).status_code == 400
    assert _snapshot(client) == before
    _move(client, "investigator-1", "scene.fog_harbor_dock")
    assert _share(client, record_id).status_code == 200
    _move(client, "investigator-1", "scene.fog_harbor_inn")
    before = _snapshot(client)
    assert _decide(client, record_id).status_code == 400
    assert _snapshot(client) == before
    assert _decide(client, record_id, decision="reject").status_code == 200
    _move(client, "investigator-1", "scene.fog_harbor_dock")
    client.app.state.session_service.update_keeper_participant_attendance(SOURCE_ID, KeeperParticipantAttendanceRequest(
        operator_id=KEEPER_ID, actor_id="investigator-1", status="absent", absence_reason="测试离线",
        expected_state_version=_snapshot(client)["state_version"],
    ))
    before = _snapshot(client)
    assert _share(client, record_id).status_code == 400
    assert _snapshot(client) == before


def test_duplicates_stale_tabs_and_concurrent_requests_save_exactly_once(client: TestClient) -> None:
    record_id = _prepare(client)
    service = client.app.state.session_service
    version = _snapshot(client)["state_version"]
    def submit(_: int) -> str:
        try:
            service.request_npc_conversation_share(SOURCE_ID, record_id, InvestigatorNpcConversationShareRequest(
                actor_id="investigator-2", expected_state_version=version, target_actor_ids=["investigator-1"], share_confirmed=True,
            ))
            return "saved"
        except ConflictError:
            return "conflict"
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(submit, range(2))) == ["conflict", "saved"]
    before = _snapshot(client)
    assert _share(client, record_id).status_code == 400
    assert _decide(client, record_id, expected_state_version=str(version)).status_code == 409
    assert _decide(client, record_id, decision_confirmed="false").status_code == 400
    assert _decide(client, record_id, operator_id="investigator-2").status_code == 403
    assert _snapshot(client) == before
    share_id = before["npc_conversations"][0]["shares"][0]["share_id"]
    version = before["state_version"]
    def decide(approved: bool) -> str:
        try:
            service.decide_npc_conversation_share(SOURCE_ID, record_id, share_id, KeeperNpcConversationShareDecisionRequest(
                operator_id=KEEPER_ID, expected_state_version=version, approved=approved, decision_confirmed=True,
            ))
            return "saved"
        except ConflictError:
            return "conflict"
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(decide, [True, False])) == ["conflict", "saved"]
    assert _snapshot(client)["state_version"] == version + 1


def test_pending_requests_restart_and_approved_transfers_survive_cross_session_without_source_mutation(client: TestClient) -> None:
    record_id = _prepare(client)
    assert _share(client, record_id).status_code == 200
    with TestClient(create_app(client.app.state.settings)) as restarted:
        assert "批准转述" in restarted.get(f"/app/sessions/{SOURCE_ID}/keeper").text
        assert not _known(restarted).get("visible_npc_conversations")
        assert _decide(restarted, record_id).status_code == 200
    original = _resolve(client, SOURCE_ID)
    child = _activate(client, _follow_up(client, original, scenario=_returning_scenario(suffix="shared-conversation")))
    visible = _known(client, session_id=child["session_id"])["visible_npc_conversations"][0]
    assert visible["relayed_by"] and visible["text"] == STATEMENT
    assert _follow(client, record_id, session_id=child["session_id"], note="新场次只通知原听众。", status="disputed").status_code == 200
    assert "新场次只通知" not in json.dumps(_known(client, session_id=child["session_id"]), ensure_ascii=False)
    assert _snapshot(client) == original


def test_schema_refuses_forged_snapshot_targets_and_unreviewed_grants(client: TestClient) -> None:
    record_id = _prepare(client)
    with pytest.raises(ValidationError):
        InvestigatorNpcConversationShareRequest(actor_id="investigator-2", expected_state_version=1,
            target_actor_ids=["investigator-1"], share_confirmed=True, snapshot={"text": SECRET})
    assert _share(client, record_id).status_code == 200
    record = _snapshot(client)["npc_conversations"][0]
    for changes in ({"source_actor_id": "investigator-1"}, {"target_actor_ids": ["investigator-1", "investigator-1"]},
                    {"decision": "approved"}, {"snapshot": {**record["shares"][0]["snapshot"], "follow_up_notes": [SECRET]}}):
        forged = {**record, "shares": [{**record["shares"][0], **changes}]}
        with pytest.raises(ValidationError):
            NpcConversationRecord.model_validate(forged)


def test_remote_role_origin_and_identity_spoofing_cannot_share_or_approve(client: TestClient) -> None:
    record_id = _prepare(client)
    before = _snapshot(client)
    with _network_client(client.app) as player:
        player.get(f"/app/sessions/{SOURCE_ID}/join")
        response = player.post(f"/app/sessions/{SOURCE_ID}/join", data={
            "code": client.app.state.session_role_access.code_for(SOURCE_ID, "investigator-2")
        }, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
        assert response.status_code == 303
        player.headers["origin"] = "http://evil.example"
        assert _share(player, record_id).status_code == 403
        player.headers["origin"] = LOCAL_ORIGIN
        assert _share(player, record_id, actor="investigator-3").status_code == 403
        assert _snapshot(client) == before
        assert _share(player, record_id).status_code == 200
        before = _snapshot(client)
        assert _decide(player, record_id).status_code == 403
        assert _snapshot(client) == before


def test_secondhand_text_is_escaped_and_no_ai_substitution(client: TestClient) -> None:
    record_id = _prepare(client)
    npc_id = _snapshot(client)["npc_conversations"][0]["npc_id"]
    _move(client, "investigator-1", "scene.fog_harbor_inn")
    malicious = '<img src=x onerror="alert(1)">只是原话'
    assert _record(client, npc_id, text=malicious).status_code == 200
    record_id = _snapshot(client)["npc_conversations"][-1]["record_id"]
    _move(client, "investigator-1", "scene.fog_harbor_dock")
    assert _share(client, record_id).status_code == 200
    assert malicious not in client.get(f"/app/sessions/{SOURCE_ID}/keeper").text
    assert _decide(client, record_id).status_code == 200
    page = client.get(f"/app/sessions/{SOURCE_ID}/investigator/investigator-1")
    assert malicious not in page.text and "&lt;img src=x" in page.text
    service = client.app.state.session_service
    original = _session(client)
    ai_state = original.model_copy(deep=True)
    ai_state.participants[1].kind = ParticipantKind.AI
    ai_state.participant_attendance.pop("investigator-2", None)
    ai_state.state_version += 1
    service.repository.save(ai_state, expected_version=original.state_version, reason="synthetic_ai_actor")
    with pytest.raises(PermissionError, match="AI 不能替玩家"):
        service.request_npc_conversation_share(SOURCE_ID, record_id, InvestigatorNpcConversationShareRequest(
            actor_id="investigator-2", expected_state_version=ai_state.state_version, target_actor_ids=["investigator-1"], share_confirmed=True))
