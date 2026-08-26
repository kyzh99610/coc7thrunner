from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import coc_runner.application.session_service as session_service_module
from coc_runner.application.dice_execution import LocalDiceExecutionBackend
from coc_runner.domain.combat import (
    COC7_COMBAT_RULE_REFERENCE,
    COC7_COMBAT_SHEET_REFERENCE,
    CombatActorKind,
    NpcCombatStatus,
    resolve_investigator_combat_skill_value,
)
from coc_runner.domain.dice import (
    AttackDefenseMode,
    AttackResolution,
    D100Roll,
    evaluate_d100_roll,
)
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    AdvanceCombatTurnRequest,
    EndCombatContextRequest,
    InvestigatorNpcDefenseRequest,
    InvestigatorNpcMeleeAttackRequest,
    KeeperNpcAttackDeclarationRequest,
    KeeperNpcMeleeDefenseRequest,
    KeeperNpcStateRequest,
    ScenarioNpcCombatProfile,
    StartCombatContextRequest,
)
from coc_runner.domain.scenario_examples import fog_harbor_bells_payload
from tests.helpers import make_participant, make_scenario
from tests.test_session_import import KEEPER_ID, _get_snapshot


NPC_ID = "npc.harbor-enforcer"
NPC_NAME = "贺凛"
NPC_SECRET = "SECRET_NPC_COMBAT_MOTIVE"
SCENE_ID = "scene.tide-cave"


def _scenario() -> dict:
    return make_scenario(
        start_scene_id=SCENE_ID,
        scenes=[
            {
                "scene_id": SCENE_ID,
                "title": "潮洞",
                "summary": "潮声压住了远处脚步。",
                "phase": "confrontation",
                "revealed": True,
            }
        ],
        npcs=[
            {
                "npc_id": NPC_ID,
                "name": NPC_NAME,
                "role": "搬运头目",
                "initial_attitude": "hostile_and_cornered",
                "keeper_notes": [NPC_SECRET],
                "combat_profile": {
                    "strength": 65,
                    "constitution": 55,
                    "size": 65,
                    "dexterity": 55,
                    "fighting_brawl": 55,
                    "dodge": 27,
                    "attack_label": "短棍挥击",
                    "damage_expression": "1d3+db",
                },
            }
        ],
    )


def _start_active_session(client: TestClient, *, participant_count: int = 2) -> str:
    response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "战斗 Keeper",
            "keeper_id": KEEPER_ID,
            "scenario": _scenario(),
            "participants": [
                make_participant(f"investigator-{index}", f"调查员{index}")
                for index in range(1, participant_count + 1)
            ],
        },
    )
    assert response.status_code == 201, response.text
    session_id = response.json()["session_id"]
    activated = client.post(
        f"/playtest/sessions/{session_id}/keeper/lifecycle",
        data={"operator_id": KEEPER_ID, "target_status": "active"},
    )
    assert activated.status_code == 200, activated.text
    return session_id


def _reveal_npc(client: TestClient, session_id: str) -> int:
    version = _get_snapshot(client, session_id)["state_version"]
    response = client.app.state.session_service.update_keeper_npc_state(
        session_id,
        NPC_ID,
        KeeperNpcStateRequest(
            operator_id=KEEPER_ID,
            expected_state_version=version,
            stance="敌意且被逼入绝境",
            known_to_investigators=True,
            present_in_current_scene=True,
            public_note="贺凛握着短棍挡住潮洞出口。",
            update_confirmed=True,
        ),
    )
    return response.state_version


def _start_combat(
    client: TestClient,
    session_id: str,
    *,
    starting_actor_id: str,
) -> int:
    version = _get_snapshot(client, session_id)["state_version"]
    response = client.app.state.session_service.start_combat_context(
        session_id,
        StartCombatContextRequest(
            operator_id=KEEPER_ID,
            npc_actor_ids=[NPC_ID],
            starting_actor_id=starting_actor_id,
            expected_state_version=version,
        ),
    )
    return response.state_version


def _use_rolls(client: TestClient, *totals: int) -> None:
    remaining = iter(totals)

    def roller(
        target: int,
        *,
        seed: int | None = None,
        bonus_dice: int = 0,
        penalty_dice: int = 0,
    ) -> D100Roll:
        total = next(remaining)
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


def _declare_attack(client: TestClient, session_id: str, target_actor_id: str) -> int:
    version = _get_snapshot(client, session_id)["state_version"]
    response = client.app.state.session_service.declare_keeper_npc_attack(
        session_id,
        KeeperNpcAttackDeclarationRequest(
            operator_id=KEEPER_ID,
            npc_id=NPC_ID,
            target_actor_id=target_actor_id,
            expected_state_version=version,
            declaration_confirmed=True,
        ),
    )
    return response.state_version


