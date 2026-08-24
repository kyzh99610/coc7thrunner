from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

import coc_runner.application.session_service as session_service_module
from coc_runner.application.dice_execution import LocalDiceExecutionBackend
from coc_runner.domain.canonical_state import NpcRuntimeState
from coc_runner.domain.combat import (
    COC7_FIREARM_RULE_REFERENCE,
    COC7_FIREARM_SHEET_REFERENCE,
    FirearmDefenseChoice,
    NpcAttackMode,
    resolve_firearm_dice_modifiers,
)
from coc_runner.domain.dice import D100Roll, evaluate_d100_roll
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    AdvanceCombatTurnRequest,
    CombatContext,
    EndCombatContextRequest,
    InvestigatorNpcDefenseRequest,
    InvestigatorNpcFirearmResponseRequest,
    KeeperCombatNpcDistanceRequest,
    KeeperNpcAttackDeclarationRequest,
    KeeperNpcFirearmAimRequest,
    KeeperNpcFirearmReloadRequest,
    KeeperNpcFirearmRepairRequest,
    KeeperNpcStateRequest,
    ScenarioNpcFirearmProfile,
    StartCombatContextRequest,
)
from coc_runner.domain.scenario_examples import fog_harbor_bells_payload
from tests.helpers import make_participant, make_scenario
from tests.test_session_import import KEEPER_ID, _get_snapshot


NPC_ID = "npc.firearm-threat"
NPC_NAME = "顾九"
NPC_SECRET = "KEEPER_ONLY_FIREARM_MOTIVE"
SCENE_ID = "scene.firearm-confrontation"
WEAPON_ID = "npc-weapon.gu-revolver"


def _scenario(
    *,
    starting_loaded_ammo: int = 6,
    starting_reserve_ammo: int = 12,
    firearm_profile: dict | None = None,
) -> dict:
    return make_scenario(
        start_scene_id=SCENE_ID,
        scenes=[
            {
                "scene_id": SCENE_ID,
                "title": "封锁仓库",
                "summary": "雨水敲击铁皮屋顶，仓库出口已被封住。",
                "phase": "confrontation",
                "revealed": True,
            }
        ],
        npcs=[
            {
                "npc_id": NPC_ID,
                "name": NPC_NAME,
                "role": "持枪看守",
                "initial_attitude": "hostile_and_cornered",
                "keeper_notes": [NPC_SECRET],
                "combat_profile": {
                    "strength": 55,
                    "constitution": 55,
                    "size": 55,
                    "dexterity": 55,
                    "fighting_brawl": 45,
                    "dodge": 27,
                    "attack_label": "枪托挥击",
                    "damage_expression": "1d3+db",
                    "firearm_profile": firearm_profile or {
                        "weapon_id": WEAPON_ID,
                        "name": "旧式 .32 左轮手枪",
                        "skill_name": "射击（手枪）",
                        "skill_value": 40,
                        "damage_expression": "1d8",
                        "base_range_yards": 15,
                        "impaling": True,
                        "attacks_per_round": "1(3)",
                        "magazine_capacity": 6,
                        "starting_loaded_ammo": starting_loaded_ammo,
                        "starting_reserve_ammo": starting_reserve_ammo,
                        "malfunction_threshold": 100,
                        "source_anchor": "COC七版规则空白卡.xlsx 人物卡!B54:AJ56",
                    },
                },
            }
        ],
    )


def _start_active_session(
    client: TestClient,
    *,
    scenario: dict | None = None,
) -> str:
    response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "枪战 Keeper",
            "keeper_id": KEEPER_ID,
            "scenario": scenario or _scenario(),
            "participants": [
                make_participant("investigator-1", "调查员甲"),
                make_participant("investigator-2", "调查员乙"),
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


def _reveal_and_start_combat(
    client: TestClient,
    session_id: str,
    *,
    distance_feet: int = 40,
    participant_npc_distance_feet: dict[str, dict[str, int]] | None = None,
) -> int:
    service = client.app.state.session_service
    version = _get_snapshot(client, session_id)["state_version"]
    revealed = service.update_keeper_npc_state(
        session_id,
        NPC_ID,
        KeeperNpcStateRequest(
            operator_id=KEEPER_ID,
            expected_state_version=version,
            stance="持枪守住仓库出口",
            known_to_investigators=True,
            present_in_current_scene=True,
            public_note="顾九亮出一把旧式左轮，但尚未扣动扳机。",
            update_confirmed=True,
        ),
    )
    started = service.start_combat_context(
        session_id,
        StartCombatContextRequest(
            operator_id=KEEPER_ID,
            npc_actor_ids=[NPC_ID],
            participant_npc_distance_feet=(
                participant_npc_distance_feet or {}
            ),
            npc_distance_feet=(
                {}
                if participant_npc_distance_feet is not None
                else {NPC_ID: distance_feet}
            ),
            starting_actor_id=NPC_ID,
            expected_state_version=revealed.state_version,
        ),
    )
    return started.state_version


def _declare_firearm_attack(
    client: TestClient,
    session_id: str,
    *,
    target_actor_id: str = "investigator-1",
    shot_count: int = 1,
) -> int:
    service = client.app.state.session_service
    version = _get_snapshot(client, session_id)["state_version"]
    response = service.declare_keeper_npc_attack(
        session_id,
        KeeperNpcAttackDeclarationRequest(
            operator_id=KEEPER_ID,
            npc_id=NPC_ID,
            target_actor_id=target_actor_id,
            attack_mode=NpcAttackMode.FIREARM,
            shot_count=shot_count,
            expected_state_version=version,
            declaration_confirmed=True,
        ),
    )
    return response.state_version


def _aim_firearm(
    client: TestClient,
    session_id: str,
    *,
    target_actor_id: str = "investigator-1",
) -> int:
    service = client.app.state.session_service
    version = _get_snapshot(client, session_id)["state_version"]
    response = service.aim_keeper_npc_firearm(
        session_id,
        KeeperNpcFirearmAimRequest(
            operator_id=KEEPER_ID,
            npc_id=NPC_ID,
            target_actor_id=target_actor_id,
            expected_state_version=version,
            aim_confirmed=True,
        ),
    )
    return response.state_version


def _use_rolls(client: TestClient, *totals: int) -> list[dict[str, int]]:
    remaining: Iterator[int] = iter(totals)
    calls: list[dict[str, int]] = []

    def roller(
        target: int,
        *,
        seed: int | None = None,
        bonus_dice: int = 0,
        penalty_dice: int = 0,
    ) -> D100Roll:
        total = next(remaining)
        calls.append(
            {
                "target": target,
                "bonus_dice": bonus_dice,
                "penalty_dice": penalty_dice,
            }
        )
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
    return calls


def _advance_to_next_npc_turn(
    client: TestClient,
    session_id: str,
    current_version: int,
) -> int:
    service = client.app.state.session_service
    for _ in range(3):
        advanced = service.advance_combat_turn(
            session_id,
            AdvanceCombatTurnRequest(
                operator_id=KEEPER_ID,
                expected_state_version=current_version,
            ),
        )
        current_version = advanced.state_version
    assert advanced.combat_context.current_actor_id == NPC_ID
    return current_version


def _malfunction_and_advance_to_npc_turn(
    client: TestClient,
    session_id: str,
) -> int:
    pending_version = _declare_firearm_attack(client, session_id)
    _use_rolls(client, 100)
    response = client.app.state.session_service.resolve_investigator_npc_firearm_response(
        session_id,
        InvestigatorNpcFirearmResponseRequest(
            actor_id="investigator-1",
            response_mode=FirearmDefenseChoice.DO_NOT_DIVE,
            expected_state_version=pending_version,
        ),
    )
    assert response.malfunctioned is True
    return _advance_to_next_npc_turn(client, session_id, response.state_version)


def test_npc_firearm_profile_and_runtime_are_rule_and_card_anchored(
    client: TestClient,
) -> None:
    profile = ScenarioNpcFirearmProfile(
        weapon_id=WEAPON_ID,
        name="旧式 .32 左轮手枪",
        skill_value=40,
        damage_expression="1d8",
        base_range_yards=15,
        impaling=True,
        attacks_per_round="1(3)",
        magazine_capacity=6,
        starting_loaded_ammo=6,
        starting_reserve_ammo=12,
        malfunction_threshold=100,
    )
    assert profile.skill_name == "射击（手枪）"
    assert "PDF p96-102" in COC7_FIREARM_RULE_REFERENCE
    assert "B54:AJ56" in COC7_FIREARM_SHEET_REFERENCE
    assert resolve_firearm_dice_modifiers(
        range_bonus_dice=1,
        aimed=False,
        multiple_shots=False,
        cover_penalty_dice=1,
    ).bonus_dice == 0
    with pytest.raises(ValueError, match="cannot exceed"):
        ScenarioNpcFirearmProfile(
            weapon_id=WEAPON_ID,
            name="错误弹仓",
            skill_value=40,
            damage_expression="1d8",
            base_range_yards=15,
            magazine_capacity=6,
            starting_loaded_ammo=7,
            malfunction_threshold=100,
        )

    session_id = _start_active_session(client)
    runtime = _get_snapshot(client, session_id)["canonical_state"]["npc_runtime"][NPC_ID]
    assert runtime["firearm_loaded_ammo"] == 6
    assert runtime["firearm_reserve_ammo"] == 12
    assert runtime.get("firearm_malfunctioned") is None

    fog_harbor = fog_harbor_bells_payload()
    antagonist = next(
        npc for npc in fog_harbor["npcs"] if npc["npc_id"] == "npc.fog_harbor.he"
    )
    firearm = antagonist["combat_profile"]["firearm_profile"]
    assert firearm["name"] == "旧式 .32 左轮手枪"
    assert firearm["starting_reserve_ammo"] == 12
    assert firearm["source_anchor"].endswith("人物卡!B54:AJ56")


def test_keeper_declares_card_backed_firearm_and_public_views_remain_safe(
    client: TestClient,
) -> None:
    session_id = _start_active_session(client)
    _reveal_and_start_combat(client, session_id)
    pending_version = _declare_firearm_attack(client, session_id)
    snapshot = _get_snapshot(client, session_id)
    pending = snapshot["combat_context"]["pending_npc_attack"]
    assert pending["attack_mode"] == NpcAttackMode.FIREARM.value
    assert pending["weapon_id"] == WEAPON_ID
    assert pending["distance_feet"] == 40
    assert pending.get("shot_count", 1) == 1
    assert snapshot["state_version"] == pending_version

    owner_page = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    assert owner_page.status_code == 200
    assert "正在向你开枪" in owner_page.text
    assert "卧倒寻找掩护（闪避" in owner_page.text
    assert "不卧倒，直接结算射击" in owner_page.text
    assert "枪击不能用反击或普通闪避回应" in owner_page.text
    assert 'name="skill_value"' not in owner_page.text
    assert 'name="damage_expression"' not in owner_page.text
    assert 'name="distance_feet"' not in owner_page.text
    assert 'name="firearm_loaded_ammo"' not in owner_page.text
    assert NPC_SECRET not in owner_page.text

    peer_page = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-2"
    )
    assert "其他角色不能代答" in peer_page.text
    assert 'name="response_mode" value="dive_for_cover"' not in peer_page.text
    player_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "investigator", "viewer_id": "investigator-1"},
    ).json()
    assert "firearm_loaded_ammo" not in str(player_state)
    assert NPC_SECRET not in str(player_state)


