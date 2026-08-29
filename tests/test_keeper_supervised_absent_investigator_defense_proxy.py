from __future__ import annotations

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.domain.combat import FirearmDefenseChoice
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    InvestigatorNpcAutomaticFireSweepResponseRequest,
    KeeperNpcAutomaticFireSweepProxyResponseRequest,
    KeeperParticipantAttendanceRequest,
    ParticipantAttendanceStatus,
    PendingNpcAutomaticFireSweepTarget,
    SessionState,
    ViewerRole,
)
from coc_runner.domain.secrets import filter_session_for_viewer
from tests.helpers import make_participant
from tests.test_keeper_supervised_npc_automatic_fire_sweep import (
    FOUR_TARGET_IDS,
    TARGET_IDS,
    _declaration_request,
    _respond,
    _start_sweep_session,
)
from tests.test_keeper_supervised_npc_firearm_combat import NPC_ID, _scenario, _use_rolls
from tests.test_session_import import KEEPER_ID, _get_snapshot


def _mark_attendance(
    client: TestClient,
    session_id: str,
    *,
    actor_id: str,
    state_version: int,
    status: ParticipantAttendanceStatus,
    proxy_enabled: bool = False,
    absence_reason: str | None = None,
):
    return client.app.state.session_service.update_keeper_participant_attendance(
        session_id,
        KeeperParticipantAttendanceRequest(
            operator_id=KEEPER_ID,
            actor_id=actor_id,
            status=status,
            keeper_npc_sweep_defense_proxy_enabled=proxy_enabled,
            absence_reason=absence_reason,
            expected_state_version=state_version,
        ),
    )


def _proxy_respond(
    client: TestClient,
    session_id: str,
    *,
    actor_id: str,
    response_mode: FirearmDefenseChoice,
    state_version: int,
    confirmed: bool = True,
    operator_id: str = KEEPER_ID,
):
    return client.app.state.session_service.resolve_keeper_npc_automatic_fire_sweep_proxy_response(
        session_id,
        KeeperNpcAutomaticFireSweepProxyResponseRequest(
            operator_id=operator_id,
            target_actor_id=actor_id,
            response_mode=response_mode,
            expected_state_version=state_version,
            absence_and_proxy_confirmed=confirmed,
        ),
    )


@pytest.mark.parametrize("human_count", [1, 4])
def test_new_sessions_initialize_attendance_for_one_to_four_humans(
    client: TestClient,
    human_count: int,
) -> None:
    target_ids = tuple(f"investigator-{index}" for index in range(1, human_count + 1))
    session_id, _ = _start_sweep_session(
        client,
        target_ids=target_ids,
        with_transitions=False,
    )

    snapshot = _get_snapshot(client, session_id)

    assert set(snapshot["participant_attendance"]) == set(target_ids)
    assert {
        attendance["status"]
        for attendance in snapshot["participant_attendance"].values()
    } == {"present"}
    assert not any(
        attendance["keeper_npc_sweep_defense_proxy_enabled"]
        for attendance in snapshot["participant_attendance"].values()
    )


