from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.dice_execution import LocalDiceExecutionBackend
from coc_runner.application.investigator_creation import (
    format_manual_melee_weapon_lines,
    parse_manual_melee_weapon_lines,
)
from coc_runner.domain.combat import (
    COC7_MELEE_WEAPON_RULE_REFERENCE,
    COC7_MELEE_WEAPON_SHEET_REFERENCE,
    MeleeDamageBonusMode,
    format_melee_damage_profile,
    melee_impaling_extra_damage_expression,
    parse_melee_damage_profile,
    resolve_investigator_melee_weapon_skill_value,
)
from coc_runner.domain.dice import (
    AttackDefenseMode,
    D100Roll,
    RollOutcome,
    evaluate_d100_roll,
    maximum_damage_expression,
    roll_damage_expression,
)
from coc_runner.domain.models import (
    Character,
    CharacterAttributes,
    CharacterMeleeWeaponProfile,
    InvestigatorNpcMeleeAttackRequest,
    KeeperNpcMeleeDefenseRequest,
    KeeperNpcStateRequest,
    StartCombatContextRequest,
)
from knowledge.ingest import KnowledgeIngestor, XlsxCellSnapshot, XlsxSheetSnapshot
from tests.helpers import make_participant, make_scenario
from tests.test_session_import import KEEPER_ID, _get_snapshot


NPC_ID = "npc.melee-weapon-target"
MELEE_WEAPON_ID = "melee-weapon.test-medium-knife"
NPC_SECRET = "KEEPER-ONLY-MELEE-WEAPON-SECRET"


def _scenario() -> dict:
    return make_scenario(
        start_scene_id="scene.melee-weapon-test",
        scenes=[
            {
                "scene_id": "scene.melee-weapon-test",
                "title": "封闭库房",
                "summary": "Keeper 已确认双方进入近战距离。",
                "phase": "confrontation",
                "revealed": True,
            }
        ],
        npcs=[
            {
                "npc_id": NPC_ID,
                "name": "蒙面看守",
                "role": "测试目标",
                "initial_attitude": "hostile",
                "keeper_notes": [NPC_SECRET],
                "combat_profile": {
                    "strength": 55,
                    "constitution": 70,
                    "size": 70,
                    "dexterity": 40,
                    "fighting_brawl": 45,
                    "dodge": 20,
                    "armor_value": 1,
                    "attack_label": "警棍",
                    "damage_expression": "1d6+db",
                },
            }
        ],
    )


def _start_session(client: TestClient) -> tuple[str, int]:
    participant = make_participant("investigator-1", "林舟")
    participant["character"]["skills"]["格斗（斗殴）"] = 65
    participant["character"]["melee_weapons"] = [
        {
            "weapon_id": MELEE_WEAPON_ID,
            "name": "中型刀具",
            "skill_name": "斗殴",
            "card_skill_value": 25,
            "damage_expression": "1d1+1",
            "damage_bonus_mode": "full",
            "impaling": True,
            "source_anchor": "COC七版规则空白卡.xlsx 武器列表!B14:F14",
        }
    ]
    response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "近战 Keeper",
            "keeper_id": KEEPER_ID,
            "scenario": _scenario(),
            "participants": [participant],
        },
    )
    assert response.status_code == 201, response.text
    session_id = response.json()["session_id"]
    activated = client.post(
        f"/playtest/sessions/{session_id}/keeper/lifecycle",
        data={"operator_id": KEEPER_ID, "target_status": "active"},
    )
    assert activated.status_code == 200, activated.text
    version = _get_snapshot(client, session_id)["state_version"]
    revealed = client.app.state.session_service.update_keeper_npc_state(
        session_id,
        NPC_ID,
        KeeperNpcStateRequest(
            operator_id=KEEPER_ID,
            expected_state_version=version,
            stance="敌意",
            known_to_investigators=True,
            present_in_current_scene=True,
            public_note="看守举起警棍。",
            update_confirmed=True,
        ),
    )
    combat = client.app.state.session_service.start_combat_context(
        session_id,
        StartCombatContextRequest(
            operator_id=KEEPER_ID,
            npc_actor_ids=[NPC_ID],
            starting_actor_id="investigator-1",
            expected_state_version=revealed.state_version,
        ),
    )
    return session_id, combat.state_version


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