def test_npc_shotgun_uses_each_investigator_distance_damage_band(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    shotgun = {
        "weapon_id": WEAPON_ID,
        "name": "12 号霰弹枪（泵动）",
        "skill_name": "射击（步枪/霰弹枪）",
        "skill_value": 40,
        "damage_expression": "4d6",
        "base_range_yards": 10,
        "range_damage_bands": [
            {"maximum_range_yards": 10, "damage_expression": "4d6"},
            {"maximum_range_yards": 20, "damage_expression": "2d6"},
            {"maximum_range_yards": 50, "damage_expression": "1d6"},
        ],
        "impaling": False,
        "attacks_per_round": "1",
        "magazine_capacity": 5,
        "starting_loaded_ammo": 5,
        "starting_reserve_ammo": 5,
        "malfunction_threshold": 100,
        "source_anchor": "COC七版规则空白卡.xlsx 武器列表!B60:I60",
    }
    session_id = _start_active_session(
        client,
        scenario=_scenario(firearm_profile=shotgun),
    )
    _reveal_and_start_combat(
        client,
        session_id,
        participant_npc_distance_feet={
            "investigator-1": {NPC_ID: 30},
            "investigator-2": {NPC_ID: 150},
        },
    )
    keeper_page = client.get(f"/app/sessions/{session_id}/keeper")
    assert keeper_page.status_code == 200
    assert "伤害 4d6/2d6/1d6" in keeper_page.text
    assert "射程 10/20/50 码" in keeper_page.text
    damage_calls: list[tuple[str, str]] = []

    def roll_damage(
        expression: str,
        *,
        db_expression: str | None = None,
        seed: int | None = None,
    ) -> int:
        assert db_expression is None
        assert seed is None
        damage_calls.append(("roll", expression))
        return 1

    def maximum_damage(expression: str, *, db_expression: str | None = None) -> int:
        assert db_expression is None
        damage_calls.append(("maximum", expression))
        return 1

    monkeypatch.setattr(session_service_module, "roll_damage_expression", roll_damage)
    monkeypatch.setattr(session_service_module, "maximum_damage_expression", maximum_damage)

    near_pending_version = _declare_firearm_attack(
        client,
        session_id,
        target_actor_id="investigator-1",
    )
    _use_rolls(client, 30)
    near = client.app.state.session_service.resolve_investigator_npc_firearm_response(
        session_id,
        InvestigatorNpcFirearmResponseRequest(
            actor_id="investigator-1",
            response_mode=FirearmDefenseChoice.DO_NOT_DIVE,
            expected_state_version=near_pending_version,
        ),
    )

    assert near.damage_expression == "4d6"
    assert near.damage_range_maximum_yards == 10
    assert near.final_damage == 1
    next_npc_version = _advance_to_next_npc_turn(
        client,
        session_id,
        near.state_version,
    )
    far_pending = client.app.state.session_service.declare_keeper_npc_attack(
        session_id,
        KeeperNpcAttackDeclarationRequest(
            operator_id=KEEPER_ID,
            npc_id=NPC_ID,
            target_actor_id="investigator-2",
            attack_mode=NpcAttackMode.FIREARM,
            shot_count=1,
            expected_state_version=next_npc_version,
            declaration_confirmed=True,
        ),
    )
    _use_rolls(client, 1)
    far = client.app.state.session_service.resolve_investigator_npc_firearm_response(
        session_id,
        InvestigatorNpcFirearmResponseRequest(
            actor_id="investigator-2",
            response_mode=FirearmDefenseChoice.DO_NOT_DIVE,
            expected_state_version=far_pending.state_version,
        ),
    )

    assert far.damage_expression == "1d6"
    assert far.damage_range_maximum_yards == 50
    assert far.final_damage == 1
    assert damage_calls == [("roll", "4d6"), ("maximum", "1d6")]
    event = _get_snapshot(client, session_id)["timeline"][-1]
    assert event["structured_payload"]["damage_expression"] == "1d6"
    assert event["structured_payload"]["damage_range_maximum_yards"] == 50
    assert "按 50 码档结算 1d6 伤害" in event["text"]
    assert NPC_SECRET not in str(event)


def test_keeper_declares_card_bounded_multiple_shots_and_target_sees_count(
    client: TestClient,
) -> None:
    session_id = _start_active_session(client)
    _reveal_and_start_combat(client, session_id)
    pending_version = _declare_firearm_attack(client, session_id, shot_count=3)
    snapshot = _get_snapshot(client, session_id)
    pending = snapshot["combat_context"]["pending_npc_attack"]
    assert pending["shot_count"] == 3
    assert snapshot["state_version"] == pending_version
    declaration = snapshot["timeline"][-1]
    assert "连续射击 3 发" in declaration["text"]
    assert declaration["structured_payload"]["shot_count"] == 3
    assert "firearm_loaded_ammo" not in declaration["structured_payload"]

    owner_page = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    assert owner_page.status_code == 200
    assert "连续 3 发" in owner_page.text
    assert "对整组射击卧倒寻找掩护" in owner_page.text
    assert "成功会让每一发增加 1 个惩罚骰" in owner_page.text
    peer_page = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-2"
    )
    assert "其他角色不能代答" in peer_page.text
    assert 'name="response_mode" value="dive_for_cover"' not in peer_page.text


def test_keeper_npc_aim_applies_only_to_first_shot_against_same_target(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id = _start_active_session(client)
    _reveal_and_start_combat(client, session_id)
    aimed_version = _aim_firearm(client, session_id)
    aimed_snapshot = _get_snapshot(client, session_id)
    aimed_runtime = aimed_snapshot["canonical_state"]["npc_runtime"][NPC_ID]
    assert aimed_runtime["firearm_aimed_target_actor_id"] == "investigator-1"
    assert aimed_snapshot["combat_context"]["current_turn_action_recorded"] is True
    aim_event = aimed_snapshot["timeline"][-1]
    assert "完整行动" in aim_event["text"]
    assert "首枪获得 1 个奖励骰" in aim_event["text"]
    assert aim_event["structured_payload"] == {
        "control_type": "keeper_npc_firearm_aim",
        "npc_id": NPC_ID,
        "target_actor_id": "investigator-1",
        "weapon_id": WEAPON_ID,
        "rules_reference": COC7_FIREARM_RULE_REFERENCE,
    }
    player_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "investigator", "viewer_id": "investigator-1"},
    ).json()
    assert "firearm_aimed_target_actor_id" not in str(player_state)
    assert "firearm_loaded_ammo" not in str(player_state)

    next_npc_version = _advance_to_next_npc_turn(
        client,
        session_id,
        aimed_version,
    )
    declared = client.app.state.session_service.declare_keeper_npc_attack(
        session_id,
        KeeperNpcAttackDeclarationRequest(
            operator_id=KEEPER_ID,
            npc_id=NPC_ID,
            target_actor_id="investigator-1",
            attack_mode=NpcAttackMode.FIREARM,
            shot_count=3,
            expected_state_version=next_npc_version,
            declaration_confirmed=True,
        ),
    )
    assert declared.pending_attack.aim_bonus_applies is True
    declared_snapshot = _get_snapshot(client, session_id)
    assert declared_snapshot["canonical_state"]["npc_runtime"][NPC_ID].get(
        "firearm_aimed_target_actor_id"
    ) is None
    assert "首枪使用上一行动建立的瞄准奖励" in declared.message

    calls = _use_rolls(client, 30, 80, 80)
    monkeypatch.setattr(
        session_service_module,
        "roll_damage_expression",
        lambda expression, *, db_expression=None, seed=None: 2,
    )
    response = client.app.state.session_service.resolve_investigator_npc_firearm_response(
        session_id,
        InvestigatorNpcFirearmResponseRequest(
            actor_id="investigator-1",
            response_mode=FirearmDefenseChoice.DO_NOT_DIVE,
            expected_state_version=declared.state_version,
        ),
    )

    assert response.aim_bonus_used is True
    assert response.shots_fired == 3
    assert response.hit_count == 1
    assert calls == [
        {"target": 40, "bonus_dice": 0, "penalty_dice": 0},
        {"target": 40, "bonus_dice": 0, "penalty_dice": 1},
        {"target": 40, "bonus_dice": 0, "penalty_dice": 1},
    ]
    resolved_snapshot = _get_snapshot(client, session_id)
    public_payload = resolved_snapshot["timeline"][-1]["structured_payload"]
    assert public_payload["aim_bonus_used"] is True
    assert "shot_roll_totals" not in public_payload
    assert resolved_snapshot["canonical_state"]["npc_runtime"][NPC_ID][
        "firearm_loaded_ammo"
    ] == 3


