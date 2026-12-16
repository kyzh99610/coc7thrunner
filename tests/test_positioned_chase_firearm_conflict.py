from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

import coc_runner.application.session_service as session_service_module
from coc_runner.application.dice_execution import LocalDiceExecutionBackend
from coc_runner.domain.chase import (
    COC7_CHASE_RANGED_RULE_REFERENCE,
    COC7_CHASE_RANGED_SHEET_REFERENCE,
    ChaseActionType,
    ChaseFirearmMode,
    ChaseOutcomeCandidate,
    ChaseRulesProfile,
    ChaseStatus,
)
from coc_runner.domain.combat import (
    FirearmRangeBand,
    resolve_firearm_dice_modifiers,
)
from coc_runner.domain.dice import D100Roll, evaluate_d100_roll
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    InvestigatorChaseActionRequest,
    InvestigatorChaseNpcFirearmAttackRequest,
    InvestigatorChaseNpcMeleeAttackRequest,
    KeeperChaseDecision,
    KeeperChaseDecisionRequest,
    KeeperChaseNpcFirearmResolutionRequest,
    StartChaseRequest,
)
from tests.helpers import make_participant, make_scenario
from tests.test_session_import import KEEPER_ID, _get_snapshot


NPC_ID = "npc.chase-firearm-quarry"
WEAPON_ID = "weapon.chase-revolver"
NPC_SECRET = "KEEPER_ONLY_CHASE_FIREARM_TRUTH"


def _use_rolls(client: TestClient, totals: Iterator[int]) -> None:
    def roller(
        target: int,
        *,
        seed: int | None = None,
        bonus_dice: int = 0,
        penalty_dice: int = 0,
    ) -> D100Roll:
        total = next(totals)
        selected_tens, unit_die = divmod(total if total < 100 else 0, 10)
        return D100Roll(
            seed=seed,
            unit_die=unit_die,
            tens_dice=[selected_tens],
            selected_tens=selected_tens,
            total=total,
            target=target,
            bonus_dice=bonus_dice,
            penalty_dice=penalty_dice,
            outcome=evaluate_d100_roll(total, target),
        )

    client.app.state.session_service.dice_execution_backend = LocalDiceExecutionBackend(
        roller=roller
    )


def _weapon() -> dict[str, object]:
    return {
        "weapon_id": WEAPON_ID,
        "name": ".32 左轮手枪",
        "skill_name": "射击（手枪）",
        "card_skill_value": 70,
        "damage_expression": "1d6",
        "base_range_yards": 15,
        "impaling": True,
        "attacks_per_round": "1(3)",
        "magazine_capacity": 6,
        "malfunction_threshold": 100,
        "starting_reserve_ammo": 12,
        "source_anchor": "COC七版规则空白卡.xlsx 人物卡!B51:AM52",
    }


def _start_active_session(client: TestClient) -> tuple[str, int]:
    first = make_participant("investigator-1", "林舟")
    first["character"]["attributes"].update(
        {
            "strength": 70,
            "dexterity": 75,
            "size": 55,
            "constitution": 70,
        }
    )
    first["character"]["skills"].update(
        {"跳跃": 70, "射击（手枪）": 70, "格斗（斗殴）": 65}
    )
    first["character"]["weapons"] = [_weapon()]
    second = make_participant("investigator-2", "周岚")
    second["character"]["attributes"].update(
        {
            "strength": 50,
            "dexterity": 60,
            "size": 55,
            "constitution": 65,
        }
    )
    second["character"]["skills"].update({"跳跃": 55})
    response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "追逐 Keeper",
            "keeper_id": KEEPER_ID,
            "scenario": make_scenario(
                npcs=[
                    {
                        "npc_id": NPC_ID,
                        "name": "携箱逃客",
                        "role": "正在逃离的嫌疑人",
                        "keeper_notes": [NPC_SECRET],
                        "combat_profile": {
                            "strength": 50,
                            "constitution": 55,
                            "size": 50,
                            "dexterity": 50,
                            "fighting_brawl": 45,
                            "dodge": 25,
                            "armor_value": 0,
                            "attack_label": "肘击",
                            "damage_expression": "1d3",
                        },
                    }
                ]
            ),
            "participants": [first, second],
        },
    )
    assert response.status_code == 201, response.text
    session_id = response.json()["session_id"]
    activate = client.post(
        f"/playtest/sessions/{session_id}/keeper/lifecycle",
        data={"operator_id": KEEPER_ID, "target_status": "active"},
    )
    assert activate.status_code == 200, activate.text
    return session_id, _get_snapshot(client, session_id)["state_version"]


