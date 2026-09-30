from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.application.ai_provider_contracts import AiTableRole
from coc_runner.application.ai_turn_context import AiTurnContextBuilder
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    KeeperInvestigatorSceneRequest,
    KeeperNpcConversationRequest,
    KeeperNpcStateRequest,
)
from coc_runner.domain.npc_conversation import (
    NpcConversationFollowUp,
    NpcConversationRecord,
    NpcConversationStatus,
    follow_up_npc_conversation,
    npc_conversation_context_lines,
    project_npc_conversations,
)
from coc_runner.main import create_app
from tests.test_keeper_supervised_campaign_world_memory import (
    KEEPER_ID, SOURCE_ID, _start_source, _resolve, _follow_up,
)
from tests.test_keeper_supervised_npc_registration import _register
from tests.test_keeper_supervised_npc_state import _investigator_state
from tests.test_keeper_supervised_returning_npc_reentry import _activate, _returning_scenario
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


STATEMENT = "凌晨两点，我看见邮差提着一个蓝色箱子离开码头。"
PROMISE = "明晚我会把那份夜班簿带到旅店。"
SECRET = "Keeper 秘密备用：值班员其实销毁了原件。"


def _snapshot(client: TestClient, session_id: str = SOURCE_ID) -> dict:
    return client.app.state.session_service.snapshot_session(session_id)


def _move(client: TestClient, actor_id: str, scene_id: str) -> None:
    client.app.state.session_service.move_keeper_investigators(
        SOURCE_ID, KeeperInvestigatorSceneRequest(
            operator_id=KEEPER_ID, expected_state_version=_snapshot(client)["state_version"],
            actor_ids=[actor_id], target_scene_id=scene_id, reason="分队调查听众测试",
            transition_confirmed=True, keeper_override_confirmed=True,
        ),
    )


def _setup(client: TestClient, count: int = 2, *, hidden: bool = False) -> str:
    _start_source(client, participant_count=count)
    if count > 1:
        _move(client, "investigator-1", "scene.fog_harbor_inn")
    response = _register(
        client, SOURCE_ID, expected_state_version=_snapshot(client)["state_version"],
        operator_id=KEEPER_ID, introduce_now=not hidden, introduction_confirmed=not hidden,
    )
    assert response.status_code == 200, response.text
    return next(npc["npc_id"] for npc in _snapshot(client)["scenario"]["npcs"] if npc["name"] == "旧电台值班员")


def _record(client: TestClient, target_npc_id: str, *, session_id: str = SOURCE_ID, **overrides):
    data = {
        "operator_id": KEEPER_ID, "expected_state_version": str(_snapshot(client, session_id)["state_version"]),
        "npc_id": target_npc_id, "kind": "statement", "text": STATEMENT,
        "publish_to_witnesses": "true", "record_confirmed": "true",
    }
    data.update(overrides)
    return client.post(f"/app/sessions/{session_id}/keeper/npc-conversations", data=data)


def _follow(client: TestClient, record_id: str, *, session_id: str = SOURCE_ID, **overrides):
    data = {
        "operator_id": KEEPER_ID, "expected_state_version": str(_snapshot(client, session_id)["state_version"]),
        "status": "corroborated", "note": "公开值班表和邮戳能够互相印证。", "follow_up_confirmed": "true",
    }
    data.update(overrides)
    return client.post(f"/app/sessions/{session_id}/keeper/npc-conversations/{record_id}/follow-up", data=data)


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_conversation_records_freeze_witnesses_without_revealing_clues_or_changing_npc(client: TestClient, count: int) -> None:
    npc_id = _setup(client, count)
    before = _snapshot(client)
    response = _record(client, npc_id)
    assert response.status_code == 200, response.text
    after = _snapshot(client)
    record = after["npc_conversations"][0]
    known_ids = [f"investigator-{index}" for index in range(2 if count > 1 else 1, count + 1)]
    assert record["heard_by_actor_ids"] == known_ids
    assert record["status"] == "open"
    assert record["source_event_id"] == after["timeline"][-1]["event_id"]
    assert after["timeline"][-1]["visibility_scope"] == "shared_subset"
    assert after["state_version"] == before["state_version"] + 1
    assert 'aria-label="人物"' in response.text and 'aria-label="跟进状态"' in response.text
    for key in ("scenario", "canonical_state", "character_states", "progress_state", "behavior_memory", "draft_actions", "reviewed_actions"):
        assert after[key] == before[key], key
    for index in range(1, count + 1):
        state = _investigator_state(client, SOURCE_ID, f"investigator-{index}")
        assert (STATEMENT in json.dumps(state, ensure_ascii=False)) is (f"investigator-{index}" in known_ids)
        if f"investigator-{index}" in known_ids:
            visible = state["visible_npc_conversations"][0]
            assert "heard_by_actor_ids" not in visible and "source_scene_id" not in visible
            page = client.get(f"/app/sessions/{SOURCE_ID}/investigator/investigator-{index}")
            assert "你记得的 NPC 证言与约定" in page.text and STATEMENT in page.text
    if count > 1:
        _move(client, "investigator-1", "scene.fog_harbor_dock")
        fresh = _snapshot(client)
        client.app.state.session_service.update_keeper_npc_state(
            SOURCE_ID, npc_id, KeeperNpcStateRequest(
                operator_id=KEEPER_ID, expected_state_version=fresh["state_version"], stance="戒备",
                known_to_investigators=True, present_in_current_scene=True,
                public_note="新来的调查员现在也认识值班员。", update_confirmed=True,
            ),
        )
        player = _investigator_state(client, SOURCE_ID, "investigator-1")
        assert "旧电台值班员" in json.dumps(player, ensure_ascii=False)
        assert STATEMENT not in json.dumps(player, ensure_ascii=False)
    builder = AiTurnContextBuilder(client.app.state.session_service)
    keeper_context = builder.build_context(SOURCE_ID, role=AiTableRole.KEEPER)
    assert STATEMENT in keeper_context.to_stable_json()
    assert "不等同事实" in keeper_context.to_stable_json()
    if count > 1:
        assert STATEMENT not in builder.build_context(SOURCE_ID, role=AiTableRole.PLAYER, actor_id="investigator-1").to_stable_json()
    assert STATEMENT in " ".join(client.app.state.session_service.build_keeper_context_pack(SOURCE_ID).npc_conversation_lines)


