from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

import coc_runner.application.session_service as session_service_module
from coc_runner.application.dice_execution import LocalDiceExecutionBackend
from coc_runner.application.investigator_creation import (
    format_manual_weapon_lines,
    parse_manual_weapon_lines,
)
from coc_runner.application.session_service import SessionService
from coc_runner.domain.combat import (
    COC7_FIREARM_RULE_REFERENCE,
    COC7_FIREARM_SHEET_REFERENCE,
    FirearmRangeBand,
    firearm_outcome_meets_required_level,
    firearm_roll_malfunctions,
    resolve_firearm_attack_parameters,
    resolve_firearm_dice_modifiers,
    resolve_firearm_max_shots_per_round,
    resolve_investigator_firearm_skill_value,
)
from coc_runner.domain.dice import (
    AttackDefenseMode,
    D100Roll,
    RollOutcome,
    evaluate_d100_roll,
    maximum_damage_expression,
)
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    AdvanceCombatTurnRequest,
    CharacterImportSyncPolicy,
    CharacterWeaponProfile,
    EndCombatContextRequest,
    InvestigatorFirearmAimRequest,
    InvestigatorFirearmReloadRequest,
    InvestigatorNpcFirearmAttackRequest,
    InvestigatorNpcMeleeAttackRequest,
    KeeperCombatNpcDistanceRequest,
    KeeperNpcMeleeDefenseRequest,
    KeeperNpcStateRequest,
    SessionCharacterState,
    SessionWeaponState,
    StartCombatContextRequest,
    ViewerRole,
)
from knowledge.ingest import KnowledgeIngestor, XlsxCellSnapshot, XlsxSheetSnapshot
from tests.helpers import make_participant, make_scenario
from tests.test_session_import import KEEPER_ID, _get_snapshot


NPC_ID = "npc.firearm-target"
WEAPON_ID = "weapon.test-32-revolver"


def _weapon(
    *,
    capacity: int = 6,
    reserve: int = 6,
    malfunction: int = 100,
    attacks_per_round: str = "1(3)",
) -> dict:
    return {
        "weapon_id": WEAPON_ID,
        "name": ".32 左轮手枪",
        "skill_name": "射击（手枪）",
        "card_skill_value": 20,
        "damage_expression": "1d8",
        "base_range_yards": 15,
        "impaling": True,
        "attacks_per_round": attacks_per_round,
        "magazine_capacity": capacity,
        "malfunction_threshold": malfunction,
        "starting_reserve_ammo": reserve,
        "source_anchor": "人物卡!B54:AJ54",
    }


def _scenario() -> dict:
    return make_scenario(
        start_scene_id="scene.firearm-test",
        scenes=[
            {
                "scene_id": "scene.firearm-test",
                "title": "封闭靶场",
                "summary": "Keeper 正在确认安全距离。",
                "phase": "confrontation",
                "revealed": True,
            }
        ],
        npcs=[
            {
                "npc_id": NPC_ID,
                "name": "持械嫌疑人",
                "role": "测试目标",
                "initial_attitude": "hostile",
                "keeper_notes": ["KEEPER-ONLY-FIREARM-HP"],
                "combat_profile": {
                    "strength": 60,
                    "constitution": 70,
                    "size": 70,
                    "dexterity": 40,
                    "fighting_brawl": 45,
                    "dodge": 20,
                    "attack_label": "短棍",
                    "damage_expression": "1d4+db",
                },
            }
        ],
    )


