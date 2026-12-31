from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.models import SessionStatus, UpdateSessionLifecycleRequest
from coc_runner.main import create_app
from tests.helpers import can_act, make_participant, make_scenario, part
from tests.test_gameplay_submission_navigation import _declare, _snapshot
from tests.test_keeper_supervised_player_turn import KEEPER_ID
from tests.test_keeper_supervised_scenario_resolution import (
    FULL_CONCLUSION_ID,
    _create_session,
    _start_session,
)
from tests.test_keeper_supervised_scene_transition import _use_next_d100_roll


def _create(client: TestClient, *, fog: bool) -> tuple[str, str]:
    if fog:
        sid, keeper, _ = _create_session(client)
        return sid, keeper
    response = client.post("/sessions/start", json={
        "keeper_name": "生命周期验收主持人", "keeper_id": KEEPER_ID,
        "scenario": make_scenario(),
        "participants": [make_participant("investigator-1", "合成调查员")],
    })
    assert response.status_code == 201
    return response.json()["session_id"], KEEPER_ID


def _set_status(client: TestClient, sid: str, keeper: str, target: str, *, fog: bool) -> None:
    if target == "planned":
        return
    if fog and target == "completed":
        response = client.post(f"/sessions/{sid}/keeper/scenario-resolution", json={
            "operator_id": keeper, "expected_state_version": _snapshot(client, sid)["state_version"],
            "conclusion_id": FULL_CONCLUSION_ID, "public_epilogue": "合成测试：本局由主持人收束。",
            "keeper_note": "SYNTHETIC_ENDING_KEEPER_ONLY",
            "override_reason": "仅用于隔离测试的提前结局。",
            "resolution_confirmed": True, "override_confirmed": True,
        })
        assert response.status_code == 201, response.text
    else:
        client.app.state.session_service.update_keeper_session_lifecycle(sid, UpdateSessionLifecycleRequest(
            operator_id=keeper, target_status=SessionStatus(target),
            expected_state_version=_snapshot(client, sid)["state_version"],
        ))


@pytest.mark.parametrize("fog", [False, True])
@pytest.mark.parametrize("target,keeper_heading,player_heading", [
    ("planned", "还没开场", "等主持人开场"),
    ("paused", "本局暂停中", "本局暂停中"),
    ("completed", "本局已结束", "本局已结束"),
])
def test_non_active_guidance_matches_saved_lifecycle_and_never_writes(
    client: TestClient, fog: bool, target: str, keeper_heading: str, player_heading: str,
) -> None:
    sid, keeper = _create(client, fog=fog)
    if target != "planned":
        _start_session(client, sid, keeper)
    _set_status(client, sid, keeper, target, fog=fog)
    before = _snapshot(client, sid)
    for _ in range(2):
        keeper_page = client.get(f"/app/sessions/{sid}/keeper")
        player_page = client.get(f"/app/sessions/{sid}/investigator/investigator-1")
        assert keeper_page.status_code == player_page.status_code == 200
        assert keeper_heading in part(keeper_page.text, "keeper-next-step")
        assert player_heading in part(player_page.text, "investigator-turn-status")
        assert not can_act(player_page.text) and "/skill-check" not in player_page.text
        assert "SYNTHETIC_ENDING_KEEPER_ONLY" not in player_page.text
        player_recap = f"/app/sessions/{sid}/investigator/investigator-1/recap"
        assert player_recap in player_page.text and f"/app/sessions/{sid}/recap" not in player_page.text
        assert client.get(player_recap).status_code == 200
        if target == "completed":
            assert 'href="#keeper-development-phase"' in keeper_page.text
        assert _snapshot(client, sid) == before
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as resumed:
        assert keeper_heading in resumed.get(f"/app/sessions/{sid}/keeper").text
        assert player_heading in resumed.get(f"/app/sessions/{sid}/investigator/investigator-1").text
        assert _snapshot(resumed, sid) == before


@pytest.mark.parametrize("fog", [False, True])
def test_start_and_resume_restore_player_action_guidance(client: TestClient, fog: bool) -> None:
    sid, keeper = _create(client, fog=fog)
    _start_session(client, sid, keeper)
    for resumed in (False, True):
        if resumed:
            _set_status(client, sid, keeper, "paused", fog=fog)
            _set_status(client, sid, keeper, "active", fog=fog)
        before = _snapshot(client, sid)
        page = client.get(f"/app/sessions/{sid}/investigator/investigator-1")
        assert page.status_code == 200
        assert can_act(page.text) and not part(page.text, "investigator-turn-status")
        assert _snapshot(client, sid) == before


@pytest.mark.parametrize("target", ["paused", "completed"])
def test_resolved_rule_receipt_is_history_not_current_pending_work(client: TestClient, target: str) -> None:
    sid, keeper = _create(client, fog=False)
    _start_session(client, sid, keeper)
    declaration = _declare(client, sid)
    assert declaration.status_code == 303
    action_id = _snapshot(client, sid)["authoritative_actions"][-1]["action_id"]
    _use_next_d100_roll(client, 7)
    roll = client.post(f"/app/sessions/{sid}/investigator/investigator-1/skill-check", data={
        "expected_state_version": str(_snapshot(client, sid)["state_version"]),
        "skill_name": "侦查", "dice_modifier": "normal",
    }, follow_redirects=False)
    assert roll.status_code == 303
    resolution = client.post(f"/app/sessions/{sid}/keeper/narration", data={
        "operator_id": keeper, "expected_state_version": str(_snapshot(client, sid)["state_version"]),
        "narration_text": "主持人确认脚印来自摆渡人。", "visibility_scope": "public",
        "narration_confirmed": "true", f"resolve_player_action__{action_id}": "true",
    }, follow_redirects=False)
    assert resolution.status_code == 303
    _set_status(client, sid, keeper, target, fog=False)
    before = _snapshot(client, sid)
    assert not inspect_player_turn(client.app.state.session_service.repository.get(sid)).source_actions
    for _ in range(3):
        page = client.get(roll.headers["location"])
        assert page.status_code == 200
        assert "你的行动已经交给主持人" not in part(page.text, "investigator-turn-status")
        assert _snapshot(client, sid) == before
