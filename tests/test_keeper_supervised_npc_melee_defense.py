from __future__ import annotations

import pytest
import re
from fastapi.testclient import TestClient

import coc_runner.application.session_service as session_service_module
from coc_runner.domain.dice import AttackDefenseMode, AttackResolution
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    AdvanceCombatTurnRequest,
    CombatContext,
    EndCombatContextRequest,
    InvestigatorNpcMeleeAttackRequest,
    KeeperCombatNpcDistanceRequest,
    KeeperNpcMeleeDefenseRequest,
)
from tests.test_keeper_supervised_npc_combat import (
    NPC_ID,
    NPC_SECRET,
    _reveal_npc,
    _start_active_session,
    _start_combat,
    _use_rolls,
)
from tests.test_session_import import KEEPER_ID, _get_snapshot


def _declare_investigator_attack(client: TestClient, session_id: str, version: int):
    return client.app.state.session_service.declare_investigator_npc_melee_attack(
        session_id,
        InvestigatorNpcMeleeAttackRequest(
            actor_id="investigator-1",
            target_npc_id=NPC_ID,
            expected_state_version=version,
        ),
    )


def test_legacy_combat_context_defaults_new_pending_attack_to_absent() -> None:
    context = CombatContext.model_validate(
        {
            "participant_actor_ids": ["investigator-1", NPC_ID],
            "selected_npc_ids": [NPC_ID],
            "turn_order": [
                {
                    "actor_id": "investigator-1",
                    "display_name": "调查员1",
                    "dexterity": 50,
                    "actor_kind": "investigator",
                },
                {
                    "actor_id": NPC_ID,
                    "display_name": "贺凛",
                    "dexterity": 40,
                    "actor_kind": "npc",
                },
            ],
            "current_actor_id": "investigator-1",
        }
    )

    assert context.pending_investigator_npc_melee_attack is None
    assert "pending_investigator_npc_melee_attack" not in context.model_dump(
        mode="json"
    )


def test_keeper_selected_extreme_counterattack_rolls_ordinary_damage(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id = _start_active_session(client)
    _reveal_npc(client, session_id)
    version = _start_combat(client, session_id, starting_actor_id="investigator-1")
    declaration = _declare_investigator_attack(client, session_id, version)
    pending = _get_snapshot(client, session_id)

    assert pending["combat_context"]["current_turn_action_recorded"] is False
    assert pending["combat_context"]["pending_investigator_npc_melee_attack"][
        "actor_id"
    ] == "investigator-1"
    assert pending["character_states"]["investigator-1"]["current_hit_points"] == 11

    _use_rolls(client, 80, 10)
    monkeypatch.setattr(
        session_service_module,
        "roll_damage_expression",
        lambda _expression, *, db_expression=None, seed=None: 6,
    )
    response = client.app.state.session_service.resolve_keeper_npc_melee_defense(
        session_id,
        KeeperNpcMeleeDefenseRequest(
            operator_id=KEEPER_ID,
            npc_id=NPC_ID,
            defense_mode=AttackDefenseMode.COUNTERATTACK,
            expected_state_version=declaration.state_version,
            response_confirmed=True,
        ),
    )

    assert response.attack_resolution == AttackResolution.COUNTERATTACK_SUCCESS
    assert response.damage_target_id == "investigator-1"
    assert response.damage_expression == "1d3+db"
    assert response.extreme_damage_applied is False
    assert response.final_damage == 6
    assert response.hp_before == 11
    assert response.hp_after == 5
    assert response.kp_follow_up_required is True
    after = _get_snapshot(client, session_id)
    assert after["combat_context"].get("pending_investigator_npc_melee_attack") is None
    assert after["combat_context"]["current_turn_action_recorded"] is True
    assert after["character_states"]["investigator-1"]["current_hit_points"] == 5
    assert after["canonical_state"]["npc_runtime"][NPC_ID]["current_hit_points"] == 12
    public_event = after["timeline"][-1]
    assert public_event["structured_payload"]["defense_mode"] == "counterattack"
    assert "hp_before" not in public_event["structured_payload"]
    assert "hp_after" not in public_event["structured_payload"]

    player_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "investigator", "viewer_id": "investigator-2"},
    ).json()
    assert NPC_SECRET not in str(player_state)
    assert player_state.get("character_states", {}).get("investigator-1") is None


def test_pending_investigator_attack_failures_are_zero_mutation(
    client: TestClient,
) -> None:
    session_id = _start_active_session(client)
    _reveal_npc(client, session_id)
    version = _start_combat(client, session_id, starting_actor_id="investigator-1")
    declaration = _declare_investigator_attack(client, session_id, version)
    service = client.app.state.session_service
    pending = _get_snapshot(client, session_id)

    invalid_requests = (
        KeeperNpcMeleeDefenseRequest(
            operator_id=KEEPER_ID,
            npc_id=NPC_ID,
            defense_mode=AttackDefenseMode.DODGE,
            expected_state_version=declaration.state_version,
            response_confirmed=False,
        ),
        KeeperNpcMeleeDefenseRequest(
            operator_id="not-the-keeper",
            npc_id=NPC_ID,
            defense_mode=AttackDefenseMode.DODGE,
            expected_state_version=declaration.state_version,
            response_confirmed=True,
        ),
        KeeperNpcMeleeDefenseRequest(
            operator_id=KEEPER_ID,
            npc_id="npc.forged",
            defense_mode=AttackDefenseMode.DODGE,
            expected_state_version=declaration.state_version,
            response_confirmed=True,
        ),
        KeeperNpcMeleeDefenseRequest(
            operator_id=KEEPER_ID,
            npc_id=NPC_ID,
            defense_mode=AttackDefenseMode.DODGE,
            expected_state_version=version,
            response_confirmed=True,
        ),
    )
    for invalid_request in invalid_requests:
        with pytest.raises((ValueError, PermissionError, ConflictError)):
            service.resolve_keeper_npc_melee_defense(session_id, invalid_request)
        assert _get_snapshot(client, session_id) == pending

    with pytest.raises(ConflictError, match="等待 Keeper"):
        _declare_investigator_attack(client, session_id, declaration.state_version)
    assert _get_snapshot(client, session_id) == pending