def test_attendance_models_reject_ambiguous_proxy_states_and_accept_legacy_snapshot(
    client: TestClient,
) -> None:
    with pytest.raises(ValidationError, match="必须填写"):
        KeeperParticipantAttendanceRequest(
            operator_id=KEEPER_ID,
            actor_id=TARGET_IDS[0],
            status=ParticipantAttendanceStatus.ABSENT,
            expected_state_version=1,
        )
    with pytest.raises(ValidationError, match="在场调查员不能开启"):
        KeeperParticipantAttendanceRequest(
            operator_id=KEEPER_ID,
            actor_id=TARGET_IDS[0],
            status=ParticipantAttendanceStatus.PRESENT,
            keeper_npc_sweep_defense_proxy_enabled=True,
            expected_state_version=1,
        )

    session_id, _ = _start_sweep_session(client)
    legacy_payload = _get_snapshot(client, session_id)
    legacy_payload.pop("participant_attendance")

    restored = SessionState.model_validate(legacy_payload)

    assert restored.participant_attendance == {}
    restored_view = filter_session_for_viewer(
        restored,
        viewer_id=TARGET_IDS[0],
        viewer_role=ViewerRole.INVESTIGATOR,
    )
    assert (
        restored_view.participant_attendance[TARGET_IDS[0]].status
        == ParticipantAttendanceStatus.PRESENT
    )
    legacy_response = PendingNpcAutomaticFireSweepTarget.model_validate(
        {
            "target_actor_id": TARGET_IDS[0],
            "target_display_name": "调查员1",
            "distance_feet": 40,
            "rounds_allocated": 4,
            "response_mode": "do_not_dive",
            "responded_at": datetime.now(timezone.utc),
        }
    )
    assert legacy_response.response_source == "investigator"


def test_keeper_attendance_update_is_versioned_and_reason_is_scoped(
    client: TestClient,
) -> None:
    session_id, version = _start_sweep_session(client)
    service = client.app.state.session_service
    before = _get_snapshot(client, session_id)
    with pytest.raises(PermissionError):
        service.update_keeper_participant_attendance(
            session_id,
            KeeperParticipantAttendanceRequest(
                operator_id="not-the-keeper",
                actor_id=TARGET_IDS[0],
                status=ParticipantAttendanceStatus.ABSENT,
                keeper_npc_sweep_defense_proxy_enabled=True,
                absence_reason="临时断线",
                expected_state_version=version,
            ),
        )
    assert _get_snapshot(client, session_id) == before

    updated = _mark_attendance(
        client,
        session_id,
        actor_id=TARGET_IDS[0],
        state_version=version,
        status=ParticipantAttendanceStatus.ABSENT,
        proxy_enabled=True,
        absence_reason="临时断线，等待重连",
    )
    after = _get_snapshot(client, session_id)
    with pytest.raises(ConflictError):
        _mark_attendance(
            client,
            session_id,
            actor_id=TARGET_IDS[1],
            state_version=version,
            status=ParticipantAttendanceStatus.ABSENT,
            proxy_enabled=True,
            absence_reason="陈旧页面提交",
        )
    assert _get_snapshot(client, session_id) == after

    keeper_view = service.get_session_view(
        session_id,
        viewer_id=KEEPER_ID,
        viewer_role=ViewerRole.KEEPER,
    )
    owner_view = service.get_session_view(
        session_id,
        viewer_id=TARGET_IDS[0],
        viewer_role=ViewerRole.INVESTIGATOR,
    )
    peer_view = service.get_session_view(
        session_id,
        viewer_id=TARGET_IDS[1],
        viewer_role=ViewerRole.INVESTIGATOR,
    )
    assert updated.attendance.absence_reason == "临时断线，等待重连"
    assert (
        keeper_view.participant_attendance[TARGET_IDS[0]].absence_reason
        == "临时断线，等待重连"
    )
    assert (
        owner_view.participant_attendance[TARGET_IDS[0]].absence_reason
        == "临时断线，等待重连"
    )
    assert peer_view.participant_attendance[TARGET_IDS[0]].absence_reason is None
    assert "临时断线" not in str(after["timeline"][-1])


def test_attendance_rejects_ai_participant_without_mutation(
    client: TestClient,
) -> None:
    started = client.post(
        "/sessions/start",
        json={
            "keeper_id": KEEPER_ID,
            "keeper_name": "出席边界 Keeper",
            "scenario": _scenario(),
            "participants": [
                make_participant("human-1", "真人调查员"),
                make_participant("ai-1", "AI 调查员", kind="ai"),
            ],
        },
    )
    assert started.status_code == 201, started.text
    session_id = started.json()["session_id"]
    before = _get_snapshot(client, session_id)

    with pytest.raises(ValueError, match="只适用于真人"):
        _mark_attendance(
            client,
            session_id,
            actor_id="ai-1",
            state_version=before["state_version"],
            status=ParticipantAttendanceStatus.ABSENT,
            proxy_enabled=True,
            absence_reason="AI 不适用",
        )

    assert _get_snapshot(client, session_id) == before


