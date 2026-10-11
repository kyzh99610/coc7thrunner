from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from coc_runner.application.ai_provider_contracts import AiTableRole
from coc_runner.application.ai_turn_context import AiTurnContextBuilder
from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    ActionEffects, LanguagePreference, ParticipantKind, PlayerActionRequest,
    SessionState, SessionStatus, UpdateSessionLifecycleRequest,
)
from coc_runner.main import create_app
from tests.test_keeper_supervised_npc_conversations import (
    KEEPER_ID, SOURCE_ID, STATEMENT, SECRET, _follow, _move, _record, _setup, _snapshot,
)
from tests.test_keeper_supervised_campaign_world_memory import _follow_up, _resolve
from tests.test_keeper_supervised_improvised_npc_continuity import _investigator_state
from tests.test_keeper_supervised_returning_npc_reentry import _activate, _returning_scenario
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


QUESTION = "我拿出公开值班表，请值班员解释两点和三点的矛盾。"


def _question(
    client: TestClient, record_id: str, *, actor_id: str = "investigator-2",
    session_id: str = SOURCE_ID, **overrides: str,
) -> Response:
    data = {
        "expected_state_version": str(_snapshot(client, session_id)["state_version"]),
        "action_text": QUESTION, "npc_conversation_record_id": record_id,
    }
    data.update(overrides)
    return client.post(f"/app/sessions/{session_id}/investigator/{actor_id}/action", data=data)


def _session(client: TestClient, session_id: str = SOURCE_ID) -> SessionState:
    return client.app.state.session_service.get_keeper_workspace(session_id)[0]


def _prepare(client: TestClient, count: int = 4) -> str:
    npc_id = _setup(client, count)
    assert _record(client, npc_id).status_code == 200
    return _snapshot(client)["npc_conversations"][0]["record_id"]


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_known_conversation_can_be_cited_without_answering_or_changing_world(client: TestClient, count: int) -> None:
    record_id = _prepare(client, count)
    actor = "investigator-1" if count == 1 else "investigator-2"
    before = _snapshot(client)
    page = client.get(f"/app/sessions/{SOURCE_ID}/investigator/{actor}")
    assert 'aria-label="引用已知 NPC 对话"' in page.text and record_id in page.text
    response = _question(client, record_id, actor_id=actor)
    assert response.status_code == 200, response.text
    after = _snapshot(client)
    source = inspect_player_turn(_session(client)).source_actions[0]
    reference = source.structured_action["npc_conversation_reference"]
    assert reference["record_id"] == record_id and reference["text"] == STATEMENT
    assert reference["status"] == "open" and source.text == QUESTION
    assert source.visibility_scope.value == "shared_subset"
    assert source.visible_to == ([actor] if count == 1 else [f"investigator-{index}" for index in range(2, count + 1)])
    assert after["state_version"] == before["state_version"] + 1
    for key in ("npc_conversations", "scenario", "canonical_state", "character_states", "progress_state", "draft_actions", "reviewed_actions", "behavior_memory"):
        assert after[key] == before[key], key
    for forbidden in ("heard_by_actor_ids", "source_scene_id", "operator_id"):
        assert forbidden not in reference
    keeper = client.get(f"/app/sessions/{SOURCE_ID}/keeper")
    assert "引用的 NPC 原话（提交时记录；不等同事实）" in keeper.text
    assert QUESTION in keeper.text and STATEMENT in keeper.text


def test_unknown_private_or_guessed_record_ids_fail_identically_without_mutation(client: TestClient) -> None:
    known = _prepare(client)
    npc_id = _snapshot(client)["npc_conversations"][0]["npc_id"]
    assert _record(client, npc_id, text=SECRET, publish_to_witnesses="false").status_code == 200
    private = _snapshot(client)["npc_conversations"][-1]["record_id"]
    before = _snapshot(client)
    for record_id, actor in ((known, "investigator-1"), (private, "investigator-2"), ("not-a-record", "investigator-2")):
        response = _question(client, record_id, actor_id=actor)
        assert response.status_code == 400 and "无法引用未获知" in response.text
        assert SECRET not in response.text
        assert _snapshot(client) == before
    outsider_page = client.get(f"/app/sessions/{SOURCE_ID}/investigator/investigator-1")
    assert 'name="npc_conversation_record_id"' not in outsider_page.text


