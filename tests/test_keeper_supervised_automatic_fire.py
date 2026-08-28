from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import coc_runner.application.session_service as session_service_module
from coc_runner.domain.automatic_fire import (
    FirearmFiringMode,
    automatic_fire_volley_capacity,
    build_automatic_fire_volley_plan,
    parse_firearm_rate_profile,
    resolve_automatic_fire_skill_name,
    resolve_automatic_fire_hit_profile,
    resolve_automatic_fire_volley_parameters,
    resolve_reviewed_automatic_fire_skill,
)
from coc_runner.domain.combat import (
    FirearmDefenseChoice,
    NpcAttackMode,
    firearm_outcome_meets_required_level,
)
from coc_runner.domain.dice import RollOutcome
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    InvestigatorNpcAutomaticFireAttackRequest,
    InvestigatorNpcAutomaticFireResponseRequest,
    KeeperNpcAttackDeclarationRequest,
    ScenarioNpcFirearmProfile,
)
from tests.test_keeper_supervised_firearm_combat import (
    NPC_ID as TARGET_NPC_ID,
    WEAPON_ID as INVESTIGATOR_WEAPON_ID,
    _get_snapshot,
    _start_session,
    _use_rolls as _use_investigator_rolls,
    _weapon,
)
from tests.test_keeper_supervised_npc_firearm_combat import (
    NPC_ID as SHOOTER_NPC_ID,
    NPC_SECRET,
    WEAPON_ID as NPC_WEAPON_ID,
    _reveal_and_start_combat,
    _scenario as _npc_scenario,
    _start_active_session,
    _use_rolls as _use_npc_rolls,
)
from tests.test_session_import import KEEPER_ID


def _automatic_investigator_weapon(
    *,
    rate: str = "1(2)or全自动",
    name: str = "测试冲锋枪",
    skill_name: str = "射击（冲锋枪）",
) -> dict:
    return {
        **_weapon(capacity=30, reserve=60, attacks_per_round=rate),
        "name": name,
        "skill_name": skill_name,
        "damage_expression": "1d8",
        "base_range_yards": 100,
        "malfunction_threshold": 100,
    }


def _automatic_npc_firearm(*, rate: str = "1(3)or全自动") -> dict:
    return {
        "weapon_id": NPC_WEAPON_ID,
        "name": "测试冲锋枪",
        "skill_name": "射击（冲锋枪）",
        "skill_value": 40,
        "damage_expression": "1d10+2",
        "base_range_yards": 20,
        "impaling": True,
        "attacks_per_round": rate,
        "magazine_capacity": 20,
        "starting_loaded_ammo": 20,
        "starting_reserve_ammo": 20,
        "malfunction_threshold": 96,
        "source_anchor": "COC七版规则空白卡.xlsx 武器列表",
    }


def _set_character_armor(
    client: TestClient,
    session_id: str,
    *,
    actor_id: str,
    armor_value: int,
) -> None:
    service = client.app.state.session_service
    current = service.repository.get(session_id)
    assert current is not None
    snapshot = current.model_dump(mode="json")
    participant = next(
        item for item in snapshot["participants"] if item["actor_id"] == actor_id
    )
    participant["character"]["armor_value"] = armor_value
    snapshot["state_version"] = current.state_version + 1
    service.repository.save(
        type(current).model_validate(snapshot),
        reason="test_character_sheet_armor_fixture",
        expected_version=current.state_version,
    )


def _set_character_skill(
    client: TestClient,
    session_id: str,
    *,
    actor_id: str,
    skill_name: str,
    skill_value: int,
) -> int:
    service = client.app.state.session_service
    current = service.repository.get(session_id)
    assert current is not None
    snapshot = current.model_dump(mode="json")
    participant = next(
        item for item in snapshot["participants"] if item["actor_id"] == actor_id
    )
    participant["character"]["skills"][skill_name] = skill_value
    snapshot["state_version"] = current.state_version + 1
    updated = type(current).model_validate(snapshot)
    service.repository.save(
        updated,
        reason="test_character_sheet_automatic_fire_skill_fixture",
        expected_version=current.state_version,
    )
    return updated.state_version


