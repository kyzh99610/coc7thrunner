from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

import coc_runner.application.session_service as session_service_module
from coc_runner.domain.automatic_fire import FirearmFiringMode
from coc_runner.domain.combat import FirearmDefenseChoice
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    InvestigatorNpcAutomaticFireSweepResponseRequest,
    KeeperCombatSweepTransitionRequest,
    KeeperNpcAutomaticFireSweepDeclarationRequest,
    KeeperNpcAutomaticFireSweepTargetAllocation,
    KeeperNpcStateRequest,
    StartCombatContextRequest,
    ViewerRole,
)
from tests.helpers import make_participant
from tests.test_keeper_supervised_automatic_fire import _automatic_npc_firearm
from tests.test_keeper_supervised_npc_firearm_combat import (
    NPC_ID,
    _scenario,
    _use_rolls,
)
from tests.test_session_import import KEEPER_ID, _get_snapshot


TARGET_IDS = ("investigator-1", "investigator-2", "investigator-3")
FOUR_TARGET_IDS = (*TARGET_IDS, "investigator-4")


def _start_sweep_session(
    client: TestClient,
    *,
    malfunction_threshold: int = 96,
    with_transitions: bool = True,
    target_ids: tuple[str, ...] = TARGET_IDS,
    transition_distance_feet: int = 9,
) -> tuple[str, int]:
    firearm = {
        **_automatic_npc_firearm(),
        "malfunction_threshold": malfunction_threshold,
    }
    started = client.post(
        "/sessions/start",
        json={
            "keeper_name": "NPC 扫射测试主持人",
            "keeper_id": KEEPER_ID,
            "scenario": _scenario(firearm_profile=firearm),
            "participants": [
                make_participant(actor_id, f"调查员{index}")
                for index, actor_id in enumerate(target_ids, start=1)
            ],
        },
    )
    assert started.status_code == 201, started.text
    session_id = started.json()["session_id"]
    activated = client.post(
        f"/app/sessions/{session_id}/keeper/lifecycle",
        data={"operator_id": KEEPER_ID, "target_status": "active"},
    )
    assert activated.status_code == 200, activated.text
    service = client.app.state.session_service
    version = _get_snapshot(client, session_id)["state_version"]
    revealed = service.update_keeper_npc_state(
        session_id,
        NPC_ID,
        KeeperNpcStateRequest(
            operator_id=KEEPER_ID,
            expected_state_version=version,
            stance="举起冲锋枪封锁通道",
            known_to_investigators=True,
            present_in_current_scene=True,
            public_note="枪口正在三名调查员之间移动。",
            update_confirmed=True,
        ),
    )
    combat = service.start_combat_context(
        session_id,
        StartCombatContextRequest(
            operator_id=KEEPER_ID,
            starting_actor_id=NPC_ID,
            npc_actor_ids=[NPC_ID],
            participant_npc_distance_feet={
                actor_id: {NPC_ID: 40} for actor_id in target_ids
            },
            expected_state_version=revealed.state_version,
        ),
    )
    version = combat.state_version
    if with_transitions:
        for first_target_id, second_target_id in zip(target_ids, target_ids[1:]):
            transition = service.set_keeper_combat_sweep_transition(
                session_id,
                KeeperCombatSweepTransitionRequest(
                    operator_id=KEEPER_ID,
                    shooter_actor_id=NPC_ID,
                    first_target_actor_id=first_target_id,
                    second_target_actor_id=second_target_id,
                    distance_feet=transition_distance_feet,
                    expected_state_version=version,
                    distance_confirmed=True,
                    within_sweep_arc_confirmed=True,
                ),
            )
            version = transition.state_version
    return session_id, version


def test_players_cannot_see_whom_an_npc_could_sweep(client: TestClient) -> None:
    session_id, _version = _start_sweep_session(client)
    service = client.app.state.session_service
    keeper = service.get_session_view(session_id, viewer_id=None, viewer_role=ViewerRole.KEEPER)
    assert len(keeper.combat_context.sweep_transition_facts) == 2
    for actor_id in TARGET_IDS:
        player = service.get_session_view(session_id, viewer_id=actor_id, viewer_role=ViewerRole.INVESTIGATOR)
        assert player.combat_context.sweep_transition_facts == []
        assert "一起扫射" not in player.model_dump_json()
        assert "一起扫射" not in client.get(f"/app/sessions/{session_id}/investigator/{actor_id}").text
    assert "一起扫射" in keeper.model_dump_json()