def test_hidden_statement_and_followup_stay_keeper_only_after_npc_introduction(client: TestClient) -> None:
    npc_id = _setup(client, 1, hidden=True)
    refused = _record(client, npc_id)
    assert refused.status_code == 400 and "先单独介绍" in refused.text
    assert "npc_conversations" not in _snapshot(client)
    assert _record(client, npc_id, text=SECRET, publish_to_witnesses="false").status_code == 200
    record_id = _snapshot(client)["npc_conversations"][0]["record_id"]
    fresh = _snapshot(client)
    client.app.state.session_service.update_keeper_npc_state(
        SOURCE_ID, npc_id, KeeperNpcStateRequest(
            operator_id=KEEPER_ID, expected_state_version=fresh["state_version"], stance="戒备",
            known_to_investigators=True, present_in_current_scene=True,
            public_note="值班员现在向你介绍自己。", update_confirmed=True,
        ),
    )
    assert _follow(client, record_id, note="Keeper 秘密跟进：他已埋掉副本。", status="disputed").status_code == 200
    player = _investigator_state(client, SOURCE_ID, "investigator-1")
    assert SECRET not in json.dumps(player, ensure_ascii=False)
    assert "秘密跟进" not in json.dumps(player, ensure_ascii=False)
    assert _snapshot(client)["timeline"][-1]["visibility_scope"] == "kp_only"
    assert "npc_conversation_lines" not in AiTurnContextBuilder(client.app.state.session_service).build_context(
        SOURCE_ID, role=AiTableRole.PLAYER, actor_id="investigator-1"
    ).context_payload


def test_followups_preserve_original_words_and_witnesses_through_three_sessions_and_restart(client: TestClient) -> None:
    npc_id = _setup(client, 3)
    assert _record(client, npc_id, kind="promise", text=PROMISE).status_code == 200
    promise = _snapshot(client)["npc_conversations"][0]
    source = _resolve(client, SOURCE_ID)
    child = _activate(client, _follow_up(client, source, scenario=_returning_scenario(suffix="conversation")))
    assert child["npc_conversations"] == source["npc_conversations"]
    service = client.app.state.session_service
    assert service.build_keeper_context_pack(child["session_id"]).npc_conversation_lines
    assert service.build_keeper_context_pack(child["session_id"], include_campaign_world_memory=False).npc_conversation_lines == []
    assert "前案记录" in client.get(f"/app/sessions/{child['session_id']}/keeper").text
    assert _follow(client, promise["record_id"], session_id=child["session_id"], status="fulfilled", note="他把夜班簿交给了原约定的两名调查员。").status_code == 200
    after = _snapshot(client, child["session_id"])
    assert after["npc_conversations"][0]["text"] == PROMISE
    assert after["npc_conversations"][0]["heard_by_actor_ids"] == ["investigator-2", "investigator-3"]
    assert _snapshot(client) == source
    third = _activate(client, _follow_up(client, _resolve(client, child["session_id"]), scenario=_returning_scenario(suffix="third")))
    with TestClient(create_app(client.app.state.settings)) as restarted:
        assert _snapshot(restarted, third["session_id"])["npc_conversations"] == third["npc_conversations"]
        first = _investigator_state(restarted, third["session_id"], "investigator-1")
        peer = _investigator_state(restarted, third["session_id"], "investigator-2")
        assert PROMISE not in json.dumps(first, ensure_ascii=False)
        assert peer["visible_npc_conversations"][0]["status"] == "fulfilled"
        assert "交给了原约定" in peer["visible_npc_conversations"][0]["follow_up_notes"][0]