def test_blank_card_melee_damage_profiles_and_extreme_rules_are_structured() -> None:
    full = parse_melee_damage_profile("1D4+2+DB")
    half = parse_melee_damage_profile("1D3+半DB")
    fixed = parse_melee_damage_profile("2D8")

    assert full.damage_expression == "1d4+2"
    assert full.damage_bonus_mode == MeleeDamageBonusMode.FULL
    assert half.damage_expression == "1d3"
    assert half.damage_bonus_mode == MeleeDamageBonusMode.HALF
    assert fixed.damage_bonus_mode == MeleeDamageBonusMode.NONE
    assert format_melee_damage_profile(
        damage_expression=half.damage_expression,
        damage_bonus_mode=half.damage_bonus_mode,
    ) == "1d3+半DB"
    assert roll_damage_expression("1d1+halfdb", db_expression="2", seed=7) == 2
    assert roll_damage_expression("1d1+halfdb", db_expression="-1", seed=7) == 0
    assert maximum_damage_expression("1d4+halfdb", db_expression="1d4") == 6
    assert maximum_damage_expression("1d3+db", db_expression="-1") == 2
    assert melee_impaling_extra_damage_expression("1d4+2") == "1d4"
    assert melee_impaling_extra_damage_expression("2d6+2") == "2d6"
    assert "PDF p86-88" in COC7_MELEE_WEAPON_RULE_REFERENCE
    assert "武器列表!B3:J29" in COC7_MELEE_WEAPON_SHEET_REFERENCE

    with pytest.raises(ValueError, match="未实现|只支持"):
        parse_melee_damage_profile("1D6+燃烧")
    with pytest.raises(ValueError, match="至少 1 点"):
        parse_melee_damage_profile("0D0")
    with pytest.raises(ValueError, match="伤害骰"):
        CharacterMeleeWeaponProfile(
            name="无骰贯穿条目",
            skill_name="斗殴",
            card_skill_value=25,
            damage_expression="2",
            impaling=True,
        )


def test_melee_weapon_profile_is_backward_compatible_and_skill_uses_live_card() -> None:
    legacy = Character(
        name="旧角色",
        occupation="记者",
        age=28,
        attributes=CharacterAttributes(
            strength=50,
            constitution=55,
            size=60,
            dexterity=65,
            appearance=45,
            intelligence=70,
            power=60,
            education=75,
        ),
    )
    assert "melee_weapons" not in legacy.model_dump(mode="json")
    assert resolve_investigator_melee_weapon_skill_value(
        skill_name="斗殴",
        skills={"格斗（斗殴）": 68},
        card_skill_value=25,
    ) == 68
    assert resolve_investigator_melee_weapon_skill_value(
        skill_name="剑",
        skills={},
        card_skill_value=20,
    ) == 20


def test_manual_melee_rows_round_trip_and_special_effects_fail_closed() -> None:
    raw = (
        "中型刀具 | 斗殴 | 25 | 1D4+2+DB | 是\n"
        "长鞭 | 鞭子 | 5 | 1D3+半DB | 否"
    )
    weapons = parse_manual_melee_weapon_lines(raw)

    assert weapons == [
        CharacterMeleeWeaponProfile(
            weapon_id="manual-melee-weapon-1",
            name="中型刀具",
            skill_name="斗殴",
            card_skill_value=25,
            damage_expression="1d4+2",
            damage_bonus_mode=MeleeDamageBonusMode.FULL,
            impaling=True,
            source_anchor="manual_melee_weapon_line_1",
        ),
        CharacterMeleeWeaponProfile(
            weapon_id="manual-melee-weapon-2",
            name="长鞭",
            skill_name="鞭子",
            card_skill_value=5,
            damage_expression="1d3",
            damage_bonus_mode=MeleeDamageBonusMode.HALF,
            source_anchor="manual_melee_weapon_line_2",
        ),
    ]
    assert format_manual_melee_weapon_lines(weapons) == (
        "中型刀具 | 斗殴 | 25 | 1d4+2+DB | 是\n"
        "长鞭 | 鞭子 | 5 | 1d3+半DB | 否"
    )

    with pytest.raises(ValueError) as error:
        parse_manual_melee_weapon_lines(
            "燃烧的火把 | 斗殴 | 25 | 1D6+燃烧 | 否"
        )
    assert error.value.args[0]["code"] == "manual_character_melee_weapon_rule_invalid"


def test_xlsx_melee_row_extracts_profile_without_false_firearm_ambiguity() -> None:
    sheet = XlsxSheetSnapshot(
        name="人物卡",
        merged_ranges=[],
        cells={
            "B54": XlsxCellSnapshot("中型刀具"),
            "M54": XlsxCellSnapshot("斗殴"),
            "Q54": XlsxCellSnapshot("25"),
            "W54": XlsxCellSnapshot("1D4+2+DB"),
            "AA54": XlsxCellSnapshot("接触"),
            "AC54": XlsxCellSnapshot("√"),
        },
    )

    firearms, firearm_ambiguities, _ = (
        KnowledgeIngestor._extract_integrated_workbook_weapons(
            sheet,
            source_workbook="COC七版规则空白卡.xlsx",
        )
    )
    melee, ambiguities, provenance = (
        KnowledgeIngestor._extract_integrated_workbook_melee_weapons(
            sheet,
            source_workbook="COC七版规则空白卡.xlsx",
        )
    )

    assert firearms == []
    assert firearm_ambiguities == []
    assert ambiguities == []
    assert melee[0].weapon_id == "melee-weapon-sheet-row-54"
    assert melee[0].damage_expression == "1d4+2"
    assert melee[0].damage_bonus_mode == MeleeDamageBonusMode.FULL
    assert melee[0].impaling is True
    assert provenance["melee_weapons.melee-weapon-sheet-row-54"].source_anchor == (
        "B54:AJ54"
    )