def _prepare_active_chase(
    client: TestClient,
    *,
    starting_lead: int = 3,
) -> tuple[str, int]:
    session_id, version = _start_active_session(client)
    service = client.app.state.session_service
    started = service.start_chase_context(
        session_id,
        StartChaseRequest(
            operator_id=KEEPER_ID,
            quarry_id=NPC_ID,
            quarry_movement_rate=8,
            quarry_dexterity=50,
            pursuer_actor_ids=["investigator-1", "investigator-2"],
            starting_lead=starting_lead,
            escape_threshold=8,
            obstacle_label="翻越积水木箱",
            rules_profile=ChaseRulesProfile.POSITIONED_COC7,
            max_rounds=4,
            expected_state_version=version,
        ),
    )
    _use_rolls(client, iter([30, 30]))
    first_speed = service.perform_investigator_chase_action(
        session_id,
        InvestigatorChaseActionRequest(
            actor_id="investigator-1",
            action_type=ChaseActionType.SPEED_CHECK,
            expected_state_version=started.state_version,
        ),
    )
    prepared = service.perform_investigator_chase_action(
        session_id,
        InvestigatorChaseActionRequest(
            actor_id="investigator-2",
            action_type=ChaseActionType.SPEED_CHECK,
            expected_state_version=first_speed.state_version,
        ),
    )
    assert prepared.chase_context.status == ChaseStatus.ACTIVE
    assert prepared.chase_context.current_turn_actor_id == "investigator-1"
    pursuer = next(
        item
        for item in prepared.chase_context.pursuers
        if item.actor_id == "investigator-1"
    )
    assert pursuer.movement_actions_remaining == 2
    return session_id, prepared.state_version


def _declare(
    client: TestClient,
    session_id: str,
    version: int,
    *,
    mode: ChaseFirearmMode,
    shot_count: int = 1,
):
    return client.app.state.session_service.declare_investigator_chase_npc_firearm_attack(
        session_id,
        InvestigatorChaseNpcFirearmAttackRequest(
            actor_id="investigator-1",
            weapon_id=WEAPON_ID,
            shot_count=shot_count,
            firing_mode=mode,
            expected_state_version=version,
        ),
    )


def _resolve(
    client: TestClient,
    session_id: str,
    version: int,
    *,
    distance_feet: int = 50,
):
    return client.app.state.session_service.resolve_keeper_chase_npc_firearm_attack(
        session_id,
        KeeperChaseNpcFirearmResolutionRequest(
            operator_id=KEEPER_ID,
            npc_id=NPC_ID,
            distance_feet=distance_feet,
            expected_state_version=version,
            range_confirmed=True,
        ),
    )


def test_chase_firearm_modifier_adds_one_moving_penalty_die() -> None:
    stationary = resolve_firearm_dice_modifiers(
        range_bonus_dice=0,
        aimed=False,
        multiple_shots=False,
    )
    moving = resolve_firearm_dice_modifiers(
        range_bonus_dice=0,
        aimed=False,
        multiple_shots=False,
        chase_moving_penalty_dice=1,
    )
    moving_multiple = resolve_firearm_dice_modifiers(
        range_bonus_dice=0,
        aimed=False,
        multiple_shots=True,
        chase_moving_penalty_dice=1,
    )

    assert (stationary.bonus_dice, stationary.penalty_dice) == (0, 0)
    assert (moving.bonus_dice, moving.penalty_dice) == (0, 1)
    assert (moving_multiple.bonus_dice, moving_multiple.penalty_dice) == (0, 2)
    with pytest.raises(ValueError, match="chase moving"):
        resolve_firearm_dice_modifiers(
            range_bonus_dice=0,
            aimed=False,
            multiple_shots=False,
            chase_moving_penalty_dice=2,
        )


