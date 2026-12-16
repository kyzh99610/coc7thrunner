from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.dice_execution import LocalDiceExecutionBackend
from coc_runner.domain.chase import (
    COC7_CHASE_CONFLICT_RULE_REFERENCE,
    COC7_CHASE_CONFLICT_SHEET_REFERENCE,
    ChaseActionType,
    ChaseOutcomeCandidate,
    ChaseRulesProfile,
    ChaseStatus,
)
from coc_runner.domain.dice import (
    AttackDefenseMode,
    AttackResolution,
    D100Roll,
    evaluate_d100_roll,
)
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    InvestigatorChaseActionRequest,
    InvestigatorChaseNpcMeleeAttackRequest,
    KeeperChaseDecision,
    KeeperChaseDecisionRequest,
    KeeperChaseNpcMeleeDefenseRequest,
    StartChaseRequest,
)
from tests.helpers import make_participant, make_scenario
from tests.test_session_import import KEEPER_ID, _get_snapshot


NPC_ID = "npc.chase-quarry"
WEAPON_ID = "melee-weapon.chase-knife"
NPC_SECRET = "KEEPER_ONLY_CHASE_CONFLICT_TRUTH"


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
        {"跳跃": 70, "格斗（斗殴）": 65}
    )
    first["character"]["melee_weapons"] = [
        {
            "weapon_id": WEAPON_ID,
            "name": "中型刀具",
            "skill_name": "格斗（斗殴）",
            "card_skill_value": 65,
            "damage_expression": "1d1",
            "damage_bonus_mode": "none",
            "impaling": False,
            "source_anchor": "COC七版规则空白卡.xlsx 人物卡!B51:AM52",
        }
    ]
    second = make_participant("investigator-2", "周岚")
    second["character"]["attributes"].update(
        {
            "strength": 50,
            "dexterity": 60,
            "size": 55,
            "constitution": 65,
        }
    )
    second["character"]["skills"].update({"跳跃": 55, "格斗（斗殴）": 45})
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
                            "damage_expression": "1d1",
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


def _reach_quarry_with_one_action(client: TestClient) -> tuple[str, int]:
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
            starting_lead=2,
            escape_threshold=8,
            obstacle_label="翻越积水木箱",
            rules_profile=ChaseRulesProfile.POSITIONED_COC7,
            max_rounds=4,
            expected_state_version=version,
        ),
    )
    _use_rolls(client, iter([10, 40, 20]))
    first_speed = service.perform_investigator_chase_action(
        session_id,
        InvestigatorChaseActionRequest(
            actor_id="investigator-1",
            action_type=ChaseActionType.SPEED_CHECK,
            expected_state_version=started.state_version,
        ),
    )
    second_speed = service.perform_investigator_chase_action(
        session_id,
        InvestigatorChaseActionRequest(
            actor_id="investigator-2",
            action_type=ChaseActionType.SPEED_CHECK,
            expected_state_version=first_speed.state_version,
        ),
    )
    caught = service.perform_investigator_chase_action(
        session_id,
        InvestigatorChaseActionRequest(
            actor_id="investigator-1",
            action_type=ChaseActionType.MOVE,
            positions_to_move=2,
            skill_name="跳跃",
            expected_state_version=second_speed.state_version,
        ),
    )
    pursuer = next(
        item
        for item in caught.chase_context.pursuers
        if item.actor_id == "investigator-1"
    )
    assert caught.chase_context.status == ChaseStatus.AWAITING_KEEPER_RESOLUTION
    assert caught.chase_context.outcome_candidate == ChaseOutcomeCandidate.CAUGHT
    assert caught.chase_context.contact_actor_id == "investigator-1"
    assert pursuer.movement_actions_remaining == 1
    return session_id, caught.state_version