@pytest.mark.parametrize(
    ("notation", "discrete", "burst", "full_auto"),
    [
        ("1(3)", 3, None, False),
        ("1 or 2", 2, None, False),
        ("1(2)or全自动", 2, None, True),
        ("1 or 3 burst", 1, 3, False),
        ("1or3连射", 1, 3, False),
        ("全自动", 0, None, True),
        ("1/自动", 1, None, True),
    ],
)
def test_blank_card_rate_notation_exposes_only_declared_modes(
    notation: str,
    discrete: int,
    burst: int | None,
    full_auto: bool,
) -> None:
    profile = parse_firearm_rate_profile(notation)

    assert profile.maximum_discrete_shots == discrete
    assert profile.burst_size == burst
    assert profile.full_auto_supported is full_auto


def test_full_auto_skill_uses_core_rule_and_blank_card_ak_mapping() -> None:
    rifle_skill = "射击（步枪/霰弹枪）"

    assert resolve_automatic_fire_skill_name(
        card_skill_name=rifle_skill,
        mode=FirearmFiringMode.BURST,
    ) == rifle_skill
    assert resolve_automatic_fire_skill_name(
        card_skill_name=rifle_skill,
        mode=FirearmFiringMode.FULL_AUTO,
    ) == "射击（冲锋枪）"
    assert resolve_automatic_fire_skill_name(
        card_skill_name="Firearms (Submachine Gun)",
        mode=FirearmFiringMode.FULL_AUTO,
    ) == "Firearms (Submachine Gun)"
    with pytest.raises(ValueError, match="冲锋枪还是机枪"):
        resolve_automatic_fire_skill_name(
            card_skill_name="射击（重武器）",
            mode=FirearmFiringMode.FULL_AUTO,
        )

    reviewed = resolve_reviewed_automatic_fire_skill(
        card_skill_name=rifle_skill,
        card_skill_value=70,
        mode=FirearmFiringMode.FULL_AUTO,
        reviewed_full_auto_skill_name="射击（冲锋枪）",
        reviewed_full_auto_skill_value=47,
    )
    assert reviewed.skill_name == "射击（冲锋枪）"
    assert reviewed.skill_value == 47
    assert reviewed.uses_separate_full_auto_skill is True
    with pytest.raises(ValueError, match="还需复核射击（冲锋枪）"):
        resolve_reviewed_automatic_fire_skill(
            card_skill_name=rifle_skill,
            card_skill_value=70,
            mode=FirearmFiringMode.FULL_AUTO,
        )


def test_npc_full_auto_skill_fields_must_be_reviewed_as_a_pair() -> None:
    payload = {
        **_automatic_npc_firearm(),
        "skill_name": "射击（步枪/霰弹枪）",
        "skill_value": 55,
        "full_auto_skill_name": "射击（冲锋枪）",
    }

    with pytest.raises(ValueError, match="reviewed together"):
        ScenarioNpcFirearmProfile.model_validate(payload)
    profile = ScenarioNpcFirearmProfile.model_validate(
        {**payload, "full_auto_skill_value": 40}
    )
    assert profile.full_auto_skill_name == "射击（冲锋枪）"
    assert profile.full_auto_skill_value == 40


def test_automatic_fire_plan_uses_skill_tenth_with_minimum_three() -> None:
    profile = parse_firearm_rate_profile("1(2)or全自动")

    assert automatic_fire_volley_capacity(20) == 3
    assert automatic_fire_volley_capacity(47) == 4
    assert [
        volley.bullets
        for volley in build_automatic_fire_volley_plan(
            mode=FirearmFiringMode.FULL_AUTO,
            rounds_to_fire=11,
            skill_value=47,
            rate_profile=profile,
        )
    ] == [4, 4, 3]
    assert [
        volley.bullets
        for volley in build_automatic_fire_volley_plan(
            mode=FirearmFiringMode.FULL_AUTO,
            rounds_to_fire=7,
            skill_value=63,
            rate_profile=profile,
        )
    ] == [4, 3]
    with pytest.raises(ValueError, match="每阵至少 3 发"):
        build_automatic_fire_volley_plan(
            mode=FirearmFiringMode.FULL_AUTO,
            rounds_to_fire=4,
            skill_value=20,
            rate_profile=profile,
        )