@pytest.mark.parametrize("kind,status", [("statement", "fulfilled"), ("promise", "corroborated"), ("promise", "disputed")])
def test_invalid_outcome_kind_cannot_silently_promote_or_fulfill_conversation(client: TestClient, kind: str, status: str) -> None:
    npc_id = _setup(client, 1)
    assert _record(client, npc_id, kind=kind).status_code == 200
    before = _snapshot(client)
    response = _follow(client, before["npc_conversations"][0]["record_id"], status=status)
    assert response.status_code == 400
    assert _snapshot(client) == before


@pytest.mark.parametrize("overrides", [
    {"record_confirmed": "false"}, {"operator_id": "investigator-1"},
    {"kind": "automatic_truth"}, {"text": "   "}, {"npc_id": "npc.missing"},
])
def test_bad_record_requests_do_not_mutate_any_state(client: TestClient, overrides: dict) -> None:
    npc_id = _setup(client, 1)
    before = _snapshot(client)
    assert _record(client, npc_id, **overrides).status_code in {400, 403}
    assert _snapshot(client) == before


def test_offstage_npc_cannot_be_recorded_as_present_witnessed_conversation(client: TestClient) -> None:
    npc_id = _setup(client, 1)
    fresh = _snapshot(client)
    client.app.state.session_service.update_keeper_npc_state(
        SOURCE_ID, npc_id, KeeperNpcStateRequest(
            operator_id=KEEPER_ID, expected_state_version=fresh["state_version"], stance="戒备",
            known_to_investigators=True, present_in_current_scene=False,
            public_note="值班员离开了码头。", update_confirmed=True,
        ),
    )
    before = _snapshot(client)
    response = _record(client, npc_id)
    assert response.status_code == 400 and "NPC 不在当前场景" in response.text
    assert _snapshot(client) == before


def test_stale_duplicate_and_unconfirmed_followups_have_no_effect(client: TestClient) -> None:
    npc_id = _setup(client, 1)
    version = _snapshot(client)["state_version"]
    assert _record(client, npc_id).status_code == 200
    record = _snapshot(client)["npc_conversations"][0]
    before = _snapshot(client)
    assert _record(client, npc_id, expected_state_version=str(version)).status_code == 409
    assert _follow(client, record["record_id"], follow_up_confirmed="false").status_code == 400
    assert _follow(client, "missing-record").status_code == 400
    assert _snapshot(client) == before
    assert _follow(client, record["record_id"], status="disputed", note="邮戳却写着三点，需回访核对。").status_code == 200
    changed = _snapshot(client)
    assert changed["npc_conversations"][0]["text"] == STATEMENT
    assert _follow(client, record["record_id"], status="disputed", note="邮戳却写着三点，需回访核对。").status_code == 400
    assert _snapshot(client) == changed


def test_simultaneous_keeper_records_save_exactly_once(client: TestClient) -> None:
    npc_id = _setup(client, 1)
    service = client.app.state.session_service
    version = _snapshot(client)["state_version"]
    def submit(text: str) -> str:
        try:
            service.record_keeper_npc_conversation(SOURCE_ID, npc_id, KeeperNpcConversationRequest(
                operator_id=KEEPER_ID, expected_state_version=version, kind="statement",
                text=text, publish_to_witnesses=True, record_confirmed=True,
            ))
        except ConflictError:
            return "conflict"
        return "saved"
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(submit, [STATEMENT, "邮差其实是往灯塔走的。"]))
    assert sorted(results) == ["conflict", "saved"]
    after = _snapshot(client)
    assert after["state_version"] == version + 1
    assert len(after["npc_conversations"]) == 1