def test_chase_melee_attack_spends_one_action_and_waits_for_keeper(
    client: TestClient,
) -> None:
    session_id, version = _reach_quarry_with_one_action(client)
    service = client.app.state.session_service

    declared = service.declare_investigator_chase_npc_melee_attack(
        session_id,
        InvestigatorChaseNpcMeleeAttackRequest(
            actor_id="investigator-1",
            weapon_id=WEAPON_ID,
            expected_state_version=version,
        ),
    )

    pursuer = next(
        item
        for item in declared.chase_context.pursuers
        if item.actor_id == "investigator-1"
    )
    assert declared.movement_actions_spent == 1
    assert declared.movement_actions_remaining == 0
    assert pursuer.movement_actions_remaining == 0
    assert declared.pending_attack.weapon_id == WEAPON_ID
    assert declared.pending_attack.attack_target_value == 65
    assert declared.chase_context.melee_conflict_history == []
    assert declared.chase_context.status == ChaseStatus.AWAITING_KEEPER_RESOLUTION
    assert "等待 Keeper" in declared.message
    with pytest.raises(ConflictError, match="追逐近战攻击"):
        service.decide_chase_outcome(
            session_id,
            KeeperChaseDecisionRequest(
                operator_id=KEEPER_ID,
                decision=KeeperChaseDecision.CONFIRM_CAUGHT,
                expected_state_version=declared.state_version,
            ),
        )

    _use_rolls(client, iter([20, 80]))
    resolved = service.resolve_keeper_chase_npc_melee_defense(
        session_id,
        KeeperChaseNpcMeleeDefenseRequest(
            operator_id=KEEPER_ID,
            npc_id=NPC_ID,
            defense_mode=AttackDefenseMode.DODGE,
            expected_state_version=declared.state_version,
            response_confirmed=True,
        ),
    )

    assert resolved.attack_resolution == AttackResolution.HIT
    assert resolved.final_damage == 1
    assert resolved.chase_context.pending_investigator_npc_melee_attack is None
    assert resolved.chase_context.status == ChaseStatus.AWAITING_KEEPER_RESOLUTION
    assert resolved.chase_context.outcome_candidate == ChaseOutcomeCandidate.CAUGHT
    record = resolved.chase_context.melee_conflict_history[-1]
    assert record.movement_actions_before == 1
    assert record.movement_actions_spent == 1
    assert record.movement_actions_remaining == 0
    assert record.position == resolved.chase_context.quarry_position
    assert record.attack_resolution == AttackResolution.HIT
    assert COC7_CHASE_CONFLICT_RULE_REFERENCE.startswith("COC7th核心规则书v1.2.1.pdf")
    assert "PDF p120-121" in COC7_CHASE_CONFLICT_RULE_REFERENCE
    assert "COC七版规则空白卡.xlsx" in COC7_CHASE_CONFLICT_SHEET_REFERENCE

    with pytest.raises(ConflictError, match="每名追逐者每轮最多"):
        service.declare_investigator_chase_npc_melee_attack(
            session_id,
            InvestigatorChaseNpcMeleeAttackRequest(
                actor_id="investigator-1",
                weapon_id=WEAPON_ID,
                expected_state_version=resolved.state_version,
            ),
        )
    confirmed = service.decide_chase_outcome(
        session_id,
        KeeperChaseDecisionRequest(
            operator_id=KEEPER_ID,
            decision=KeeperChaseDecision.CONFIRM_CAUGHT,
            expected_state_version=resolved.state_version,
        ),
    )
    assert confirmed.chase_context.status == ChaseStatus.CAUGHT


def test_chase_melee_counterattack_updates_only_attacker_public_state(
    client: TestClient,
) -> None:
    session_id, version = _reach_quarry_with_one_action(client)
    service = client.app.state.session_service
    hp_before = _get_snapshot(client, session_id)["character_states"][
        "investigator-1"
    ]["current_hit_points"]
    declared = service.declare_investigator_chase_npc_melee_attack(
        session_id,
        InvestigatorChaseNpcMeleeAttackRequest(
            actor_id="investigator-1",
            expected_state_version=version,
        ),
    )
    _use_rolls(client, iter([90, 20]))

    resolved = service.resolve_keeper_chase_npc_melee_defense(
        session_id,
        KeeperChaseNpcMeleeDefenseRequest(
            operator_id=KEEPER_ID,
            npc_id=NPC_ID,
            defense_mode=AttackDefenseMode.COUNTERATTACK,
            expected_state_version=declared.state_version,
            response_confirmed=True,
        ),
    )

    assert resolved.attack_resolution == AttackResolution.COUNTERATTACK_SUCCESS
    assert resolved.damage_target_id == "investigator-1"
    assert resolved.hp_before == hp_before
    assert resolved.hp_after == hp_before - 1
    assert resolved.final_damage == 1
    investigator_view = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "investigator", "viewer_id": "investigator-1"},
    ).json()
    serialized = str(investigator_view)
    assert NPC_SECRET not in serialized
    assert "fighting_brawl" not in serialized
    assert "keeper_notes" not in serialized
    assert "defense_target_value" not in str(investigator_view["chase_context"])
    assert investigator_view["chase_context"]["melee_conflict_history"][-1][
        "attack_resolution"
    ] == AttackResolution.COUNTERATTACK_SUCCESS.value


