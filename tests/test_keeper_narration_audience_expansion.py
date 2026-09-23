from __future__ import annotations

from fastapi.testclient import TestClient

from coc_runner.application.player_turn_resolution import build_player_turn_token, inspect_player_turn
from coc_runner.domain.models import ViewerRole
from tests.test_keeper_supervised_player_turn import _submit_action
from tests.test_keeper_supervised_scene_transition import PUBLIC_ARCHIVE_ID, _start_session
from tests.test_session_import import KEEPER_ID
from tests.test_split_party_action_audience import _move


def _local_source(client: TestClient) -> tuple[str, str, str]:
    session_id = _start_session(client, participant_count=2)
    service = client.app.state.session_service
    _move(client, session_id, ["investigator-1"], PUBLIC_ARCHIVE_ID)
    before = service.repository.get(session_id)
    private_observation = "档案室里只属于这组的红色封蜡痕迹。"
    submitted = _submit_action(
        client, session_id, "investigator-1",
        expected_state_version=before.state_version,
        turn_token=build_player_turn_token(before),
        action_text=private_observation,
    )
    assert submitted.status_code == 200, submitted.text
    source = inspect_player_turn(service.repository.get(session_id)).source_actions[0]
    assert source.visibility_scope.value == "shared_subset"
    return session_id, source.action_id, private_observation


def _view(client: TestClient, session_id: str, actor_id: str) -> str:
    return client.app.state.session_service.get_session_view(
        session_id, viewer_id=actor_id, viewer_role=ViewerRole.INVESTIGATOR,
    ).model_dump_json()


def test_local_source_cannot_be_accidentally_published_by_keeper_narration(client: TestClient) -> None:
    session_id, source_id, private_observation = _local_source(client)
    service = client.app.state.session_service
    version = service.repository.get(session_id).state_version
    public_text = "这是一段未经二次确认的公开裁定。"
    payload = {
        "operator_id": KEEPER_ID,
        "expected_state_version": version,
        "narration_text": public_text,
        "visibility_scope": "public",
        "source_player_action_ids": [source_id],
        "narration_confirmed": True,
    }
    api_response = client.post(f"/sessions/{session_id}/keeper/narration", json=payload)
    assert api_response.status_code == 400, api_response.text
    assert service.repository.get(session_id).state_version == version

    form_response = client.post(
        f"/app/sessions/{session_id}/keeper/narration",
        data={
            "operator_id": KEEPER_ID,
            "expected_state_version": str(version),
            "narration_text": public_text,
            "visibility_scope": "public",
            f"resolve_player_action__{source_id}": "true",
            "narration_confirmed": "true",
        },
    )
    assert form_response.status_code == 400, form_response.text
    assert service.repository.get(session_id).state_version == version
    assert source_id in inspect_player_turn(service.repository.get(session_id)).source_action_ids
    assert public_text not in _view(client, session_id, "investigator-2")
    assert private_observation not in _view(client, session_id, "investigator-2")
    keeper_page = client.get(f"/app/sessions/{session_id}/keeper")
    assert keeper_page.status_code == 200
    assert '<option value="">请选择叙事可见范围</option>' in keeper_page.text
    assert 'name="audience_expansion_confirmed"' in keeper_page.text


def test_local_keeper_result_can_stay_private_without_expansion_ack(client: TestClient) -> None:
    session_id, source_id, private_observation = _local_source(client)
    service = client.app.state.session_service
    local_result = "档案室内的调查员确认线索仍需核对。"
    response = client.post(
        f"/sessions/{session_id}/keeper/narration",
        json={
            "operator_id": KEEPER_ID,
            "expected_state_version": service.repository.get(session_id).state_version,
            "narration_text": local_result,
            "visibility_scope": "investigator_private",
            "recipient_actor_id": "investigator-1",
            "source_player_action_ids": [source_id],
            "narration_confirmed": True,
        },
    )
    assert response.status_code == 201, response.text
    assert not inspect_player_turn(service.repository.get(session_id)).source_actions
    assert local_result in _view(client, session_id, "investigator-1")
    assert local_result not in _view(client, session_id, "investigator-2")
    assert private_observation not in _view(client, session_id, "investigator-2")


def test_original_local_witnesses_can_receive_group_result_without_expansion_ack(
    client: TestClient,
) -> None:
    session_id = _start_session(client, participant_count=3)
    service = client.app.state.session_service
    _move(client, session_id, ["investigator-1", "investigator-3"], PUBLIC_ARCHIVE_ID)
    before = service.repository.get(session_id)
    submitted = _submit_action(
        client, session_id, "investigator-1",
        expected_state_version=before.state_version,
        turn_token=build_player_turn_token(before),
        action_text="我们在档案室低声讨论没有公开的登记页。",
    )
    assert submitted.status_code == 200, submitted.text
    source = inspect_player_turn(service.repository.get(session_id)).source_actions[0]
    assert set(source.visible_to) == {"investigator-1", "investigator-3"}
    local_result = "Keeper 仅向档案室这组说明登记页已经核对。"
    response = client.post(
        f"/sessions/{session_id}/keeper/narration",
        json={
            "operator_id": KEEPER_ID,
            "expected_state_version": service.repository.get(session_id).state_version,
            "narration_text": local_result,
            "visibility_scope": "shared_subset",
            "recipient_actor_ids": ["investigator-1", "investigator-3"],
            "source_player_action_ids": [source.action_id],
            "narration_confirmed": True,
        },
    )
    assert response.status_code == 201, response.text
    assert "audience_expansion_confirmed" not in response.json()["authoritative_action"]["structured_action"]
    assert local_result in _view(client, session_id, "investigator-3")
    assert local_result not in _view(client, session_id, "investigator-2")