def test_stop_and_shoot_spends_one_ap_only_after_keeper_range_confirmation(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id, version = _prepare_active_chase(client)
    before = _get_snapshot(client, session_id)

    declared = _declare(
        client,
        session_id,
        version,
        mode=ChaseFirearmMode.STOP_AND_SHOOT,
    )

    after_declaration = _get_snapshot(client, session_id)
    assert declared.movement_actions_spent == 1
    assert declared.movement_actions_remaining == 1
    assert after_declaration["character_states"]["investigator-1"]["weapon_states"][
        WEAPON_ID
    ]["loaded_ammo"] == before["character_states"]["investigator-1"][
        "weapon_states"
    ][WEAPON_ID]["loaded_ammo"]
    assert declared.pending_attack.firing_mode == ChaseFirearmMode.STOP_AND_SHOOT
    assert declared.chase_context.firearm_conflict_history == []
    assert "等待 Keeper" in declared.message

    _use_rolls(client, iter([30]))
    monkeypatch.setattr(
        session_service_module,
        "roll_damage_expression",
        lambda expression, *, db_expression=None, seed=None: 2,
    )
    resolved = _resolve(client, session_id, declared.state_version)

    assert resolved.range_band == FirearmRangeBand.LONG
    assert resolved.shot_results[0].roll.penalty_dice == 0
    assert resolved.chase_moving_penalty_applied is False
    assert resolved.movement_actions_spent == 1
    assert resolved.movement_actions_remaining == 1
    assert resolved.ammo_remaining == 5
    assert resolved.final_damage == 2
    assert resolved.chase_context.pending_investigator_npc_firearm_attack is None
    assert resolved.chase_context.current_turn_actor_id == "investigator-1"
    assert resolved.chase_context.firearm_conflict_history[-1].distance_feet == 50
    assert resolved.chase_context.firearm_conflict_history[-1].shots_fired == 1


def test_shoot_while_moving_keeps_ap_adds_penalty_and_allows_movement(
    client: TestClient,
) -> None:
    session_id, version = _prepare_active_chase(client)
    declared = _declare(
        client,
        session_id,
        version,
        mode=ChaseFirearmMode.SHOOT_WHILE_MOVING,
    )
    assert declared.movement_actions_spent == 0
    assert declared.movement_actions_remaining == 2

    _use_rolls(client, iter([30]))
    resolved = _resolve(client, session_id, declared.state_version)
    assert resolved.shot_results[0].roll.penalty_dice == 1
    assert resolved.chase_moving_penalty_applied is True
    assert resolved.movement_actions_remaining == 2
    assert resolved.chase_context.current_turn_actor_id == "investigator-1"

    _use_rolls(client, iter([20]))
    moved = client.app.state.session_service.perform_investigator_chase_action(
        session_id,
        InvestigatorChaseActionRequest(
            actor_id="investigator-1",
            action_type=ChaseActionType.MOVE,
            positions_to_move=1,
            skill_name="跳跃",
            expected_state_version=resolved.state_version,
        ),
    )
    assert moved.movement_actions_spent == 1
    assert moved.position_after == moved.position_before + 1


def test_moving_multi_shot_applies_two_net_penalty_dice_and_consumes_each_round(
    client: TestClient,
) -> None:
    session_id, version = _prepare_active_chase(client)
    declared = _declare(
        client,
        session_id,
        version,
        mode=ChaseFirearmMode.SHOOT_WHILE_MOVING,
        shot_count=3,
    )
    _use_rolls(client, iter([80, 80, 80]))

    resolved = _resolve(client, session_id, declared.state_version)

    assert resolved.shots_requested == 3
    assert resolved.shots_fired == 3
    assert resolved.ammo_remaining == 3
    assert resolved.multiple_shot_penalty_applied is True
    assert resolved.chase_moving_penalty_applied is True
    assert [shot.roll.penalty_dice for shot in resolved.shot_results] == [2, 2, 2]


def test_noncurrent_actor_and_stale_version_fail_before_declaration_mutation(
    client: TestClient,
) -> None:
    session_id, version = _prepare_active_chase(client)
    before = _get_snapshot(client, session_id)
    service = client.app.state.session_service

    with pytest.raises(ConflictError, match="当前 DEX 行动位"):
        service.declare_investigator_chase_npc_firearm_attack(
            session_id,
            InvestigatorChaseNpcFirearmAttackRequest(
                actor_id="investigator-2",
                weapon_id=WEAPON_ID,
                firing_mode=ChaseFirearmMode.SHOOT_WHILE_MOVING,
                expected_state_version=version,
            ),
        )
    with pytest.raises(ConflictError):
        _declare(
            client,
            session_id,
            version - 1,
            mode=ChaseFirearmMode.SHOOT_WHILE_MOVING,
        )

    assert _get_snapshot(client, session_id) == before


def test_unauthorized_keeper_cannot_resolve_or_mutate_pending_firearm(
    client: TestClient,
) -> None:
    session_id, version = _prepare_active_chase(client)
    declared = _declare(
        client,
        session_id,
        version,
        mode=ChaseFirearmMode.SHOOT_WHILE_MOVING,
    )
    before = _get_snapshot(client, session_id)

    with pytest.raises(PermissionError, match="Keeper"):
        client.app.state.session_service.resolve_keeper_chase_npc_firearm_attack(
            session_id,
            KeeperChaseNpcFirearmResolutionRequest(
                operator_id="intruder",
                npc_id=NPC_ID,
                distance_feet=50,
                expected_state_version=declared.state_version,
                range_confirmed=True,
            ),
        )

    assert _get_snapshot(client, session_id) == before


def test_keeper_must_confirm_valid_distance_before_dice_or_ammo_mutation(
    client: TestClient,
) -> None:
    session_id, version = _prepare_active_chase(client)
    declared = _declare(
        client,
        session_id,
        version,
        mode=ChaseFirearmMode.SHOOT_WHILE_MOVING,
    )
    before = _get_snapshot(client, session_id)
    service = client.app.state.session_service

    with pytest.raises(ValueError, match="明确确认"):
        service.resolve_keeper_chase_npc_firearm_attack(
            session_id,
            KeeperChaseNpcFirearmResolutionRequest(
                operator_id=KEEPER_ID,
                npc_id=NPC_ID,
                distance_feet=40,
                expected_state_version=declared.state_version,
                range_confirmed=False,
            ),
        )
    with pytest.raises(ValueError):
        _resolve(
            client,
            session_id,
            declared.state_version,
            distance_feet=1000,
        )

    assert _get_snapshot(client, session_id) == before
    assert before["chase_context"]["pending_investigator_npc_firearm_attack"]
    assert before["character_states"]["investigator-1"]["weapon_states"][WEAPON_ID][
        "loaded_ammo"
    ] == 6


def test_one_attack_per_round_blocks_second_firearm_and_contact_melee(
    client: TestClient,
) -> None:
    session_id, version = _prepare_active_chase(client, starting_lead=2)
    declared = _declare(
        client,
        session_id,
        version,
        mode=ChaseFirearmMode.SHOOT_WHILE_MOVING,
    )
    _use_rolls(client, iter([80]))
    resolved = _resolve(client, session_id, declared.state_version)

    with pytest.raises(ConflictError, match="每轮最多"):
        _declare(
            client,
            session_id,
            resolved.state_version,
            mode=ChaseFirearmMode.SHOOT_WHILE_MOVING,
        )

    _use_rolls(client, iter([20]))
    caught = client.app.state.session_service.perform_investigator_chase_action(
        session_id,
        InvestigatorChaseActionRequest(
            actor_id="investigator-1",
            action_type=ChaseActionType.MOVE,
            positions_to_move=2,
            skill_name="跳跃",
            expected_state_version=resolved.state_version,
        ),
    )
    assert caught.chase_context.outcome_candidate == ChaseOutcomeCandidate.CAUGHT
    with pytest.raises(ConflictError, match="每轮最多"):
        client.app.state.session_service.declare_investigator_chase_npc_melee_attack(
            session_id,
            InvestigatorChaseNpcMeleeAttackRequest(
                actor_id="investigator-1",
                expected_state_version=caught.state_version,
            ),
        )


def test_defeated_quarry_waits_for_keeper_and_cannot_continue(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id, version = _prepare_active_chase(client)
    declared = _declare(
        client,
        session_id,
        version,
        mode=ChaseFirearmMode.SHOOT_WHILE_MOVING,
    )
    _use_rolls(client, iter([30]))
    monkeypatch.setattr(
        session_service_module,
        "roll_damage_expression",
        lambda expression, *, db_expression=None, seed=None: 99,
    )

    resolved = _resolve(client, session_id, declared.state_version)

    assert resolved.target_defeated is True
    assert resolved.chase_context.status == ChaseStatus.AWAITING_KEEPER_RESOLUTION
    assert resolved.chase_context.outcome_candidate == ChaseOutcomeCandidate.CAUGHT
    assert resolved.chase_context.outcome_reason == "quarry_incapacitated"
    with pytest.raises(ValueError, match="失去战斗能力"):
        client.app.state.session_service.decide_chase_outcome(
            session_id,
            KeeperChaseDecisionRequest(
                operator_id=KEEPER_ID,
                decision=KeeperChaseDecision.CONTINUE,
                expected_state_version=resolved.state_version,
            ),
        )
    confirmed = client.app.state.session_service.decide_chase_outcome(
        session_id,
        KeeperChaseDecisionRequest(
            operator_id=KEEPER_ID,
            decision=KeeperChaseDecision.CONFIRM_CAUGHT,
            expected_state_version=resolved.state_version,
        ),
    )
    assert confirmed.chase_context.status == ChaseStatus.CAUGHT


def test_chase_firearm_is_playable_in_both_workspaces_and_public_safe(
    client: TestClient,
) -> None:
    session_id, version = _prepare_active_chase(client)
    player_page = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    assert player_page.status_code == 200
    assert "追逐中的远程攻击" in player_page.text
    assert f"/app/sessions/{session_id}/investigator/investigator-1/chase/firearm-attack" in player_page.text
    assert WEAPON_ID in player_page.text
    assert "PDF p124" in player_page.text
    assert "H38/J38" in player_page.text

    declared = client.post(
        f"/app/sessions/{session_id}/investigator/investigator-1/chase/firearm-attack",
        data={
            "weapon_id": WEAPON_ID,
            "shot_count": "1",
            "firing_mode": ChaseFirearmMode.SHOOT_WHILE_MOVING.value,
            "expected_state_version": str(version),
        },
    )
    assert declared.status_code == 200, declared.text
    assert "追逐火器攻击已声明" in declared.text
    assert "尚未掷骰、耗弹或结算伤害" in declared.text

    current_version = _get_snapshot(client, session_id)["state_version"]
    keeper_page = client.get(f"/app/sessions/{session_id}/keeper")
    assert keeper_page.status_code == 200
    assert "追逐火器等待 Keeper 确认射程" in keeper_page.text
    assert "Keeper 判断距离（英尺）" in keeper_page.text
    assert f"/app/sessions/{session_id}/keeper/chase/firearm-resolution" in keeper_page.text
    assert "追逐位置不会自动换算成英尺" in keeper_page.text

    _use_rolls(client, iter([30]))
    resolved = client.post(
        f"/app/sessions/{session_id}/keeper/chase/firearm-resolution",
        data={
            "operator_id": KEEPER_ID,
            "npc_id": NPC_ID,
            "distance_feet": "40",
            "range_confirmed": "true",
            "expected_state_version": str(current_version),
        },
    )
    assert resolved.status_code == 200, resolved.text
    assert "追逐火器已由 Keeper 确认射程并结算" in resolved.text
    assert "Keeper 确认距离：40 英尺" in resolved.text
    assert NPC_SECRET not in resolved.text

    investigator_view = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "investigator", "viewer_id": "investigator-1"},
    ).json()
    serialized = str(investigator_view)
    assert NPC_SECRET not in serialized
    assert "keeper_notes" not in serialized
    assert "armor_value" not in serialized
    assert "current_hit_points" not in str(
        investigator_view["chase_context"]["firearm_conflict_history"]
    )
    payload = investigator_view["visible_events"][-1]["structured_payload"]
    assert payload["rules_reference"] == COC7_CHASE_RANGED_RULE_REFERENCE
    assert payload["character_sheet_reference"] == COC7_CHASE_RANGED_SHEET_REFERENCE