@pytest.mark.parametrize("count", [1, 2, 3, 4])
@pytest.mark.parametrize("empty_choice", ["", "   "])
def test_known_npc_does_not_force_reference_on_unrelated_action(
    client: TestClient, count: int, empty_choice: str,
) -> None:
    _prepare(client, count)
    actor = "investigator-1" if count == 1 else "investigator-2"
    text = "我暂不追问证言，先检查眼前的普通维修标记。"
    before = _snapshot(client)
    response = _question(client, empty_choice, actor_id=actor, action_text=text,
                         keep_action_draft="true")
    assert response.status_code == 200, response.text
    source = inspect_player_turn(_session(client)).source_actions[0]
    assert source.text == text and source.actor_id == actor
    assert "npc_conversation_reference" not in source.structured_action
    after = _snapshot(client)
    assert after["state_version"] == before["state_version"] + 1
    for key in ("npc_conversations", "scenario", "canonical_state", "character_states",
                "progress_state", "draft_actions", "reviewed_actions", "behavior_memory"):
        assert after[key] == before[key]


def test_stale_non_reference_action_keeps_text_without_executing(client: TestClient) -> None:
    _prepare(client)
    before = _snapshot(client)
    text = '我检查窗边的 <刻线>，还没有行动。'
    response = _question(client, "", action_text=text, expected_state_version="1",
                         keep_action_draft="true")
    assert response.status_code == 409
    assert "我检查窗边的 &lt;刻线&gt;，还没有行动。" in response.text
    assert 'aria-label="未提交的行动文字"' in response.text
    assert _snapshot(client) == before


def test_reference_visibility_cannot_expand_when_party_rejoins_or_splits(client: TestClient) -> None:
    record_id = _prepare(client)
    _move(client, "investigator-1", "scene.fog_harbor_dock")
    _move(client, "investigator-4", "scene.fog_harbor_inn")
    service = client.app.state.session_service
    result = service.submit_player_action(SOURCE_ID, PlayerActionRequest(
        actor_id="investigator-2", action_text=QUESTION,
        expected_state_version=_snapshot(client)["state_version"],
        npc_conversation_record_id=record_id, visibility_scope="public",
    ))
    assert result.authoritative_action.visible_to == ["investigator-2", "investigator-3"]
    for actor, expected in (("investigator-1", False), ("investigator-2", True), ("investigator-3", True), ("investigator-4", False)):
        view = json.dumps(_investigator_state(client, SOURCE_ID, actor), ensure_ascii=False)
        assert (QUESTION in view) is expected
        context = AiTurnContextBuilder(service).build_context(SOURCE_ID, role=AiTableRole.PLAYER, actor_id=actor)
        assert (QUESTION in context.to_stable_json()) is expected
    keeper_context = AiTurnContextBuilder(service).build_context(SOURCE_ID, role=AiTableRole.KEEPER)
    assert any(event.get("npc_conversation_reference", {}).get("record_id") == record_id
               for event in keeper_context.context_payload["recent_visible_timeline"])


@pytest.mark.parametrize("scope,recipients,expected", [
    ("investigator_private", ["investigator-3"], ["investigator-2"]),
    ("shared_subset", ["investigator-1", "investigator-4"], ["investigator-2", "investigator-4"]),
])
def test_explicit_private_audience_is_not_widened(client: TestClient, scope: str, recipients: list[str], expected: list[str]) -> None:
    record_id = _prepare(client)
    result = client.app.state.session_service.submit_player_action(SOURCE_ID, PlayerActionRequest(
        actor_id="investigator-2", action_text=QUESTION, npc_conversation_record_id=record_id,
        expected_state_version=_snapshot(client)["state_version"], visibility_scope=scope, visible_to=recipients,
    ))
    assert result.authoritative_action.visible_to == expected