def test_pending_investigator_attack_blocks_turn_end_and_distance_change(
    client: TestClient,
) -> None:
    session_id = _start_active_session(client)
    _reveal_npc(client, session_id)
    version = _start_combat(client, session_id, starting_actor_id="investigator-1")
    declaration = _declare_investigator_attack(client, session_id, version)
    service = client.app.state.session_service
    pending = _get_snapshot(client, session_id)

    with pytest.raises(ValueError, match="等待 Keeper"):
        service.advance_combat_turn(
            session_id,
            AdvanceCombatTurnRequest(
                operator_id=KEEPER_ID,
                expected_state_version=declaration.state_version,
            ),
        )
    with pytest.raises(ValueError, match="等待 Keeper"):
        service.end_combat_context(
            session_id,
            EndCombatContextRequest(
                operator_id=KEEPER_ID,
                end_reason="deescalated",
                expected_state_version=declaration.state_version,
            ),
        )
    with pytest.raises(ConflictError, match="不能改变相对距离"):
        service.set_keeper_combat_npc_distance(
            session_id,
            KeeperCombatNpcDistanceRequest(
                operator_id=KEEPER_ID,
                participant_actor_id="investigator-1",
                npc_id=NPC_ID,
                distance_feet=10,
                expected_state_version=declaration.state_version,
                distance_confirmed=True,
            ),
        )
    assert _get_snapshot(client, session_id) == pending


def test_web_flow_keeps_npc_defense_on_keeper_side(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id = _start_active_session(client)
    _reveal_npc(client, session_id)
    version = _start_combat(client, session_id, starting_actor_id="investigator-1")
    declared = client.post(
        f"/app/sessions/{session_id}/investigator/investigator-1/npc-melee-attack",
        data={
            "target_npc_id": NPC_ID,
            "melee_weapon_id": "",
            "expected_state_version": version,
        },
    )

    assert declared.status_code == 200, declared.text
    assert "近战攻击已声明" in declared.text
    assert "尚未掷骰或结算伤害" in declared.text
    assert 'name="defense_mode"' not in declared.text
    assert NPC_SECRET not in declared.text

    keeper_page = client.get(f"/app/sessions/{session_id}/keeper")
    assert keeper_page.status_code == 200
    assert "等待 Keeper 选择 NPC 防御" in keeper_page.text
    assert 'action="/app/sessions/' in keeper_page.text
    assert "/keeper/combat/npc-melee-defense" in keeper_page.text
    assert 'name="response_confirmed"' in keeper_page.text
    assert 'name="defense_mode" value="dodge"' in keeper_page.text
    assert 'name="defense_mode" value="counterattack"' in keeper_page.text
    defense_forms = re.findall(
        rf'<form\b[^>]*action="/app/sessions/{re.escape(session_id)}/keeper/combat/npc-melee-defense"[^>]*>(.*?)</form>',
        keeper_page.text, re.S,
    )
    assert defense_forms
    for body in defense_forms:
        for locked_field in ("attack_target_value", "defense_target_value", "damage_expression"):
            assert f'name="{locked_field}"' not in body

    pending = _get_snapshot(client, session_id)
    environmental_bypass = client.post(
        f"/app/sessions/{session_id}/keeper/environmental-damage",
        data={"operator_id": KEEPER_ID, "expected_state_version": pending["state_version"],
              "target_actor_id": "investigator-1", "damage_label": "不能替代未结算攻击的环境伤害",
              "damage_expression": "1d3", "damage_total": "2", "dice_source": "table",
              "armor_mode": "ignore", "reason": "试图绕过正在等待 NPC 防御的攻击。", "damage_confirmed": "true"},
    )
    assert environmental_bypass.status_code == 400
    assert _get_snapshot(client, session_id) == pending
    missing_confirmation = client.post(
        f"/app/sessions/{session_id}/keeper/combat/npc-melee-defense",
        data={
            "operator_id": KEEPER_ID,
            "npc_id": NPC_ID,
            "defense_mode": "dodge",
            "expected_state_version": pending["state_version"],
        },
    )
    assert missing_confirmation.status_code == 400
    assert "必须明确确认" in missing_confirmation.text
    assert _get_snapshot(client, session_id) == pending

    _use_rolls(client, 20, 80)
    monkeypatch.setattr(
        session_service_module,
        "roll_damage_expression",
        lambda expression, *, db_expression=None, seed=None: 4,
    )
    resolved = client.post(
        f"/app/sessions/{session_id}/keeper/combat/npc-melee-defense",
        data={
            "operator_id": KEEPER_ID,
            "npc_id": NPC_ID,
            "defense_mode": "dodge",
            "expected_state_version": pending["state_version"],
            "response_confirmed": "true",
        },
    )
    assert resolved.status_code == 200, resolved.text
    assert "NPC 近战防御已由 Keeper 结算" in resolved.text
    assert "命中" in resolved.text
    after = _get_snapshot(client, session_id)
    assert after["combat_context"].get("pending_investigator_npc_melee_attack") is None
    assert after["combat_context"]["current_turn_action_recorded"] is True