def _start_session(
    client: TestClient,
    *,
    distance_feet: int | None = 30,
    capacity: int = 6,
    reserve: int = 6,
    malfunction: int = 100,
    attacks_per_round: str = "1(3)",
    participant_count: int = 1,
    weapon_payload: dict | None = None,
) -> tuple[str, int]:
    participants = []
    for index in range(1, participant_count + 1):
        participant = make_participant(
            f"investigator-{index}",
            f"调查员{index}",
        )
        if index == 1:
            selected_weapon = weapon_payload or _weapon(
                capacity=capacity,
                reserve=reserve,
                malfunction=malfunction,
                attacks_per_round=attacks_per_round,
            )
            participant["character"]["skills"][selected_weapon["skill_name"]] = 70
            participant["character"]["weapons"] = [selected_weapon]
        participants.append(participant)
    started = client.post(
        "/sessions/start",
        json={
            "keeper_name": "枪械测试 Keeper",
            "keeper_id": KEEPER_ID,
            "scenario": _scenario(),
            "participants": participants,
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
    version = _get_snapshot(client, session_id)["state_version"]
    revealed = service.update_keeper_npc_state(
        session_id,
        NPC_ID,
        KeeperNpcStateRequest(
            operator_id=KEEPER_ID,
            expected_state_version=version,
            stance="敌对",
            known_to_investigators=True,
            present_in_current_scene=True,
            public_note="嫌疑人站在 Keeper 确认的位置。",
            update_confirmed=True,
        ),
    )
    combat = service.start_combat_context(
        session_id,
        StartCombatContextRequest(
            operator_id=KEEPER_ID,
            starting_actor_id="investigator-1",
            npc_actor_ids=[NPC_ID],
            npc_distance_feet=(
                {NPC_ID: distance_feet} if distance_feet is not None else {}
            ),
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
            tens_dice=[selected_tens] * (bonus_dice + penalty_dice + 1),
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


def _advance_back_to_investigator(client: TestClient, session_id: str) -> int:
    service = client.app.state.session_service
    version = _get_snapshot(client, session_id)["state_version"]
    advanced = service.advance_combat_turn(
        session_id,
        AdvanceCombatTurnRequest(
            operator_id=KEEPER_ID,
            expected_state_version=version,
        ),
    )
    if advanced.combat_context.current_actor_id != "investigator-1":
        advanced = service.advance_combat_turn(
            session_id,
            AdvanceCombatTurnRequest(
                operator_id=KEEPER_ID,
                expected_state_version=advanced.state_version,
            ),
        )
    assert advanced.combat_context.current_actor_id == "investigator-1"
    return advanced.state_version


def test_firearm_rules_are_anchored_to_rulebook_and_blank_card() -> None:
    assert "PDF p96-102" in COC7_FIREARM_RULE_REFERENCE
    assert "远程攻击" in COC7_FIREARM_RULE_REFERENCE
    assert "瞄准" in COC7_FIREARM_RULE_REFERENCE
    assert "多发射击" in COC7_FIREARM_RULE_REFERENCE
    assert "霰弹枪" in COC7_FIREARM_RULE_REFERENCE
    assert "B54:AJ56" in COC7_FIREARM_SHEET_REFERENCE
    assert "武器列表!B58:I66" in COC7_FIREARM_SHEET_REFERENCE
    assert "武器列表!B67:N89" in COC7_FIREARM_SHEET_REFERENCE
    assert "每轮" in COC7_FIREARM_SHEET_REFERENCE
    assert "故障值" in COC7_FIREARM_SHEET_REFERENCE


def test_firearm_range_difficulty_and_point_blank_bonus_are_deterministic() -> None:
    point_blank = resolve_firearm_attack_parameters(
        distance_feet=39,
        base_range_yards=15,
        dexterity=65,
    )
    base = resolve_firearm_attack_parameters(
        distance_feet=40,
        base_range_yards=15,
        dexterity=65,
    )
    long = resolve_firearm_attack_parameters(
        distance_feet=90,
        base_range_yards=15,
        dexterity=65,
    )
    extreme = resolve_firearm_attack_parameters(
        distance_feet=180,
        base_range_yards=15,
        dexterity=65,
    )

    assert (point_blank.range_band, point_blank.bonus_dice) == (
        FirearmRangeBand.POINT_BLANK,
        1,
    )
    assert base.required_outcome == RollOutcome.SUCCESS
    assert long.required_outcome == RollOutcome.HARD_SUCCESS
    assert extreme.required_outcome == RollOutcome.EXTREME_SUCCESS
    assert firearm_outcome_meets_required_level(
        RollOutcome.EXTREME_SUCCESS,
        RollOutcome.HARD_SUCCESS,
    )
    assert not firearm_outcome_meets_required_level(
        RollOutcome.SUCCESS,
        RollOutcome.HARD_SUCCESS,
    )
    with pytest.raises(ValueError, match="四倍"):
        resolve_firearm_attack_parameters(
            distance_feet=181,
            base_range_yards=15,
            dexterity=65,
        )


def test_firearm_skill_maximum_damage_and_malfunction_rules() -> None:
    assert resolve_investigator_firearm_skill_value(
        skill_name="射击（手枪）",
        skills={"射击(手枪)": 72},
        card_skill_value=20,
    ) == 72
    assert resolve_investigator_firearm_skill_value(
        skill_name="射击（手枪）",
        skills={},
        card_skill_value=20,
    ) == 20
    assert maximum_damage_expression("1d8+2") == 10
    assert firearm_roll_malfunctions(roll_total=100, malfunction_threshold=100)
    assert not firearm_roll_malfunctions(roll_total=99, malfunction_threshold=100)


@pytest.mark.parametrize(
    ("card_value", "expected"),
    [
        ("1", 1),
        ("2", 2),
        ("1(3)", 3),
        ("1（3）", 3),
        (" 1 ( 3 ) ", 3),
        ("1(30)", 1),
        ("20", 1),
        ("1/自动", 1),
        ("全自动", 1),
        ("", 1),
    ],
)
def test_blank_card_attacks_per_round_resolves_only_discrete_shots(
    card_value: str,
    expected: int,
) -> None:
    assert resolve_firearm_max_shots_per_round(card_value) == expected


def test_aim_and_multiple_shot_modifiers_net_and_cap_deterministically() -> None:
    assert resolve_firearm_dice_modifiers(
        range_bonus_dice=1,
        aimed=True,
        multiple_shots=True,
    ).bonus_dice == 1
    assert resolve_firearm_dice_modifiers(
        range_bonus_dice=0,
        aimed=False,
        multiple_shots=True,
    ).penalty_dice == 1
    assert resolve_firearm_dice_modifiers(
        range_bonus_dice=0,
        aimed=True,
        multiple_shots=False,
    ).bonus_dice == 1
    capped = resolve_firearm_dice_modifiers(
        range_bonus_dice=2,
        aimed=True,
        multiple_shots=False,
    )
    assert (capped.bonus_dice, capped.penalty_dice) == (2, 0)
    with pytest.raises(ValueError, match="range bonus"):
        resolve_firearm_dice_modifiers(
            range_bonus_dice=-1,
            aimed=False,
            multiple_shots=False,
        )


def test_character_import_weapon_merge_preserves_runtime_compatible_profiles() -> None:
    current = CharacterWeaponProfile.model_validate(_weapon(capacity=6, reserve=2))
    conflicting = current.model_copy(update={"magazine_capacity": 2})
    added = current.model_copy(
        update={
            "weapon_id": "weapon.added",
            "name": "备用手枪",
        }
    )

    merged, applied, conflicts = SessionService._resolve_imported_weapon_profiles(
        current_weapons=[current],
        imported_weapons=[conflicting, added],
        sync_policy=CharacterImportSyncPolicy.REFRESH_WITH_MERGE,
    )
    static_only, static_applied, static_conflicts = (
        SessionService._resolve_imported_weapon_profiles(
            current_weapons=[current],
            imported_weapons=[added],
            sync_policy=CharacterImportSyncPolicy.REFRESH_STATIC_FIELDS_ONLY,
        )
    )

    assert merged == [current, added]
    assert applied is True
    assert conflicts == [WEAPON_ID]
    assert static_only == [current]
    assert static_applied is False
    assert static_conflicts == []


def test_manual_weapon_rows_follow_blank_card_order_and_reject_bad_rules() -> None:
    raw = ".32 左轮手枪 | 射击（手枪） | 20 | 1d8 | 15 | 是 | 1(3) | 6 | 100 | 12"
    weapons = parse_manual_weapon_lines(raw)

    assert len(weapons) == 1
    weapon = weapons[0]
    assert weapon.weapon_id == "manual-weapon-1"
    assert weapon.damage_expression == "1d8"
    assert weapon.impaling is True
    assert weapon.starting_reserve_ammo == 12
    assert format_manual_weapon_lines(weapons) == raw
    with pytest.raises(ValueError):
        parse_manual_weapon_lines("伪造武器 | 射击（手枪） | 99 | 任意伤害")


def test_manual_shotgun_row_round_trips_blank_card_damage_and_range_bands() -> None:
    raw = (
        "12 号霰弹枪（泵动） | 射击（步枪/霰弹枪） | 25 | "
        "4D6/2D6/1D6 | 10/20/50 | 否 | 1 | 5 | 100 | 10"
    )

    weapons = parse_manual_weapon_lines(raw)

    assert len(weapons) == 1
    assert weapons[0].damage_expression == "4d6"
    assert weapons[0].base_range_yards == 10
    assert [
        (band.maximum_range_yards, band.damage_expression)
        for band in weapons[0].range_damage_bands
    ] == [(10, "4d6"), (20, "2d6"), (50, "1d6")]
    assert format_manual_weapon_lines(weapons) == raw.replace("D", "d")
    with pytest.raises(ValueError):
        parse_manual_weapon_lines(
            "坏霰弹枪 | 射击（步枪/霰弹枪） | 25 | "
            "4d6/2d6 | 10/20/50 | 否 | 1 | 5 | 100 | 10"
        )


def test_xlsx_weapon_row_extracts_structured_profile_and_provenance() -> None:
    sheet = XlsxSheetSnapshot(
        name="人物卡",
        merged_ranges=[],
        cells={
            "B54": XlsxCellSnapshot(".32(7.65mm)左轮手枪"),
            "M54": XlsxCellSnapshot("射击（手枪）"),
            "Q54": XlsxCellSnapshot("20"),
            "W54": XlsxCellSnapshot("1D8"),
            "AA54": XlsxCellSnapshot("15"),
            "AC54": XlsxCellSnapshot("√"),
            "AE54": XlsxCellSnapshot("1(3)"),
            "AG54": XlsxCellSnapshot("6"),
            "AJ54": XlsxCellSnapshot("100"),
        },
    )

    weapons, ambiguities, provenance = (
        KnowledgeIngestor._extract_integrated_workbook_weapons(
            sheet,
            source_workbook="COC七版规则空白卡.xlsx",
        )
    )

    assert ambiguities == []
    assert len(weapons) == 1
    assert weapons[0] == CharacterWeaponProfile(
        weapon_id="weapon-sheet-row-54",
        name=".32(7.65mm)左轮手枪",
        skill_name="射击（手枪）",
        card_skill_value=20,
        damage_expression="1d8",
        base_range_yards=15,
        impaling=True,
        attacks_per_round="1(3)",
        magazine_capacity=6,
        malfunction_threshold=100,
        starting_reserve_ammo=0,
        source_anchor="人物卡!B54:AJ54",
    )
    assert provenance["weapons.weapon-sheet-row-54"].source_anchor == "B54:AJ54"


def test_xlsx_shotgun_row_extracts_range_dependent_damage_profile() -> None:
    sheet = XlsxSheetSnapshot(
        name="人物卡",
        merged_ranges=[],
        cells={
            "B55": XlsxCellSnapshot("12 号霰弹枪（泵动）"),
            "M55": XlsxCellSnapshot("射击（步枪/霰弹枪）"),
            "Q55": XlsxCellSnapshot("25"),
            "W55": XlsxCellSnapshot("4D6/2D6/1D6"),
            "AA55": XlsxCellSnapshot("10/20/50"),
            "AC55": XlsxCellSnapshot("×"),
            "AE55": XlsxCellSnapshot("1"),
            "AG55": XlsxCellSnapshot("5"),
            "AJ55": XlsxCellSnapshot("100"),
        },
    )

    weapons, ambiguities, provenance = (
        KnowledgeIngestor._extract_integrated_workbook_weapons(
            sheet,
            source_workbook="COC七版规则空白卡.xlsx",
        )
    )

    assert ambiguities == []
    assert len(weapons) == 1
    assert weapons[0].damage_expression == "4d6"
    assert weapons[0].base_range_yards == 10
    assert [
        (band.maximum_range_yards, band.damage_expression)
        for band in weapons[0].range_damage_bands
    ] == [(10, "4d6"), (20, "2d6"), (50, "1d6")]
    assert provenance["weapons.weapon-sheet-row-55"].source_anchor == "B55:AJ55"


def test_weapon_runtime_schema_rejects_mismatched_state_key() -> None:
    with pytest.raises(ValidationError, match="keys must match"):
        SessionCharacterState(
            actor_id="investigator-1",
            current_hit_points=10,
            current_magic_points=10,
            current_sanity=50,
            weapon_states={
                "forged-key": SessionWeaponState(
                    weapon_id=WEAPON_ID,
                    loaded_ammo=6,
                )
            },
        )


def test_keeper_distance_and_card_backed_single_shot_mutate_once(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id, version = _start_session(client, distance_feet=40)
    _use_rolls(client, 50)
    monkeypatch.setattr(
        session_service_module,
        "roll_damage_expression",
        lambda expression, *, db_expression=None, seed=None: 4,
    )

    response = client.app.state.session_service.perform_investigator_npc_firearm_attack(
        session_id,
        InvestigatorNpcFirearmAttackRequest(
            actor_id="investigator-1",
            target_npc_id=NPC_ID,
            weapon_id=WEAPON_ID,
            expected_state_version=version,
        ),
    )

    assert response.skill_value == 70
    assert response.range_band == FirearmRangeBand.BASE
    assert response.required_outcome == RollOutcome.SUCCESS
    assert response.success is True
    assert response.final_damage == 4
    assert response.ammo_remaining == 5
    after = _get_snapshot(client, session_id)
    assert after["character_states"]["investigator-1"]["weapon_states"][WEAPON_ID][
        "loaded_ammo"
    ] == 5
    assert after["canonical_state"]["npc_runtime"][NPC_ID]["current_hit_points"] == 10
    assert after["combat_context"]["current_turn_action_recorded"] is True
    public_event = after["timeline"][-1]
    assert public_event["structured_payload"]["rules_reference"] == COC7_FIREARM_RULE_REFERENCE
    assert "current_hit_points" not in str(public_event)

    with pytest.raises(ConflictError):
        client.app.state.session_service.perform_investigator_npc_firearm_attack(
            session_id,
            InvestigatorNpcFirearmAttackRequest(
                actor_id="investigator-1",
                target_npc_id=NPC_ID,
                weapon_id=WEAPON_ID,
                expected_state_version=version,
            ),
        )
    assert _get_snapshot(client, session_id) == after


def test_investigator_shotgun_uses_target_distance_damage_band(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    shotgun = {
        **_weapon(capacity=5, reserve=10, attacks_per_round="1"),
        "name": "12 号霰弹枪（泵动）",
        "skill_name": "射击（步枪/霰弹枪）",
        "damage_expression": "4d6",
        "base_range_yards": 10,
        "range_damage_bands": [
            {"maximum_range_yards": 10, "damage_expression": "4d6"},
            {"maximum_range_yards": 20, "damage_expression": "2d6"},
            {"maximum_range_yards": 50, "damage_expression": "1d6"},
        ],
        "impaling": False,
    }
    rolled_expressions: list[str] = []

    def roll_damage(
        expression: str,
        *,
        db_expression: str | None = None,
        seed: int | None = None,
    ) -> int:
        assert db_expression is None
        assert seed is None
        rolled_expressions.append(expression)
        return 5

    monkeypatch.setattr(session_service_module, "roll_damage_expression", roll_damage)
    session_id, version = _start_session(
        client,
        distance_feet=60,
        weapon_payload=shotgun,
    )
    player_page = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    assert player_page.status_code == 200
    assert "伤害 4d6/2d6/1d6" in player_page.text
    assert "射程 10/20/50 码" in player_page.text
    assert "霰弹枪按人物卡的配对射程档自动选择伤害" in player_page.text
    _use_rolls(client, 30)

    response = client.app.state.session_service.perform_investigator_npc_firearm_attack(
        session_id,
        InvestigatorNpcFirearmAttackRequest(
            actor_id="investigator-1",
            target_npc_id=NPC_ID,
            weapon_id=WEAPON_ID,
            expected_state_version=version,
        ),
    )

    assert response.range_band == FirearmRangeBand.LONG
    assert response.required_outcome == RollOutcome.HARD_SUCCESS
    assert response.damage_expression == "2d6"
    assert response.damage_range_maximum_yards == 20
    assert response.final_damage == 5
    assert rolled_expressions == ["2d6"]
    event = _get_snapshot(client, session_id)["timeline"][-1]
    assert event["structured_payload"]["damage_expression"] == "2d6"
    assert event["structured_payload"]["damage_range_maximum_yards"] == 20
    assert "按 20 码档结算 2d6 伤害" in event["text"]


def test_shotgun_beyond_card_maximum_range_fails_without_mutation(
    client: TestClient,
) -> None:
    shotgun = {
        **_weapon(capacity=5, reserve=10, attacks_per_round="1"),
        "name": "12 号霰弹枪（泵动）",
        "skill_name": "射击（步枪/霰弹枪）",
        "damage_expression": "4d6",
        "base_range_yards": 10,
        "range_damage_bands": [
            {"maximum_range_yards": 10, "damage_expression": "4d6"},
            {"maximum_range_yards": 20, "damage_expression": "2d6"},
            {"maximum_range_yards": 50, "damage_expression": "1d6"},
        ],
        "impaling": False,
    }
    session_id, version = _start_session(
        client,
        distance_feet=151,
        weapon_payload=shotgun,
    )
    before = _get_snapshot(client, session_id)

    with pytest.raises(ValueError, match="分段表"):
        client.app.state.session_service.perform_investigator_npc_firearm_attack(
            session_id,
            InvestigatorNpcFirearmAttackRequest(
                actor_id="investigator-1",
                target_npc_id=NPC_ID,
                weapon_id=WEAPON_ID,
                expected_state_version=version,
            ),
        )

    assert _get_snapshot(client, session_id) == before


def test_full_action_aim_persists_until_next_matching_shot_then_is_consumed(
    client: TestClient,
) -> None:
    session_id, version = _start_session(client, distance_feet=40)
    service = client.app.state.session_service

    aimed = service.aim_investigator_firearm(
        session_id,
        InvestigatorFirearmAimRequest(
            actor_id="investigator-1",
            target_npc_id=NPC_ID,
            weapon_id=WEAPON_ID,
            expected_state_version=version,
        ),
    )
    aimed_snapshot = _get_snapshot(client, session_id)
    assert aimed.weapon_name == ".32 左轮手枪"
    assert aimed_snapshot["combat_context"]["current_turn_action_recorded"] is True
    assert aimed_snapshot["character_states"]["investigator-1"]["weapon_states"][
        WEAPON_ID
    ]["aimed_target_npc_id"] == NPC_ID

    next_version = _advance_back_to_investigator(client, session_id)
    _use_rolls(client, 50)
    fired = service.perform_investigator_npc_firearm_attack(
        session_id,
        InvestigatorNpcFirearmAttackRequest(
            actor_id="investigator-1",
            target_npc_id=NPC_ID,
            weapon_id=WEAPON_ID,
            expected_state_version=next_version,
        ),
    )

    assert fired.aim_bonus_used is True
    assert fired.shots_requested == 1
    assert fired.shots_fired == 1
    assert fired.shot_results[0].roll.bonus_dice == 1
    assert fired.shot_results[0].roll.penalty_dice == 0
    weapon_state = _get_snapshot(client, session_id)["character_states"][
        "investigator-1"
    ]["weapon_states"][WEAPON_ID]
    assert weapon_state.get("aimed_target_npc_id") is None


def test_aimed_three_shot_attack_resolves_each_shot_and_card_ammo_once(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id, version = _start_session(client, distance_feet=40)
    service = client.app.state.session_service
    aimed = service.aim_investigator_firearm(
        session_id,
        InvestigatorFirearmAimRequest(
            actor_id="investigator-1",
            target_npc_id=NPC_ID,
            weapon_id=WEAPON_ID,
            expected_state_version=version,
        ),
    )
    next_version = _advance_back_to_investigator(client, session_id)
    assert next_version > aimed.state_version
    _use_rolls(client, 30, 40, 80)
    monkeypatch.setattr(
        session_service_module,
        "roll_damage_expression",
        lambda expression, *, db_expression=None, seed=None: 1,
    )

    response = service.perform_investigator_npc_firearm_attack(
        session_id,
        InvestigatorNpcFirearmAttackRequest(
            actor_id="investigator-1",
            target_npc_id=NPC_ID,
            weapon_id=WEAPON_ID,
            shot_count=3,
            expected_state_version=next_version,
        ),
    )

    assert response.shots_requested == 3
    assert response.shots_fired == 3
    assert response.multiple_shot_penalty_applied is True
    assert response.aim_bonus_used is True
    assert [shot.success for shot in response.shot_results] == [True, True, False]
    assert [
        (shot.roll.bonus_dice, shot.roll.penalty_dice)
        for shot in response.shot_results
    ] == [(0, 0), (0, 1), (0, 1)]
    assert response.final_damage == 2
    assert response.ammo_remaining == 3
    after = _get_snapshot(client, session_id)
    assert after["canonical_state"]["npc_runtime"][NPC_ID]["current_hit_points"] == 12
    public_payload = after["timeline"][-1]["structured_payload"]
    assert public_payload["shots_fired"] == 3
    assert "current_hit_points" not in str(public_payload)


def test_multiple_shots_stop_on_malfunction_and_consume_only_attempted_rounds(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id, version = _start_session(
        client,
        distance_feet=40,
        malfunction=96,
    )
    _use_rolls(client, 30, 96, 20)
    monkeypatch.setattr(
        session_service_module,
        "roll_damage_expression",
        lambda expression, *, db_expression=None, seed=None: 1,
    )

    response = client.app.state.session_service.perform_investigator_npc_firearm_attack(
        session_id,
        InvestigatorNpcFirearmAttackRequest(
            actor_id="investigator-1",
            target_npc_id=NPC_ID,
            weapon_id=WEAPON_ID,
            shot_count=3,
            expected_state_version=version,
        ),
    )

    assert response.shots_fired == 2
    assert [shot.malfunctioned for shot in response.shot_results] == [False, True]
    assert response.malfunctioned is True
    assert response.ammo_remaining == 4
    weapon_state = _get_snapshot(client, session_id)["character_states"][
        "investigator-1"
    ]["weapon_states"][WEAPON_ID]
    assert weapon_state["malfunctioned"] is True


def test_multiple_shots_stop_when_target_is_defeated(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id, version = _start_session(client, distance_feet=40)
    _use_rolls(client, 30, 40, 50)
    monkeypatch.setattr(
        session_service_module,
        "roll_damage_expression",
        lambda expression, *, db_expression=None, seed=None: 20,
    )

    response = client.app.state.session_service.perform_investigator_npc_firearm_attack(
        session_id,
        InvestigatorNpcFirearmAttackRequest(
            actor_id="investigator-1",
            target_npc_id=NPC_ID,
            weapon_id=WEAPON_ID,
            shot_count=3,
            expected_state_version=version,
        ),
    )

    assert response.target_defeated is True
    assert response.shots_fired == 1
    assert response.ammo_remaining == 5
    assert len(response.shot_results) == 1


def test_shot_count_over_card_rate_or_loaded_ammo_fails_without_mutation(
    client: TestClient,
) -> None:
    rate_session_id, rate_version = _start_session(
        client,
        attacks_per_round="1",
    )
    service = client.app.state.session_service
    rate_before = _get_snapshot(client, rate_session_id)
    with pytest.raises(ValueError, match="最多射击 1 发"):
        service.perform_investigator_npc_firearm_attack(
            rate_session_id,
            InvestigatorNpcFirearmAttackRequest(
                actor_id="investigator-1",
                target_npc_id=NPC_ID,
                weapon_id=WEAPON_ID,
                shot_count=2,
                expected_state_version=rate_version,
            ),
        )
    assert _get_snapshot(client, rate_session_id) == rate_before

    ammo_session_id, ammo_version = _start_session(client, capacity=2)
    ammo_before = _get_snapshot(client, ammo_session_id)
    with pytest.raises(ConflictError, match="足够弹药"):
        service.perform_investigator_npc_firearm_attack(
            ammo_session_id,
            InvestigatorNpcFirearmAttackRequest(
                actor_id="investigator-1",
                target_npc_id=NPC_ID,
                weapon_id=WEAPON_ID,
                shot_count=3,
                expected_state_version=ammo_version,
            ),
        )
    assert _get_snapshot(client, ammo_session_id) == ammo_before


def test_long_range_regular_success_misses_but_consumes_one_round(
    client: TestClient,
) -> None:
    session_id, version = _start_session(client, distance_feet=60)
    _use_rolls(client, 40)

    response = client.app.state.session_service.perform_investigator_npc_firearm_attack(
        session_id,
        InvestigatorNpcFirearmAttackRequest(
            actor_id="investigator-1",
            target_npc_id=NPC_ID,
            weapon_id=WEAPON_ID,
            expected_state_version=version,
        ),
    )

    assert response.roll.outcome == RollOutcome.SUCCESS
    assert response.range_band == FirearmRangeBand.LONG
    assert response.required_outcome == RollOutcome.HARD_SUCCESS
    assert response.success is False
    assert response.final_damage == 0
    assert response.ammo_remaining == 5
    assert _get_snapshot(client, session_id)["canonical_state"]["npc_runtime"][NPC_ID][
        "current_hit_points"
    ] == 14


def test_extreme_impaling_hit_uses_maximum_plus_roll(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id, version = _start_session(client, distance_feet=150)
    _use_rolls(client, 10)
    monkeypatch.setattr(
        session_service_module,
        "maximum_damage_expression",
        lambda expression, *, db_expression=None: 8,
    )
    monkeypatch.setattr(
        session_service_module,
        "roll_damage_expression",
        lambda expression, *, db_expression=None, seed=None: 3,
    )

    response = client.app.state.session_service.perform_investigator_npc_firearm_attack(
        session_id,
        InvestigatorNpcFirearmAttackRequest(
            actor_id="investigator-1",
            target_npc_id=NPC_ID,
            weapon_id=WEAPON_ID,
            expected_state_version=version,
        ),
    )

    assert response.range_band == FirearmRangeBand.EXTREME
    assert response.roll.outcome == RollOutcome.EXTREME_SUCCESS
    assert response.success is True
    assert response.final_damage == 11


def test_malfunction_locks_weapon_and_reload_cannot_clear_it(client: TestClient) -> None:
    session_id, version = _start_session(
        client,
        distance_feet=30,
        malfunction=96,
    )
    _use_rolls(client, 96)
    response = client.app.state.session_service.perform_investigator_npc_firearm_attack(
        session_id,
        InvestigatorNpcFirearmAttackRequest(
            actor_id="investigator-1",
            target_npc_id=NPC_ID,
            weapon_id=WEAPON_ID,
            expected_state_version=version,
        ),
    )
    assert response.malfunctioned is True
    assert response.success is False
    assert response.ammo_remaining == 5

    next_version = _advance_back_to_investigator(client, session_id)
    before = _get_snapshot(client, session_id)
    with pytest.raises(ConflictError, match="Keeper"):
        client.app.state.session_service.reload_investigator_firearm(
            session_id,
            InvestigatorFirearmReloadRequest(
                actor_id="investigator-1",
                weapon_id=WEAPON_ID,
                expected_state_version=next_version,
            ),
        )
    assert _get_snapshot(client, session_id) == before


def test_reload_consumes_only_registered_reserve_and_the_current_action(
    client: TestClient,
) -> None:
    session_id, version = _start_session(client, distance_feet=30, reserve=2)
    _use_rolls(client, 80)
    client.app.state.session_service.perform_investigator_npc_firearm_attack(
        session_id,
        InvestigatorNpcFirearmAttackRequest(
            actor_id="investigator-1",
            target_npc_id=NPC_ID,
            weapon_id=WEAPON_ID,
            expected_state_version=version,
        ),
    )
    next_version = _advance_back_to_investigator(client, session_id)

    response = client.app.state.session_service.reload_investigator_firearm(
        session_id,
        InvestigatorFirearmReloadRequest(
            actor_id="investigator-1",
            weapon_id=WEAPON_ID,
            expected_state_version=next_version,
        ),
    )

    assert response.rounds_loaded == 1
    assert response.loaded_ammo == 6
    assert response.reserve_ammo == 1
    assert _get_snapshot(client, session_id)["combat_context"][
        "current_turn_action_recorded"
    ] is True


def test_reload_melee_and_combat_end_clear_stored_firearm_aim(
    client: TestClient,
) -> None:
    session_id, version = _start_session(client, distance_feet=40)
    service = client.app.state.session_service
    _use_rolls(client, 90)
    fired = service.perform_investigator_npc_firearm_attack(
        session_id,
        InvestigatorNpcFirearmAttackRequest(
            actor_id="investigator-1",
            target_npc_id=NPC_ID,
            weapon_id=WEAPON_ID,
            expected_state_version=version,
        ),
    )
    next_version = _advance_back_to_investigator(client, session_id)
    aimed = service.aim_investigator_firearm(
        session_id,
        InvestigatorFirearmAimRequest(
            actor_id="investigator-1",
            target_npc_id=NPC_ID,
            weapon_id=WEAPON_ID,
            expected_state_version=next_version,
        ),
    )
    next_version = _advance_back_to_investigator(client, session_id)
    reloaded = service.reload_investigator_firearm(
        session_id,
        InvestigatorFirearmReloadRequest(
            actor_id="investigator-1",
            weapon_id=WEAPON_ID,
            expected_state_version=next_version,
        ),
    )
    assert reloaded.state_version > aimed.state_version > fired.state_version
    assert _get_snapshot(client, session_id)["character_states"]["investigator-1"][
        "weapon_states"
    ][WEAPON_ID].get("aimed_target_npc_id") is None

    next_version = _advance_back_to_investigator(client, session_id)
    aimed_again = service.aim_investigator_firearm(
        session_id,
        InvestigatorFirearmAimRequest(
            actor_id="investigator-1",
            target_npc_id=NPC_ID,
            weapon_id=WEAPON_ID,
            expected_state_version=next_version,
        ),
    )
    next_version = _advance_back_to_investigator(client, session_id)
    _use_rolls(client, 30, 90)
    melee_declaration = service.declare_investigator_npc_melee_attack(
        session_id,
        InvestigatorNpcMeleeAttackRequest(
            actor_id="investigator-1",
            target_npc_id=NPC_ID,
            expected_state_version=next_version,
        ),
    )
    melee = service.resolve_keeper_npc_melee_defense(
        session_id,
        KeeperNpcMeleeDefenseRequest(
            operator_id=KEEPER_ID,
            npc_id=NPC_ID,
            defense_mode=AttackDefenseMode.DODGE,
            expected_state_version=melee_declaration.state_version,
            response_confirmed=True,
        ),
    )
    assert melee.state_version > aimed_again.state_version
    assert _get_snapshot(client, session_id)["character_states"]["investigator-1"][
        "weapon_states"
    ][WEAPON_ID].get("aimed_target_npc_id") is None

    next_version = _advance_back_to_investigator(client, session_id)
    final_aim = service.aim_investigator_firearm(
        session_id,
        InvestigatorFirearmAimRequest(
            actor_id="investigator-1",
            target_npc_id=NPC_ID,
            weapon_id=WEAPON_ID,
            expected_state_version=next_version,
        ),
    )
    ended = service.end_combat_context(
        session_id,
        EndCombatContextRequest(
            operator_id=KEEPER_ID,
            end_reason="deescalated",
            expected_state_version=final_aim.state_version,
        ),
    )
    assert ended.combat_context.status.value == "resolved"
    assert _get_snapshot(client, session_id)["character_states"]["investigator-1"][
        "weapon_states"
    ][WEAPON_ID].get("aimed_target_npc_id") is None


def test_missing_distance_wrong_actor_and_unknown_weapon_are_fail_closed(
    client: TestClient,
) -> None:
    session_id, version = _start_session(
        client,
        distance_feet=None,
        participant_count=2,
    )
    service = client.app.state.session_service
    before = _get_snapshot(client, session_id)

    with pytest.raises(ValueError, match="距离"):
        service.perform_investigator_npc_firearm_attack(
            session_id,
            InvestigatorNpcFirearmAttackRequest(
                actor_id="investigator-1",
                target_npc_id=NPC_ID,
                weapon_id=WEAPON_ID,
                expected_state_version=version,
            ),
        )
    with pytest.raises(ValueError, match="距离"):
        service.aim_investigator_firearm(
            session_id,
            InvestigatorFirearmAimRequest(
                actor_id="investigator-1",
                target_npc_id=NPC_ID,
                weapon_id=WEAPON_ID,
                expected_state_version=version,
            ),
        )
    with pytest.raises(PermissionError):
        service.perform_investigator_npc_firearm_attack(
            session_id,
            InvestigatorNpcFirearmAttackRequest(
                actor_id="investigator-2",
                target_npc_id=NPC_ID,
                weapon_id=WEAPON_ID,
                expected_state_version=version,
            ),
        )
    assert _get_snapshot(client, session_id) == before

    distance = service.set_keeper_combat_npc_distance(
        session_id,
        KeeperCombatNpcDistanceRequest(
            operator_id=KEEPER_ID,
            participant_actor_id="investigator-1",
            npc_id=NPC_ID,
            distance_feet=30,
            expected_state_version=version,
            distance_confirmed=True,
        ),
    )
    after_distance = _get_snapshot(client, session_id)
    with pytest.raises(PermissionError):
        service.aim_investigator_firearm(
            session_id,
            InvestigatorFirearmAimRequest(
                actor_id="investigator-2",
                target_npc_id=NPC_ID,
                weapon_id=WEAPON_ID,
                expected_state_version=distance.state_version,
            ),
        )
    with pytest.raises(ValueError, match="没有登记"):
        service.perform_investigator_npc_firearm_attack(
            session_id,
            InvestigatorNpcFirearmAttackRequest(
                actor_id="investigator-1",
                target_npc_id=NPC_ID,
                weapon_id="weapon.forged",
                expected_state_version=distance.state_version,
            ),
        )
    assert _get_snapshot(client, session_id) == after_distance


def test_investigator_firearm_uses_only_own_npc_distance(
    client: TestClient,
) -> None:
    session_id, version = _start_session(
        client,
        distance_feet=None,
        participant_count=2,
    )
    service = client.app.state.session_service
    other_distance = service.set_keeper_combat_npc_distance(
        session_id,
        KeeperCombatNpcDistanceRequest(
            operator_id=KEEPER_ID,
            participant_actor_id="investigator-2",
            npc_id=NPC_ID,
            distance_feet=30,
            expected_state_version=version,
            distance_confirmed=True,
        ),
    )
    before = _get_snapshot(client, session_id)

    with pytest.raises(ValueError, match="距离"):
        service.perform_investigator_npc_firearm_attack(
            session_id,
            InvestigatorNpcFirearmAttackRequest(
                actor_id="investigator-1",
                target_npc_id=NPC_ID,
                weapon_id=WEAPON_ID,
                expected_state_version=other_distance.state_version,
            ),
        )
    with pytest.raises(ValueError, match="距离"):
        service.aim_investigator_firearm(
            session_id,
            InvestigatorFirearmAimRequest(
                actor_id="investigator-1",
                target_npc_id=NPC_ID,
                weapon_id=WEAPON_ID,
                expected_state_version=other_distance.state_version,
            ),
        )
    assert _get_snapshot(client, session_id) == before
    player_page = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    assert player_page.status_code == 200
    assert "当前没有同时满足“Keeper 已确认距离" in player_page.text

    own_distance = service.set_keeper_combat_npc_distance(
        session_id,
        KeeperCombatNpcDistanceRequest(
            operator_id=KEEPER_ID,
            participant_actor_id="investigator-1",
            npc_id=NPC_ID,
            distance_feet=25,
            expected_state_version=other_distance.state_version,
            distance_confirmed=True,
        ),
    )
    player_page = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    assert player_page.status_code == 200
    assert "持械嫌疑人 · 25 英尺" in player_page.text
    aimed = service.aim_investigator_firearm(
        session_id,
        InvestigatorFirearmAimRequest(
            actor_id="investigator-1",
            target_npc_id=NPC_ID,
            weapon_id=WEAPON_ID,
            expected_state_version=own_distance.state_version,
        ),
    )
    assert aimed.target_npc_id == NPC_ID
    unrelated_move = service.set_keeper_combat_npc_distance(
        session_id,
        KeeperCombatNpcDistanceRequest(
            operator_id=KEEPER_ID,
            participant_actor_id="investigator-2",
            npc_id=NPC_ID,
            distance_feet=35,
            expected_state_version=aimed.state_version,
            distance_confirmed=True,
        ),
    )
    assert unrelated_move.aim_cleared is False
    after_unrelated = _get_snapshot(client, session_id)
    assert after_unrelated["character_states"]["investigator-1"]["weapon_states"][
        WEAPON_ID
    ]["aimed_target_npc_id"] == NPC_ID

    related_move = service.set_keeper_combat_npc_distance(
        session_id,
        KeeperCombatNpcDistanceRequest(
            operator_id=KEEPER_ID,
            participant_actor_id="investigator-1",
            npc_id=NPC_ID,
            distance_feet=26,
            expected_state_version=unrelated_move.state_version,
            distance_confirmed=True,
        ),
    )
    assert related_move.aim_cleared is True
    after_related = _get_snapshot(client, session_id)
    assert after_related["character_states"]["investigator-1"]["weapon_states"][
        WEAPON_ID
    ].get("aimed_target_npc_id") is None


def test_weapon_runtime_is_visible_only_to_owner_and_keeper(client: TestClient) -> None:
    session_id, version = _start_session(client, participant_count=2)
    service = client.app.state.session_service
    service.aim_investigator_firearm(
        session_id,
        InvestigatorFirearmAimRequest(
            actor_id="investigator-1",
            target_npc_id=NPC_ID,
            weapon_id=WEAPON_ID,
            expected_state_version=version,
        ),
    )
    owner = service.get_session_view(
        session_id,
        viewer_id="investigator-1",
        viewer_role=ViewerRole.INVESTIGATOR,
    ).model_dump(mode="json")
    peer = service.get_session_view(
        session_id,
        viewer_id="investigator-2",
        viewer_role=ViewerRole.INVESTIGATOR,
    ).model_dump(mode="json")
    keeper = service.get_session_view(
        session_id,
        viewer_id=KEEPER_ID,
        viewer_role=ViewerRole.KEEPER,
    ).model_dump(mode="json")

    assert owner["own_character_state"]["weapon_states"][WEAPON_ID]["loaded_ammo"] == 6
    assert owner["own_character_state"]["weapon_states"][WEAPON_ID][
        "aimed_target_npc_id"
    ] == NPC_ID
    assert peer["own_character_state"].get("weapon_states") is None
    assert "loaded_ammo" not in str(peer)
    assert "aimed_target_npc_id" not in str(peer)
    assert keeper["visible_character_states_by_actor"]["investigator-1"][
        "weapon_states"
    ][WEAPON_ID]["loaded_ammo"] == 6
    assert keeper["visible_character_states_by_actor"]["investigator-1"][
        "weapon_states"
    ][WEAPON_ID]["aimed_target_npc_id"] == NPC_ID
    assert "KEEPER-ONLY-FIREARM-HP" not in str(owner)
    assert "KEEPER-ONLY-FIREARM-HP" not in str(peer)


def test_modern_combat_forms_show_card_weapon_without_editable_rule_values(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id, version = _start_session(client, distance_feet=None)
    keeper_page = client.get(f"/app/sessions/{session_id}/keeper")
    assert keeper_page.status_code == 200
    assert "更新战斗距离" in keeper_page.text
    assert 'name="distance_feet"' in keeper_page.text

    distance_page = client.post(
        f"/app/sessions/{session_id}/keeper/combat/npc-distance",
        data={
            "operator_id": KEEPER_ID,
            "participant_actor_id": "investigator-1",
            "npc_id": NPC_ID,
            "distance_feet": "30",
            "expected_state_version": str(version),
            "distance_confirmed": "true",
        },
    )
    assert distance_page.status_code == 200, distance_page.text
    assert "战斗距离已由 Keeper 确认" in distance_page.text

    player_page = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    assert player_page.status_code == 200
    assert "人物卡武器" in player_page.text
    assert ".32 左轮手枪" in player_page.text
    assert COC7_FIREARM_RULE_REFERENCE in player_page.text
    assert COC7_FIREARM_SHEET_REFERENCE in player_page.text
    assert "/npc-firearm-attack" in player_page.text
    assert "/firearm-aim" in player_page.text
    assert 'name="weapon_id"' in player_page.text
    assert 'name="shot_count"' in player_page.text
    assert "每轮栏 1(3)（最多 3 发）" in player_page.text
    assert 'name="attack_target_value"' not in player_page.text
    assert 'name="damage_expression"' not in player_page.text
    assert 'name="base_range_yards"' not in player_page.text
    assert 'name="loaded_ammo"' not in player_page.text

    _use_rolls(client, 50)
    monkeypatch.setattr(
        session_service_module,
        "roll_damage_expression",
        lambda expression, *, db_expression=None, seed=None: 2,
    )
    fired = client.post(
        f"/app/sessions/{session_id}/investigator/investigator-1/npc-firearm-attack",
        data={
            "target_npc_id": NPC_ID,
            "weapon_id": WEAPON_ID,
            "shot_count": "1",
            "expected_state_version": str(version + 1),
            "attack_target_value": "99",
            "damage_expression": "99d99",
        },
    )
    assert fired.status_code == 200, fired.text
    assert "本回合射击已结算" in fired.text
    assert "射击：请求 1 发 · 实际 1 发" in fired.text
    assert "人物卡技能：射击（手枪） 70" in fired.text
    assert "99d99" not in fired.text


def test_modern_aim_form_records_only_card_weapon_and_public_target(
    client: TestClient,
) -> None:
    session_id, version = _start_session(client, distance_feet=40)
    aimed = client.post(
        f"/app/sessions/{session_id}/investigator/investigator-1/firearm-aim",
        data={
            "target_npc_id": NPC_ID,
            "weapon_id": WEAPON_ID,
            "expected_state_version": str(version),
            "attack_target_value": "99",
            "aim_bonus_dice": "20",
        },
    )

    assert aimed.status_code == 200, aimed.text
    assert "本回合瞄准已记录" in aimed.text
    assert ".32 左轮手枪" in aimed.text
    assert "1 个奖励骰" in aimed.text
    assert "aim_bonus_dice" not in aimed.text
    weapon_state = _get_snapshot(client, session_id)["character_states"][
        "investigator-1"
    ]["weapon_states"][WEAPON_ID]
    assert weapon_state["aimed_target_npc_id"] == NPC_ID
