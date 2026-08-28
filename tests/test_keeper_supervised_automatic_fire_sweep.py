from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

import coc_runner.application.session_service as session_service_module
from coc_runner.domain.automatic_fire import (
    FirearmFiringMode,
    automatic_fire_transition_rounds,
    build_automatic_fire_sweep_plan,
    parse_firearm_rate_profile,
)
from coc_runner.domain.models import (
    AdvanceCombatTurnRequest,
    AutomaticFireSweepTargetAllocation,
    InvestigatorNpcAutomaticFireSweepRequest,
    KeeperCombatSweepTransitionRequest,
    KeeperNpcStateRequest,
    StartCombatContextRequest,
)
from tests.helpers import make_participant, make_scenario
from tests.test_keeper_supervised_automatic_fire import (
    _automatic_investigator_weapon,
    _use_investigator_rolls,
)
from tests.test_keeper_supervised_firearm_combat import _get_snapshot
from tests.test_session_import import KEEPER_ID


TARGET_A = "npc.sweep-a"
TARGET_B = "npc.sweep-b"
WEAPON_ID = "weapon.test-32-revolver"


def _sweep_scenario() -> dict:
    def npc(npc_id: str, name: str, *, armor_value: int) -> dict:
        return {
            "npc_id": npc_id,
            "name": name,
            "role": "自动射击测试目标",
            "initial_attitude": "hostile",
            "keeper_notes": [f"KEEPER-ONLY-{npc_id}"],
            "combat_profile": {
                "strength": 60,
                "constitution": 70,
                "size": 70,
                "dexterity": 40,
                "fighting_brawl": 45,
                "dodge": 20,
                "attack_label": "短棍",
                "damage_expression": "1d4+db",
                "armor_value": armor_value,
            },
        }

    return make_scenario(
        start_scene_id="scene.sweep-test",
        scenes=[
            {
                "scene_id": "scene.sweep-test",
                "title": "仓库射界",
                "summary": "Keeper 正在确认多个目标的相对位置。",
                "phase": "confrontation",
                "revealed": True,
            }
        ],
        npcs=[
            npc(TARGET_A, "左侧守卫", armor_value=0),
            npc(TARGET_B, "右侧守卫", armor_value=2),
        ],
    )


def _start_sweep_session(client: TestClient) -> tuple[str, int]:
    participant = make_participant("investigator-1", "扫射测试员")
    weapon = _automatic_investigator_weapon()
    participant["character"]["skills"]["射击（冲锋枪）"] = 40
    participant["character"]["weapons"] = [weapon]
    started = client.post(
        "/sessions/start",
        json={
            "keeper_name": "扫射测试 Keeper",
            "keeper_id": KEEPER_ID,
            "scenario": _sweep_scenario(),
            "participants": [participant],
        },
    )
    assert started.status_code == 201, started.text
    session_id = started.json()["session_id"]
    activated = client.post(
        f"/playtest/sessions/{session_id}/keeper/lifecycle",
        data={"operator_id": KEEPER_ID, "target_status": "active"},
    )
    assert activated.status_code == 200, activated.text

    service = client.app.state.session_service
    state_version = _get_snapshot(client, session_id)["state_version"]
    for npc_id in (TARGET_A, TARGET_B):
        revealed = service.update_keeper_npc_state(
            session_id,
            npc_id,
            KeeperNpcStateRequest(
                operator_id=KEEPER_ID,
                expected_state_version=state_version,
                stance="敌对",
                known_to_investigators=True,
                present_in_current_scene=True,
                public_note="守卫位于 Keeper 已确认的位置。",
                update_confirmed=True,
            ),
        )
        state_version = revealed.state_version
    combat = service.start_combat_context(
        session_id,
        StartCombatContextRequest(
            operator_id=KEEPER_ID,
            starting_actor_id="investigator-1",
            npc_actor_ids=[TARGET_A, TARGET_B],
            participant_npc_distance_feet={
                "investigator-1": {TARGET_A: 30, TARGET_B: 600}
            },
            expected_state_version=state_version,
        ),
    )
    return session_id, combat.state_version