def _declaration_request(
    state_version: int,
    *,
    rounds: tuple[int, ...] = (4, 4, 4),
    target_ids: tuple[str, ...] = TARGET_IDS,
) -> KeeperNpcAutomaticFireSweepDeclarationRequest:
    return KeeperNpcAutomaticFireSweepDeclarationRequest(
        operator_id=KEEPER_ID,
        npc_id=NPC_ID,
        targets=[
            KeeperNpcAutomaticFireSweepTargetAllocation(
                target_actor_id=actor_id,
                rounds_to_fire=rounds_to_fire,
            )
            for actor_id, rounds_to_fire in zip(target_ids, rounds)
        ],
        expected_state_version=state_version,
        declaration_confirmed=True,
    )


def _respond(
    client: TestClient,
    session_id: str,
    *,
    actor_id: str,
    response_mode: FirearmDefenseChoice,
    state_version: int,
):
    return client.app.state.session_service.resolve_investigator_npc_automatic_fire_sweep_response(
        session_id,
        InvestigatorNpcAutomaticFireSweepResponseRequest(
            actor_id=actor_id,
            response_mode=response_mode,
            expected_state_version=state_version,
        ),
    )


def test_sweep_declaration_requires_unique_two_to_four_targets() -> None:
    with pytest.raises(ValidationError, match="at least 2 items"):
        KeeperNpcAutomaticFireSweepDeclarationRequest(
            operator_id=KEEPER_ID,
            npc_id=NPC_ID,
            targets=[
                KeeperNpcAutomaticFireSweepTargetAllocation(
                    target_actor_id=TARGET_IDS[0],
                    rounds_to_fire=4,
                )
            ],
            expected_state_version=1,
            declaration_confirmed=True,
        )
    with pytest.raises(ValidationError, match="不能重复"):
        KeeperNpcAutomaticFireSweepDeclarationRequest(
            operator_id=KEEPER_ID,
            npc_id=NPC_ID,
            targets=[
                KeeperNpcAutomaticFireSweepTargetAllocation(
                    target_actor_id=TARGET_IDS[0],
                    rounds_to_fire=4,
                ),
                KeeperNpcAutomaticFireSweepTargetAllocation(
                    target_actor_id=TARGET_IDS[0],
                    rounds_to_fire=4,
                ),
            ],
            expected_state_version=1,
            declaration_confirmed=True,
        )


def test_two_and_four_target_sweep_boundaries_resolve_without_early_attack(
    client: TestClient,
) -> None:
    two_session_id, two_version = _start_sweep_session(
        client,
        target_ids=TARGET_IDS[:2],
    )
    two_declared = client.app.state.session_service.declare_keeper_npc_automatic_fire_sweep(
        two_session_id,
        _declaration_request(
            two_version,
            target_ids=TARGET_IDS[:2],
            rounds=(3, 3),
        ),
    )
    assert len(two_declared.pending_attack.sweep_targets) == 2

    session_id, version = _start_sweep_session(
        client,
        target_ids=FOUR_TARGET_IDS,
        transition_distance_feet=3,
    )
    service = client.app.state.session_service
    declared = service.declare_keeper_npc_automatic_fire_sweep(
        session_id,
        _declaration_request(
            version,
            target_ids=FOUR_TARGET_IDS,
            rounds=(3, 3, 3, 3),
        ),
    )
    assert len(declared.pending_attack.sweep_targets) == 4
    assert declared.pending_attack.automatic_rounds == 12
    _use_rolls(client, 80, 80, 80, 80)

    current_version = declared.state_version
    for actor_id in (
        FOUR_TARGET_IDS[1],
        FOUR_TARGET_IDS[0],
        FOUR_TARGET_IDS[3],
    ):
        response = _respond(
            client,
            session_id,
            actor_id=actor_id,
            response_mode=FirearmDefenseChoice.DO_NOT_DIVE,
            state_version=current_version,
        )
        assert response.resolution_completed is False
        current_version = response.state_version
        snapshot = _get_snapshot(client, session_id)
        assert snapshot["canonical_state"]["npc_runtime"][NPC_ID][
            "firearm_loaded_ammo"
        ] == 20
        assert snapshot["combat_context"]["current_turn_action_recorded"] is False

    resolved = _respond(
        client,
        session_id,
        actor_id=FOUR_TARGET_IDS[2],
        response_mode=FirearmDefenseChoice.DO_NOT_DIVE,
        state_version=current_version,
    )
    assert resolved.resolution_completed is True
    assert len(resolved.target_results) == 4
    assert resolved.transition_rounds_wasted == 3
    assert resolved.rounds_expended == 15
    assert [
        volley.volley_number
        for target in resolved.target_results
        for volley in target.volley_results
    ] == [1, 2, 3, 4]