def test_card_melee_weapon_ui_and_extreme_impaling_damage_are_authoritative(
    client: TestClient,
) -> None:
    session_id, version = _start_session(client)
    page = client.get(f"/app/sessions/{session_id}/investigator/investigator-1")

    assert page.status_code == 200
    assert 'name="melee_weapon_id"' in page.text
    assert "中型刀具" in page.text
    assert "1d1+1+DB" in page.text
    assert NPC_SECRET not in page.text

    before_invalid = _get_snapshot(client, session_id)
    with pytest.raises(ValueError, match="不属于"):
        client.app.state.session_service.declare_investigator_npc_melee_attack(
            session_id,
            InvestigatorNpcMeleeAttackRequest(
                actor_id="investigator-1",
                target_npc_id=NPC_ID,
                weapon_id="melee-weapon.forged",
                expected_state_version=version,
            ),
        )
    assert _get_snapshot(client, session_id) == before_invalid

    _use_rolls(client, 5, 80)
    declaration = client.app.state.session_service.declare_investigator_npc_melee_attack(
        session_id,
        InvestigatorNpcMeleeAttackRequest(
            actor_id="investigator-1",
            target_npc_id=NPC_ID,
            weapon_id=MELEE_WEAPON_ID,
            expected_state_version=version,
        ),
    )

    assert declaration.pending_attack.weapon_id == MELEE_WEAPON_ID
    assert declaration.pending_attack.weapon_name == "中型刀具"
    assert declaration.pending_attack.attack_label == "斗殴"
    assert declaration.pending_attack.attack_target_value == 65
    pending = _get_snapshot(client, session_id)
    assert pending["canonical_state"]["npc_runtime"][NPC_ID]["current_hit_points"] == 14
    assert pending["combat_context"]["current_turn_action_recorded"] is False
    player_pending = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    assert "你的近战攻击正在等待 Keeper 回应" in player_pending.text
    assert NPC_SECRET not in player_pending.text
    keeper_pending = client.get(f"/app/sessions/{session_id}/keeper")
    assert "等待 Keeper 选择 NPC 防御" in keeper_pending.text
    assert 'name="defense_mode" value="dodge"' in keeper_pending.text
    assert 'name="defense_mode" value="counterattack"' in keeper_pending.text

    response = client.app.state.session_service.resolve_keeper_npc_melee_defense(
        session_id,
        KeeperNpcMeleeDefenseRequest(
            operator_id=KEEPER_ID,
            npc_id=NPC_ID,
            defense_mode=AttackDefenseMode.DODGE,
            expected_state_version=declaration.state_version,
            response_confirmed=True,
        ),
    )

    assert response.weapon_id == MELEE_WEAPON_ID
    assert response.weapon_name == "中型刀具"
    assert response.attack_label == "斗殴"
    assert response.attack_target_value == 65
    assert response.roll.outcome == RollOutcome.EXTREME_SUCCESS
    assert response.damage_expression == "1d1+1+db"
    assert response.damage_bonus_mode == MeleeDamageBonusMode.FULL
    assert response.impaling is True
    assert response.extreme_damage_applied is True
    assert response.impaling_extra_damage_applied is True
    assert response.final_damage == 2

    after = _get_snapshot(client, session_id)
    public_event = after["timeline"][-1]
    assert public_event["visibility_scope"] == "public"
    assert public_event["structured_payload"]["weapon_id"] == MELEE_WEAPON_ID
    assert public_event["structured_payload"]["damage_expression"] == "1d1+1+db"
    assert public_event["structured_payload"]["impaling_extra_damage_applied"] is True
    assert COC7_MELEE_WEAPON_RULE_REFERENCE in public_event["structured_payload"][
        "rules_reference"
    ]
    player_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "investigator", "viewer_id": "investigator-1"},
    ).json()
    assert NPC_SECRET not in str(player_state)
    projected_npc = next(
        npc
        for npc in player_state["canonical_projection"]["npcs"]
        if npc["npc_id"] == NPC_ID
    )
    assert "current_hit_points" not in projected_npc


def test_manual_creation_page_exposes_reviewed_melee_weapon_fields(
    client: TestClient,
) -> None:
    response = client.get("/app/investigators/new")

    assert response.status_code == 200
    assert 'name="melee_weapons_text"' in response.text
    assert "中型刀具 | 斗殴 | 25 | 1d4+2+DB | 是" in response.text
    assert "燃烧、眩晕等未建模特殊效果" in response.text
    assert COC7_MELEE_WEAPON_RULE_REFERENCE in response.text
    assert COC7_MELEE_WEAPON_SHEET_REFERENCE in response.text