def _set_target_separation(
    client: TestClient,
    session_id: str,
    *,
    state_version: int,
    distance_feet: int = 9,
) -> int:
    response = client.app.state.session_service.set_keeper_combat_sweep_transition(
        session_id,
        KeeperCombatSweepTransitionRequest(
            operator_id=KEEPER_ID,
            shooter_actor_id="investigator-1",
            first_target_actor_id=TARGET_A,
            second_target_actor_id=TARGET_B,
            distance_feet=distance_feet,
            expected_state_version=state_version,
            distance_confirmed=True,
            within_sweep_arc_confirmed=True,
        ),
    )
    return response.state_version


def _sweep_request(state_version: int) -> InvestigatorNpcAutomaticFireSweepRequest:
    return InvestigatorNpcAutomaticFireSweepRequest(
        actor_id="investigator-1",
        weapon_id=WEAPON_ID,
        targets=[
            AutomaticFireSweepTargetAllocation(
                target_npc_id=TARGET_A,
                rounds_to_fire=4,
            ),
            AutomaticFireSweepTargetAllocation(
                target_npc_id=TARGET_B,
                rounds_to_fire=4,
            ),
        ],
        expected_state_version=state_version,
    )


def test_sweep_plan_counts_transition_rounds_without_turning_them_into_volleys() -> None:
    assert automatic_fire_transition_rounds(0) == 0
    assert automatic_fire_transition_rounds(1) == 1
    assert automatic_fire_transition_rounds(3) == 1
    assert automatic_fire_transition_rounds(4) == 2
    plan = build_automatic_fire_sweep_plan(
        target_allocations=[("a", 4), ("b", 4), ("c", 4)],
        transition_distances_feet=[9, 30],
        skill_value=40,
        rate_profile=parse_firearm_rate_profile("1(2)or全自动"),
    )
    assert [target.target_id for target in plan.targets] == ["a", "b", "c"]
    assert [volley.volley_number for target in plan.targets for volley in target.volleys] == [
        1,
        2,
        3,
    ]
    assert [item.rounds_wasted for item in plan.transitions] == [3, 10]
    assert plan.allocated_rounds == 12
    assert plan.transition_rounds == 13
    assert plan.total_rounds == 25


def test_sweep_plan_rejects_duplicate_targets_or_missing_transition_facts() -> None:
    rate = parse_firearm_rate_profile("1(2)or全自动")
    with pytest.raises(ValueError, match="不能重复"):
        build_automatic_fire_sweep_plan(
            target_allocations=[("a", 4), ("a", 4)],
            transition_distances_feet=[9],
            skill_value=40,
            rate_profile=rate,
        )
    with pytest.raises(ValueError, match="相邻目标间距"):
        build_automatic_fire_sweep_plan(
            target_allocations=[("a", 4), ("b", 4)],
            transition_distances_feet=[],
            skill_value=40,
            rate_profile=rate,
        )


def test_sweep_request_requires_two_unique_targets() -> None:
    with pytest.raises(ValidationError):
        InvestigatorNpcAutomaticFireSweepRequest(
            actor_id="investigator-1",
            weapon_id=WEAPON_ID,
            targets=[
                AutomaticFireSweepTargetAllocation(
                    target_npc_id=TARGET_A,
                    rounds_to_fire=4,
                )
            ],
            expected_state_version=1,
        )
    with pytest.raises(ValidationError, match="不能重复"):
        InvestigatorNpcAutomaticFireSweepRequest(
            actor_id="investigator-1",
            weapon_id=WEAPON_ID,
            targets=[
                AutomaticFireSweepTargetAllocation(
                    target_npc_id=TARGET_A,
                    rounds_to_fire=4,
                ),
                AutomaticFireSweepTargetAllocation(
                    target_npc_id=TARGET_A,
                    rounds_to_fire=4,
                ),
            ],
            expected_state_version=1,
        )