def test_keeper_sweep_declaration_records_plan_without_dice_ammo_or_damage(
    client: TestClient,
) -> None:
    session_id, version = _start_sweep_session(client)
    before = _get_snapshot(client, session_id)

    declared = client.app.state.session_service.declare_keeper_npc_automatic_fire_sweep(
        session_id,
        _declaration_request(version),
    )

    assert declared.pending_attack.firing_mode == FirearmFiringMode.FULL_AUTO
    assert declared.pending_attack.automatic_rounds == 12
    assert [
        (target.target_actor_id, target.rounds_allocated)
        for target in declared.pending_attack.sweep_targets
    ] == [
        ("investigator-1", 4),
        ("investigator-2", 4),
        ("investigator-3", 4),
    ]
    assert [
        target.transition_rounds_before
        for target in declared.pending_attack.sweep_targets
    ] == [0, 3, 3]
    after = _get_snapshot(client, session_id)
    assert (
        after["canonical_state"]["npc_runtime"][NPC_ID]["firearm_loaded_ammo"]
        == before["canonical_state"]["npc_runtime"][NPC_ID][
            "firearm_loaded_ammo"
        ]
        == 20
    )
    assert after["character_states"] == before["character_states"]
    assert after["combat_context"]["current_turn_action_recorded"] is False
    payload = after["timeline"][-1]["structured_payload"]
    assert payload["planned_transition_rounds"] == 6
    assert "skill_value" not in str(payload)
    assert "firearm_loaded_ammo" not in str(payload)