def test_investigator_quarry_never_exposes_chase_firearm_path(
    client: TestClient,
) -> None:
    session_id, version = _start_active_session(client)
    service = client.app.state.session_service
    started = service.start_chase_context(
        session_id,
        StartChaseRequest(
            operator_id=KEEPER_ID,
            quarry_id="investigator-2",
            quarry_movement_rate=8,
            quarry_dexterity=50,
            pursuer_actor_ids=["investigator-1"],
            starting_lead=2,
            escape_threshold=8,
            obstacle_label="翻越积水木箱",
            rules_profile=ChaseRulesProfile.POSITIONED_COC7,
            max_rounds=4,
            expected_state_version=version,
        ),
    )
    _use_rolls(client, iter([30]))
    prepared = service.perform_investigator_chase_action(
        session_id,
        InvestigatorChaseActionRequest(
            actor_id="investigator-1",
            action_type=ChaseActionType.SPEED_CHECK,
            expected_state_version=started.state_version,
        ),
    )
    page = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    assert page.status_code == 200
    assert "声明追逐火器攻击" not in page.text
    with pytest.raises(ValueError, match="调查员目标"):
        service.declare_investigator_chase_npc_firearm_attack(
            session_id,
            InvestigatorChaseNpcFirearmAttackRequest(
                actor_id="investigator-1",
                weapon_id=WEAPON_ID,
                firing_mode=ChaseFirearmMode.SHOOT_WHILE_MOVING,
                expected_state_version=prepared.state_version,
            ),
        )