def test_combat_profile_and_blank_card_defaults_follow_local_rule_references() -> None:
    profile = ScenarioNpcCombatProfile(
        strength=65,
        constitution=55,
        size=65,
        dexterity=55,
        fighting_brawl=55,
        dodge=27,
    )

    assert profile.max_hit_points == 12
    assert resolve_investigator_combat_skill_value(
        skill_name="格斗（斗殴）",
        skills={},
        dexterity=65,
    ) == 25
    assert resolve_investigator_combat_skill_value(
        skill_name="闪避",
        skills={},
        dexterity=65,
    ) == 32
    assert resolve_investigator_combat_skill_value(
        skill_name="斗殴",
        skills={"斗殴": 47},
        dexterity=65,
    ) == 47
    assert "核心规则书v1.2.1" in COC7_COMBAT_RULE_REFERENCE
    assert "空白卡.xlsx" in COC7_COMBAT_SHEET_REFERENCE

    fog_harbor = fog_harbor_bells_payload()
    antagonist = next(npc for npc in fog_harbor["npcs"] if npc["npc_id"] == "npc.fog_harbor.he")
    assert antagonist["name"] == "贺凛"
    assert antagonist["combat_profile"]["max_hit_points"] == 12


def test_hidden_or_absent_npc_cannot_enter_combat_and_no_state_changes(
    client: TestClient,
) -> None:
    session_id = _start_active_session(client)
    service = client.app.state.session_service
    before = _get_snapshot(client, session_id)

    with pytest.raises(ValueError):
        service.start_combat_context(
            session_id,
            StartCombatContextRequest(
                operator_id=KEEPER_ID,
                npc_actor_ids=[NPC_ID],
                expected_state_version=before["state_version"],
            ),
        )

    assert _get_snapshot(client, session_id) == before


@pytest.mark.parametrize("participant_count", [1, 2, 3, 4])
def test_supervised_npc_combat_supports_one_to_four_investigators(
    client: TestClient,
    participant_count: int,
) -> None:
    session_id = _start_active_session(client, participant_count=participant_count)
    _reveal_npc(client, session_id)
    _start_combat(client, session_id, starting_actor_id="investigator-1")

    turn_order = _get_snapshot(client, session_id)["combat_context"]["turn_order"]
    assert len(turn_order) == participant_count + 1
    assert {item["actor_id"] for item in turn_order} == {
        NPC_ID,
        *(f"investigator-{index}" for index in range(1, participant_count + 1)),
    }


def test_keeper_revealed_npc_joins_dex_order_without_leaking_exact_hp(
    client: TestClient,
) -> None:
    session_id = _start_active_session(client)
    _reveal_npc(client, session_id)
    _start_combat(client, session_id, starting_actor_id="investigator-1")
    snapshot = _get_snapshot(client, session_id)

    npc_entry = next(
        item for item in snapshot["combat_context"]["turn_order"] if item["actor_id"] == NPC_ID
    )
    assert npc_entry == {
        "actor_id": NPC_ID,
        "display_name": NPC_NAME,
        "dexterity": 55,
        "actor_kind": CombatActorKind.NPC.value,
    }
    assert snapshot["combat_context"]["rules_reference"] == COC7_COMBAT_RULE_REFERENCE
    assert snapshot["combat_context"]["character_sheet_reference"] == COC7_COMBAT_SHEET_REFERENCE
    keeper_runtime = snapshot["canonical_state"]["npc_runtime"][NPC_ID]
    assert keeper_runtime["current_hit_points"] == 12
    assert keeper_runtime["max_hit_points"] == 12

    player_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "investigator", "viewer_id": "investigator-1"},
    ).json()
    projected_npc = next(
        npc for npc in player_state["canonical_projection"]["npcs"] if npc["npc_id"] == NPC_ID
    )
    assert projected_npc["combat_capable"] is True
    assert projected_npc["combat_status"] == NpcCombatStatus.READY.value
    assert projected_npc.get("current_hit_points") is None
    assert projected_npc.get("max_hit_points") is None
    assert player_state["scenario"]["npcs"] == []
    assert NPC_SECRET not in str(player_state)