def test_npc_aim_does_not_follow_a_different_target(
    client: TestClient,
) -> None:
    session_id = _start_active_session(client)
    _reveal_and_start_combat(client, session_id)
    aimed_version = _aim_firearm(client, session_id, target_actor_id="investigator-1")
    next_npc_version = _advance_to_next_npc_turn(client, session_id, aimed_version)
    declared = client.app.state.session_service.declare_keeper_npc_attack(
        session_id,
        KeeperNpcAttackDeclarationRequest(
            operator_id=KEEPER_ID,
            npc_id=NPC_ID,
            target_actor_id="investigator-2",
            attack_mode=NpcAttackMode.FIREARM,
            expected_state_version=next_npc_version,
            declaration_confirmed=True,
        ),
    )
    assert declared.pending_attack.aim_bonus_applies is False
    assert _get_snapshot(client, session_id)["canonical_state"]["npc_runtime"][
        NPC_ID
    ].get("firearm_aimed_target_actor_id") is None

    calls = _use_rolls(client, 30)
    response = client.app.state.session_service.resolve_investigator_npc_firearm_response(
        session_id,
        InvestigatorNpcFirearmResponseRequest(
            actor_id="investigator-2",
            response_mode=FirearmDefenseChoice.DO_NOT_DIVE,
            expected_state_version=declared.state_version,
        ),
    )
    assert response.aim_bonus_used is False
    assert calls == [{"target": 40, "bonus_dice": 0, "penalty_dice": 0}]


def test_npc_other_actions_and_combat_end_clear_stored_aim(
    client: TestClient,
) -> None:
    session_id = _start_active_session(
        client,
        scenario=_scenario(starting_loaded_ammo=4),
    )
    _reveal_and_start_combat(client, session_id)
    aimed_version = _aim_firearm(client, session_id)
    next_npc_version = _advance_to_next_npc_turn(client, session_id, aimed_version)
    reloaded = client.app.state.session_service.reload_keeper_npc_firearm(
        session_id,
        KeeperNpcFirearmReloadRequest(
            operator_id=KEEPER_ID,
            npc_id=NPC_ID,
            expected_state_version=next_npc_version,
            reload_confirmed=True,
        ),
    )
    assert reloaded.loaded_ammo == 6
    assert _get_snapshot(client, session_id)["canonical_state"]["npc_runtime"][
        NPC_ID
    ].get("firearm_aimed_target_actor_id") is None

    second_session_id = _start_active_session(client)
    _reveal_and_start_combat(client, second_session_id)
    second_aimed_version = _aim_firearm(client, second_session_id)
    ended = client.app.state.session_service.end_combat_context(
        second_session_id,
        EndCombatContextRequest(
            operator_id=KEEPER_ID,
            end_reason="deescalated",
            expected_state_version=second_aimed_version,
        ),
    )
    assert ended.combat_context.status.value == "resolved"
    assert _get_snapshot(client, second_session_id)["canonical_state"][
        "npc_runtime"
    ][NPC_ID].get("firearm_aimed_target_actor_id") is None

    third_session_id = _start_active_session(client)
    _reveal_and_start_combat(client, third_session_id)
    third_aimed_version = _aim_firearm(client, third_session_id)
    third_npc_version = _advance_to_next_npc_turn(
        client,
        third_session_id,
        third_aimed_version,
    )
    declared_melee = client.app.state.session_service.declare_keeper_npc_attack(
        third_session_id,
        KeeperNpcAttackDeclarationRequest(
            operator_id=KEEPER_ID,
            npc_id=NPC_ID,
            target_actor_id="investigator-1",
            attack_mode=NpcAttackMode.MELEE,
            expected_state_version=third_npc_version,
            declaration_confirmed=True,
        ),
    )
    assert declared_melee.pending_attack.aim_bonus_applies is False
    assert _get_snapshot(client, third_session_id)["canonical_state"][
        "npc_runtime"
    ][NPC_ID].get("firearm_aimed_target_actor_id") is None