def test_short_burst_uses_weapon_fixed_count_not_skill_capacity() -> None:
    profile = parse_firearm_rate_profile("1or3连射")

    plan = build_automatic_fire_volley_plan(
        mode=FirearmFiringMode.BURST,
        rounds_to_fire=3,
        skill_value=80,
        rate_profile=profile,
    )

    assert [(volley.volley_number, volley.bullets) for volley in plan] == [(1, 3)]
    with pytest.raises(ValueError, match="固定弹数"):
        build_automatic_fire_volley_plan(
            mode=FirearmFiringMode.BURST,
            rounds_to_fire=2,
            skill_value=80,
            rate_profile=profile,
        )


def test_later_volleys_cap_penalty_then_raise_difficulty_until_impossible() -> None:
    results = [
        resolve_automatic_fire_volley_parameters(
            volley_number=number,
            base_required_outcome=RollOutcome.SUCCESS,
        )
        for number in range(1, 8)
    ]

    assert [(item.penalty_dice, item.required_outcome) for item in results[:6]] == [
        (0, RollOutcome.SUCCESS),
        (1, RollOutcome.SUCCESS),
        (2, RollOutcome.SUCCESS),
        (2, RollOutcome.HARD_SUCCESS),
        (2, RollOutcome.EXTREME_SUCCESS),
        (2, RollOutcome.CRITICAL_SUCCESS),
    ]
    assert results[6].impossible is True
    assert results[6].required_outcome is None
    assert firearm_outcome_meets_required_level(
        RollOutcome.CRITICAL_SUCCESS,
        RollOutcome.CRITICAL_SUCCESS,
    )


def test_aim_and_cover_net_before_automatic_difficulty_escalation() -> None:
    first = resolve_automatic_fire_volley_parameters(
        volley_number=1,
        base_required_outcome=RollOutcome.SUCCESS,
        range_bonus_dice=1,
        aimed=True,
        cover_penalty_dice=1,
    )
    fourth = resolve_automatic_fire_volley_parameters(
        volley_number=4,
        base_required_outcome=RollOutcome.SUCCESS,
        range_bonus_dice=1,
        aimed=True,
        cover_penalty_dice=1,
    )

    assert (first.bonus_dice, first.penalty_dice) == (1, 0)
    assert fourth.penalty_dice == 2
    assert fourth.required_outcome == RollOutcome.HARD_SUCCESS


def test_automatic_hit_count_and_impaling_depend_on_required_difficulty() -> None:
    regular = resolve_automatic_fire_hit_profile(
        volley_bullets=5,
        roll_outcome=RollOutcome.SUCCESS,
        required_outcome=RollOutcome.SUCCESS,
    )
    extreme = resolve_automatic_fire_hit_profile(
        volley_bullets=5,
        roll_outcome=RollOutcome.EXTREME_SUCCESS,
        required_outcome=RollOutcome.SUCCESS,
    )
    required_extreme = resolve_automatic_fire_hit_profile(
        volley_bullets=5,
        roll_outcome=RollOutcome.EXTREME_SUCCESS,
        required_outcome=RollOutcome.EXTREME_SUCCESS,
    )

    assert (regular.bullets_hit, regular.impaling_bullets) == (2, 0)
    assert (extreme.bullets_hit, extreme.impaling_bullets) == (5, 2)
    assert (required_extreme.bullets_hit, required_extreme.impaling_bullets) == (5, 0)