def test_investigator_attack_uses_card_values_and_rejects_duplicate_or_stale_write(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id = _start_active_session(client)
    _reveal_npc(client, session_id)
    version = _start_combat(client, session_id, starting_actor_id="investigator-1")
    _use_rolls(client, 20, 80)
    monkeypatch.setattr(
        session_service_module,
        "roll_damage_expression",
        lambda expression, *, db_expression=None, seed=None: 5,
    )

    service = client.app.state.session_service
    declaration = service.declare_investigator_npc_melee_attack(
        session_id,
        InvestigatorNpcMeleeAttackRequest(
            actor_id="investigator-1",
            target_npc_id=NPC_ID,
            expected_state_version=version,
        ),
    )

    assert declaration.pending_attack.attack_target_value == 25
    assert declaration.pending_attack.weapon_name == "徒手"
    pending = _get_snapshot(client, session_id)
    assert pending["canonical_state"]["npc_runtime"][NPC_ID]["current_hit_points"] == 12
    assert pending["combat_context"]["current_turn_action_recorded"] is False
    assert pending["combat_context"]["pending_investigator_npc_melee_attack"]

    response = service.resolve_keeper_npc_melee_defense(
        session_id,
        KeeperNpcMeleeDefenseRequest(
            operator_id=KEEPER_ID,
            npc_id=NPC_ID,
            defense_mode=AttackDefenseMode.DODGE,
            expected_state_version=declaration.state_version,
            response_confirmed=True,
        ),
    )

    assert response.attack_target_value == 25
    assert response.defense_target_value == 27
    assert response.attack_resolution == AttackResolution.HIT
    assert response.final_damage == 5
    assert response.target_condition_label == "已受伤"
    after = _get_snapshot(client, session_id)
    runtime = after["canonical_state"]["npc_runtime"][NPC_ID]
    assert runtime["current_hit_points"] == 7
    assert runtime["combat_status"] == NpcCombatStatus.WOUNDED.value
    assert after["combat_context"]["current_turn_action_recorded"] is True

    with pytest.raises(ConflictError):
        service.declare_investigator_npc_melee_attack(
            session_id,
            InvestigatorNpcMeleeAttackRequest(
                actor_id="investigator-1",
                target_npc_id=NPC_ID,
                expected_state_version=version,
            ),
        )
    current_version = after["state_version"]
    with pytest.raises(ConflictError, match="已经完成"):
        service.declare_investigator_npc_melee_attack(
            session_id,
            InvestigatorNpcMeleeAttackRequest(
                actor_id="investigator-1",
                target_npc_id=NPC_ID,
                expected_state_version=current_version,
            ),
        )
    assert _get_snapshot(client, session_id) == after


def test_pending_npc_attack_blocks_keeper_and_only_target_can_dodge(
    client: TestClient,
) -> None:
    session_id = _start_active_session(client)
    _reveal_npc(client, session_id)
    _start_combat(client, session_id, starting_actor_id=NPC_ID)
    pending_version = _declare_attack(client, session_id, "investigator-1")
    service = client.app.state.session_service
    pending_snapshot = _get_snapshot(client, session_id)

    with pytest.raises(ValueError, match="等待"):
        service.advance_combat_turn(
            session_id,
            AdvanceCombatTurnRequest(
                operator_id=KEEPER_ID,
                expected_state_version=pending_version,
            ),
        )
    with pytest.raises(ValueError, match="等待"):
        service.end_combat_context(
            session_id,
            EndCombatContextRequest(
                operator_id=KEEPER_ID,
                end_reason="deescalated",
                expected_state_version=pending_version,
            ),
        )
    with pytest.raises(PermissionError):
        service.resolve_investigator_npc_defense(
            session_id,
            InvestigatorNpcDefenseRequest(
                actor_id="investigator-2",
                defense_mode=AttackDefenseMode.DODGE,
                expected_state_version=pending_version,
            ),
        )
    assert _get_snapshot(client, session_id) == pending_snapshot

    _use_rolls(client, 40, 30)
    response = service.resolve_investigator_npc_defense(
        session_id,
        InvestigatorNpcDefenseRequest(
            actor_id="investigator-1",
            defense_mode=AttackDefenseMode.DODGE,
            expected_state_version=pending_version,
        ),
    )
    assert response.defense_target_value == 32
    assert response.attack_resolution == AttackResolution.DODGE_SUCCESS
    assert response.final_damage == 0
    after = _get_snapshot(client, session_id)
    assert after["combat_context"].get("pending_npc_attack") is None
    assert after["combat_context"]["current_turn_action_recorded"] is True
    assert after["character_states"]["investigator-1"]["current_hit_points"] == 11


def test_defeated_npc_is_skipped_when_keeper_advances_turn(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id = _start_active_session(client)
    _reveal_npc(client, session_id)
    version = _start_combat(client, session_id, starting_actor_id="investigator-1")
    _use_rolls(client, 20, 80)
    monkeypatch.setattr(
        session_service_module,
        "roll_damage_expression",
        lambda expression, *, db_expression=None, seed=None: 99,
    )
    service = client.app.state.session_service
    declaration = service.declare_investigator_npc_melee_attack(
        session_id,
        InvestigatorNpcMeleeAttackRequest(
            actor_id="investigator-1",
            target_npc_id=NPC_ID,
            expected_state_version=version,
        ),
    )
    attack = service.resolve_keeper_npc_melee_defense(
        session_id,
        KeeperNpcMeleeDefenseRequest(
            operator_id=KEEPER_ID,
            npc_id=NPC_ID,
            defense_mode=AttackDefenseMode.DODGE,
            expected_state_version=declaration.state_version,
            response_confirmed=True,
        ),
    )
    assert attack.target_defeated is True

    second_actor = service.advance_combat_turn(
        session_id,
        AdvanceCombatTurnRequest(
            operator_id=KEEPER_ID,
            expected_state_version=attack.state_version,
        ),
    )
    assert second_actor.combat_context.current_actor_id == "investigator-2"
    wrapped = service.advance_combat_turn(
        session_id,
        AdvanceCombatTurnRequest(
            operator_id=KEEPER_ID,
            expected_state_version=second_actor.state_version,
        ),
    )
    assert wrapped.combat_context.current_actor_id == "investigator-1"
    assert wrapped.combat_context.round_number == 2


def test_counterattack_damages_npc_and_modern_web_forms_keep_values_fixed(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id = _start_active_session(client)
    _reveal_npc(client, session_id)
    start_version = _start_combat(client, session_id, starting_actor_id=NPC_ID)

    keeper_page = client.get(f"/app/sessions/{session_id}/keeper")
    assert keeper_page.status_code == 200
    assert "声明 NPC 攻击并等待目标选择防御" in keeper_page.text
    assert "HP 12/12" in keeper_page.text
    assert COC7_COMBAT_RULE_REFERENCE in keeper_page.text
    assert NPC_SECRET not in keeper_page.text

    declared = client.post(
        f"/app/sessions/{session_id}/keeper/combat/npc-attack/declare",
        data={
            "operator_id": KEEPER_ID,
            "npc_id": NPC_ID,
            "target_actor_id": "investigator-1",
            "expected_state_version": start_version,
            "declaration_confirmed": "true",
        },
    )
    assert declared.status_code == 200, declared.text
    assert "NPC 攻击已声明" in declared.text

    player_page = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    assert player_page.status_code == 200
    assert "现在由你本人选择防御方式" in player_page.text
    assert "闪避（32）" in player_page.text
    assert 'name="counterattack_weapon_id"' in player_page.text
    assert "徒手 · 格斗（斗殴） 25 · 1d3+DB" in player_page.text
    assert "以所选人物卡武器反击" in player_page.text
    assert 'name="attack_target_value"' not in player_page.text
    assert 'name="defense_target_value"' not in player_page.text
    assert 'name="damage_expression"' not in player_page.text
    assert "HP 12/12" not in player_page.text
    assert NPC_SECRET not in player_page.text

    other_page = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-2"
    )
    assert "其他角色不能代答" in other_page.text
    assert 'name="defense_mode" value="dodge"' not in other_page.text

    _use_rolls(client, 80, 20)
    monkeypatch.setattr(
        session_service_module,
        "roll_damage_expression",
        lambda expression, *, db_expression=None, seed=None: 4,
    )
    defended = client.post(
        f"/app/sessions/{session_id}/investigator/investigator-1/npc-defense",
        data={
            "defense_mode": "counterattack",
            "expected_state_version": _get_snapshot(client, session_id)["state_version"],
        },
    )
    assert defended.status_code == 200, defended.text
    assert "NPC 攻击回应已结算" in defended.text
    assert "反击成功" in defended.text
    after = _get_snapshot(client, session_id)
    assert after["canonical_state"]["npc_runtime"][NPC_ID]["current_hit_points"] == 8

    before_legacy = _get_snapshot(client, session_id)
    legacy = client.post(
        f"/app/sessions/{session_id}/investigator/investigator-1/melee-attack",
        data={
            "melee_target_actor_id": "investigator-2",
            "attack_target_value": "99",
            "defense_target_value": "1",
        },
    )
    assert legacy.status_code == 409
    assert "不接受手填攻击或防御数值" in legacy.text
    assert _get_snapshot(client, session_id) == before_legacy
