from __future__ import annotations

from copy import deepcopy

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.application.scenario_resolution import collect_scenario_resolution_runtime_blockers
from coc_runner.domain.models import (
    KeeperInvestigatorSceneRequest,
    KeeperSceneFocusRequest,
    KeeperPromptStatus,
    KPDraftRequest,
    PlayerActionRequest,
    QueuedKPPrompt,
)
from coc_runner.domain.npc_attitude import same_attitude
from tests.test_keeper_narration_npc_outcome import _setup, _state, _narrate


def _split_table(client: TestClient, **prompt_changes: object) -> tuple[str, QueuedKPPrompt]:
    sid = _setup(client)
    service = client.app.state.session_service
    before = _state(client, sid)
    old_scene = before.current_scene.scene_id
    service.move_keeper_investigators(sid, KeeperInvestigatorSceneRequest(
        operator_id=before.keeper_id, expected_state_version=before.state_version,
        actor_ids=["investigator-1", "investigator-2"], target_scene_id="scene.fog_harbor_inn",
        reason="两人在旅店询问柜员，其他调查员留在码头。", transition_confirmed=True,
    ))
    service.focus_keeper_investigator_scene(sid, KeeperSceneFocusRequest(
        operator_id=before.keeper_id, expected_state_version=_state(client, sid).state_version,
        actor_id="investigator-1", focus_confirmed=True,
    ))
    state = _state(client, sid)
    prompt = QueuedKPPrompt.model_validate({
        "prompt_text": "码头的联络人仍等着原组核对交接，请稍后回来处理。",
        "category": "npc_pressure", "scene_id": old_scene, "assigned_to": state.keeper_id, **prompt_changes,
    })
    state.progress_state.queued_kp_prompts.append(prompt)
    version = state.state_version
    state.state_version += 1
    service.repository.save(state, reason="test_pending_remote_npc_reminder", expected_version=version)
    return sid, prompt


def _introduce(client: TestClient, sid: str, **changes: object) -> Response:
    return _narrate(client, sid, **{
        "narration_text": "阿岚向旅店里的两人介绍自己，仍保持戒备，等待他们说明来意。",
        "visibility_scope": "shared_subset", "recipient_actor_ids": ["investigator-1", "investigator-2"],
        "npc_outcome": {"npc_id": "npc.fog_harbor.alan", "stance": "guarded",
                        "present_in_current_scene": True, "update_confirmed": True}, **changes,
    })


@pytest.mark.parametrize("status", [KeeperPromptStatus.PENDING, KeeperPromptStatus.ACKNOWLEDGED])
@pytest.mark.parametrize("category", ["npc_pressure", "npc_reaction"])
def test_remote_npc_reminder_does_not_prevent_initial_local_introduction(
    client: TestClient, status: KeeperPromptStatus, category: str,
) -> None:
    sid, _ = _split_table(client, status=status, category=category)
    before = _state(client, sid).model_copy(deep=True)
    response = _introduce(client, sid)
    assert response.status_code == 201, response.text
    after = _state(client, sid)
    assert after.state_version == before.state_version + 1
    assert after.progress_state.queued_kp_prompts == before.progress_state.queued_kp_prompts
    assert after.character_states == before.character_states
    assert after.investigator_scenes == before.investigator_scenes
    assert after.current_scene == before.current_scene
    assert after.canonical_state.world_time_state == before.canonical_state.world_time_state
    npc = after.canonical_state.npc_runtime["npc.fog_harbor.alan"]
    assert same_attitude(npc.stance, "戒备") and npc.active_scene_id == "scene.fog_harbor_inn"
    assert npc.visible_to == ["investigator-1", "investigator-2"]
    assert "active_keeper_prompt" in collect_scenario_resolution_runtime_blockers(after)
    for i in range(1, 5):
        page = client.get(f"/app/sessions/{sid}/investigator/investigator-{i}")
        assert ("阿岚向旅店里的两人介绍自己" in page.text) == (i in {1, 2})
        assert "码头的联络人仍等着原组" not in page.text