def test_ak_full_auto_requires_current_submachine_gun_skill_before_mutation(
    client: TestClient,
) -> None:
    weapon = _automatic_investigator_weapon(
        name="AK-47 测试步枪",
        skill_name="射击（步枪/霰弹枪）",
    )
    session_id, version = _start_session(
        client,
        distance_feet=60,
        weapon_payload=weapon,
    )
    service = client.app.state.session_service
    before = _get_snapshot(client, session_id)
    player_page = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    assert "全自动（对应技能待复核）" in player_page.text
    assert "全自动射击当前不可执行" in player_page.text
    assert 'name="firing_mode" value="full_auto"' not in player_page.text

    with pytest.raises(ValueError, match="射击（冲锋枪）"):
        service.perform_investigator_npc_automatic_fire(
            session_id,
            InvestigatorNpcAutomaticFireAttackRequest(
                actor_id="investigator-1",
                target_npc_id=TARGET_NPC_ID,
                weapon_id=INVESTIGATOR_WEAPON_ID,
                firing_mode=FirearmFiringMode.FULL_AUTO,
                rounds_to_fire=7,
                expected_state_version=version,
            ),
        )
    assert _get_snapshot(client, session_id) == before

    version = _set_character_skill(
        client,
        session_id,
        actor_id="investigator-1",
        skill_name="射击（冲锋枪）",
        skill_value=47,
    )
    enabled_page = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    assert "全自动（射击（冲锋枪） 47）" in enabled_page.text
    assert 'name="firing_mode" value="full_auto"' in enabled_page.text
    _use_investigator_rolls(client, 80, 80)
    response = service.perform_investigator_npc_automatic_fire(
        session_id,
        InvestigatorNpcAutomaticFireAttackRequest(
            actor_id="investigator-1",
            target_npc_id=TARGET_NPC_ID,
            weapon_id=INVESTIGATOR_WEAPON_ID,
            firing_mode=FirearmFiringMode.FULL_AUTO,
            rounds_to_fire=7,
            expected_state_version=version,
        ),
    )

    assert response.skill_name == "射击（冲锋枪）"
    assert response.skill_value == 47
    assert response.volley_capacity == 4
    assert [item.bullets_fired for item in response.volley_results] == [4, 3]