def test_network_investigator_and_cross_origin_cannot_record_or_follow_up(client: TestClient) -> None:
    npc_id = _setup(client, 1)
    assert _record(client, npc_id).status_code == 200
    before = _snapshot(client)
    record_id = before["npc_conversations"][0]["record_id"]
    with _network_client(client.app) as player:
        player.get(f"/app/sessions/{SOURCE_ID}/join")
        joined = player.post(f"/app/sessions/{SOURCE_ID}/join", data={
            "code": client.app.state.session_role_access.code_for(SOURCE_ID, "investigator-1")
        }, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
        assert joined.status_code == 303
        player.headers["origin"] = LOCAL_ORIGIN
        assert _record(player, npc_id).status_code == 403
        assert _follow(player, record_id).status_code == 403
        assert player.get(f"/app/sessions/{SOURCE_ID}/keeper").status_code == 403
    with _network_client(client.app) as keeper:
        keeper.get(f"/app/sessions/{SOURCE_ID}/join")
        joined = keeper.post(f"/app/sessions/{SOURCE_ID}/join", data={
            "code": client.app.state.session_role_access.code_for(SOURCE_ID, "keeper")
        }, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
        assert joined.status_code == 303
        keeper.get(f"/app/sessions/{SOURCE_ID}/keeper")
        payload = {
            "operator_id": KEEPER_ID, "expected_state_version": before["state_version"],
            "npc_id": npc_id, "kind": "statement", "text": "跨站提交不能保存",
            "record_confirmed": "true",
        }
        refused = keeper.post(f"/app/sessions/{SOURCE_ID}/keeper/npc-conversations", data=payload,
            headers={"origin": "http://evil.example"})
        assert refused.status_code == 403
        assert _snapshot(client) == before
        allowed = keeper.post(f"/app/sessions/{SOURCE_ID}/keeper/npc-conversations", data={
            **payload, "text": "合法的同源 Keeper 私密记录"
        }, headers={"origin": LOCAL_ORIGIN})
        assert allowed.status_code == 200, allowed.text
        assert len(_snapshot(client)["npc_conversations"]) == 2


def test_dynamic_conversation_text_is_escaped_and_empty_legacy_views_keep_shape(client: TestClient) -> None:
    npc_id = _setup(client, 1)
    assert "npc_conversations" not in _snapshot(client)
    assert "visible_npc_conversations" not in _investigator_state(client, SOURCE_ID, "investigator-1")
    malicious = '<svg onload="alert(1)">只是原话</svg>'
    assert _record(client, npc_id, text=malicious).status_code == 200
    for suffix in ("keeper", "investigator/investigator-1"):
        page = client.get(f"/app/sessions/{SOURCE_ID}/{suffix}")
        assert malicious not in page.text
        assert "&lt;svg onload=" in page.text


def test_domain_outcomes_require_history_and_audiences_are_not_guessed() -> None:
    now = datetime.now(timezone.utc)
    record = NpcConversationRecord(
        record_id="record-1", npc_id="npc-1", npc_name="证人", kind="promise", text=PROMISE,
        source_session_id="session-old", source_scene_id="private-scene-id",
        source_event_id="event-old", heard_by_actor_ids=["actor-original"], created_at=now,
    )
    assert project_npc_conversations([record], keeper=False, viewer_id="actor-new") == []
    assert project_npc_conversations([record], keeper=False, viewer_id=None) == []
    with pytest.raises(ValidationError):
        NpcConversationRecord.model_validate({**record.model_dump(), "status": "fulfilled"})
    with pytest.raises(ValidationError):
        KeeperNpcConversationRequest(operator_id=KEEPER_ID, expected_state_version=1, kind="promise",
            text=PROMISE, record_confirmed=True, heard_by_actor_ids=["actor-forged"])
    finished = follow_up_npc_conversation(record, NpcConversationFollowUp(
        session_id="session-new", operator_id=KEEPER_ID, status=NpcConversationStatus.FULFILLED,
        note="公开交付后由 Keeper 确认。", created_at=now + timedelta(seconds=1),
    ))
    assert record.status == NpcConversationStatus.OPEN and record.follow_ups == []
    projected = project_npc_conversations([finished], keeper=False, viewer_id="actor-original")
    assert "private-scene-id" not in json.dumps([view.model_dump(mode="json") for view in projected])
    assert "约定已履行" in npc_conversation_context_lines(projected)[0]
    with pytest.raises(ValidationError, match="时区"):
        NpcConversationRecord.model_validate({**record.model_dump(), "created_at": now.replace(tzinfo=None)})


def test_context_prioritizes_open_followups_but_does_not_drop_saved_history() -> None:
    now = datetime.now(timezone.utc)
    records = [NpcConversationRecord(
        record_id=f"record-{index}", npc_id="npc-original", npc_name="值班员", kind="promise",
        text=f"尚待履行的第 {index} 项约定", source_session_id="session-old",
        source_scene_id="scene-old", source_event_id=f"event-{index}",
        heard_by_actor_ids=["actor-original"], created_at=now + timedelta(seconds=index),
    ) for index in range(12)]
    completed = follow_up_npc_conversation(records[-1], NpcConversationFollowUp(
        session_id="session-new", operator_id=KEEPER_ID, status="fulfilled", note="最新一项已经履行。",
        created_at=now + timedelta(minutes=1),
    ))
    records[-1] = completed
    projected = project_npc_conversations(records, keeper=False, viewer_id="actor-original")
    lines = npc_conversation_context_lines(projected)
    assert len(projected) == 12 and len(lines) == 8
    assert "第 10 项" in lines[0]
    assert all("已履行" not in line for line in lines)