@pytest.mark.parametrize("change", [
    {"scene_id": None}, {"scene_id": "scene.fog_harbor_inn"},
    {"category": None}, {"category": "unknown"}, {"category": "hazard"},
    {"category": "san_aftermath"}, {"category": "combat_follow_up"},
    {"san_actor_id": "investigator-1"}, {"combat_actor_id": "investigator-1"},
    {"wound_consciousness_pending": True}, {"duration_rounds": 2},
    {"wound_consciousness_pending": False}, {"san_loss_applied": 0},
    {"aftermath_label": "待处理"}, {"assigned_to": "investigator-1"},
    {"scene_id": "scene.not-registered"},
])
def test_initial_introduction_keeps_local_global_unknown_and_rule_prompts_blocking(
    client: TestClient, change: dict[str, object],
) -> None:
    sid, _ = _split_table(client, **change)
    before = deepcopy(_state(client, sid).model_dump(mode="json"))
    response = _introduce(client, sid)
    assert response.status_code == 409 and "还有待办没处理" in response.text
    assert _state(client, sid).model_dump(mode="json") == before


def test_mixed_reminders_cannot_hide_a_local_prompt(client: TestClient) -> None:
    sid, _ = _split_table(client)
    service = client.app.state.session_service
    state = _state(client, sid)
    state.progress_state.queued_kp_prompts.append(QueuedKPPrompt(
        prompt_text="旅店当前仍有一项待核对事项。", category="npc_reaction",
        scene_id=state.current_scene.scene_id,
    ))
    version = state.state_version
    state.state_version += 1
    service.repository.save(state, reason="test_mixed_reminders", expected_version=version)
    before = _state(client, sid)
    assert _introduce(client, sid).status_code == 409
    assert _state(client, sid) == before


def test_remote_reminders_do_not_bypass_review_or_enable_substantive_npc_changes(client: TestClient) -> None:
    sid, _ = _split_table(client)
    before = _state(client, sid)
    response = _introduce(client, sid, npc_outcome={
        "npc_id": "npc.fog_harbor.alan", "stance": "无条件交出所有记录",
        "present_in_current_scene": True, "update_confirmed": True,
    })
    assert response.status_code == 409 and _state(client, sid) == before
    client.app.state.session_service.submit_kp_draft(sid, KPDraftRequest(
        draft_text="这是尚未审核的本组回答。", expected_state_version=before.state_version,
    ))
    before = _state(client, sid)
    response = _introduce(client, sid)
    assert response.status_code == 409 and "还有草稿没审" in response.text
    assert _state(client, sid) == before


def test_remote_reminder_and_unresolved_actions_survive_introduction_restart_and_rollback(client: TestClient) -> None:
    from coc_runner.main import create_app

    sid, _ = _split_table(client)
    service = client.app.state.session_service
    for actor in ("investigator-1", "investigator-4"):
        service.submit_player_action(sid, PlayerActionRequest(
            actor_id=actor, expected_state_version=_state(client, sid).state_version,
            action_text="我向本地工作人员询问尚待核对的记录，等待答复。",
        ))
    before = _state(client, sid)
    sources = inspect_player_turn(before).source_action_ids
    assert _introduce(client, sid).status_code == 201
    after = _state(client, sid)
    assert inspect_player_turn(after).source_action_ids == sources
    assert after.progress_state.queued_kp_prompts == before.progress_state.queued_kp_prompts
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert _state(resumed, sid) == after
        assert resumed.post(f"/sessions/{sid}/rollback", json={"target_version": before.state_version}).status_code == 200
        restored = _state(resumed, sid)
        assert restored.canonical_state.npc_runtime == before.canonical_state.npc_runtime
        assert restored.progress_state.queued_kp_prompts == before.progress_state.queued_kp_prompts
        assert inspect_player_turn(restored).source_action_ids == sources