def test_proxy_response_requires_current_absence_explicit_scope_and_confirmation(
    client: TestClient,
) -> None:
    session_id, version = _start_sweep_session(client)
    service = client.app.state.session_service
    absent = _mark_attendance(
        client,
        session_id,
        actor_id=TARGET_IDS[0],
        state_version=version,
        status=ParticipantAttendanceStatus.ABSENT,
        proxy_enabled=False,
        absence_reason="临时离席",
    )
    declared = service.declare_keeper_npc_automatic_fire_sweep(
        session_id,
        _declaration_request(absent.state_version),
    )
    before = _get_snapshot(client, session_id)
    with pytest.raises(PermissionError, match="开启 NPC 扫射防御代管"):
        _proxy_respond(
            client,
            session_id,
            actor_id=TARGET_IDS[0],
            response_mode=FirearmDefenseChoice.DO_NOT_DIVE,
            state_version=declared.state_version,
        )
    assert _get_snapshot(client, session_id) == before

    enabled = _mark_attendance(
        client,
        session_id,
        actor_id=TARGET_IDS[0],
        state_version=declared.state_version,
        status=ParticipantAttendanceStatus.ABSENT,
        proxy_enabled=True,
        absence_reason="临时离席",
    )
    before = _get_snapshot(client, session_id)
    with pytest.raises(ValueError, match="必须明确确认"):
        _proxy_respond(
            client,
            session_id,
            actor_id=TARGET_IDS[0],
            response_mode=FirearmDefenseChoice.DO_NOT_DIVE,
            state_version=enabled.state_version,
            confirmed=False,
        )
    with pytest.raises(PermissionError):
        _proxy_respond(
            client,
            session_id,
            actor_id=TARGET_IDS[0],
            response_mode=FirearmDefenseChoice.DO_NOT_DIVE,
            state_version=enabled.state_version,
            operator_id="not-the-keeper",
        )
    with pytest.raises(PermissionError, match="标记为缺席"):
        service.resolve_investigator_npc_automatic_fire_sweep_response(
            session_id,
            InvestigatorNpcAutomaticFireSweepResponseRequest(
                actor_id=TARGET_IDS[0],
                response_mode=FirearmDefenseChoice.DO_NOT_DIVE,
                expected_state_version=enabled.state_version,
            ),
        )
    assert _get_snapshot(client, session_id) == before