def test_investigator_full_auto_resolves_volleys_ammo_and_per_bullet_armor(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    weapon = _automatic_investigator_weapon()
    session_id, version = _start_session(
        client,
        distance_feet=60,
        weapon_payload=weapon,
    )
    service = client.app.state.session_service
    snapshot = _get_snapshot(client, session_id)
    snapshot["canonical_state"]["npc_runtime"][TARGET_NPC_ID]["current_hit_points"] = 30
    snapshot["canonical_state"]["npc_runtime"][TARGET_NPC_ID]["max_hit_points"] = 30
    snapshot["scenario"]["npcs"][0]["combat_profile"]["armor_value"] = 1
    snapshot["state_version"] = version + 1
    service.repository.save(
        service.repository.get(session_id).model_validate(snapshot),
        reason="test_automatic_fire_armor_fixture",
        expected_version=version,
    )
    version += 1
    _use_investigator_rolls(client, 50, 30)
    monkeypatch.setattr(
        session_service_module,
        "roll_damage_expression",
        lambda expression, *, db_expression=None, seed=None: 3,
    )

    response = service.perform_investigator_npc_automatic_fire(
        session_id,
        InvestigatorNpcAutomaticFireAttackRequest(
            actor_id="investigator-1",
            target_npc_id=TARGET_NPC_ID,
            weapon_id=INVESTIGATOR_WEAPON_ID,
            firing_mode=FirearmFiringMode.FULL_AUTO,
            rounds_to_fire=12,
            expected_state_version=version,
        ),
    )

    assert response.volley_capacity == 7
    assert [item.bullets_fired for item in response.volley_results] == [7, 5]
    assert [item.penalty_dice for item in response.volley_results] == [0, 1]
    assert response.hit_count == 5
    assert response.final_damage == 10
    assert response.rounds_fired == 12
    assert response.ammo_remaining == 18
    after = _get_snapshot(client, session_id)
    event = after["timeline"][-1]
    assert event["structured_payload"]["firing_mode"] == "full_auto"
    assert "current_hit_points" not in str(event)
    assert after["combat_context"]["current_turn_action_recorded"] is True


def test_investigator_short_burst_extreme_hits_all_and_half_impales(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    weapon = _automatic_investigator_weapon(
        rate="1or3连射",
        name="M4 测试步枪",
        skill_name="射击（步枪/霰弹枪）",
    )
    session_id, version = _start_session(
        client,
        distance_feet=60,
        weapon_payload=weapon,
    )
    _use_investigator_rolls(client, 5)
    monkeypatch.setattr(
        session_service_module,
        "roll_damage_expression",
        lambda expression, *, db_expression=None, seed=None: 2,
    )

    response = client.app.state.session_service.perform_investigator_npc_automatic_fire(
        session_id,
        InvestigatorNpcAutomaticFireAttackRequest(
            actor_id="investigator-1",
            target_npc_id=TARGET_NPC_ID,
            weapon_id=INVESTIGATOR_WEAPON_ID,
            firing_mode=FirearmFiringMode.BURST,
            rounds_to_fire=3,
            expected_state_version=version,
        ),
    )

    assert response.hit_count == 3
    assert response.impaling_hit_count == 1
    assert response.volley_results[0].bullets_hit == 3
    assert response.ammo_remaining == 27


def test_investigator_unsupported_mode_and_ammo_overflow_fail_without_mutation(
    client: TestClient,
) -> None:
    weapon = _automatic_investigator_weapon()
    session_id, version = _start_session(
        client,
        distance_feet=60,
        weapon_payload=weapon,
    )
    before = _get_snapshot(client, session_id)

    with pytest.raises(ValueError, match="不支持"):
        client.app.state.session_service.perform_investigator_npc_automatic_fire(
            session_id,
            InvestigatorNpcAutomaticFireAttackRequest(
                actor_id="investigator-1",
                target_npc_id=TARGET_NPC_ID,
                weapon_id=INVESTIGATOR_WEAPON_ID,
                firing_mode=FirearmFiringMode.BURST,
                rounds_to_fire=3,
                expected_state_version=version,
            ),
        )
    assert _get_snapshot(client, session_id) == before

    with pytest.raises(ConflictError, match="足够弹药"):
        client.app.state.session_service.perform_investigator_npc_automatic_fire(
            session_id,
            InvestigatorNpcAutomaticFireAttackRequest(
                actor_id="investigator-1",
                target_npc_id=TARGET_NPC_ID,
                weapon_id=INVESTIGATOR_WEAPON_ID,
                firing_mode=FirearmFiringMode.FULL_AUTO,
                rounds_to_fire=31,
                expected_state_version=version,
            ),
        )
    assert _get_snapshot(client, session_id) == before


def test_npc_rifle_full_auto_requires_reviewed_smg_skill_before_declaration(
    client: TestClient,
) -> None:
    unreviewed_firearm = {
        **_automatic_npc_firearm(),
        "name": "AK-47 测试步枪",
        "skill_name": "射击（步枪/霰弹枪）",
        "skill_value": 55,
    }
    session_id = _start_active_session(
        client,
        scenario=_npc_scenario(firearm_profile=unreviewed_firearm),
    )
    version = _reveal_and_start_combat(client, session_id, distance_feet=40)
    keeper_page = client.get(f"/app/sessions/{session_id}/keeper")
    assert "全自动射击当前不可声明" in keeper_page.text
    assert "还需复核射击（冲锋枪）技能值" in keeper_page.text
    before = _get_snapshot(client, session_id)

    with pytest.raises(ValueError, match="还需复核射击（冲锋枪）"):
        client.app.state.session_service.declare_keeper_npc_attack(
            session_id,
            KeeperNpcAttackDeclarationRequest(
                operator_id=KEEPER_ID,
                npc_id=SHOOTER_NPC_ID,
                target_actor_id="investigator-1",
                attack_mode=NpcAttackMode.FIREARM,
                firing_mode=FirearmFiringMode.FULL_AUTO,
                automatic_rounds=8,
                expected_state_version=version,
                declaration_confirmed=True,
            ),
        )
    assert _get_snapshot(client, session_id) == before

    reviewed_firearm = {
        **unreviewed_firearm,
        "full_auto_skill_name": "射击（冲锋枪）",
        "full_auto_skill_value": 40,
    }
    reviewed_session_id = _start_active_session(
        client,
        scenario=_npc_scenario(firearm_profile=reviewed_firearm),
    )
    reviewed_version = _reveal_and_start_combat(
        client,
        reviewed_session_id,
        distance_feet=40,
    )
    reviewed_page = client.get(f"/app/sessions/{reviewed_session_id}/keeper")
    assert "全自动 · 射击（冲锋枪） 40 · 每阵最多 4 发" in reviewed_page.text
    declared = client.app.state.session_service.declare_keeper_npc_attack(
        reviewed_session_id,
        KeeperNpcAttackDeclarationRequest(
            operator_id=KEEPER_ID,
            npc_id=SHOOTER_NPC_ID,
            target_actor_id="investigator-1",
            attack_mode=NpcAttackMode.FIREARM,
            firing_mode=FirearmFiringMode.FULL_AUTO,
            automatic_rounds=8,
            expected_state_version=reviewed_version,
            declaration_confirmed=True,
        ),
    )
    assert declared.pending_attack.firing_mode == FirearmFiringMode.FULL_AUTO
    assert declared.pending_attack.automatic_rounds == 8
    target_page = client.get(
        f"/app/sessions/{reviewed_session_id}/investigator/investigator-1"
    )
    assert "射击（冲锋枪） 40" not in target_page.text
    assert "射击（步枪/霰弹枪） 55" not in target_page.text
    _use_npc_rolls(client, 45, 45)
    response = client.app.state.session_service.resolve_investigator_npc_automatic_fire_response(
        reviewed_session_id,
        InvestigatorNpcAutomaticFireResponseRequest(
            actor_id="investigator-1",
            response_mode=FirearmDefenseChoice.DO_NOT_DIVE,
            expected_state_version=declared.state_version,
        ),
    )
    assert response.volley_capacity == 4
    assert response.hit_count == 0
    public_event = _get_snapshot(client, reviewed_session_id)["timeline"][-1]
    assert "skill_value" not in str(public_event)
    assert "射击（冲锋枪） 40" not in str(public_event)
    assert "射击（步枪/霰弹枪） 55" not in str(public_event)


def test_npc_full_auto_waits_for_target_and_resolves_public_safe(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id = _start_active_session(
        client,
        scenario=_npc_scenario(firearm_profile=_automatic_npc_firearm()),
    )
    version = _reveal_and_start_combat(client, session_id, distance_feet=40)
    declared = client.app.state.session_service.declare_keeper_npc_attack(
        session_id,
        KeeperNpcAttackDeclarationRequest(
            operator_id=KEEPER_ID,
            npc_id=SHOOTER_NPC_ID,
            target_actor_id="investigator-1",
            attack_mode=NpcAttackMode.FIREARM,
            firing_mode=FirearmFiringMode.FULL_AUTO,
            automatic_rounds=8,
            expected_state_version=version,
            declaration_confirmed=True,
        ),
    )
    target_page = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    peer_page = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-2"
    )
    assert "8 发全自动射击" in target_page.text
    assert "/npc-automatic-fire-response" in target_page.text
    assert "射击（冲锋枪） 40" not in target_page.text
    assert NPC_SECRET not in target_page.text
    assert "其他角色不能代答" in peer_page.text
    assert "/npc-automatic-fire-response" not in peer_page.text

    _use_npc_rolls(client, 30, 30)
    monkeypatch.setattr(
        session_service_module,
        "roll_damage_expression",
        lambda expression, *, db_expression=None, seed=None: 1,
    )
    response = client.app.state.session_service.resolve_investigator_npc_automatic_fire_response(
        session_id,
        InvestigatorNpcAutomaticFireResponseRequest(
            actor_id="investigator-1",
            response_mode=FirearmDefenseChoice.DO_NOT_DIVE,
            expected_state_version=declared.state_version,
        ),
    )

    assert response.rounds_requested == 8
    assert response.rounds_fired == 8
    assert response.volley_capacity == 4
    assert [item.penalty_dice for item in response.volley_results] == [0, 1]
    assert response.hit_count == 4
    assert response.final_damage == 4
    assert response.hp_before is not None
    assert response.hp_after == response.hp_before - 4
    after = _get_snapshot(client, session_id)
    assert after["combat_context"].get("pending_npc_attack") is None
    assert after["combat_context"]["current_turn_action_recorded"] is True
    public_event = after["timeline"][-1]
    assert "skill_value" not in str(public_event)
    assert "firearm_loaded_ammo" not in str(public_event)
    assert NPC_SECRET not in str(public_event)


def test_npc_full_auto_cover_and_malfunction_apply_to_volleys_once(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    firearm = {**_automatic_npc_firearm(), "malfunction_threshold": 96}
    session_id = _start_active_session(
        client,
        scenario=_npc_scenario(firearm_profile=firearm),
    )
    version = _reveal_and_start_combat(client, session_id, distance_feet=40)
    declared = client.app.state.session_service.declare_keeper_npc_attack(
        session_id,
        KeeperNpcAttackDeclarationRequest(
            operator_id=KEEPER_ID,
            npc_id=SHOOTER_NPC_ID,
            target_actor_id="investigator-1",
            attack_mode=NpcAttackMode.FIREARM,
            firing_mode=FirearmFiringMode.FULL_AUTO,
            automatic_rounds=12,
            expected_state_version=version,
            declaration_confirmed=True,
        ),
    )
    calls = _use_npc_rolls(client, 20, 30, 96)
    monkeypatch.setattr(
        session_service_module,
        "roll_damage_expression",
        lambda expression, *, db_expression=None, seed=None: 1,
    )

    response = client.app.state.session_service.resolve_investigator_npc_automatic_fire_response(
        session_id,
        InvestigatorNpcAutomaticFireResponseRequest(
            actor_id="investigator-1",
            response_mode=FirearmDefenseChoice.DIVE_FOR_COVER,
            expected_state_version=declared.state_version,
        ),
    )

    assert response.dive_for_cover_succeeded is True
    assert response.next_action_forfeited is True
    assert response.malfunctioned is True
    assert response.rounds_fired == 8
    assert [item.penalty_dice for item in response.volley_results] == [1, 2]
    assert calls[1]["penalty_dice"] == 1
    assert calls[2]["penalty_dice"] == 2
    snapshot = _get_snapshot(client, session_id)
    runtime = snapshot["canonical_state"]["npc_runtime"][SHOOTER_NPC_ID]
    assert runtime["firearm_loaded_ammo"] == 12
    assert runtime["firearm_malfunctioned"] is True


def test_npc_automatic_volley_applies_character_armor_per_bullet_then_major_wound(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id = _start_active_session(
        client,
        scenario=_npc_scenario(firearm_profile=_automatic_npc_firearm()),
    )
    _set_character_armor(
        client,
        session_id,
        actor_id="investigator-1",
        armor_value=1,
    )
    version = _reveal_and_start_combat(client, session_id, distance_feet=40)
    declared = client.app.state.session_service.declare_keeper_npc_attack(
        session_id,
        KeeperNpcAttackDeclarationRequest(
            operator_id=KEEPER_ID,
            npc_id=SHOOTER_NPC_ID,
            target_actor_id="investigator-1",
            attack_mode=NpcAttackMode.FIREARM,
            firing_mode=FirearmFiringMode.FULL_AUTO,
            automatic_rounds=4,
            expected_state_version=version,
            declaration_confirmed=True,
        ),
    )
    _use_npc_rolls(client, 30)
    monkeypatch.setattr(
        session_service_module,
        "roll_damage_expression",
        lambda expression, *, db_expression=None, seed=None: 4,
    )

    response = client.app.state.session_service.resolve_investigator_npc_automatic_fire_response(
        session_id,
        InvestigatorNpcAutomaticFireResponseRequest(
            actor_id="investigator-1",
            response_mode=FirearmDefenseChoice.DO_NOT_DIVE,
            expected_state_version=declared.state_version,
        ),
    )

    assert response.hit_count == 2
    assert response.armor_value == 1
    assert response.final_damage == 6
    assert response.hp_before == 11
    assert response.hp_after == 5
    assert response.kp_follow_up_required is True
    state = _get_snapshot(client, session_id)["character_states"]["investigator-1"]
    assert state["heavy_wound_active"] is True


def test_automatic_fire_web_forms_use_fixed_card_and_scenario_fields(
    client: TestClient,
) -> None:
    session_id, _version = _start_session(
        client,
        distance_feet=60,
        weapon_payload=_automatic_investigator_weapon(),
    )
    player_page = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )

    assert player_page.status_code == 200
    assert "全自动" in player_page.text
    assert "每阵最多 7 发" in player_page.text
    assert "/npc-automatic-fire" in player_page.text
    assert 'name="rounds_to_fire"' in player_page.text
    assert 'name="rounds_to_fire" min="3"' in player_page.text
    assert 'max="30"' in player_page.text
    assert 'name="skill_value"' not in player_page.text
    assert 'name="damage_expression"' not in player_page.text
    assert "多目标扫射只在 Keeper 已为该射手确认目标间距" in player_page.text
    assert "不接受玩家自报规则事实" in player_page.text
    creation_page = client.get("/app/investigators/new")
    assert creation_page.status_code == 200
    assert "固定 2–3 发短点射以及“全自动”齐射" in creation_page.text
    assert "自动武器模式尚未实现" not in creation_page.text


def test_investigator_automatic_fire_web_round_trip_ignores_forged_rules_fields(
    client: TestClient,
) -> None:
    session_id, version = _start_session(
        client,
        distance_feet=60,
        weapon_payload=_automatic_investigator_weapon(),
    )
    _use_investigator_rolls(client, 80, 80)

    resolved = client.post(
        f"/app/sessions/{session_id}/investigator/investigator-1/npc-automatic-fire",
        data={
            "target_npc_id": TARGET_NPC_ID,
            "weapon_id": INVESTIGATOR_WEAPON_ID,
            "firing_mode": "full_auto",
            "rounds_to_fire": "12",
            "expected_state_version": str(version),
            "skill_value": "99",
            "damage_expression": "99d99",
            "loaded_ammo": "500",
            "volley_capacity": "99",
        },
    )

    assert resolved.status_code == 200, resolved.text
    assert "本回合自动射击已结算" in resolved.text
    assert "人物卡技能 射击（冲锋枪） 70" in resolved.text
    assert "声明 12 发 · 实际 12 发" in resolved.text
    assert "弹仓剩余：18" in resolved.text
    assert "99d99" not in resolved.text
    assert "人物卡技能 射击（冲锋枪） 99" not in resolved.text
    snapshot = _get_snapshot(client, session_id)
    assert snapshot["combat_context"]["current_turn_action_recorded"] is True
    assert snapshot["timeline"][-1]["structured_payload"]["volley_capacity"] == 7


def test_npc_automatic_fire_web_round_trip_keeps_keeper_fields_private(
    client: TestClient,
) -> None:
    session_id = _start_active_session(
        client,
        scenario=_npc_scenario(firearm_profile=_automatic_npc_firearm()),
    )
    version = _reveal_and_start_combat(client, session_id, distance_feet=40)

    declared = client.post(
        f"/app/sessions/{session_id}/keeper/combat/npc-attack/declare",
        data={
            "operator_id": KEEPER_ID,
            "npc_id": SHOOTER_NPC_ID,
            "target_actor_id": "investigator-1",
            "attack_mode": "firearm",
            "shot_count": "1",
            "firing_mode": "full_auto",
            "automatic_rounds": "8",
            "expected_state_version": str(version),
            "declaration_confirmed": "true",
            "skill_value": "99",
            "damage_expression": "99d99",
            "firearm_loaded_ammo": "500",
        },
    )

    assert declared.status_code == 200, declared.text
    assert "8 发全自动射击" in declared.text
    _use_npc_rolls(client, 80, 80)
    current_version = _get_snapshot(client, session_id)["state_version"]
    resolved = client.post(
        f"/app/sessions/{session_id}/investigator/investigator-1/npc-automatic-fire-response",
        data={
            "response_mode": "do_not_dive",
            "expected_state_version": str(current_version),
            "skill_value": "99",
            "damage_expression": "99d99",
            "automatic_rounds": "1",
            "firearm_loaded_ammo": "500",
        },
    )

    assert resolved.status_code == 200, resolved.text
    assert "本回合 NPC 自动射击已结算" in resolved.text
    assert "声明 8 发 · 实际 8 发" in resolved.text
    assert "NPC 的精确技能值、弹药余量与 Keeper-only 资料不会在这里显示" in resolved.text
    assert "射击（冲锋枪） 40" not in resolved.text
    assert "99d99" not in resolved.text
    assert NPC_SECRET not in resolved.text
    snapshot = _get_snapshot(client, session_id)
    assert snapshot["canonical_state"]["npc_runtime"][SHOOTER_NPC_ID][
        "firearm_loaded_ammo"
    ] == 12