def test_only_contact_actor_with_remaining_action_can_attack(
    client: TestClient,
) -> None:
    session_id, version = _reach_quarry_with_one_action(client)
    service = client.app.state.session_service
    with pytest.raises(PermissionError, match="实际追上"):
        service.declare_investigator_chase_npc_melee_attack(
            session_id,
            InvestigatorChaseNpcMeleeAttackRequest(
                actor_id="investigator-2",
                expected_state_version=version,
            ),
        )
    session = service.repository.get(session_id)
    assert session is not None and session.chase_context is not None
    expected_version = session.state_version
    contact = next(
        entry
        for entry in session.chase_context.pursuers
        if entry.actor_id == "investigator-1"
    )
    contact.movement_actions_remaining = 0
    session.state_version += 1
    service.repository.save(
        session,
        reason="test_chase_conflict_no_remaining_action_fixture",
        expected_version=expected_version,
    )
    with pytest.raises(ConflictError, match="没有剩余行动点"):
        service.declare_investigator_chase_npc_melee_attack(
            session_id,
            InvestigatorChaseNpcMeleeAttackRequest(
                actor_id="investigator-1",
                expected_state_version=session.state_version,
            ),
        )


def test_chase_melee_is_playable_from_investigator_and_keeper_workspaces(
    client: TestClient,
) -> None:
    session_id, version = _reach_quarry_with_one_action(client)
    investigator_page = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    assert investigator_page.status_code == 200
    assert "已与目标进入同一位置" in investigator_page.text
    assert "消耗 1 AP 声明追逐近战攻击" in investigator_page.text
    assert WEAPON_ID in investigator_page.text
    assert "PDF p120-121" in investigator_page.text
    assert "COC七版规则空白卡.xlsx" in investigator_page.text

    declared = client.post(
        f"/app/sessions/{session_id}/investigator/investigator-1/chase/melee-attack",
        data={
            # The first UI option is unarmed and posts an empty form value.
            "weapon_id": "",
            "expected_state_version": version,
        },
    )
    assert declared.status_code == 200, declared.text
    assert "追逐近战攻击已声明" in declared.text
    assert "武器：徒手" in declared.text
    assert "尚未掷骰或结算伤害" in declared.text

    current_version = _get_snapshot(client, session_id)["state_version"]
    keeper_page = client.get(f"/app/sessions/{session_id}/keeper")
    assert keeper_page.status_code == 200
    assert "追逐近战等待 NPC 防御" in keeper_page.text
    assert "令 NPC 闪避" in keeper_page.text
    assert "令 NPC 反击" in keeper_page.text
    assert f"/app/sessions/{session_id}/keeper/chase/melee-defense" in keeper_page.text
    assert "先结算当前已声明的追逐近战攻击" in keeper_page.text

    _use_rolls(client, iter([20, 80]))
    resolved = client.post(
        f"/app/sessions/{session_id}/keeper/chase/melee-defense",
        data={
            "operator_id": KEEPER_ID,
            "npc_id": NPC_ID,
            "defense_mode": "dodge",
            "response_confirmed": "true",
            "expected_state_version": current_version,
        },
    )
    assert resolved.status_code == 200, resolved.text
    assert "追逐近战防御已由 Keeper 结算" in resolved.text
    assert "攻击已消耗 1 AP" in resolved.text
    assert "确认已经追上" in resolved.text
    assert "最近追逐动作" in resolved.text
    assert NPC_SECRET not in resolved.text


def test_investigator_quarry_never_exposes_npc_melee_path(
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
            starting_lead=1,
            escape_threshold=8,
            obstacle_label="翻越积水木箱",
            rules_profile=ChaseRulesProfile.POSITIONED_COC7,
            max_rounds=4,
            expected_state_version=version,
        ),
    )
    _use_rolls(client, iter([10, 20]))
    prepared = service.perform_investigator_chase_action(
        session_id,
        InvestigatorChaseActionRequest(
            actor_id="investigator-1",
            action_type=ChaseActionType.SPEED_CHECK,
            expected_state_version=started.state_version,
        ),
    )
    caught = service.perform_investigator_chase_action(
        session_id,
        InvestigatorChaseActionRequest(
            actor_id="investigator-1",
            action_type=ChaseActionType.MOVE,
            positions_to_move=1,
            skill_name="跳跃",
            expected_state_version=prepared.state_version,
        ),
    )
    assert caught.chase_context.quarry_kind.value == "investigator"
    assert caught.chase_context.status == ChaseStatus.AWAITING_KEEPER_RESOLUTION
    page = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    assert page.status_code == 200
    assert "你已追上另一名调查员" in page.text
    assert "消耗 1 AP 声明追逐近战攻击" not in page.text
    with pytest.raises(ValueError, match="调查员目标"):
        service.declare_investigator_chase_npc_melee_attack(
            session_id,
            InvestigatorChaseNpcMeleeAttackRequest(
                actor_id="investigator-1",
                expected_state_version=caught.state_version,
            ),
        )