def test_four_target_sweep_supports_mixed_self_and_keeper_proxy_responses(
    client: TestClient,
) -> None:
    session_id, version = _start_sweep_session(
        client,
        target_ids=FOUR_TARGET_IDS,
        transition_distance_feet=3,
    )
    service = client.app.state.session_service
    absent = _mark_attendance(
        client,
        session_id,
        actor_id=FOUR_TARGET_IDS[2],
        state_version=version,
        status=ParticipantAttendanceStatus.ABSENT,
        proxy_enabled=True,
        absence_reason="网络中断，Keeper 暂代扫射防御",
    )
    declared = service.declare_keeper_npc_automatic_fire_sweep(
        session_id,
        _declaration_request(
            absent.state_version,
            target_ids=FOUR_TARGET_IDS,
            rounds=(3, 3, 3, 3),
        ),
    )
    _use_rolls(client, 20, 80, 80, 80, 80)

    first = _respond(
        client,
        session_id,
        actor_id=FOUR_TARGET_IDS[0],
        response_mode=FirearmDefenseChoice.DO_NOT_DIVE,
        state_version=declared.state_version,
    )
    proxied = _proxy_respond(
        client,
        session_id,
        actor_id=FOUR_TARGET_IDS[2],
        response_mode=FirearmDefenseChoice.DIVE_FOR_COVER,
        state_version=first.state_version,
    )
    assert proxied.response_source == "keeper_absence_proxy"
    assert proxied.resolution_completed is False
    after_proxy = _get_snapshot(client, session_id)
    assert after_proxy["canonical_state"]["npc_runtime"][NPC_ID][
        "firearm_loaded_ammo"
    ] == 20
    assert after_proxy["combat_context"]["forfeited_action_counts"] == {
        FOUR_TARGET_IDS[2]: 1
    }

    owner_view = service.get_session_view(
        session_id,
        viewer_id=FOUR_TARGET_IDS[2],
        viewer_role=ViewerRole.INVESTIGATOR,
    )
    peer_view = service.get_session_view(
        session_id,
        viewer_id=FOUR_TARGET_IDS[1],
        viewer_role=ViewerRole.INVESTIGATOR,
    )
    assert owner_view.combat_context is not None
    assert peer_view.combat_context is not None
    owner_target = owner_view.combat_context.pending_npc_attack.sweep_targets[2]
    peer_target = peer_view.combat_context.pending_npc_attack.sweep_targets[2]
    assert owner_target.response_source == "keeper_absence_proxy"
    assert owner_target.proxy_operator_id == KEEPER_ID
    assert owner_target.response_mode == FirearmDefenseChoice.DIVE_FOR_COVER
    assert peer_target.response_source is None
    assert peer_target.proxy_operator_id is None
    assert peer_target.response_mode is None

    second = _respond(
        client,
        session_id,
        actor_id=FOUR_TARGET_IDS[1],
        response_mode=FirearmDefenseChoice.DO_NOT_DIVE,
        state_version=proxied.state_version,
    )
    resolved = _respond(
        client,
        session_id,
        actor_id=FOUR_TARGET_IDS[3],
        response_mode=FirearmDefenseChoice.DO_NOT_DIVE,
        state_version=second.state_version,
    )

    assert resolved.resolution_completed is True
    assert [target.response_source for target in resolved.target_results] == [
        "investigator",
        "investigator",
        "keeper_absence_proxy",
        "investigator",
    ]
    snapshot = _get_snapshot(client, session_id)
    public_event = snapshot["timeline"][-1]
    assert public_event["visibility_scope"] == "public"
    assert all(
        "response_mode" not in target and "response_source" not in target
        for target in public_event["structured_payload"]["target_results"]
    )
    proxy_private_events = [
        event
        for event in snapshot["timeline"]
        if event["visibility_scope"] == "investigator_private"
        and event["visible_to"] == [FOUR_TARGET_IDS[2]]
        and (event.get("structured_payload") or {}).get("response_source")
        == "keeper_absence_proxy"
    ]
    assert len(proxy_private_events) == 1


def test_marking_present_disables_proxy_and_blocks_further_proxy_use(
    client: TestClient,
) -> None:
    session_id, version = _start_sweep_session(client)
    absent = _mark_attendance(
        client,
        session_id,
        actor_id=TARGET_IDS[0],
        state_version=version,
        status=ParticipantAttendanceStatus.ABSENT,
        proxy_enabled=True,
        absence_reason="短暂离席",
    )
    declared = client.app.state.session_service.declare_keeper_npc_automatic_fire_sweep(
        session_id,
        _declaration_request(absent.state_version),
    )
    present = _mark_attendance(
        client,
        session_id,
        actor_id=TARGET_IDS[0],
        state_version=declared.state_version,
        status=ParticipantAttendanceStatus.PRESENT,
    )
    assert present.attendance.keeper_npc_sweep_defense_proxy_enabled is False
    assert present.attendance.absence_reason is None
    before = _get_snapshot(client, session_id)

    with pytest.raises(PermissionError, match="明确标记缺席"):
        _proxy_respond(
            client,
            session_id,
            actor_id=TARGET_IDS[0],
            response_mode=FirearmDefenseChoice.DO_NOT_DIVE,
            state_version=present.state_version,
        )

    assert _get_snapshot(client, session_id) == before


