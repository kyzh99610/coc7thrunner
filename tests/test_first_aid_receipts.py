from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from coc_runner.api.routes.web_app import _saved_first_aid_receipt
from coc_runner.application.dice_execution import LocalDiceExecutionBackend
from coc_runner.domain.dice import D100Roll, evaluate_d100_roll
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.first_aid import FIRST_AID_RECEIPT, validate_emergency_first_aid
from coc_runner.domain.models import (
    InvestigatorFirstAidRequest, ParticipantAttendanceState, ParticipantKind, ScenarioScene, SceneState,
    SessionStatus, ViewerRole,
)
from tests.test_gameplay_submission_navigation import _snapshot
from tests.test_high_risk_gameplay_receipts import _assert_reads_only, _result, _result_html
from tests.test_keeper_supervised_player_turn import _start_session


def _setup(client: TestClient, *, count: int = 4, total: int = 20) -> tuple[str, list[int]]:
    sid = _start_session(client, participant_count=count)
    service = client.app.state.session_service
    session = service.repository.get(sid)
    before = session.state_version
    for participant in session.participants:
        participant.character.skills.update({"急救": 60, "医学": 70})
    session.participants[0].display_name = '<img src="https://invalid.test/patient"> 合成伤者'
    target = session.character_states["investigator-1"]
    target.current_hit_points = 0
    target.heavy_wound_active = target.is_unconscious = target.is_dying = target.rescue_window_open = True
    session.state_version += 1
    service.repository.save(session, expected_version=before, reason="synthetic_first_aid_fixture")
    calls: list[int] = []

    def roll(target: int, *, seed: int | None = None, bonus_dice: int = 0, penalty_dice: int = 0) -> D100Roll:
        calls.append(total)
        return D100Roll(
            target=target, total=total, unit_die=total % 10, selected_tens=total // 10,
            tens_dice=[total // 10], outcome=evaluate_d100_roll(total, target),
            seed=seed, bonus_dice=bonus_dice, penalty_dice=penalty_dice,
        )

    service.dice_execution_backend = LocalDiceExecutionBackend(roller=roll)
    return sid, calls


def _form(client: TestClient, sid: str) -> dict[str, Any]:
    return {"first_aid_target_actor_id": "investigator-1", "first_aid_skill_name": "急救",
            "expected_state_version": _snapshot(client, sid)["state_version"]}


@pytest.mark.parametrize("count", [2, 3, 4])
@pytest.mark.parametrize("total", [20, 95])
def test_first_aid_saves_exact_scoped_result_once_and_survives_refresh_live_restart_and_rollback(
    client: TestClient, count: int, total: int,
) -> None:
    sid, calls = _setup(client, count=count, total=total)
    url = f"/app/sessions/{sid}/investigator/investigator-2/first-aid"
    data = _form(client, sid)
    before = _snapshot(client, sid)
    response = client.post(url, data=data, follow_redirects=False)
    assert response.status_code == 303, response.text
    location = response.headers["location"]
    assert "first-aid-recorded" in location and "receipt_event_id=" in location
    assert "invalid.test" not in location and "合成伤者" not in location
    saved = _snapshot(client, sid)
    assert saved["state_version"] == before["state_version"] + 1
    assert len(saved["timeline"]) == len(before["timeline"]) + 1
    assert calls == [total]
    assert saved["scenario"] == before["scenario"] and saved["canonical_state"] == before["canonical_state"]
    event = saved["timeline"][-1]
    assert event["structured_payload"]["control_type"] == FIRST_AID_RECEIPT
    assert event["visibility_scope"] == "shared_subset"
    assert event["visible_to"] == ["investigator-2", "investigator-1"]
    assert saved["character_states"]["investigator-1"]["death_confirmed"] is False
    assert saved["character_states"]["investigator-1"]["is_stable"] == (total == 20)
    assert saved["character_states"]["investigator-1"]["current_hit_points"] == (1 if total == 20 else 0)
    assert saved["draft_actions"] == before["draft_actions"]
    _assert_reads_only(client, sid, location, "已保存的紧急急救回执")
    receipt = _result(client.get(location))
    assert f"掷骰：{total}" in receipt and "不代表当前伤势" in receipt
    assert '<img src="https://invalid.test/patient">' not in client.get(location).text
    assert client.post(url, data=data, follow_redirects=False).status_code == 409
    assert _snapshot(client, sid) == saved and calls == [total]
    for actor in ("investigator-1", *[f"investigator-{i}" for i in range(3, count + 1)]):
        peer_url = location.replace("/investigator/investigator-2?", f"/investigator/{actor}?")
        assert not _result(client.get(peer_url))
        selected = urlsplit(peer_url)
        assert not _result_html(client.get(selected.path + "/live", params=parse_qs(selected.query)).json()["html"])
    for actor in [f"investigator-{i}" for i in range(3, count + 1)]:
        view = client.app.state.session_service.get_session_view(sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR)
        assert event["event_id"] not in {item.event_id for item in view.visible_events}
        assert "伤势后续仍需 Keeper 裁定" not in _result(client.get(
            location.replace("/investigator/investigator-2?", f"/investigator/{actor}?"),
        ))
    target_view = client.app.state.session_service.get_session_view(
        sid, viewer_id="investigator-1", viewer_role=ViewerRole.INVESTIGATOR,
    )
    assert event["event_id"] in {item.event_id for item in target_view.visible_events}
    assert client.post(f"/sessions/{sid}/rollback", json={"target_version": before["state_version"]}).status_code == 200
    assert not _result(client.get(location)) and calls == [total]


def test_first_aid_form_versions_and_missing_version_fail_before_rolling(client: TestClient) -> None:
    sid, calls = _setup(client)
    for prefix in ("app", "playtest"):
        url = f"/{prefix}/sessions/{sid}/investigator/investigator-2"
        html = client.get(url).text
        first_aid_form = html.split(f'action="{url}/first-aid"', 1)[1].split("</form>", 1)[0]
        assert f'name="expected_state_version" value="{_snapshot(client, sid)["state_version"]}"' in first_aid_form
        before = _snapshot(client, sid)
        data = _form(client, sid)
        data.pop("expected_state_version")
        assert client.post(url + "/first-aid", data=data).status_code == (400 if prefix == "app" else 422)
        assert _snapshot(client, sid) == before and calls == []


@pytest.mark.parametrize("case", [
    "paused", "planned", "completed", "absent", "ai", "unconscious", "dying", "dead", "zero_hp",
    "separated", "already_stable", "target_dead", "target_healthy", "medicine", "missing_skill", "self",
])
def test_invalid_rescue_is_rejected_before_dice_or_state_change(client: TestClient, case: str) -> None:
    sid, calls = _setup(client)
    service = client.app.state.session_service
    session = service.repository.get(sid)
    before_version = session.state_version
    healer = session.character_states["investigator-2"]
    target = session.character_states["investigator-1"]
    if case in {"paused", "planned", "completed"}:
        session.status = SessionStatus(case)
    elif case == "absent":
        session.participant_attendance["investigator-2"] = ParticipantAttendanceState(
            actor_id="investigator-2", status="absent", updated_by_operator_id=session.keeper_id,
            absence_reason="合成缺席测试",
        )
    elif case == "ai":
        session.participants[1].kind = ParticipantKind.AI
        session.participant_attendance.pop("investigator-2", None)
    elif case in {"unconscious", "dying", "dead"}:
        setattr(healer, {"unconscious": "is_unconscious", "dying": "is_dying", "dead": "death_confirmed"}[case], True)
    elif case == "zero_hp":
        healer.current_hit_points = 0
    elif case == "separated":
        session.scenario.scenes.append(ScenarioScene(
            scene_id=session.current_scene.scene_id, title=session.current_scene.title,
            summary=session.current_scene.summary,
        ))
        other_scene = ScenarioScene(title="合成分队地点", summary="无法跨地点立即施救。")
        session.scenario.scenes.append(other_scene)
        session.investigator_scenes = {
            participant.actor_id: session.current_scene.model_copy(deep=True)
            for participant in session.participants
        }
        session.investigator_scenes["investigator-2"] = SceneState(
            scene_id=other_scene.scene_id, title="合成分队地点", summary="调查员正在另一地点，无法立即救助同伴。",
        )
    elif case == "already_stable":
        target.is_dying = False
        target.is_stable = True
    elif case == "target_dead":
        target.death_confirmed = True
    elif case == "target_healthy":
        target.is_dying = target.is_unconscious = False
    elif case == "missing_skill":
        session.participants[1].character.skills["急救"] = 0
    session.state_version += 1
    service.repository.save(session, expected_version=before_version, reason="synthetic_rescue_rejection")
    before = _snapshot(client, sid)
    data = _form(client, sid)
    if case == "medicine":
        data["first_aid_skill_name"] = "医学"
    if case == "self":
        data["first_aid_target_actor_id"] = "investigator-2"
    response = client.post(f"/app/sessions/{sid}/investigator/investigator-2/first-aid", data=data, follow_redirects=False)
    assert response.status_code == 400, response.text
    assert "location" not in response.headers and not _result(response)
    assert _snapshot(client, sid) == before and calls == []


def test_one_investigator_cannot_rescue_themself_and_pure_validation_does_not_mutate(client: TestClient) -> None:
    sid, calls = _setup(client, count=1)
    service = client.app.state.session_service
    session = service.repository.get(sid)
    before = session.model_dump(mode="json")
    with pytest.raises(ValueError, match="first_aid_healer_unavailable"):
        validate_emergency_first_aid(session, healer=session.participants[0], target=session.participants[0], skill_name="急救")
    assert session.model_dump(mode="json") == before and calls == []


@pytest.mark.parametrize("total", [20, 95])
def test_failed_save_persists_neither_wound_change_receipt_nor_growth_mark(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, total: int,
) -> None:
    sid, calls = _setup(client, total=total)
    before = _snapshot(client, sid)

    def fail(*args: Any, **kwargs: Any) -> None:
        raise ConflictError("synthetic first aid save race")

    monkeypatch.setattr(client.app.state.session_service.repository, "save", fail)
    response = client.post(f"/app/sessions/{sid}/investigator/investigator-2/first-aid", data=_form(client, sid), follow_redirects=False)
    assert response.status_code == 409 and "location" not in response.headers and not _result(response)
    assert _snapshot(client, sid) == before and calls == [total]


def test_concurrent_rescuers_commit_only_one_complete_result(client: TestClient) -> None:
    sid, _ = _setup(client)
    service = client.app.state.session_service
    before = _snapshot(client, sid)
    barrier = Barrier(2)

    def roll(target: int, **kwargs: Any) -> D100Roll:
        barrier.wait(timeout=5)
        return D100Roll(target=target, total=20, unit_die=0, selected_tens=2, tens_dice=[2], outcome=evaluate_d100_roll(20, target))

    service.dice_execution_backend = LocalDiceExecutionBackend(roller=roll)

    def rescue(actor: str) -> str:
        try:
            service.perform_investigator_first_aid(sid, InvestigatorFirstAidRequest(
                actor_id=actor, target_actor_id="investigator-1", skill_name="急救",
                expected_state_version=before["state_version"],
            ))
            return "saved"
        except ConflictError:
            return "conflict"

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(rescue, ["investigator-2", "investigator-3"])) == ["conflict", "saved"]
    after = _snapshot(client, sid)
    assert after["state_version"] == before["state_version"] + 1
    assert len(after["timeline"]) == len(before["timeline"]) + 1
    assert after["character_states"]["investigator-1"]["is_stable"] is True
    assert sum(len(state["skill_development_marks"]) for state in after["character_states"].values()) == 1