def test_referencing_original_record_does_not_promote_truth_and_keeper_can_resolve(client: TestClient) -> None:
    record_id = _prepare(client)
    assert _question(client, record_id).status_code == 200
    source = inspect_player_turn(_session(client)).source_actions[0]
    before = _snapshot(client)
    rejected_expansion = client.post(f"/sessions/{SOURCE_ID}/keeper/narration", json={
        "operator_id": KEEPER_ID, "expected_state_version": before["state_version"],
        "narration_text": "调查员2与值班员核对了钟声时间。", "visibility_scope": "public",
        "source_player_action_ids": [source.action_id], "narration_confirmed": True,
    })
    assert rejected_expansion.status_code in {400, 409}
    assert _snapshot(client) == before
    resolved = client.post(f"/sessions/{SOURCE_ID}/keeper/narration", json={
        "operator_id": KEEPER_ID, "expected_state_version": before["state_version"],
        "narration_text": "值班员表示可能记错，需要再核对。", "visibility_scope": "shared_subset",
        "recipient_actor_ids": ["investigator-2", "investigator-3", "investigator-4"],
        "source_player_action_ids": [source.action_id], "narration_confirmed": True,
    })
    assert resolved.status_code == 201, resolved.text
    assert not inspect_player_turn(_session(client)).source_actions
    assert _snapshot(client)["npc_conversations"] == before["npc_conversations"]
    assert _follow(client, record_id, status="disputed", note="值班表和原话时间不一致，待回访核对。").status_code == 200
    historical = _session(client).authoritative_actions
    original = next(item for item in historical if item.action_id == source.action_id)
    assert original.structured_action["npc_conversation_reference"]["status"] == "open"
    assert _snapshot(client)["npc_conversations"][0]["status"] == "disputed"


def test_reference_survives_follow_up_sessions_without_requiring_npc_to_be_recalled(client: TestClient) -> None:
    record_id = _prepare(client, 3)
    source = _resolve(client, SOURCE_ID)
    second = _activate(client, _follow_up(client, source, scenario=_returning_scenario(suffix="question")))
    assert _question(client, record_id, session_id=second["session_id"]).status_code == 200
    action = inspect_player_turn(_session(client, second["session_id"])).source_actions[0]
    assert action.structured_action["npc_conversation_reference"]["source_session_id"] == SOURCE_ID
    with TestClient(create_app(client.app.state.settings)) as restarted:
        loaded = inspect_player_turn(_session(restarted, second["session_id"])).source_actions[0]
        assert loaded == action
        assert QUESTION not in json.dumps(_investigator_state(restarted, second["session_id"], "investigator-1"), ensure_ascii=False)
        assert QUESTION in client.get(f"/app/sessions/{second['session_id']}/keeper").text


@pytest.mark.parametrize("override", [
    {"structured_action": {"type": "free_text_action", "npc_conversation_reference": {"text": "伪造原话"}}},
    {"structured_action": {"type": "free_text_action", "effects": {"auto_apply": True}}},
    {"effects": ActionEffects()}, {"visibility_scope": "system_internal"}, {"action_text": "   "},
])
def test_forged_reference_or_effects_are_rejected_atomically(client: TestClient, override: dict) -> None:
    record_id = _prepare(client)
    before = _snapshot(client)
    with pytest.raises(ValueError):
        client.app.state.session_service.submit_player_action(SOURCE_ID, PlayerActionRequest(
            **{"actor_id": "investigator-2", "action_text": QUESTION,
               "npc_conversation_record_id": record_id, "expected_state_version": before["state_version"], **override}
        ))
    assert _snapshot(client) == before


def test_stale_duplicate_and_concurrent_questions_do_not_apply_twice(client: TestClient) -> None:
    record_id = _prepare(client)
    before = _snapshot(client)
    service = client.app.state.session_service
    def submit() -> str:
        try:
            service.submit_player_action(SOURCE_ID, PlayerActionRequest(
                actor_id="investigator-2", action_text=QUESTION, npc_conversation_record_id=record_id,
                expected_state_version=before["state_version"],
            ))
        except ConflictError:
            return "conflict"
        return "saved"
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _: submit(), range(2))) == ["conflict", "saved"]
    after = _snapshot(client)
    assert after["state_version"] == before["state_version"] + 1
    assert len(inspect_player_turn(_session(client)).source_actions) == 1
    duplicate = _question(client, record_id)
    assert duplicate.status_code == 409
    assert _snapshot(client) == after