def test_keeper_can_explicitly_relay_reviewed_result_across_groups(client: TestClient) -> None:
    session_id, source_id, private_observation = _local_source(client)
    service = client.app.state.session_service
    approved_message = "Keeper 确认可以通过电话告知队友：档案室有可追查的登记记录。"
    response = client.post(
        f"/sessions/{session_id}/keeper/narration",
        json={
            "operator_id": KEEPER_ID,
            "expected_state_version": service.repository.get(session_id).state_version,
            "narration_text": approved_message,
            "visibility_scope": "shared_subset",
            "recipient_actor_ids": ["investigator-1", "investigator-2"],
            "source_player_action_ids": [source_id],
            "narration_confirmed": True,
            "audience_expansion_confirmed": True,
        },
    )
    assert response.status_code == 201, response.text
    action = response.json()["authoritative_action"]
    assert action["visibility_scope"] == "shared_subset"
    assert action["structured_action"]["audience_expansion_confirmed"] is True
    assert not inspect_player_turn(service.repository.get(session_id)).source_actions
    assert approved_message in _view(client, session_id, "investigator-2")
    assert private_observation not in _view(client, session_id, "investigator-2")


def test_generic_manual_action_cannot_bypass_local_narration_guard(client: TestClient) -> None:
    session_id, source_id, private_observation = _local_source(client)
    service = client.app.state.session_service
    version = service.repository.get(session_id).state_version
    marker = "通用入口不应绕开跨组二次确认。"
    response = client.post(
        f"/sessions/{session_id}/manual-action",
        json={
            "operator_id": KEEPER_ID,
            "expected_state_version": version,
            "actor_id": KEEPER_ID,
            "action_text": marker,
            "visibility_scope": "public",
            "structured_action": {
                "type": "keeper_narration",
                "resolves_player_actions": True,
                "source_player_action_ids": [source_id],
            },
        },
    )
    assert response.status_code == 400, response.text
    assert service.repository.get(session_id).state_version == version
    assert source_id in inspect_player_turn(service.repository.get(session_id)).source_action_ids
    assert marker not in _view(client, session_id, "investigator-2")
    assert private_observation not in _view(client, session_id, "investigator-2")


def test_generic_manual_action_cannot_impersonate_checked_keeper_resolution(client: TestClient) -> None:
    session_id, source_id, _private_observation = _local_source(client)
    service = client.app.state.session_service
    version = service.repository.get(session_id).state_version
    for scope, recipients in (("kp_only", [KEEPER_ID]), ("public", [])):
        response = client.post(
            f"/sessions/{session_id}/manual-action",
            json={
                "operator_id": KEEPER_ID,
                "expected_state_version": version,
                "actor_id": KEEPER_ID,
                "action_text": "不能通过通用入口伪造玩家声明的裁定。",
                "visibility_scope": scope,
                "visible_to": recipients,
                "structured_action": {
                    "type": "keeper_narration",
                    "resolves_player_actions": True,
                    "source_player_action_ids": [source_id],
                    "audience_expansion_confirmed": True,
                },
            },
        )
        assert response.status_code == 400, response.text
        assert service.repository.get(session_id).state_version == version
        assert source_id in inspect_player_turn(service.repository.get(session_id)).source_action_ids


def test_keeper_form_relay_requires_explicit_checkbox(client: TestClient) -> None:
    session_id, source_id, private_observation = _local_source(client)
    service = client.app.state.session_service
    relayed = "Keeper 明确确认通过电话转述了线索方向。"
    response = client.post(
        f"/app/sessions/{session_id}/keeper/narration",
        data={
            "operator_id": KEEPER_ID,
            "expected_state_version": str(service.repository.get(session_id).state_version),
            "narration_text": relayed,
            "visibility_scope": "public",
            f"resolve_player_action__{source_id}": "true",
            "narration_confirmed": "true",
            "audience_expansion_confirmed": "true",
        },
    )
    assert response.status_code == 200, response.text
    assert not inspect_player_turn(service.repository.get(session_id)).source_actions
    assert service.repository.get(session_id).authoritative_actions[-1].structured_action[
        "audience_expansion_confirmed"
    ] is True
    assert relayed in _view(client, session_id, "investigator-2")
    assert private_observation not in _view(client, session_id, "investigator-2")
