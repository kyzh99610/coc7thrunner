from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from typing import Any

from coc_runner.domain.models import KeeperInvestigatorSceneRequest, KeeperSceneFocusRequest
from coc_runner.main import create_app
from tests import test_keeper_supervised_npc_social_resolution as social


ARCHIVE_ID = "scene.archive"


def _pending_remote_social(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> tuple[str, dict[str, Any], dict[str, Any]]:
    scenario = social._scenario()
    scenario["scenes"].append({
        "scene_id": ARCHIVE_ID, "title": "档案室", "summary": "安静的档案室。",
        "phase": "investigation", "revealed": True,
    })
    monkeypatch.setattr(social, "_scenario", lambda: scenario)
    sid = social._start_session(client)
    service = client.app.state.session_service
    session = service.repository.get(sid)
    service.move_keeper_investigators(sid, KeeperInvestigatorSceneRequest(
        operator_id=social.KEEPER_ID, expected_state_version=session.state_version,
        actor_ids=["investigator-1"], target_scene_id=ARCHIVE_ID,
        reason="分头查阅档案", transition_confirmed=True,
    ))
    source, receipt = social._declare_and_check(client, sid, actor_id="investigator-2")
    service.focus_keeper_investigator_scene(sid, KeeperSceneFocusRequest(
        operator_id=social.KEEPER_ID, expected_state_version=service.repository.get(sid).state_version,
        actor_id="investigator-1", focus_confirmed=True,
    ))
    return sid, source, receipt


def test_remote_social_resolution_does_not_teleport_npc(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    sid, source, receipt = _pending_remote_social(client, monkeypatch)
    service = client.app.state.session_service
    before = service.repository.get(sid).model_copy(deep=True)
    result = social._resolve(
        client, sid, source_action_id=source["action_id"], receipt_action_id=receipt["action_id"],
    )
    assert result.status_code == 400, result.text
    assert "切换主持视角" in result.text
    assert service.repository.get(sid) == before

    switched = client.post(f"/app/sessions/{sid}/keeper/scene-focus", data={
        "operator_id": social.KEEPER_ID, "expected_state_version": before.state_version,
        "actor_id": "investigator-2", "focus_confirmed": "true",
    })
    assert switched.status_code == 200
    accepted = social._resolve(
        client, sid, source_action_id=source["action_id"], receipt_action_id=receipt["action_id"],
    )
    assert accepted.status_code == 201, accepted.text
    after = service.repository.get(sid)
    assert after.canonical_state.npc_runtime[social.NPC_ID].active_scene_id == social.SCENE_ID
    assert after.investigator_scenes == before.investigator_scenes
    assert source["action_id"] not in social._pending_action_ids(client, sid)
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        restored = resumed.app.state.session_service.repository.get(sid)
        assert restored == after


def test_remote_social_card_offers_focus_instead_of_wrong_scene_targets(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    sid, source, _ = _pending_remote_social(client, monkeypatch)
    page = client.get(f"/app/sessions/{sid}/keeper")
    assert page.status_code == 200
    section = page.text.split('id="keeper-npc-social-resolution"', 1)[1]
    card = section.split(f'data-source-action-id="{source["action_id"]}"', 1)[1].split('</article>', 1)[0]
    assert "切换到这名调查员的主持视角" in card
    assert "雾港码头" in card
    assert f'/app/sessions/{sid}/keeper/scene-focus' in card
    assert 'name="actor_id" value="investigator-2"' in card
    assert "keeper-npc-social-form" not in card