def test_ai_investigator_reference_remains_a_draft(client: TestClient) -> None:
    record_id = _prepare(client)
    service = client.app.state.session_service
    session = _session(client)
    session.participants[1].kind = ParticipantKind.AI
    session.participant_attendance.pop("investigator-2", None)
    expected_version = session.state_version
    session.state_version += 1
    service.repository.save(session, reason="synthetic_ai_investigator", expected_version=expected_version)
    before = _snapshot(client)
    result = service.submit_player_action(SOURCE_ID, PlayerActionRequest(
        actor_id="investigator-2", action_text=QUESTION, npc_conversation_record_id=record_id,
        expected_state_version=before["state_version"],
    ))
    assert result.draft_action is not None and result.authoritative_action is None
    assert result.draft_action.review_status.value == "pending"
    assert result.draft_action.structured_action["npc_conversation_reference"]["text"] == STATEMENT
    after = _snapshot(client)
    assert after["npc_conversations"] == before["npc_conversations"]
    assert after["authoritative_actions"] == before["authoritative_actions"]


def test_network_identity_and_cross_origin_cannot_reference_someone_elses_record(client: TestClient) -> None:
    record_id = _prepare(client)
    before = _snapshot(client)
    with _network_client(client.app) as player:
        player.get(f"/app/sessions/{SOURCE_ID}/join")
        joined = player.post(f"/app/sessions/{SOURCE_ID}/join", data={
            "code": client.app.state.session_role_access.code_for(SOURCE_ID, "investigator-1")
        }, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
        assert joined.status_code == 303
        player.headers["origin"] = LOCAL_ORIGIN
        assert _question(player, record_id).status_code == 403
        assert _question(player, record_id, actor_id="investigator-1").status_code == 400
        player.headers["origin"] = "http://evil.example"
        assert _question(player, record_id, actor_id="investigator-1").status_code == 403
    assert _snapshot(client) == before


def test_reference_copy_is_escaped_and_legacy_action_schema_keeps_shape(client: TestClient) -> None:
    npc_id = _setup(client, 1)
    text = '<img src="https://invalid.example" onerror="alert(1)">证言'
    assert _record(client, npc_id, text=text).status_code == 200
    record_id = _snapshot(client)["npc_conversations"][0]["record_id"]
    assert _question(client, record_id, actor_id="investigator-1").status_code == 200
    for suffix in ("keeper", "investigator/investigator-1"):
        page = client.get(f"/app/sessions/{SOURCE_ID}/{suffix}")
        assert text not in page.text and "&lt;img src=" in page.text
    assert "npc_conversation_record_id" not in PlayerActionRequest(actor_id="investigator-1", action_text="普通行动").model_dump()
    assert PlayerActionRequest(actor_id="investigator-1", action_text="普通行动").language_preference is None


def test_paused_session_does_not_accept_reference_action(client: TestClient) -> None:
    record_id = _prepare(client)
    service = client.app.state.session_service
    service.update_keeper_session_lifecycle(SOURCE_ID, UpdateSessionLifecycleRequest(
        operator_id=KEEPER_ID, target_status=SessionStatus.PAUSED,
        expected_state_version=_snapshot(client)["state_version"], language_preference=LanguagePreference.ZH_CN,
    ))
    before = _snapshot(client)
    with pytest.raises(ValueError):
        service.submit_player_action(SOURCE_ID, PlayerActionRequest(
            actor_id="investigator-2", action_text=QUESTION, npc_conversation_record_id=record_id,
            expected_state_version=before["state_version"],
        ))
    assert _snapshot(client) == before


def test_action_reference_keeps_latest_followup_without_copying_whole_history(client: TestClient) -> None:
    record_id = _prepare(client)
    assert _follow(client, record_id, note="先核对公开值班表，发现时间不一致。", status="disputed").status_code == 200
    assert _follow(client, record_id, note="最新问题：需要解释那只蓝色箱子的来历。", status="open").status_code == 200
    before = _snapshot(client)
    assert _question(client, record_id).status_code == 200
    reference = inspect_player_turn(_session(client)).source_actions[0].structured_action["npc_conversation_reference"]
    assert reference["follow_up_notes"] == ["最新问题：需要解释那只蓝色箱子的来历。"]
    assert len(_snapshot(client)["npc_conversations"][0]["follow_ups"]) == 2
    assert _snapshot(client)["npc_conversations"] == before["npc_conversations"]