def test_saved_projection_is_kind_actor_scoped_and_field_allowlisted() -> None:
    event: dict[str, Any] = {"event_id": "saved", "event_type": "manual_action", "actor_type": "investigator",
        "actor_id": "healer", "is_authoritative": True, "structured_payload": {
            "control_type": FIRST_AID_RECEIPT, "target_actor_name": "当时的伤者", "skill_name": "急救",
            "skill_value": 60, "before_state_label": "濒死", "after_state_label": "昏迷但稳定",
            "keeper_truth": "PRIVATE_SENTINEL", "patient_secret": "PRIVATE_SENTINEL",
        }}
    result = _saved_first_aid_receipt([event], event_id="saved", actor_id="healer")
    assert result is not None and result["payload"]["target_actor_name"] == "当时的伤者"
    assert "PRIVATE_SENTINEL" not in repr(result)
    for invalid in (event | {"actor_id": "peer"}, event | {"actor_type": "keeper"},
                    event | {"is_authoritative": False}, event | {"event_type": "draft_action"},
                    event | {"structured_payload": {"control_type": "investigator_npc_melee_attack_declaration"}}):
        assert _saved_first_aid_receipt([invalid], event_id="saved", actor_id="healer") is None


def test_historical_rescue_does_not_change_with_later_health_name_skill_or_session_completion(client: TestClient) -> None:
    sid, calls = _setup(client)
    response = client.post(
        f"/app/sessions/{sid}/investigator/investigator-2/first-aid", data=_form(client, sid), follow_redirects=False,
    )
    assert response.status_code == 303
    location = response.headers["location"]
    original = _result(client.get(location))
    service = client.app.state.session_service
    session = service.repository.get(sid)
    before = session.state_version
    session.participants[0].display_name = "后续角色名"
    session.participants[1].character.skills["急救"] = 85
    state = session.character_states["investigator-1"]
    state.current_hit_points = 5
    state.is_stable = state.is_unconscious = state.is_dying = state.rescue_window_open = False
    session.status = SessionStatus.COMPLETED
    session.state_version += 1
    service.repository.save(session, expected_version=before, reason="synthetic_later_recovery_and_completion")
    _assert_reads_only(client, sid, location, "已保存的紧急急救回执")
    assert _result(client.get(location)) == original and calls == [20]
    assert "后续角色名" not in original and "60" in original and "昏迷但稳定" in original


def test_role_protected_rescue_denies_other_actor_and_foreign_origin_before_rolling(client: TestClient) -> None:
    from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client

    sid, calls = _setup(client)
    access = client.app.state.session_role_access
    before = _snapshot(client, sid)
    url = f"/app/sessions/{sid}/investigator/investigator-2/first-aid"
    with _network_client(client.app) as network:
        assert network.get(f"/app/sessions/{sid}/join").status_code == 200
        assert network.post(f"/app/sessions/{sid}/join", data={
            "code": access.code_for(sid, "investigator-3"),
        }, headers={"origin": LOCAL_ORIGIN}).status_code == 200
        assert network.post(url, data=_form(client, sid), headers={"origin": LOCAL_ORIGIN}).status_code == 403
        assert network.post(url, data=_form(client, sid), headers={"origin": "https://foreign.invalid"}).status_code == 403
    assert _snapshot(client, sid) == before and calls == []