def test_three_targets_respond_independently_then_resolve_atomically(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id, version = _start_sweep_session(client)
    service = client.app.state.session_service
    declared = service.declare_keeper_npc_automatic_fire_sweep(
        session_id,
        _declaration_request(version),
    )
    before_responses = _get_snapshot(client, session_id)
    calls = _use_rolls(client, 20, 80, 30, 30, 30)
    monkeypatch.setattr(
        session_service_module,
        "roll_damage_expression",
        lambda _expression: 1,
    )

    first = _respond(
        client,
        session_id,
        actor_id="investigator-1",
        response_mode=FirearmDefenseChoice.DIVE_FOR_COVER,
        state_version=declared.state_version,
    )
    assert first.resolution_completed is False
    assert first.remaining_response_count == 2
    assert first.dive_for_cover_succeeded is True
    after_first = _get_snapshot(client, session_id)
    assert {
        actor_id: state["current_hit_points"]
        for actor_id, state in after_first["character_states"].items()
    } == {
        actor_id: state["current_hit_points"]
        for actor_id, state in before_responses["character_states"].items()
    }
    assert after_first["canonical_state"]["npc_runtime"][NPC_ID][
        "firearm_loaded_ammo"
    ] == 20
    assert after_first["combat_context"]["current_turn_action_recorded"] is False
    assert after_first["combat_context"]["forfeited_action_counts"] == {
        "investigator-1": 1
    }
    assert after_first["timeline"][-1]["visibility_scope"] == "investigator_private"
    assert after_first["timeline"][-1]["visible_to"] == ["investigator-1"]

    second = _respond(
        client,
        session_id,
        actor_id="investigator-2",
        response_mode=FirearmDefenseChoice.DIVE_FOR_COVER,
        state_version=first.state_version,
    )
    assert second.resolution_completed is False
    assert second.remaining_response_count == 1
    assert second.dive_for_cover_succeeded is False
    after_second = _get_snapshot(client, session_id)
    assert {
        actor_id: state["current_hit_points"]
        for actor_id, state in after_second["character_states"].items()
    } == {
        actor_id: state["current_hit_points"]
        for actor_id, state in before_responses["character_states"].items()
    }
    assert after_second["canonical_state"]["npc_runtime"][NPC_ID][
        "firearm_loaded_ammo"
    ] == 20

    resolved = _respond(
        client,
        session_id,
        actor_id="investigator-3",
        response_mode=FirearmDefenseChoice.DO_NOT_DIVE,
        state_version=second.state_version,
    )

    assert resolved.resolution_completed is True
    assert resolved.remaining_response_count == 0
    assert resolved.allocated_rounds == 12
    assert resolved.planned_transition_rounds == 6
    assert resolved.transition_rounds_wasted == 6
    assert resolved.rounds_expended == 18
    assert [
        volley.volley_number
        for target in resolved.target_results
        for volley in target.volley_results
    ] == [1, 2, 3]
    assert [
        volley.penalty_dice
        for target in resolved.target_results
        for volley in target.volley_results
    ] == [1, 1, 2]
    assert [call["penalty_dice"] for call in calls] == [0, 0, 1, 1, 2]
    assert [target.hit_count for target in resolved.target_results] == [2, 2, 2]
    after = _get_snapshot(client, session_id)
    assert after["combat_context"].get("pending_npc_attack") is None
    assert after["combat_context"]["current_turn_action_recorded"] is True
    assert after["combat_context"]["forfeited_action_counts"] == {
        "investigator-1": 1,
        "investigator-2": 1,
    }
    assert after["canonical_state"]["npc_runtime"][NPC_ID][
        "firearm_loaded_ammo"
    ] == 2
    public_event = after["timeline"][-1]
    assert public_event["visibility_scope"] == "public"
    assert "current_hit_points" not in str(public_event)
    assert "firearm_loaded_ammo" not in str(public_event)


def test_pending_sweep_response_details_are_scoped_to_target_and_keeper(
    client: TestClient,
) -> None:
    session_id, version = _start_sweep_session(client)
    service = client.app.state.session_service
    declared = service.declare_keeper_npc_automatic_fire_sweep(
        session_id,
        _declaration_request(version),
    )
    _use_rolls(client, 20)
    first = _respond(
        client,
        session_id,
        actor_id="investigator-1",
        response_mode=FirearmDefenseChoice.DIVE_FOR_COVER,
        state_version=declared.state_version,
    )

    owner_view = service.get_session_view(
        session_id,
        viewer_id="investigator-1",
        viewer_role=ViewerRole.INVESTIGATOR,
    )
    peer_view = service.get_session_view(
        session_id,
        viewer_id="investigator-2",
        viewer_role=ViewerRole.INVESTIGATOR,
    )
    keeper_view = service.get_session_view(
        session_id,
        viewer_id=KEEPER_ID,
        viewer_role=ViewerRole.KEEPER,
    )

    assert owner_view.combat_context is not None
    assert peer_view.combat_context is not None
    assert keeper_view.combat_context is not None
    owner_pending = owner_view.combat_context.pending_npc_attack
    peer_pending = peer_view.combat_context.pending_npc_attack
    keeper_pending = keeper_view.combat_context.pending_npc_attack
    assert owner_pending is not None
    assert peer_pending is not None
    assert keeper_pending is not None
    owner_targets = owner_pending.sweep_targets
    peer_targets = peer_pending.sweep_targets
    keeper_targets = keeper_pending.sweep_targets
    assert owner_targets[0].response_mode == FirearmDefenseChoice.DIVE_FOR_COVER
    assert owner_targets[0].dodge_roll is not None
    assert owner_targets[1].response_mode is None
    assert peer_targets[0].response_mode is None
    assert peer_targets[0].dodge_roll is None
    assert peer_targets[0].responded_at is None
    assert keeper_targets[0].response_mode == FirearmDefenseChoice.DIVE_FOR_COVER
    assert keeper_targets[0].dodge_roll is not None
    assert first.resolution_completed is False


def test_keeper_web_declares_sweep_from_server_derived_combat_facts(
    client: TestClient,
) -> None:
    session_id, version = _start_sweep_session(client)
    keeper_page = client.get(f"/app/sessions/{session_id}/keeper")

    assert keeper_page.status_code == 200
    assert "扫射几个人" in keeper_page.text
    assert 'name="target_actor_id_1"' in keeper_page.text
    assert 'name="target_actor_id_3"' in keeper_page.text
    assert 'name="target_actor_id_4"' not in keeper_page.text
    assert 'name="rounds_to_fire_3" min="3" max="20"' in keeper_page.text
    assert 'name="skill_value"' not in keeper_page.text
    declared = client.post(
        f"/app/sessions/{session_id}/keeper/combat/npc-automatic-fire-sweep/declare",
        data={
            "operator_id": KEEPER_ID,
            "npc_id": NPC_ID,
            "target_actor_id_1": TARGET_IDS[0],
            "rounds_to_fire_1": "4",
            "target_actor_id_2": TARGET_IDS[1],
            "rounds_to_fire_2": "4",
            "target_actor_id_3": TARGET_IDS[2],
            "rounds_to_fire_3": "4",
            "target_actor_id_4": "",
            "rounds_to_fire_4": "500",
            "expected_state_version": str(version),
            "declaration_confirmed": "true",
            "skill_value": "99",
            "firearm_loaded_ammo": "500",
            "transition_rounds_before": "0",
            "distance_feet": "1",
        },
    )

    assert declared.status_code == 200, declared.text
    snapshot = _get_snapshot(client, session_id)
    pending = snapshot["combat_context"]["pending_npc_attack"]
    assert pending["automatic_rounds"] == 12
    assert [
        target["transition_rounds_before"]
        for target in pending["sweep_targets"]
    ] == [0, 3, 3]
    assert snapshot["canonical_state"]["npc_runtime"][NPC_ID][
        "firearm_loaded_ammo"
    ] == 20
    assert "99" not in str(snapshot["timeline"][-1]["structured_payload"])


def test_investigator_web_responses_remain_private_until_atomic_resolution(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id, version = _start_sweep_session(client)
    service = client.app.state.session_service
    declared = service.declare_keeper_npc_automatic_fire_sweep(
        session_id,
        _declaration_request(version),
    )
    _use_rolls(client, 20, 80, 30, 30, 30)
    monkeypatch.setattr(
        session_service_module,
        "roll_damage_expression",
        lambda _expression: 1,
    )

    for actor_id in TARGET_IDS:
        page = client.get(f"/app/sessions/{session_id}/investigator/{actor_id}")
        assert page.status_code == 200
        assert "/npc-automatic-fire-sweep-response" in page.text
        assert 'name="skill_value"' not in page.text
        assert 'name="firearm_loaded_ammo"' not in page.text

    first = client.post(
        f"/app/sessions/{session_id}/investigator/{TARGET_IDS[0]}/npc-automatic-fire-sweep-response",
        data={
            "response_mode": "dive_for_cover",
            "expected_state_version": str(declared.state_version),
            "skill_value": "99",
            "firearm_loaded_ammo": "500",
            "transition_rounds_before": "0",
        },
    )
    assert first.status_code == 200, first.text

    first_waiting_page = client.get(
        f"/app/sessions/{session_id}/investigator/{TARGET_IDS[0]}"
    )
    peer_page = client.get(
        f"/app/sessions/{session_id}/investigator/{TARGET_IDS[1]}"
    )
    assert "/npc-automatic-fire-sweep-response" not in first_waiting_page.text
    assert "/npc-automatic-fire-sweep-response" in peer_page.text
    assert "掩护检定成功" not in peer_page.text
    assert "调查员1 · 已经回应" not in peer_page.text
    assert "调查员1：卧倒寻找掩护" not in peer_page.text
    after_first = _get_snapshot(client, session_id)
    assert after_first["canonical_state"]["npc_runtime"][NPC_ID][
        "firearm_loaded_ammo"
    ] == 20

    second = client.post(
        f"/app/sessions/{session_id}/investigator/{TARGET_IDS[1]}/npc-automatic-fire-sweep-response",
        data={
            "response_mode": "dive_for_cover",
            "expected_state_version": str(after_first["state_version"]),
        },
    )
    assert second.status_code == 200, second.text
    before_final = _get_snapshot(client, session_id)
    final = client.post(
        f"/app/sessions/{session_id}/investigator/{TARGET_IDS[2]}/npc-automatic-fire-sweep-response",
        data={
            "response_mode": "do_not_dive",
            "expected_state_version": str(before_final["state_version"]),
        },
    )

    assert final.status_code == 200, final.text
    assert "第 3 阵" in final.text
    assert "firearm_loaded_ammo" not in final.text
    assert "current_hit_points" not in final.text


def test_duplicate_untargeted_and_stale_responses_fail_without_mutation(
    client: TestClient,
) -> None:
    session_id, version = _start_sweep_session(client)
    service = client.app.state.session_service
    declared = service.declare_keeper_npc_automatic_fire_sweep(
        session_id,
        _declaration_request(version),
    )
    first = _respond(
        client,
        session_id,
        actor_id="investigator-1",
        response_mode=FirearmDefenseChoice.DO_NOT_DIVE,
        state_version=declared.state_version,
    )
    before = _get_snapshot(client, session_id)

    with pytest.raises(ConflictError, match="已经回应"):
        _respond(
            client,
            session_id,
            actor_id="investigator-1",
            response_mode=FirearmDefenseChoice.DO_NOT_DIVE,
            state_version=first.state_version,
        )
    with pytest.raises(ConflictError, match="桌面刚刚变了"):
        _respond(
            client,
            session_id,
            actor_id="investigator-2",
            response_mode=FirearmDefenseChoice.DO_NOT_DIVE,
            state_version=declared.state_version,
        )
    with pytest.raises(PermissionError, match="扫射没有打向你"):
        _respond(
            client,
            session_id,
            actor_id="not-a-target",
            response_mode=FirearmDefenseChoice.DO_NOT_DIVE,
            state_version=first.state_version,
        )
    assert _get_snapshot(client, session_id) == before


def test_declaration_rejects_missing_transition_or_insufficient_total_ammo(
    client: TestClient,
) -> None:
    session_id, version = _start_sweep_session(client, with_transitions=False)
    service = client.app.state.session_service
    before = _get_snapshot(client, session_id)
    with pytest.raises(ValueError, match="60°"):
        service.declare_keeper_npc_automatic_fire_sweep(
            session_id,
            _declaration_request(version),
        )
    assert _get_snapshot(client, session_id) == before

    session_id, version = _start_sweep_session(client)
    before = _get_snapshot(client, session_id)
    with pytest.raises(ConflictError, match="弹仓里的子弹不够。"):
        service.declare_keeper_npc_automatic_fire_sweep(
            session_id,
            _declaration_request(version, rounds=(7, 7, 3)),
        )
    assert _get_snapshot(client, session_id) == before


def test_malfunction_stops_before_transition_and_later_targets(
    client: TestClient,
) -> None:
    session_id, version = _start_sweep_session(client, malfunction_threshold=96)
    service = client.app.state.session_service
    declared = service.declare_keeper_npc_automatic_fire_sweep(
        session_id,
        _declaration_request(version),
    )
    _use_rolls(client, 96)
    first = _respond(
        client,
        session_id,
        actor_id="investigator-1",
        response_mode=FirearmDefenseChoice.DO_NOT_DIVE,
        state_version=declared.state_version,
    )
    second = _respond(
        client,
        session_id,
        actor_id="investigator-2",
        response_mode=FirearmDefenseChoice.DO_NOT_DIVE,
        state_version=first.state_version,
    )
    resolved = _respond(
        client,
        session_id,
        actor_id="investigator-3",
        response_mode=FirearmDefenseChoice.DO_NOT_DIVE,
        state_version=second.state_version,
    )

    assert resolved.malfunctioned is True
    assert resolved.transition_rounds_wasted == 0
    assert resolved.rounds_expended == 4
    assert [target.rounds_fired for target in resolved.target_results] == [4, 0, 0]
    assert resolved.target_results[1].skipped_reason is not None
    assert resolved.target_results[2].skipped_reason is not None
    snapshot = _get_snapshot(client, session_id)
    runtime = snapshot["canonical_state"]["npc_runtime"][NPC_ID]
    assert runtime["firearm_loaded_ammo"] == 16
    assert runtime["firearm_malfunctioned"] is True