def test_no_dive_single_shot_uses_npc_profile_and_applies_wound(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id = _start_active_session(client)
    _reveal_and_start_combat(client, session_id)
    pending_version = _declare_firearm_attack(client, session_id)
    calls = _use_rolls(client, 20)
    monkeypatch.setattr(
        session_service_module,
        "roll_damage_expression",
        lambda expression, *, db_expression=None, seed=None: 4,
    )

    response = client.app.state.session_service.resolve_investigator_npc_firearm_response(
        session_id,
        InvestigatorNpcFirearmResponseRequest(
            actor_id="investigator-1",
            response_mode=FirearmDefenseChoice.DO_NOT_DIVE,
            expected_state_version=pending_version,
        ),
    )

    assert response.success is True
    assert response.dodge_roll is None
    assert response.final_damage == 4
    assert response.hp_before == 11
    assert response.hp_after == 7
    assert calls == [{"target": 40, "bonus_dice": 0, "penalty_dice": 0}]
    snapshot = _get_snapshot(client, session_id)
    runtime = snapshot["canonical_state"]["npc_runtime"][NPC_ID]
    assert runtime["firearm_loaded_ammo"] == 5
    assert snapshot["combat_context"].get("forfeited_action_counts") is None
    assert snapshot["combat_context"]["current_turn_action_recorded"] is True


def test_multiple_npc_shots_apply_penalty_and_resolve_each_round(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id = _start_active_session(client)
    _reveal_and_start_combat(client, session_id)
    pending_version = _declare_firearm_attack(client, session_id, shot_count=3)
    calls = _use_rolls(client, 30, 80, 30)
    monkeypatch.setattr(
        session_service_module,
        "roll_damage_expression",
        lambda expression, *, db_expression=None, seed=None: 2,
    )

    response = client.app.state.session_service.resolve_investigator_npc_firearm_response(
        session_id,
        InvestigatorNpcFirearmResponseRequest(
            actor_id="investigator-1",
            response_mode=FirearmDefenseChoice.DO_NOT_DIVE,
            expected_state_version=pending_version,
        ),
    )

    assert response.shots_requested == 3
    assert response.shots_fired == 3
    assert response.hit_count == 2
    assert response.multiple_shot_penalty_applied is True
    assert [shot.roll.total for shot in response.shot_results] == [30, 80, 30]
    assert [shot.success for shot in response.shot_results] == [True, False, True]
    assert response.attack_roll == response.shot_results[0].roll
    assert response.final_damage == 4
    assert response.hp_before == 11
    assert response.hp_after == 7
    assert calls == [
        {"target": 40, "bonus_dice": 0, "penalty_dice": 1},
        {"target": 40, "bonus_dice": 0, "penalty_dice": 1},
        {"target": 40, "bonus_dice": 0, "penalty_dice": 1},
    ]
    snapshot = _get_snapshot(client, session_id)
    runtime = snapshot["canonical_state"]["npc_runtime"][NPC_ID]
    assert runtime["firearm_loaded_ammo"] == 3
    public_payload = snapshot["timeline"][-1]["structured_payload"]
    assert public_payload["shots_requested"] == 3
    assert public_payload["shots_fired"] == 3
    assert public_payload["hit_count"] == 2
    assert public_payload["multiple_shot_penalty_applied"] is True
    assert all("roll_total" not in shot for shot in public_payload["shot_results"])
    assert snapshot["audit_log"][-1]["details"]["shot_roll_totals"] == [
        30,
        80,
        30,
    ]


def test_later_light_firearm_hit_does_not_clear_existing_heavy_wound(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id = _start_active_session(client)
    _reveal_and_start_combat(client, session_id)
    pending_version = _declare_firearm_attack(client, session_id, shot_count=2)
    _use_rolls(client, 30, 30)
    damages: Iterator[int] = iter((6, 2))
    monkeypatch.setattr(
        session_service_module,
        "roll_damage_expression",
        lambda expression, *, db_expression=None, seed=None: next(damages),
    )

    response = client.app.state.session_service.resolve_investigator_npc_firearm_response(
        session_id,
        InvestigatorNpcFirearmResponseRequest(
            actor_id="investigator-1",
            response_mode=FirearmDefenseChoice.DO_NOT_DIVE,
            expected_state_version=pending_version,
        ),
    )

    assert response.shots_fired == 2
    assert response.final_damage == 8
    assert response.hp_after == 3
    snapshot = _get_snapshot(client, session_id)
    state = snapshot["character_states"]["investigator-1"]
    assert state["heavy_wound_active"] is True
    assert state.get("is_unconscious") is not True
    assert state.get("is_dying") is not True
    assert len(snapshot["progress_state"]["queued_kp_prompts"]) == 1


def test_later_light_hit_at_zero_hp_keeps_prior_heavy_wound_dying_state(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id = _start_active_session(client)
    _reveal_and_start_combat(client, session_id)
    pending_version = _declare_firearm_attack(client, session_id, shot_count=3)
    calls = _use_rolls(client, 30, 30)
    damages: Iterator[int] = iter((6, 5))
    monkeypatch.setattr(
        session_service_module,
        "roll_damage_expression",
        lambda expression, *, db_expression=None, seed=None: next(damages),
    )

    response = client.app.state.session_service.resolve_investigator_npc_firearm_response(
        session_id,
        InvestigatorNpcFirearmResponseRequest(
            actor_id="investigator-1",
            response_mode=FirearmDefenseChoice.DO_NOT_DIVE,
            expected_state_version=pending_version,
        ),
    )

    assert response.shots_fired == 2
    assert response.hp_after == 0
    assert len(calls) == 2
    snapshot = _get_snapshot(client, session_id)
    state = snapshot["character_states"]["investigator-1"]
    assert state["heavy_wound_active"] is True
    assert state["is_unconscious"] is True
    assert state["is_dying"] is True
    assert state["rescue_window_open"] is True
    prompts = snapshot["progress_state"]["queued_kp_prompts"]
    assert len(prompts) == 1
    assert "濒死状态" in prompts[0]["prompt_text"]
    assert "造成 5 点伤害" in prompts[0]["trigger_reason"]


def test_successful_dive_applies_cover_penalty_to_every_npc_shot(
    client: TestClient,
) -> None:
    session_id = _start_active_session(client)
    _reveal_and_start_combat(client, session_id)
    pending_version = _declare_firearm_attack(client, session_id, shot_count=3)
    calls = _use_rolls(client, 20, 80, 80, 80)

    response = client.app.state.session_service.resolve_investigator_npc_firearm_response(
        session_id,
        InvestigatorNpcFirearmResponseRequest(
            actor_id="investigator-1",
            response_mode=FirearmDefenseChoice.DIVE_FOR_COVER,
            expected_state_version=pending_version,
        ),
    )

    assert response.dive_for_cover_succeeded is True
    assert response.next_action_forfeited is True
    assert response.shots_fired == 3
    assert response.hit_count == 0
    assert calls == [
        {"target": 32, "bonus_dice": 0, "penalty_dice": 0},
        {"target": 40, "bonus_dice": 0, "penalty_dice": 2},
        {"target": 40, "bonus_dice": 0, "penalty_dice": 2},
        {"target": 40, "bonus_dice": 0, "penalty_dice": 2},
    ]
    assert _get_snapshot(client, session_id)["combat_context"][
        "forfeited_action_counts"
    ] == {"investigator-1": 1}


def test_multiple_npc_shots_stop_on_malfunction_and_consume_attempted_ammo(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id = _start_active_session(client)
    _reveal_and_start_combat(client, session_id)
    pending_version = _declare_firearm_attack(client, session_id, shot_count=3)
    calls = _use_rolls(client, 30, 100)
    monkeypatch.setattr(
        session_service_module,
        "roll_damage_expression",
        lambda expression, *, db_expression=None, seed=None: 2,
    )

    response = client.app.state.session_service.resolve_investigator_npc_firearm_response(
        session_id,
        InvestigatorNpcFirearmResponseRequest(
            actor_id="investigator-1",
            response_mode=FirearmDefenseChoice.DO_NOT_DIVE,
            expected_state_version=pending_version,
        ),
    )

    assert response.shots_requested == 3
    assert response.shots_fired == 2
    assert response.hit_count == 1
    assert response.malfunctioned is True
    assert [shot.malfunctioned for shot in response.shot_results] == [False, True]
    assert len(calls) == 2
    runtime = _get_snapshot(client, session_id)["canonical_state"]["npc_runtime"][
        NPC_ID
    ]
    assert runtime["firearm_loaded_ammo"] == 4
    assert runtime["firearm_malfunctioned"] is True
    assert runtime.get("firearm_repair_actions_remaining") is None


def test_multiple_npc_shots_stop_when_target_loses_action_capacity(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id = _start_active_session(client)
    _reveal_and_start_combat(client, session_id)
    pending_version = _declare_firearm_attack(client, session_id, shot_count=3)
    calls = _use_rolls(client, 30)
    monkeypatch.setattr(
        session_service_module,
        "roll_damage_expression",
        lambda expression, *, db_expression=None, seed=None: 20,
    )

    response = client.app.state.session_service.resolve_investigator_npc_firearm_response(
        session_id,
        InvestigatorNpcFirearmResponseRequest(
            actor_id="investigator-1",
            response_mode=FirearmDefenseChoice.DO_NOT_DIVE,
            expected_state_version=pending_version,
        ),
    )

    assert response.shots_requested == 3
    assert response.shots_fired == 1
    assert response.hit_count == 1
    assert response.hp_after == 0
    assert response.kp_follow_up_required is True
    assert len(calls) == 1
    snapshot = _get_snapshot(client, session_id)
    assert snapshot["canonical_state"]["npc_runtime"][NPC_ID][
        "firearm_loaded_ammo"
    ] == 5
    assert len(snapshot["progress_state"]["queued_kp_prompts"]) == 1


def test_successful_dive_penalizes_shot_and_skips_exactly_next_action(
    client: TestClient,
) -> None:
    session_id = _start_active_session(client)
    _reveal_and_start_combat(client, session_id)
    pending_version = _declare_firearm_attack(client, session_id)
    calls = _use_rolls(client, 20, 80)

    response = client.app.state.session_service.resolve_investigator_npc_firearm_response(
        session_id,
        InvestigatorNpcFirearmResponseRequest(
            actor_id="investigator-1",
            response_mode=FirearmDefenseChoice.DIVE_FOR_COVER,
            expected_state_version=pending_version,
        ),
    )

    assert response.dive_for_cover_succeeded is True
    assert response.next_action_forfeited is True
    assert response.success is False
    assert response.attack_roll.penalty_dice == 1
    assert calls == [
        {"target": 32, "bonus_dice": 0, "penalty_dice": 0},
        {"target": 40, "bonus_dice": 0, "penalty_dice": 1},
    ]
    snapshot = _get_snapshot(client, session_id)
    assert snapshot["combat_context"]["forfeited_action_counts"] == {
        "investigator-1": 1
    }

    advanced = client.app.state.session_service.advance_combat_turn(
        session_id,
        AdvanceCombatTurnRequest(
            operator_id=KEEPER_ID,
            expected_state_version=response.state_version,
        ),
    )
    assert advanced.combat_context.current_actor_id == "investigator-2"
    assert advanced.combat_context.round_number == 2
    assert advanced.combat_context.forfeited_action_counts == {}
    timeline = _get_snapshot(client, session_id)["timeline"]
    skipped_event = next(
        event
        for event in reversed(timeline)
        if event.get("structured_payload", {}).get("control_type")
        == "combat_forfeited_action_consumed"
    )
    assert skipped_event["structured_payload"]["actor_ids"] == ["investigator-1"]
    assert "本次攻击或行动被跳过" in skipped_event["text"]


def test_failed_dive_does_not_penalize_shot_but_still_forfeits_action(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id = _start_active_session(client)
    _reveal_and_start_combat(client, session_id)
    pending_version = _declare_firearm_attack(client, session_id)
    calls = _use_rolls(client, 80, 20)
    monkeypatch.setattr(
        session_service_module,
        "roll_damage_expression",
        lambda expression, *, db_expression=None, seed=None: 3,
    )

    response = client.app.state.session_service.resolve_investigator_npc_firearm_response(
        session_id,
        InvestigatorNpcFirearmResponseRequest(
            actor_id="investigator-1",
            response_mode=FirearmDefenseChoice.DIVE_FOR_COVER,
            expected_state_version=pending_version,
        ),
    )

    assert response.dive_for_cover_succeeded is False
    assert response.next_action_forfeited is True
    assert response.success is True
    assert response.final_damage == 3
    assert response.attack_roll.penalty_dice == 0
    assert calls[1] == {"target": 40, "bonus_dice": 0, "penalty_dice": 0}
    assert _get_snapshot(client, session_id)["combat_context"][
        "forfeited_action_counts"
    ] == {"investigator-1": 1}


def test_wrong_actor_wrong_response_path_and_stale_replay_fail_closed(
    client: TestClient,
) -> None:
    session_id = _start_active_session(client)
    _reveal_and_start_combat(client, session_id)
    pending_version = _declare_firearm_attack(client, session_id)
    service = client.app.state.session_service
    before = _get_snapshot(client, session_id)

    with pytest.raises(PermissionError):
        service.resolve_investigator_npc_firearm_response(
            session_id,
            InvestigatorNpcFirearmResponseRequest(
                actor_id="investigator-2",
                response_mode=FirearmDefenseChoice.DO_NOT_DIVE,
                expected_state_version=pending_version,
            ),
        )
    with pytest.raises(ValueError, match="枪械攻击"):
        service.resolve_investigator_npc_defense(
            session_id,
            InvestigatorNpcDefenseRequest(
                actor_id="investigator-1",
                defense_mode="counterattack",
                expected_state_version=pending_version,
            ),
        )
    assert _get_snapshot(client, session_id) == before

    _use_rolls(client, 80)
    resolved = service.resolve_investigator_npc_firearm_response(
        session_id,
        InvestigatorNpcFirearmResponseRequest(
            actor_id="investigator-1",
            response_mode=FirearmDefenseChoice.DO_NOT_DIVE,
            expected_state_version=pending_version,
        ),
    )
    after = _get_snapshot(client, session_id)
    with pytest.raises(ConflictError):
        service.resolve_investigator_npc_firearm_response(
            session_id,
            InvestigatorNpcFirearmResponseRequest(
                actor_id="investigator-1",
                response_mode=FirearmDefenseChoice.DO_NOT_DIVE,
                expected_state_version=pending_version,
            ),
        )
    assert after["state_version"] == resolved.state_version
    assert _get_snapshot(client, session_id) == after


def test_out_of_range_declaration_and_malfunction_fail_closed(
    client: TestClient,
) -> None:
    session_id = _start_active_session(client)
    _reveal_and_start_combat(client, session_id, distance_feet=181)
    before = _get_snapshot(client, session_id)
    with pytest.raises(ValueError, match="超出"):
        _declare_firearm_attack(client, session_id)
    assert _get_snapshot(client, session_id) == before

    valid_session = _start_active_session(client)
    _reveal_and_start_combat(client, valid_session)
    pending_version = _declare_firearm_attack(client, valid_session)
    _use_rolls(client, 100)
    response = client.app.state.session_service.resolve_investigator_npc_firearm_response(
        valid_session,
        InvestigatorNpcFirearmResponseRequest(
            actor_id="investigator-1",
            response_mode=FirearmDefenseChoice.DO_NOT_DIVE,
            expected_state_version=pending_version,
        ),
    )
    assert response.malfunctioned is True
    assert response.success is False
    assert response.final_damage == 0
    runtime = _get_snapshot(client, valid_session)["canonical_state"]["npc_runtime"][
        NPC_ID
    ]
    assert runtime["firearm_loaded_ammo"] == 5
    assert runtime["firearm_malfunctioned"] is True

    current_version = response.state_version
    service = client.app.state.session_service
    for _ in range(3):
        advanced = service.advance_combat_turn(
            valid_session,
            AdvanceCombatTurnRequest(
                operator_id=KEEPER_ID,
                expected_state_version=current_version,
            ),
        )
        current_version = advanced.state_version
    assert advanced.combat_context.current_actor_id == NPC_ID
    with pytest.raises(ConflictError, match="故障"):
        _declare_firearm_attack(client, valid_session)


def test_npc_firearm_aim_failures_do_not_mutate_session(
    client: TestClient,
) -> None:
    session_id = _start_active_session(client)
    version = _reveal_and_start_combat(client, session_id)
    service = client.app.state.session_service
    before = _get_snapshot(client, session_id)

    with pytest.raises(ValueError, match="明确确认"):
        service.aim_keeper_npc_firearm(
            session_id,
            KeeperNpcFirearmAimRequest(
                operator_id=KEEPER_ID,
                npc_id=NPC_ID,
                target_actor_id="investigator-1",
                expected_state_version=version,
                aim_confirmed=False,
            ),
        )
    with pytest.raises(PermissionError):
        service.aim_keeper_npc_firearm(
            session_id,
            KeeperNpcFirearmAimRequest(
                operator_id="not-the-keeper",
                npc_id=NPC_ID,
                target_actor_id="investigator-1",
                expected_state_version=version,
                aim_confirmed=True,
            ),
        )
    with pytest.raises(ValueError, match="不属于当前会话"):
        service.aim_keeper_npc_firearm(
            session_id,
            KeeperNpcFirearmAimRequest(
                operator_id=KEEPER_ID,
                npc_id=NPC_ID,
                target_actor_id="missing-investigator",
                expected_state_version=version,
                aim_confirmed=True,
            ),
        )
    with pytest.raises(ConflictError):
        service.aim_keeper_npc_firearm(
            session_id,
            KeeperNpcFirearmAimRequest(
                operator_id=KEEPER_ID,
                npc_id=NPC_ID,
                target_actor_id="investigator-1",
                expected_state_version=version - 1,
                aim_confirmed=True,
            ),
        )
    assert _get_snapshot(client, session_id) == before

    empty_session_id = _start_active_session(
        client,
        scenario=_scenario(starting_loaded_ammo=0),
    )
    empty_version = _reveal_and_start_combat(client, empty_session_id)
    empty_before = _get_snapshot(client, empty_session_id)
    with pytest.raises(ConflictError, match="没有装填弹药"):
        service.aim_keeper_npc_firearm(
            empty_session_id,
            KeeperNpcFirearmAimRequest(
                operator_id=KEEPER_ID,
                npc_id=NPC_ID,
                target_actor_id="investigator-1",
                expected_state_version=empty_version,
                aim_confirmed=True,
            ),
        )
    assert _get_snapshot(client, empty_session_id) == empty_before


def test_npc_shot_count_over_card_rate_ammo_or_melee_shape_fails_without_mutation(
    client: TestClient,
) -> None:
    service = client.app.state.session_service
    rate_session = _start_active_session(client)
    rate_version = _reveal_and_start_combat(client, rate_session)
    rate_before = _get_snapshot(client, rate_session)
    with pytest.raises(ValueError, match="最多射击 3 发"):
        service.declare_keeper_npc_attack(
            rate_session,
            KeeperNpcAttackDeclarationRequest(
                operator_id=KEEPER_ID,
                npc_id=NPC_ID,
                target_actor_id="investigator-1",
                attack_mode=NpcAttackMode.FIREARM,
                shot_count=4,
                expected_state_version=rate_version,
                declaration_confirmed=True,
            ),
        )
    with pytest.raises(ValueError, match="近战攻击不能声明"):
        service.declare_keeper_npc_attack(
            rate_session,
            KeeperNpcAttackDeclarationRequest(
                operator_id=KEEPER_ID,
                npc_id=NPC_ID,
                target_actor_id="investigator-1",
                attack_mode=NpcAttackMode.MELEE,
                shot_count=2,
                expected_state_version=rate_version,
                declaration_confirmed=True,
            ),
        )
    assert _get_snapshot(client, rate_session) == rate_before

    ammo_session = _start_active_session(
        client,
        scenario=_scenario(starting_loaded_ammo=2),
    )
    ammo_version = _reveal_and_start_combat(client, ammo_session)
    ammo_before = _get_snapshot(client, ammo_session)
    with pytest.raises(ConflictError, match="没有足够弹药"):
        service.declare_keeper_npc_attack(
            ammo_session,
            KeeperNpcAttackDeclarationRequest(
                operator_id=KEEPER_ID,
                npc_id=NPC_ID,
                target_actor_id="investigator-1",
                attack_mode=NpcAttackMode.FIREARM,
                shot_count=3,
                expected_state_version=ammo_version,
                declaration_confirmed=True,
            ),
        )
    assert _get_snapshot(client, ammo_session) == ammo_before


def test_web_firearm_response_uses_safe_fixed_fields_only(
    client: TestClient,
) -> None:
    session_id = _start_active_session(client)
    start_version = _reveal_and_start_combat(client, session_id)
    keeper_page = client.get(f"/app/sessions/{session_id}/keeper")
    assert keeper_page.status_code == 200
    assert "声明 NPC 枪击并等待目标决定是否卧倒" in keeper_page.text
    assert "旧式 .32 左轮手枪" in keeper_page.text
    assert "每轮 1(3)" in keeper_page.text
    assert "装填 6/6" in keeper_page.text
    assert 'name="shot_count"' in keeper_page.text
    assert '<option value="3">3 发</option>' in keeper_page.text
    assert 'action="/app/sessions/' in keeper_page.text
    assert '/keeper/combat/npc-firearm/aim"' in keeper_page.text
    assert "用完整行动瞄准 NPC 枪械" in keeper_page.text
    assert "仅首枪获得 1 个奖励骰" in keeper_page.text
    assert 'name="skill_value"' not in keeper_page.text

    declared = client.post(
        f"/app/sessions/{session_id}/keeper/combat/npc-attack/declare",
        data={
            "operator_id": KEEPER_ID,
            "npc_id": NPC_ID,
            "target_actor_id": "investigator-1",
            "attack_mode": "firearm",
            "shot_count": "3",
            "expected_state_version": start_version,
            "declaration_confirmed": "true",
        },
    )
    assert declared.status_code == 200, declared.text
    assert "连续射击 3 发" in declared.text

    _use_rolls(client, 80, 80, 80)
    current_version = _get_snapshot(client, session_id)["state_version"]
    resolved = client.post(
        f"/app/sessions/{session_id}/investigator/investigator-1/npc-firearm-response",
        data={
            "response_mode": "do_not_dive",
            "expected_state_version": current_version,
            "skill_value": "99",
            "damage_expression": "99d99",
            "distance_feet": "0",
            "firearm_loaded_ammo": "500",
            "shot_count": "1",
        },
    )
    assert resolved.status_code == 200, resolved.text
    assert "NPC 枪械攻击回应" not in resolved.text
    assert "不卧倒" in resolved.text
    assert "连续射击（声明 3 发，实际 3 发）" in resolved.text
    assert "本回合 NPC 枪击已结算" in resolved.text
    assert "射击：声明 3 发 · 实际 3 发 · 命中 0 发" in resolved.text
    assert "第 1 发：命中 否 · 伤害 0 · 故障 否" in resolved.text
    assert "NPC 的精确技能值、弹药余量与 Keeper-only 资料不会在这里显示" in resolved.text
    assert "射击（手枪） 40" not in resolved.text
    assert "弹仓剩余" not in resolved.text
    snapshot = _get_snapshot(client, session_id)
    assert snapshot["canonical_state"]["npc_runtime"][NPC_ID][
        "firearm_loaded_ammo"
    ] == 3
    assert snapshot["combat_context"]["current_turn_action_recorded"] is True
    assert NPC_SECRET not in resolved.text


def test_web_npc_firearm_aim_round_trip_is_public_safe(
    client: TestClient,
) -> None:
    session_id = _start_active_session(client)
    start_version = _reveal_and_start_combat(client, session_id)
    aimed = client.post(
        f"/app/sessions/{session_id}/keeper/combat/npc-firearm/aim",
        data={
            "operator_id": KEEPER_ID,
            "npc_id": NPC_ID,
            "target_actor_id": "investigator-1",
            "expected_state_version": start_version,
            "aim_confirmed": "true",
            "skill_value": "99",
            "firearm_loaded_ammo": "500",
        },
    )
    assert aimed.status_code == 200, aimed.text
    assert "NPC 枪械瞄准已记录" in aimed.text
    assert "若下一次射击同一目标" in aimed.text
    assert "射击（手枪） 40" not in aimed.text
    assert "装填 500" not in aimed.text
    aimed_version = _get_snapshot(client, session_id)["state_version"]
    next_npc_version = _advance_to_next_npc_turn(
        client,
        session_id,
        aimed_version,
    )

    keeper_page = client.get(f"/app/sessions/{session_id}/keeper")
    assert keeper_page.status_code == 200
    assert "已瞄准 调查员甲" in keeper_page.text
    declared = client.post(
        f"/app/sessions/{session_id}/keeper/combat/npc-attack/declare",
        data={
            "operator_id": KEEPER_ID,
            "npc_id": NPC_ID,
            "target_actor_id": "investigator-1",
            "attack_mode": "firearm",
            "shot_count": "3",
            "expected_state_version": next_npc_version,
            "declaration_confirmed": "true",
        },
    )
    assert declared.status_code == 200, declared.text
    assert "首枪使用上一行动建立的瞄准奖励" in declared.text
    target_page = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    assert "首枪会使用 NPC 上一行动建立的瞄准奖励" in target_page.text
    assert "射击（手枪） 40" not in target_page.text
    assert "装填 6/6" not in target_page.text

    _use_rolls(client, 80, 80, 80)
    resolved = client.post(
        f"/app/sessions/{session_id}/investigator/investigator-1/npc-firearm-response",
        data={
            "response_mode": "do_not_dive",
            "expected_state_version": _get_snapshot(client, session_id)[
                "state_version"
            ],
        },
    )
    assert resolved.status_code == 200, resolved.text
    assert "瞄准奖励：是" in resolved.text
    assert "射击（手枪） 40" not in resolved.text
    assert "弹仓剩余" not in resolved.text
    peer_page = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-2"
    )
    assert "本回合 NPC 枪击已结算" not in peer_page.text
    assert "瞄准奖励：是" not in peer_page.text
    assert "firearm_loaded_ammo" not in peer_page.text
    assert NPC_SECRET not in peer_page.text


def test_web_combat_start_blank_actor_uses_default_dex_order(
    client: TestClient,
) -> None:
    session_id = _start_active_session(client)
    service = client.app.state.session_service
    version = _get_snapshot(client, session_id)["state_version"]
    revealed = service.update_keeper_npc_state(
        session_id,
        NPC_ID,
        KeeperNpcStateRequest(
            operator_id=KEEPER_ID,
            expected_state_version=version,
            stance="持枪守住仓库出口",
            known_to_investigators=True,
            present_in_current_scene=True,
            public_note="顾九亮出一把旧式左轮，但尚未扣动扳机。",
            update_confirmed=True,
        ),
    )

    response = client.post(
        f"/app/sessions/{session_id}/keeper/combat/start",
        data={
            "operator_id": KEEPER_ID,
            "expected_state_version": revealed.state_version,
            "npc_actor_id": NPC_ID,
            "npc_distance_feet": "40",
            "starting_actor_id": "",
        },
    )

    assert response.status_code == 200, response.text
    combat = _get_snapshot(client, session_id)["combat_context"]
    assert combat["current_actor_id"] == "investigator-1"
    assert combat["turn_order"][0]["actor_id"] == "investigator-1"


def test_keeper_reloads_npc_firearm_from_reviewed_reserve_ammo(
    client: TestClient,
) -> None:
    session_id = _start_active_session(
        client,
        scenario=_scenario(starting_loaded_ammo=0, starting_reserve_ammo=8),
    )
    start_version = _reveal_and_start_combat(client, session_id)

    response = client.app.state.session_service.reload_keeper_npc_firearm(
        session_id,
        KeeperNpcFirearmReloadRequest(
            operator_id=KEEPER_ID,
            npc_id=NPC_ID,
            expected_state_version=start_version,
            reload_confirmed=True,
        ),
    )

    assert response.rounds_loaded == 6
    assert response.loaded_ammo == 6
    assert response.reserve_ammo == 2
    assert response.combat_context.current_turn_action_recorded is True
    snapshot = _get_snapshot(client, session_id)
    runtime = snapshot["canonical_state"]["npc_runtime"][NPC_ID]
    assert runtime["firearm_loaded_ammo"] == 6
    assert runtime["firearm_reserve_ammo"] == 2
    event = snapshot["timeline"][-1]
    assert event["text"] == f"Keeper 确认 {NPC_NAME} 用一个完整行动为 旧式 .32 左轮手枪 装填。"
    assert event["structured_payload"] == {
        "control_type": "keeper_npc_firearm_reload",
        "npc_id": NPC_ID,
        "weapon_id": WEAPON_ID,
        "rules_reference": COC7_FIREARM_RULE_REFERENCE,
    }
    assert "rounds_loaded" not in event["structured_payload"]
    investigator_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "investigator", "viewer_id": "investigator-1"},
    ).json()
    assert "firearm_reserve_ammo" not in str(investigator_state)
    assert "firearm_loaded_ammo" not in str(investigator_state)
    after = _get_snapshot(client, session_id)
    with pytest.raises(ConflictError, match="行动位已经完成"):
        client.app.state.session_service.reload_keeper_npc_firearm(
            session_id,
            KeeperNpcFirearmReloadRequest(
                operator_id=KEEPER_ID,
                npc_id=NPC_ID,
                expected_state_version=response.state_version,
                reload_confirmed=True,
            ),
        )
    assert _get_snapshot(client, session_id) == after


def test_npc_reload_never_fabricates_more_than_available_reserve(
    client: TestClient,
) -> None:
    session_id = _start_active_session(
        client,
        scenario=_scenario(starting_loaded_ammo=4, starting_reserve_ammo=1),
    )
    start_version = _reveal_and_start_combat(client, session_id)

    response = client.app.state.session_service.reload_keeper_npc_firearm(
        session_id,
        KeeperNpcFirearmReloadRequest(
            operator_id=KEEPER_ID,
            npc_id=NPC_ID,
            expected_state_version=start_version,
            reload_confirmed=True,
        ),
    )

    assert response.rounds_loaded == 1
    assert response.loaded_ammo == 5
    assert response.reserve_ammo == 0


def test_web_npc_reload_uses_fixed_fields_and_keeps_exact_ammo_keeper_only(
    client: TestClient,
) -> None:
    session_id = _start_active_session(
        client,
        scenario=_scenario(starting_loaded_ammo=0, starting_reserve_ammo=8),
    )
    start_version = _reveal_and_start_combat(client, session_id)
    keeper_page = client.get(f"/app/sessions/{session_id}/keeper")
    assert keeper_page.status_code == 200
    assert "装填 0/6 · 备用 8" in keeper_page.text
    assert "用完整行动装填 NPC 枪械" in keeper_page.text
    assert 'name="rounds_loaded"' not in keeper_page.text
    assert 'name="firearm_reserve_ammo"' not in keeper_page.text

    response = client.post(
        f"/app/sessions/{session_id}/keeper/combat/npc-firearm/reload",
        data={
            "operator_id": KEEPER_ID,
            "npc_id": NPC_ID,
            "expected_state_version": start_version,
            "reload_confirmed": "true",
            "rounds_loaded": "500",
            "firearm_loaded_ammo": "500",
            "firearm_reserve_ammo": "5000",
        },
    )

    assert response.status_code == 200, response.text
    assert "装填 6/6 · 备用 2" in response.text
    snapshot = _get_snapshot(client, session_id)
    runtime = snapshot["canonical_state"]["npc_runtime"][NPC_ID]
    assert runtime["firearm_loaded_ammo"] == 6
    assert runtime["firearm_reserve_ammo"] == 2
    peer_page = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-2"
    )
    assert "装填 6/6" not in peer_page.text
    assert "备用 2" not in peer_page.text
    unchanged = _get_snapshot(client, session_id)
    duplicate = client.post(
        f"/app/sessions/{session_id}/keeper/combat/npc-firearm/reload",
        data={
            "operator_id": KEEPER_ID,
            "npc_id": NPC_ID,
            "expected_state_version": start_version,
            "reload_confirmed": "true",
        },
    )
    assert duplicate.status_code == 409
    assert _get_snapshot(client, session_id) == unchanged


def test_npc_reload_failures_do_not_mutate_session(
    client: TestClient,
) -> None:
    full_session = _start_active_session(client)
    full_version = _reveal_and_start_combat(client, full_session)
    full_before = _get_snapshot(client, full_session)
    service = client.app.state.session_service
    with pytest.raises(PermissionError):
        service.reload_keeper_npc_firearm(
            full_session,
            KeeperNpcFirearmReloadRequest(
                operator_id="not-the-keeper",
                npc_id=NPC_ID,
                expected_state_version=full_version,
                reload_confirmed=True,
            ),
        )
    with pytest.raises(ValueError, match="明确确认"):
        service.reload_keeper_npc_firearm(
            full_session,
            KeeperNpcFirearmReloadRequest(
                operator_id=KEEPER_ID,
                npc_id=NPC_ID,
                expected_state_version=full_version,
                reload_confirmed=False,
            ),
        )
    with pytest.raises(ConflictError, match="无需装填"):
        service.reload_keeper_npc_firearm(
            full_session,
            KeeperNpcFirearmReloadRequest(
                operator_id=KEEPER_ID,
                npc_id=NPC_ID,
                expected_state_version=full_version,
                reload_confirmed=True,
            ),
        )
    assert _get_snapshot(client, full_session) == full_before

    empty_session = _start_active_session(
        client,
        scenario=_scenario(starting_loaded_ammo=0, starting_reserve_ammo=0),
    )
    empty_version = _reveal_and_start_combat(client, empty_session)
    empty_before = _get_snapshot(client, empty_session)
    with pytest.raises(ConflictError, match="备用弹药"):
        service.reload_keeper_npc_firearm(
            empty_session,
            KeeperNpcFirearmReloadRequest(
                operator_id=KEEPER_ID,
                npc_id=NPC_ID,
                expected_state_version=empty_version,
                reload_confirmed=True,
            ),
        )
    assert _get_snapshot(client, empty_session) == empty_before


def test_malfunctioned_npc_firearm_cannot_be_cleared_by_reload(
    client: TestClient,
) -> None:
    session_id = _start_active_session(
        client,
        scenario=_scenario(starting_loaded_ammo=1, starting_reserve_ammo=6),
    )
    _reveal_and_start_combat(client, session_id)
    pending_version = _declare_firearm_attack(client, session_id)
    _use_rolls(client, 100)
    response = client.app.state.session_service.resolve_investigator_npc_firearm_response(
        session_id,
        InvestigatorNpcFirearmResponseRequest(
            actor_id="investigator-1",
            response_mode=FirearmDefenseChoice.DO_NOT_DIVE,
            expected_state_version=pending_version,
        ),
    )
    current_version = response.state_version
    for _ in range(3):
        advanced = client.app.state.session_service.advance_combat_turn(
            session_id,
            AdvanceCombatTurnRequest(
                operator_id=KEEPER_ID,
                expected_state_version=current_version,
            ),
        )
        current_version = advanced.state_version
    before = _get_snapshot(client, session_id)

    with pytest.raises(ConflictError, match="故障武器"):
        client.app.state.session_service.reload_keeper_npc_firearm(
            session_id,
            KeeperNpcFirearmReloadRequest(
                operator_id=KEEPER_ID,
                npc_id=NPC_ID,
                expected_state_version=current_version,
                reload_confirmed=True,
            ),
        )

    assert _get_snapshot(client, session_id) == before


def test_keeper_repairs_malfunction_over_rule_rolled_action_rounds(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id = _start_active_session(client)
    _reveal_and_start_combat(client, session_id)
    current_version = _malfunction_and_advance_to_npc_turn(client, session_id)
    duration_rolls: list[str] = []

    def roll_duration(expression: str, **_: object) -> int:
        duration_rolls.append(expression)
        return 3

    monkeypatch.setattr(session_service_module, "roll_damage_expression", roll_duration)
    calls = _use_rolls(client, 20)
    started = client.app.state.session_service.repair_keeper_npc_firearm(
        session_id,
        KeeperNpcFirearmRepairRequest(
            operator_id=KEEPER_ID,
            npc_id=NPC_ID,
            expected_state_version=current_version,
            repair_confirmed=True,
        ),
    )

    assert calls == [{"target": 40, "bonus_dice": 0, "penalty_dice": 0}]
    assert duration_rolls == ["1d6"]
    assert started.skill_succeeded is True
    assert started.repair_actions_required == 3
    assert started.repair_actions_remaining == 2
    assert started.malfunction_cleared is False
    assert started.combat_context.current_turn_action_recorded is True
    snapshot = _get_snapshot(client, session_id)
    runtime = snapshot["canonical_state"]["npc_runtime"][NPC_ID]
    assert runtime["firearm_malfunctioned"] is True
    assert runtime["firearm_repair_actions_remaining"] == 2
    event = snapshot["timeline"][-1]
    assert event["structured_payload"] == {
        "control_type": "keeper_npc_firearm_repair",
        "npc_id": NPC_ID,
        "weapon_id": WEAPON_ID,
        "repair_phase": "attempt",
        "malfunction_cleared": False,
        "rules_reference": COC7_FIREARM_RULE_REFERENCE,
    }
    assert "skill_target_value" not in event["structured_payload"]
    assert "repair_actions_remaining" not in event["structured_payload"]

    current_version = _advance_to_next_npc_turn(
        client, session_id, started.state_version
    )
    continued = client.app.state.session_service.repair_keeper_npc_firearm(
        session_id,
        KeeperNpcFirearmRepairRequest(
            operator_id=KEEPER_ID,
            npc_id=NPC_ID,
            expected_state_version=current_version,
            repair_confirmed=True,
        ),
    )
    assert continued.skill_roll is None
    assert continued.skill_succeeded is None
    assert continued.repair_actions_required is None
    assert continued.repair_actions_remaining == 1
    assert continued.malfunction_cleared is False
    assert duration_rolls == ["1d6"]

    current_version = _advance_to_next_npc_turn(
        client, session_id, continued.state_version
    )
    completed = client.app.state.session_service.repair_keeper_npc_firearm(
        session_id,
        KeeperNpcFirearmRepairRequest(
            operator_id=KEEPER_ID,
            npc_id=NPC_ID,
            expected_state_version=current_version,
            repair_confirmed=True,
        ),
    )
    assert completed.repair_actions_remaining is None
    assert completed.malfunction_cleared is True
    runtime = _get_snapshot(client, session_id)["canonical_state"]["npc_runtime"][
        NPC_ID
    ]
    assert runtime.get("firearm_malfunctioned") is None
    assert runtime.get("firearm_repair_actions_remaining") is None

    current_version = _advance_to_next_npc_turn(
        client, session_id, completed.state_version
    )
    declared = client.app.state.session_service.declare_keeper_npc_attack(
        session_id,
        KeeperNpcAttackDeclarationRequest(
            operator_id=KEEPER_ID,
            npc_id=NPC_ID,
            target_actor_id="investigator-1",
            attack_mode=NpcAttackMode.FIREARM,
            expected_state_version=current_version,
            declaration_confirmed=True,
        ),
    )
    assert declared.combat_context.pending_npc_attack is not None


def test_failed_firearm_repair_consumes_action_without_starting_duration(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id = _start_active_session(client)
    _reveal_and_start_combat(client, session_id)
    current_version = _malfunction_and_advance_to_npc_turn(client, session_id)

    def unexpected_duration_roll(*_: object, **__: object) -> int:
        raise AssertionError("duration must not be rolled after a failed skill check")

    monkeypatch.setattr(
        session_service_module, "roll_damage_expression", unexpected_duration_roll
    )
    _use_rolls(client, 80)
    failed = client.app.state.session_service.repair_keeper_npc_firearm(
        session_id,
        KeeperNpcFirearmRepairRequest(
            operator_id=KEEPER_ID,
            npc_id=NPC_ID,
            expected_state_version=current_version,
            repair_confirmed=True,
        ),
    )

    assert failed.skill_succeeded is False
    assert failed.repair_actions_required is None
    assert failed.repair_actions_remaining is None
    assert failed.malfunction_cleared is False
    assert failed.combat_context.current_turn_action_recorded is True
    runtime = _get_snapshot(client, session_id)["canonical_state"]["npc_runtime"][
        NPC_ID
    ]
    assert runtime["firearm_malfunctioned"] is True
    assert runtime.get("firearm_repair_actions_remaining") is None

    current_version = _advance_to_next_npc_turn(
        client, session_id, failed.state_version
    )
    monkeypatch.setattr(
        session_service_module,
        "roll_damage_expression",
        lambda expression, **_: 1 if expression == "1d6" else 0,
    )
    _use_rolls(client, 20)
    retried = client.app.state.session_service.repair_keeper_npc_firearm(
        session_id,
        KeeperNpcFirearmRepairRequest(
            operator_id=KEEPER_ID,
            npc_id=NPC_ID,
            expected_state_version=current_version,
            repair_confirmed=True,
        ),
    )
    assert retried.skill_succeeded is True
    assert retried.repair_actions_required == 1
    assert retried.repair_actions_remaining is None
    assert retried.malfunction_cleared is True


def test_web_npc_firearm_repair_uses_fixed_fields_and_keeps_progress_keeper_only(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id = _start_active_session(client)
    _reveal_and_start_combat(client, session_id)
    current_version = _malfunction_and_advance_to_npc_turn(client, session_id)
    keeper_page = client.get(f"/app/sessions/{session_id}/keeper")
    assert keeper_page.status_code == 200
    assert "故障 · 尚未开始排障" in keeper_page.text
    assert "使用 射击（手枪） 40 尝试开始排障" in keeper_page.text
    assert "尝试排除 NPC 枪械故障" in keeper_page.text
    assert 'name="skill_value"' not in keeper_page.text
    assert 'name="repair_actions_required"' not in keeper_page.text
    investigator_page = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    assert "尚未开始排障" not in investigator_page.text
    assert "射击（手枪） 40" not in investigator_page.text
    assert "排除 NPC 枪械故障" not in investigator_page.text

    monkeypatch.setattr(
        session_service_module,
        "roll_damage_expression",
        lambda expression, **_: 3 if expression == "1d6" else 0,
    )
    _use_rolls(client, 20)
    response = client.post(
        f"/app/sessions/{session_id}/keeper/combat/npc-firearm/repair",
        data={
            "operator_id": KEEPER_ID,
            "npc_id": NPC_ID,
            "expected_state_version": current_version,
            "repair_confirmed": "true",
            "skill_value": "99",
            "repair_actions_required": "1",
            "repair_actions_remaining": "0",
            "firearm_malfunctioned": "false",
        },
    )

    assert response.status_code == 200, response.text
    assert "排障剩余 2 次行动" in response.text
    snapshot = _get_snapshot(client, session_id)
    runtime = snapshot["canonical_state"]["npc_runtime"][NPC_ID]
    assert runtime["firearm_repair_actions_remaining"] == 2
    assert runtime["firearm_malfunctioned"] is True
    peer_page = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-2"
    )
    assert "排障剩余 2 次行动" not in peer_page.text
    assert "射击（手枪） 40" not in peer_page.text

    unchanged = _get_snapshot(client, session_id)
    duplicate = client.post(
        f"/app/sessions/{session_id}/keeper/combat/npc-firearm/repair",
        data={
            "operator_id": KEEPER_ID,
            "npc_id": NPC_ID,
            "expected_state_version": current_version,
            "repair_confirmed": "true",
        },
    )
    assert duplicate.status_code == 409
    assert _get_snapshot(client, session_id) == unchanged


def test_npc_firearm_repair_failures_do_not_mutate_session(
    client: TestClient,
) -> None:
    session_id = _start_active_session(client)
    current_version = _reveal_and_start_combat(client, session_id)
    before = _get_snapshot(client, session_id)
    service = client.app.state.session_service

    with pytest.raises(PermissionError):
        service.repair_keeper_npc_firearm(
            session_id,
            KeeperNpcFirearmRepairRequest(
                operator_id="not-the-keeper",
                npc_id=NPC_ID,
                expected_state_version=current_version,
                repair_confirmed=True,
            ),
        )
    with pytest.raises(ValueError, match="明确确认"):
        service.repair_keeper_npc_firearm(
            session_id,
            KeeperNpcFirearmRepairRequest(
                operator_id=KEEPER_ID,
                npc_id=NPC_ID,
                expected_state_version=current_version,
                repair_confirmed=False,
            ),
        )
    with pytest.raises(ConflictError, match="当前没有故障"):
        service.repair_keeper_npc_firearm(
            session_id,
            KeeperNpcFirearmRepairRequest(
                operator_id=KEEPER_ID,
                npc_id=NPC_ID,
                expected_state_version=current_version,
                repair_confirmed=True,
            ),
        )
    assert _get_snapshot(client, session_id) == before

    with pytest.raises(ValueError, match="repair progress requires a malfunction"):
        NpcRuntimeState(
            npc_id=NPC_ID,
            firearm_repair_actions_remaining=1,
        )


def test_legacy_combat_distance_snapshot_migrates_to_each_investigator() -> None:
    context = CombatContext.model_validate(
        {
            "participant_actor_ids": ["investigator-1", "investigator-2", NPC_ID],
            "selected_npc_ids": [NPC_ID],
            "npc_distance_feet": {NPC_ID: 40},
        }
    )

    assert context.participant_npc_distance_feet == {
        "investigator-1": {NPC_ID: 40},
        "investigator-2": {NPC_ID: 40},
    }
    serialized = context.model_dump(mode="json")
    assert "npc_distance_feet" not in serialized
    assert serialized["participant_npc_distance_feet"] == {
        "investigator-1": {NPC_ID: 40},
        "investigator-2": {NPC_ID: 40},
    }


def test_keeper_tracks_each_investigator_npc_distance_independently(
    client: TestClient,
) -> None:
    session_id = _start_active_session(client)
    version = _reveal_and_start_combat(client, session_id)
    service = client.app.state.session_service
    started = _get_snapshot(client, session_id)

    assert "npc_distance_feet" not in started["combat_context"]
    assert started["combat_context"]["participant_npc_distance_feet"] == {
        "investigator-1": {NPC_ID: 40},
        "investigator-2": {NPC_ID: 40},
    }

    first = service.set_keeper_combat_npc_distance(
        session_id,
        KeeperCombatNpcDistanceRequest(
            operator_id=KEEPER_ID,
            participant_actor_id="investigator-1",
            npc_id=NPC_ID,
            distance_feet=15,
            expected_state_version=version,
            distance_confirmed=True,
        ),
    )
    second = service.set_keeper_combat_npc_distance(
        session_id,
        KeeperCombatNpcDistanceRequest(
            operator_id=KEEPER_ID,
            participant_actor_id="investigator-2",
            npc_id=NPC_ID,
            distance_feet=80,
            expected_state_version=first.state_version,
            distance_confirmed=True,
        ),
    )

    snapshot = _get_snapshot(client, session_id)
    assert snapshot["combat_context"]["participant_npc_distance_feet"] == {
        "investigator-1": {NPC_ID: 15},
        "investigator-2": {NPC_ID: 80},
    }
    keeper_page = client.get(f"/app/sessions/{session_id}/keeper")
    assert keeper_page.status_code == 200
    assert "调查员甲 ↔ 顾九 当前距离" in keeper_page.text
    assert "调查员乙 ↔ 顾九 当前距离" in keeper_page.text
    assert keeper_page.text.count('name="participant_actor_id"') == 2
    assert "调查员甲 15 英尺" in keeper_page.text
    assert "调查员乙 80 英尺" in keeper_page.text

    declared = service.declare_keeper_npc_attack(
        session_id,
        KeeperNpcAttackDeclarationRequest(
            operator_id=KEEPER_ID,
            npc_id=NPC_ID,
            target_actor_id="investigator-2",
            attack_mode=NpcAttackMode.FIREARM,
            expected_state_version=second.state_version,
            declaration_confirmed=True,
        ),
    )
    assert declared.pending_attack.target_actor_id == "investigator-2"
    assert declared.pending_attack.distance_feet == 80


def test_npc_aim_requires_target_distance_and_position_change_clears_only_related_aim(
    client: TestClient,
) -> None:
    session_id = _start_active_session(client)
    version = _reveal_and_start_combat(
        client,
        session_id,
        participant_npc_distance_feet={"investigator-1": {NPC_ID: 40}},
    )
    service = client.app.state.session_service
    before = _get_snapshot(client, session_id)

    with pytest.raises(ValueError, match="距离"):
        service.aim_keeper_npc_firearm(
            session_id,
            KeeperNpcFirearmAimRequest(
                operator_id=KEEPER_ID,
                npc_id=NPC_ID,
                target_actor_id="investigator-2",
                expected_state_version=version,
                aim_confirmed=True,
            ),
        )
    assert _get_snapshot(client, session_id) == before

    target_two_distance = service.set_keeper_combat_npc_distance(
        session_id,
        KeeperCombatNpcDistanceRequest(
            operator_id=KEEPER_ID,
            participant_actor_id="investigator-2",
            npc_id=NPC_ID,
            distance_feet=70,
            expected_state_version=version,
            distance_confirmed=True,
        ),
    )
    aimed_version = _aim_firearm(
        client,
        session_id,
        target_actor_id="investigator-2",
    )
    assert aimed_version == target_two_distance.state_version + 1

    unrelated_move = service.set_keeper_combat_npc_distance(
        session_id,
        KeeperCombatNpcDistanceRequest(
            operator_id=KEEPER_ID,
            participant_actor_id="investigator-1",
            npc_id=NPC_ID,
            distance_feet=20,
            expected_state_version=aimed_version,
            distance_confirmed=True,
        ),
    )
    assert unrelated_move.aim_cleared is False
    after_unrelated = _get_snapshot(client, session_id)
    assert (
        after_unrelated["canonical_state"]["npc_runtime"][NPC_ID][
            "firearm_aimed_target_actor_id"
        ]
        == "investigator-2"
    )

    related_move = service.set_keeper_combat_npc_distance(
        session_id,
        KeeperCombatNpcDistanceRequest(
            operator_id=KEEPER_ID,
            participant_actor_id="investigator-2",
            npc_id=NPC_ID,
            distance_feet=75,
            expected_state_version=unrelated_move.state_version,
            distance_confirmed=True,
        ),
    )
    assert related_move.aim_cleared is True
    after_related = _get_snapshot(client, session_id)
    assert (
        after_related["canonical_state"]["npc_runtime"][NPC_ID].get(
            "firearm_aimed_target_actor_id"
        )
        is None
    )


def test_pending_npc_attack_blocks_distance_change_without_mutation(
    client: TestClient,
) -> None:
    session_id = _start_active_session(client)
    _reveal_and_start_combat(client, session_id)
    pending_version = _declare_firearm_attack(
        client,
        session_id,
        target_actor_id="investigator-2",
    )
    service = client.app.state.session_service
    before = _get_snapshot(client, session_id)

    with pytest.raises(ConflictError, match="等待调查员回应"):
        service.set_keeper_combat_npc_distance(
            session_id,
            KeeperCombatNpcDistanceRequest(
                operator_id=KEEPER_ID,
                participant_actor_id="investigator-2",
                npc_id=NPC_ID,
                distance_feet=10,
                expected_state_version=pending_version,
                distance_confirmed=True,
            ),
        )
    assert _get_snapshot(client, session_id) == before