def test_keeper_records_shooter_specific_sweep_transition_fact(client: TestClient) -> None:
    session_id, state_version = _start_sweep_session(client)
    response = client.app.state.session_service.set_keeper_combat_sweep_transition(
        session_id,
        KeeperCombatSweepTransitionRequest(
            operator_id=KEEPER_ID,
            shooter_actor_id="investigator-1",
            first_target_actor_id=TARGET_B,
            second_target_actor_id=TARGET_A,
            distance_feet=9,
            expected_state_version=state_version,
            distance_confirmed=True,
            within_sweep_arc_confirmed=True,
        ),
    )
    assert response.shooter_actor_id == "investigator-1"
    assert response.first_target_actor_id == TARGET_A
    assert response.second_target_actor_id == TARGET_B
    assert response.distance_feet == 9
    facts = response.combat_context.sweep_transition_facts
    assert len(facts) == 1
    assert facts[0].fact_key == ("investigator-1", TARGET_A, TARGET_B)

    snapshot = _get_snapshot(client, session_id)
    assert snapshot["combat_context"]["sweep_transition_facts"] == [
        {
            "shooter_actor_id": "investigator-1",
            "first_target_actor_id": TARGET_A,
            "second_target_actor_id": TARGET_B,
            "distance_feet": 9,
            "within_sweep_arc_confirmed": True,
        }
    ]
    assert "KEEPER-ONLY" not in response.model_dump_json()


def test_keeper_cannot_record_targets_from_opposing_sides_in_one_sweep_transition(
    client: TestClient,
) -> None:
    session_id, state_version = _start_sweep_session(client)
    before = _get_snapshot(client, session_id)
    with pytest.raises(ValueError, match="同为调查员或同为 NPC"):
        client.app.state.session_service.set_keeper_combat_sweep_transition(
            session_id,
            KeeperCombatSweepTransitionRequest(
                operator_id=KEEPER_ID,
                shooter_actor_id=TARGET_B,
                first_target_actor_id="investigator-1",
                second_target_actor_id=TARGET_A,
                distance_feet=9,
                expected_state_version=state_version,
                distance_confirmed=True,
                within_sweep_arc_confirmed=True,
            ),
        )
    assert _get_snapshot(client, session_id) == before