def test_keeper_and_investigator_web_surfaces_enforce_bounded_proxy_scope(
    client: TestClient,
) -> None:
    session_id, version = _start_sweep_session(client)
    keeper_page = client.get(f"/app/sessions/{session_id}/keeper")
    assert keeper_page.status_code == 200
    assert "调查员出席与临时防御代管" in keeper_page.text
    assert "代管不能提交调查行动、检定、线索分享" in keeper_page.text

    attendance_response = client.post(
        f"/app/sessions/{session_id}/keeper/participants/{TARGET_IDS[1]}/attendance",
        data={
            "operator_id": KEEPER_ID,
            "status": "absent",
            "absence_reason": "浏览器临时断线",
            "keeper_npc_sweep_defense_proxy_enabled": "true",
            "expected_state_version": str(version),
        },
    )
    assert attendance_response.status_code == 200, attendance_response.text
    snapshot = _get_snapshot(client, session_id)
    declared = client.app.state.session_service.declare_keeper_npc_automatic_fire_sweep(
        session_id,
        _declaration_request(snapshot["state_version"]),
    )

    keeper_pending = client.get(f"/app/sessions/{session_id}/keeper")
    assert keeper_pending.status_code == 200
    assert "等待 Keeper 缺席防御代管回应" in keeper_pending.text
    proxy_action = (
        f'/app/sessions/{session_id}/keeper/combat/'
        'npc-automatic-fire-sweep/proxy-response'
    )
    assert proxy_action in keeper_pending.text
    proxy_form = keeper_pending.text.split(
        f'action="{proxy_action}"', maxsplit=1
    )[1].split("</form>", maxsplit=1)[0]
    assert 'name="response_mode"' in proxy_form
    assert 'name="absence_and_proxy_confirmed"' in proxy_form
    assert 'name="action_text"' not in proxy_form
    assert 'name="skill_name"' not in proxy_form
    assert 'name="clue_id"' not in proxy_form

    owner_page = client.get(
        f"/app/sessions/{session_id}/investigator/{TARGET_IDS[1]}"
    )
    peer_page = client.get(
        f"/app/sessions/{session_id}/investigator/{TARGET_IDS[0]}"
    )
    assert "你的出席状态：暂时缺席" in owner_page.text
    assert "浏览器临时断线" in owner_page.text
    assert "不能本人提交扫射回应" in owner_page.text
    assert "/npc-automatic-fire-sweep-response" not in owner_page.text
    assert "浏览器临时断线" not in peer_page.text

    proxied = client.post(
        proxy_action,
        data={
            "operator_id": KEEPER_ID,
            "target_actor_id": TARGET_IDS[1],
            "response_mode": "do_not_dive",
            "expected_state_version": str(declared.state_version),
            "absence_and_proxy_confirmed": "true",
            "action_text": "不应被读取",
            "skill_name": "不应被读取",
            "clue_id": "不应被读取",
        },
    )
    assert proxied.status_code == 200, proxied.text
    assert "缺席防御代管授权" in proxied.text

    owner_after = client.get(
        f"/app/sessions/{session_id}/investigator/{TARGET_IDS[1]}"
    )
    peer_after = client.get(
        f"/app/sessions/{session_id}/investigator/{TARGET_IDS[0]}"
    )
    assert "Keeper 已记录你的缺席防御代管回应" in owner_after.text
    assert "不卧倒" in owner_after.text
    assert "Keeper 已记录你的缺席防御代管回应" not in peer_after.text
    assert "调查员2 · 已由 Keeper 缺席防御代管回应" not in peer_after.text
