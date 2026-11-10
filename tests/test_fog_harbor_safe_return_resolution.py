from __future__ import annotations

import json

from fastapi.testclient import TestClient
from httpx import Response
import pytest

from coc_runner.domain.models import KeeperSceneTransitionRequest, SessionState, ViewerRole
from coc_runner.domain.scenario_resolution import assess_scenario_conclusion
from tests.test_keeper_supervised_scenario_resolution import (
    _confirm_fog_harbor_rescue,
    _play_round,
    _start_session,
)


FULL = "conclusion.fog_harbor_resolved"
PARTIAL = "conclusion.fog_harbor_partial"
CAVE = "scene.fog_harbor_tide_cave"
PRIVATE_NOTE = "KEEPER_ONLY_SAFE_RETURN_NOTE"


def _investigate(client: TestClient, count: int, *, full: bool, rescue: bool = True) -> tuple[str, str]:
    result = client.post("/app/setup", data={
        "keeper_name": "安全撤回验收 KP", "scenario_template": "fog_harbor_bells",
        **{f"investigator_{i}_name": f"调查员{i}" for i in range(1, count + 1)},
    }, follow_redirects=False)
    assert result.status_code == 303
    sid = result.headers["location"].removeprefix("/app/sessions/")
    service = client.app.state.session_service
    keeper = service.repository.get(sid).keeper_id
    _start_session(client, sid, keeper)
    actions = [
        "我沿潮湿脚印检查码头石阶。",
        "我去旅店询问阿岚并核对林守潮未寄出的短信。",
        "我逐项核对第三夜账册缺页和复写纸压痕。",
        "我检查钟锤下的新铜销、钢索和退潮刻度。",
        "我沿钢索抵达潮洞，回应三短一长信号并寻找林守潮。",
    ]
    if full:
        actions.append("我拆开受潮货签夹层，固定搬运日期、暗号与走私证据。")
    for text in actions:
        _play_round(client, session_id=sid, keeper_id=keeper,
                    investigator_id="investigator-1", action_text=text)
    if rescue:
        _confirm_fog_harbor_rescue(client, session_id=sid, keeper_id=keeper)
    return sid, keeper


def _return(client: TestClient, sid: str, keeper: str, scene: str) -> None:
    service = client.app.state.session_service
    before = service.repository.get(sid)
    service.transition_keeper_scene(sid, KeeperSceneTransitionRequest(
        operator_id=keeper, expected_state_version=before.state_version,
        target_scene_id=scene, transition_confirmed=True,
        reason="调查员沿已核验路线撤回，在安全处整理经过与证据。",
    ))
    after = service.repository.get(sid)
    assert after.current_scene.scene_id == scene
    assert all(s.scene_id == scene for s in after.investigator_scenes.values())
    assert after.character_states == before.character_states
    assert after.canonical_state.world_time_state.elapsed_minutes_total == before.canonical_state.world_time_state.elapsed_minutes_total


def _resolve(
    client: TestClient, sid: str, keeper: str, conclusion_id: str, **changes: object,
) -> Response:
    state = client.app.state.session_service.repository.get(sid)
    return client.post(f"/sessions/{sid}/keeper/scenario-resolution", json={
        "operator_id": keeper, "expected_state_version": state.state_version,
        "conclusion_id": conclusion_id,
        "public_epilogue": "调查员已经完成救援，撤回后逐项核对实际获得的证据，由 Keeper 确认本案收束。",
        "keeper_note": PRIVATE_NOTE, "resolution_confirmed": True,
        "override_confirmed": False, **changes,
    })