def test_investigator_sweep_resolves_targets_in_order_and_wastes_transition_ammo(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id, state_version = _start_sweep_session(client)
    state_version = _set_target_separation(
        client,
        session_id,
        state_version=state_version,
    )
    _use_investigator_rolls(client, 20, 20)
    monkeypatch.setattr(session_service_module, "roll_damage_expression", lambda _expr: 5)

    response = client.app.state.session_service.perform_investigator_npc_automatic_fire_sweep(
        session_id,
        _sweep_request(state_version),
    )

    assert response.allocated_rounds == 8
    assert response.transition_rounds_wasted == 3
    assert response.rounds_expended == 11
    assert response.ammo_remaining == 19
    assert [item.target_npc_id for item in response.target_results] == [
        TARGET_A,
        TARGET_B,
    ]
    assert [
        volley.volley_number
        for target in response.target_results
        for volley in target.volley_results
    ] == [1, 2]
    assert response.target_results[0].hit_count == 2
    assert response.target_results[0].final_damage == 10
    assert response.target_results[1].hit_count == 2
    assert response.target_results[1].final_damage == 6
    assert response.target_results[1].volley_results[0].penalty_dice == 1
    assert response.target_results[0].distance_feet == 30
    assert response.target_results[1].distance_feet == 600
    assert response.target_results[1].base_required_outcome.value == "hard_success"

    snapshot = _get_snapshot(client, session_id)
    event = snapshot["timeline"][-1]
    assert event["structured_payload"]["control_type"] == (
        "investigator_npc_automatic_fire_sweep"
    )
    assert event["structured_payload"]["transition_rounds_wasted"] == 3
    serialized = response.model_dump_json()
    for forbidden in (
        "KEEPER-ONLY",
        "private_notes",
        "secret_state_refs",
        "raw_provider_body",
    ):
        assert forbidden not in serialized


def test_sweep_missing_separation_or_insufficient_ammo_fails_before_roll_or_write(
    client: TestClient,
) -> None:
    session_id, state_version = _start_sweep_session(client)
    before = _get_snapshot(client, session_id)
    with pytest.raises(ValueError, match="目标间距"):
        client.app.state.session_service.perform_investigator_npc_automatic_fire_sweep(
            session_id,
            _sweep_request(state_version),
        )
    assert _get_snapshot(client, session_id) == before

    state_version = _set_target_separation(
        client,
        session_id,
        state_version=state_version,
        distance_feet=120,
    )
    before = _get_snapshot(client, session_id)
    with pytest.raises(Exception, match="弹药"):
        client.app.state.session_service.perform_investigator_npc_automatic_fire_sweep(
            session_id,
            _sweep_request(state_version),
        )
    assert _get_snapshot(client, session_id) == before


def test_sweep_transition_requires_explicit_arc_confirmation_and_survives_turn_advance(
    client: TestClient,
) -> None:
    session_id, state_version = _start_sweep_session(client)
    before = _get_snapshot(client, session_id)
    with pytest.raises(ValueError, match="60°"):
        client.app.state.session_service.set_keeper_combat_sweep_transition(
            session_id,
            KeeperCombatSweepTransitionRequest(
                operator_id=KEEPER_ID,
                shooter_actor_id="investigator-1",
                first_target_actor_id=TARGET_A,
                second_target_actor_id=TARGET_B,
                distance_feet=9,
                expected_state_version=state_version,
                distance_confirmed=True,
                within_sweep_arc_confirmed=False,
            ),
        )
    assert _get_snapshot(client, session_id) == before

    state_version = _set_target_separation(
        client,
        session_id,
        state_version=state_version,
    )
    advanced = client.app.state.session_service.advance_combat_turn(
        session_id,
        AdvanceCombatTurnRequest(
            operator_id=KEEPER_ID,
            expected_state_version=state_version,
        ),
    )
    assert len(advanced.combat_context.sweep_transition_facts) == 1
    assert advanced.combat_context.sweep_transition_facts[0].fact_key == (
        "investigator-1",
        TARGET_A,
        TARGET_B,
    )


def test_sweep_malfunction_stops_before_transition_and_later_target(
    client: TestClient,
) -> None:
    session_id, state_version = _start_sweep_session(client)
    state_version = _set_target_separation(
        client,
        session_id,
        state_version=state_version,
    )
    _use_investigator_rolls(client, 100)
    response = client.app.state.session_service.perform_investigator_npc_automatic_fire_sweep(
        session_id,
        _sweep_request(state_version),
    )
    assert response.malfunctioned is True
    assert response.planned_transition_rounds == 3
    assert response.transition_rounds_wasted == 0
    assert response.rounds_expended == 4
    assert response.ammo_remaining == 26
    assert response.target_results[0].rounds_fired == 4
    assert response.target_results[1].rounds_fired == 0
    assert response.target_results[1].skipped_reason == (
        "武器在前一目标处故障，未继续扫射。"
    )


def test_sweep_web_workflow_uses_keeper_distance_and_ignores_forged_waste(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id, state_version = _start_sweep_session(client)
    keeper = client.get(f"/app/sessions/{session_id}/keeper")
    assert keeper.status_code == 200
    assert "目标间距 / 扫射转移耗弹" in keeper.text
    assert "/keeper/combat/sweep-transition" in keeper.text

    updated = client.post(
        f"/app/sessions/{session_id}/keeper/combat/sweep-transition",
        data={
            "operator_id": KEEPER_ID,
            "shooter_actor_id": "investigator-1",
            "first_target_actor_id": TARGET_A,
            "second_target_actor_id": TARGET_B,
            "distance_feet": "9",
            "expected_state_version": str(state_version),
            "distance_confirmed": "true",
            "within_sweep_arc_confirmed": "true",
        },
    )
    assert updated.status_code == 200, updated.text
    state_version += 1
    player = client.get(f"/app/sessions/{session_id}/investigator/investigator-1")
    assert player.status_code == 200
    assert "多目标全自动扫射" in player.text
    assert "/npc-automatic-fire-sweep" in player.text
    assert "转移枪口会按 Keeper 已确认的目标间距耗弹" in player.text

    _use_investigator_rolls(client, 20, 20)
    monkeypatch.setattr(session_service_module, "roll_damage_expression", lambda _expr: 5)
    resolved = client.post(
        f"/app/sessions/{session_id}/investigator/investigator-1/npc-automatic-fire-sweep",
        data={
            "expected_state_version": str(state_version),
            "weapon_id": WEAPON_ID,
            "target_npc_id_1": TARGET_A,
            "rounds_to_fire_1": "4",
            "target_npc_id_2": TARGET_B,
            "rounds_to_fire_2": "4",
            "transition_rounds_wasted": "0",
            "skill_value": "100",
        },
    )
    assert resolved.status_code == 200, resolved.text
    assert "转移枪口浪费 3 发" in resolved.text
    snapshot = _get_snapshot(client, session_id)
    weapon_state = snapshot["character_states"]["investigator-1"]["weapon_states"]
    assert weapon_state[WEAPON_ID]["loaded_ammo"] == 19