@pytest.mark.parametrize("conclusion_id", [FULL, PARTIAL])
@pytest.mark.parametrize("count,scene", [
    (1, "scene.fog_harbor_dock"), (2, "scene.fog_harbor_inn"),
    (3, "scene.fog_harbor_bell_tower"), (4, "scene.fog_harbor_tower_mechanism"),
])
def test_rescue_can_end_after_safe_return_without_override(
    client: TestClient, count: int, scene: str, conclusion_id: str,
) -> None:
    sid, keeper = _investigate(client, count, full=conclusion_id == FULL)
    service = client.app.state.session_service
    _return(client, sid, keeper, scene)
    before = service.repository.get(sid)
    conclusion = next(c for c in before.scenario.conclusions if c.conclusion_id == conclusion_id)
    assessment = assess_scenario_conclusion(before, conclusion)
    assert assessment.eligible, assessment.blocker_codes
    page = client.get(f"/app/sessions/{sid}/keeper")
    form = page.text.split(f'name="conclusion_id" value="{conclusion_id}"', 1)[1].split("</form>", 1)[0]
    assert "条件已满足" in form and 'name="override_reason"' not in form
    result = _resolve(client, sid, keeper, conclusion_id)
    assert result.status_code == 201, result.text
    after = service.repository.get(sid)
    assert after.status.value == "completed" and after.state_version == before.state_version + 1
    assert after.scenario_resolution.eligibility_met
    assert not after.scenario_resolution.eligibility_blockers
    assert after.scenario_resolution.override_reason is None
    assert after.current_scene == before.current_scene
    assert after.investigator_scenes == before.investigator_scenes
    assert after.character_states == before.character_states
    for i in range(1, count + 1):
        view = service.get_session_view(sid, viewer_id=f"investigator-{i}", viewer_role=ViewerRole.INVESTIGATOR)
        public = view.model_dump_json()
        assert conclusion.title in public and PRIVATE_NOTE not in public
        assert "他拒绝继续替搬运者校准钟声" not in public
    assert _resolve(client, sid, keeper, conclusion_id).status_code == 409
    assert service.repository.get(sid) == after


@pytest.mark.parametrize("conclusion_id", [FULL, PARTIAL])
def test_safe_return_does_not_replace_actual_rescue_confirmation(client: TestClient, conclusion_id: str) -> None:
    sid, keeper = _investigate(client, 4, full=True, rescue=False)
    _return(client, sid, keeper, "scene.fog_harbor_inn")
    service = client.app.state.session_service
    before = service.snapshot_session(sid)
    assert _resolve(client, sid, keeper, conclusion_id).status_code == 400
    assert service.snapshot_session(sid) == before


def test_safe_return_does_not_supply_missing_full_evidence(client: TestClient) -> None:
    sid, keeper = _investigate(client, 4, full=False)
    _return(client, sid, keeper, "scene.fog_harbor_inn")
    service = client.app.state.session_service
    before = service.snapshot_session(sid)
    assert _resolve(client, sid, keeper, FULL).status_code == 400
    assert service.snapshot_session(sid) == before


def test_safe_return_still_waits_for_pending_player_action(client: TestClient) -> None:
    sid, keeper = _investigate(client, 4, full=True)
    _return(client, sid, keeper, "scene.fog_harbor_inn")
    service = client.app.state.session_service
    state = service.repository.get(sid)
    result = client.post(f"/app/sessions/{sid}/investigator/investigator-4/action", data={
        "expected_state_version": state.state_version, "action_text": "我还有一项记录想先交给 Keeper 核对。",
    }, follow_redirects=False)
    assert result.status_code == 303
    before = service.snapshot_session(sid)
    assert _resolve(client, sid, keeper, FULL).status_code == 409
    assert service.snapshot_session(sid) == before


def test_saved_or_custom_scene_restrictions_are_not_silently_rewritten(client: TestClient) -> None:
    sid, keeper = _investigate(client, 1, full=True)
    _return(client, sid, keeper, "scene.fog_harbor_inn")
    saved = client.app.state.session_service.snapshot_session(sid)
    for conclusion in saved["scenario"]["conclusions"]:
        if conclusion["conclusion_id"] in {FULL, PARTIAL}:
            conclusion["required_current_scene_ids"] = [CAVE]
    restored = SessionState.model_validate(json.loads(json.dumps(saved)))
    conclusion = next(c for c in restored.scenario.conclusions if c.conclusion_id == FULL)
    assessment = assess_scenario_conclusion(restored, conclusion)
    assert not assessment.eligible and not assessment.current_scene_allowed
    assert assessment.blocker_codes == ("current_scene_not_allowed:scene.fog_harbor_inn",)
