from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import coc_runner.application.session_service as session_service_module
from coc_runner.domain.combat import (
    COC7_FIGHTING_MANEUVER_RULE_REFERENCE,
    COC7_FIGHTING_MANEUVER_SHEET_REFERENCE,
    FightingManeuverEffect,
    FightingManeuverResolution,
)
from coc_runner.domain.dice import AttackDefenseMode
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import (
    AdvanceCombatTurnRequest,
    InvestigatorNpcDefenseRequest,
    InvestigatorNpcFightingManeuverDefenseRequest,
    InvestigatorNpcFightingManeuverRequest,
    InvestigatorNpcMeleeAttackRequest,
    KeeperInvestigatorFightingManeuverEffectClearRequest,
    KeeperNpcAttackDeclarationRequest,
    KeeperNpcFightingManeuverDeclarationRequest,
    KeeperNpcFightingManeuverDefenseRequest,
    KeeperNpcMeleeDefenseRequest,
    KeeperNpcStateRequest,
    StartCombatContextRequest,
)
from tests.helpers import make_participant
from tests.test_keeper_supervised_melee_weapons import (
    NPC_ID,
    NPC_SECRET,
    _scenario,
    _use_rolls,
)
from tests.test_session_import import KEEPER_ID, _get_snapshot


MELEE_WEAPON_ID = "npc-maneuver-test-knife"


def _start_npc_turn_session(
    client: TestClient,
    *,
    npc_strength: int = 55,
    npc_size: int = 70,
    investigator_strength: int = 50,
    investigator_size: int = 60,
    include_second_participant: bool = False,
) -> tuple[str, int]:
    participant = make_participant("investigator-1", "林舟")
    participant["character"]["attributes"]["strength"] = investigator_strength
    participant["character"]["attributes"]["size"] = investigator_size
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
            "source_anchor": "test-fixture:npc-maneuver-counterattack",
        }
    ]
    participants = [participant]
    if include_second_participant:
        other = make_participant("investigator-2", "顾岚")
        other["character"]["skills"]["格斗（斗殴）"] = 55
        participants.append(other)

    scenario = _scenario()
    combat_profile = scenario["npcs"][0]["combat_profile"]
    combat_profile["strength"] = npc_strength
    combat_profile["size"] = npc_size
    started = client.post(
        "/sessions/start",
        json={
            "keeper_name": "NPC 战技 Keeper",
            "keeper_id": KEEPER_ID,
            "scenario": scenario,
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
            public_note="看守压低重心，试图控制调查员。",
            update_confirmed=True,
        ),
    )
    combat = client.app.state.session_service.start_combat_context(
        session_id,
        StartCombatContextRequest(
            operator_id=KEEPER_ID,
            npc_actor_ids=[NPC_ID],
            starting_actor_id=NPC_ID,
            expected_state_version=revealed.state_version,
        ),
    )
    return session_id, combat.state_version


def _declare_npc_maneuver(
    client: TestClient,
    session_id: str,
    version: int,
    *,
    effect: FightingManeuverEffect = FightingManeuverEffect.RESTRAIN,
    subject_label: str | None = None,
):
    return client.app.state.session_service.declare_keeper_npc_fighting_maneuver(
        session_id,
        KeeperNpcFightingManeuverDeclarationRequest(
            operator_id=KEEPER_ID,
            npc_id=NPC_ID,
            target_actor_id="investigator-1",
            effect=effect,
            subject_label=subject_label,
            expected_state_version=version,
            declaration_confirmed=True,
        ),
    )


def _resolve_npc_maneuver(
    client: TestClient,
    session_id: str,
    version: int,
    *,
    defense_mode: AttackDefenseMode = AttackDefenseMode.DODGE,
    counterattack_weapon_id: str | None = None,
):
    return (
        client.app.state.session_service.resolve_investigator_npc_fighting_maneuver_defense(
            session_id,
            InvestigatorNpcFightingManeuverDefenseRequest(
                actor_id="investigator-1",
                defense_mode=defense_mode,
                counterattack_weapon_id=counterattack_weapon_id,
                expected_state_version=version,
            ),
        )
    )


@pytest.mark.parametrize(
    (
        "npc_strength",
        "npc_size",
        "investigator_strength",
        "investigator_size",
        "expected_penalty",
    ),
    [
        (55, 70, 50, 60, 0),
        (55, 70, 82, 83, 1),
        (45, 50, 82, 83, 2),
    ],
)
def test_npc_maneuver_build_gap_applies_zero_one_or_two_penalty_dice(
    client: TestClient,
    npc_strength: int,
    npc_size: int,
    investigator_strength: int,
    investigator_size: int,
    expected_penalty: int,
) -> None:
    session_id, version = _start_npc_turn_session(
        client,
        npc_strength=npc_strength,
        npc_size=npc_size,
        investigator_strength=investigator_strength,
        investigator_size=investigator_size,
    )
    declared = _declare_npc_maneuver(client, session_id, version)

    assert declared.pending_maneuver.penalty_dice == expected_penalty
    assert "npc_build" not in declared.pending_maneuver.model_dump(mode="json")
    assert "target_build" not in declared.pending_maneuver.model_dump(mode="json")
    assert "attack_target_value" not in declared.pending_maneuver.model_dump(
        mode="json"
    )
    _use_rolls(client, 20, 80)
    resolved = _resolve_npc_maneuver(
        client,
        session_id,
        declared.state_version,
    )
    assert resolved.roll.penalty_dice == expected_penalty
    assert resolved.build_penalty_dice == expected_penalty
    assert resolved.maneuver_resolution == FightingManeuverResolution.MANEUVER_SUCCESS
    assert "PDF p88-89" in COC7_FIGHTING_MANEUVER_RULE_REFERENCE
    assert "人物卡!AM55:AP55" in COC7_FIGHTING_MANEUVER_SHEET_REFERENCE


def test_npc_build_gap_three_rejects_before_dice_or_mutation(
    client: TestClient,
) -> None:
    session_id, version = _start_npc_turn_session(
        client,
        npc_strength=30,
        npc_size=40,
        investigator_strength=82,
        investigator_size=83,
    )
    before = _get_snapshot(client, session_id)

    with pytest.raises(ValueError, match="高出 3"):
        _declare_npc_maneuver(client, session_id, version)

    assert _get_snapshot(client, session_id) == before


@pytest.mark.parametrize(
    ("effect", "subject_label"),
    [
        (FightingManeuverEffect.RESTRAIN, None),
        (FightingManeuverEffect.DISARM, "手枪"),
        (FightingManeuverEffect.KNOCK_DOWN, None),
        (FightingManeuverEffect.CREATE_DISADVANTAGE, None),
    ],
)
def test_npc_maneuver_success_applies_each_public_structured_effect(
    client: TestClient,
    effect: FightingManeuverEffect,
    subject_label: str | None,
) -> None:
    session_id, version = _start_npc_turn_session(client)
    declared = _declare_npc_maneuver(
        client,
        session_id,
        version,
        effect=effect,
        subject_label=subject_label,
    )
    _use_rolls(client, 20, 80)
    resolved = _resolve_npc_maneuver(client, session_id, declared.state_version)

    assert resolved.effect_applied is True
    assert resolved.applied_effect is not None
    assert resolved.applied_effect.effect == effect
    assert resolved.applied_effect.subject_label == subject_label
    after = _get_snapshot(client, session_id)
    effects = after["character_states"]["investigator-1"][
        "fighting_maneuver_effects"
    ]
    assert [item["effect"] for item in effects] == [effect.value]
    public_payload = after["timeline"][-1]["structured_payload"]
    assert public_payload["effect"] == effect.value
    assert "attack_target_value" not in public_payload
    assert "npc_build" not in public_payload
    assert "target_build" not in public_payload
    assert "target" not in public_payload["roll"]
    assert "target" not in public_payload["defender_roll"]


def test_only_target_can_respond_and_pending_blocks_combat_progress(
    client: TestClient,
) -> None:
    session_id, version = _start_npc_turn_session(
        client,
        include_second_participant=True,
    )
    declared = _declare_npc_maneuver(
        client,
        session_id,
        version,
        effect=FightingManeuverEffect.DISARM,
        subject_label="手杖",
    )
    before = _get_snapshot(client, session_id)
    service = client.app.state.session_service

    with pytest.raises(PermissionError, match="目标调查员"):
        service.resolve_investigator_npc_fighting_maneuver_defense(
            session_id,
            InvestigatorNpcFightingManeuverDefenseRequest(
                actor_id="investigator-2",
                defense_mode=AttackDefenseMode.DODGE,
                expected_state_version=declared.state_version,
            ),
        )
    with pytest.raises((ValueError, ConflictError), match="NPC 战技"):
        service.advance_combat_turn(
            session_id,
            AdvanceCombatTurnRequest(
                operator_id=KEEPER_ID,
                expected_state_version=declared.state_version,
            ),
        )
    assert _get_snapshot(client, session_id) == before

    peer_view = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "investigator", "viewer_id": "investigator-2"},
    ).json()
    declaration_event = next(
        event
        for event in reversed(peer_view["visible_events"])
        if (event.get("structured_payload") or {}).get("control_type")
        == "keeper_npc_fighting_maneuver_declaration"
    )
    safe_payload = declaration_event["structured_payload"]
    assert "attack_target_value" not in safe_payload
    assert "npc_build" not in safe_payload
    assert "target_build" not in safe_payload
    assert NPC_SECRET not in str(peer_view)


def test_investigator_counterattack_uses_card_weapon_and_ordinary_damage(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id, version = _start_npc_turn_session(client)
    declared = _declare_npc_maneuver(client, session_id, version)
    _use_rolls(client, 80, 1)
    monkeypatch.setattr(
        session_service_module,
        "maximum_damage_expression",
        lambda *_args, **_kwargs: pytest.fail(
            "counterattack must not use active-turn extreme damage"
        ),
    )
    monkeypatch.setattr(
        session_service_module,
        "roll_damage_expression",
        lambda _expression, *, db_expression=None, seed=None: 4,
    )

    resolved = _resolve_npc_maneuver(
        client,
        session_id,
        declared.state_version,
        defense_mode=AttackDefenseMode.COUNTERATTACK,
        counterattack_weapon_id=MELEE_WEAPON_ID,
    )

    assert (
        resolved.maneuver_resolution
        == FightingManeuverResolution.COUNTERATTACK_SUCCESS
    )
    assert resolved.counterattack_weapon_id == MELEE_WEAPON_ID
    assert resolved.counterattack_weapon_name == "中型刀具"
    assert resolved.effect_applied is False
    assert resolved.final_damage == 3
    assert resolved.target_defeated is False


def test_investigator_disadvantage_survives_dodge_then_melee_consumes_once(
    client: TestClient,
) -> None:
    session_id, version = _start_npc_turn_session(client)
    service = client.app.state.session_service
    declared = _declare_npc_maneuver(
        client,
        session_id,
        version,
        effect=FightingManeuverEffect.CREATE_DISADVANTAGE,
    )
    _use_rolls(client, 20, 80)
    applied = _resolve_npc_maneuver(client, session_id, declared.state_version)

    investigator_turn = service.advance_combat_turn(
        session_id,
        AdvanceCombatTurnRequest(
            operator_id=KEEPER_ID,
            expected_state_version=applied.state_version,
        ),
    )
    next_npc_turn = service.advance_combat_turn(
        session_id,
        AdvanceCombatTurnRequest(
            operator_id=KEEPER_ID,
            expected_state_version=investigator_turn.state_version,
        ),
    )
    attack = service.declare_keeper_npc_attack(
        session_id,
        KeeperNpcAttackDeclarationRequest(
            operator_id=KEEPER_ID,
            npc_id=NPC_ID,
            target_actor_id="investigator-1",
            expected_state_version=next_npc_turn.state_version,
            declaration_confirmed=True,
        ),
    )
    _use_rolls(client, 50, 20)
    dodged = service.resolve_investigator_npc_defense(
        session_id,
        InvestigatorNpcDefenseRequest(
            actor_id="investigator-1",
            defense_mode=AttackDefenseMode.DODGE,
            expected_state_version=attack.state_version,
        ),
    )
    assert dodged.defender_roll.penalty_dice == 0
    after_dodge = _get_snapshot(client, session_id)
    assert after_dodge["character_states"]["investigator-1"][
        "fighting_maneuver_effects"
    ][0]["effect"] == "create_disadvantage"

    next_investigator_turn = service.advance_combat_turn(
        session_id,
        AdvanceCombatTurnRequest(
            operator_id=KEEPER_ID,
            expected_state_version=dodged.state_version,
        ),
    )
    melee = service.declare_investigator_npc_melee_attack(
        session_id,
        InvestigatorNpcMeleeAttackRequest(
            actor_id="investigator-1",
            target_npc_id=NPC_ID,
            expected_state_version=next_investigator_turn.state_version,
        ),
    )
    _use_rolls(client, 50, 80)
    resolved = service.resolve_keeper_npc_melee_defense(
        session_id,
        KeeperNpcMeleeDefenseRequest(
            operator_id=KEEPER_ID,
            npc_id=NPC_ID,
            defense_mode=AttackDefenseMode.DODGE,
            expected_state_version=melee.state_version,
            response_confirmed=True,
        ),
    )
    assert resolved.roll.penalty_dice == 1
    after_melee = _get_snapshot(client, session_id)
    assert after_melee["character_states"]["investigator-1"].get(
        "fighting_maneuver_effects"
    ) in (None, [])
    assert after_melee["timeline"][-1]["structured_payload"][
        "investigator_existing_disadvantage_penalty_used"
    ] == 1


def test_investigator_disadvantage_is_consumed_by_counterattack_not_npc_attack(
    client: TestClient,
) -> None:
    session_id, version = _start_npc_turn_session(client)
    service = client.app.state.session_service
    declared = _declare_npc_maneuver(
        client,
        session_id,
        version,
        effect=FightingManeuverEffect.CREATE_DISADVANTAGE,
    )
    _use_rolls(client, 20, 80)
    applied = _resolve_npc_maneuver(client, session_id, declared.state_version)
    investigator_turn = service.advance_combat_turn(
        session_id,
        AdvanceCombatTurnRequest(
            operator_id=KEEPER_ID,
            expected_state_version=applied.state_version,
        ),
    )
    npc_turn = service.advance_combat_turn(
        session_id,
        AdvanceCombatTurnRequest(
            operator_id=KEEPER_ID,
            expected_state_version=investigator_turn.state_version,
        ),
    )
    attack = service.declare_keeper_npc_attack(
        session_id,
        KeeperNpcAttackDeclarationRequest(
            operator_id=KEEPER_ID,
            npc_id=NPC_ID,
            target_actor_id="investigator-1",
            expected_state_version=npc_turn.state_version,
            declaration_confirmed=True,
        ),
    )
    _use_rolls(client, 80, 20)
    counterattacked = service.resolve_investigator_npc_defense(
        session_id,
        InvestigatorNpcDefenseRequest(
            actor_id="investigator-1",
            defense_mode=AttackDefenseMode.COUNTERATTACK,
            counterattack_weapon_id=MELEE_WEAPON_ID,
            expected_state_version=attack.state_version,
        ),
    )

    assert counterattacked.roll.penalty_dice == 0
    assert counterattacked.defender_roll.penalty_dice == 1
    after = _get_snapshot(client, session_id)
    assert after["character_states"]["investigator-1"].get(
        "fighting_maneuver_effects"
    ) in (None, [])
    assert after["timeline"][-1]["structured_payload"][
        "investigator_existing_disadvantage_penalty_used"
    ] == 1


def test_disadvantage_combines_with_investigator_build_penalty_and_caps_at_two(
    client: TestClient,
) -> None:
    session_id, version = _start_npc_turn_session(client)
    service = client.app.state.session_service
    declared = _declare_npc_maneuver(
        client,
        session_id,
        version,
        effect=FightingManeuverEffect.CREATE_DISADVANTAGE,
    )
    _use_rolls(client, 20, 80)
    applied = _resolve_npc_maneuver(client, session_id, declared.state_version)
    investigator_turn = service.advance_combat_turn(
        session_id,
        AdvanceCombatTurnRequest(
            operator_id=KEEPER_ID,
            expected_state_version=applied.state_version,
        ),
    )
    investigator_maneuver = service.declare_investigator_npc_fighting_maneuver(
        session_id,
        InvestigatorNpcFightingManeuverRequest(
            actor_id="investigator-1",
            target_npc_id=NPC_ID,
            effect=FightingManeuverEffect.KNOCK_DOWN,
            expected_state_version=investigator_turn.state_version,
        ),
    )
    assert investigator_maneuver.pending_maneuver.penalty_dice == 1
    _use_rolls(client, 20, 80)
    resolved = service.resolve_keeper_npc_fighting_maneuver_defense(
        session_id,
        KeeperNpcFightingManeuverDefenseRequest(
            operator_id=KEEPER_ID,
            npc_id=NPC_ID,
            defense_mode=AttackDefenseMode.DODGE,
            expected_state_version=investigator_maneuver.state_version,
            response_confirmed=True,
        ),
    )
    assert resolved.attack_penalty_dice == 2
    assert resolved.roll.penalty_dice == 2
    after = _get_snapshot(client, session_id)
    assert after["character_states"]["investigator-1"].get(
        "fighting_maneuver_effects"
    ) in (None, [])


def test_keeper_must_explicitly_clear_persistent_investigator_effect(
    client: TestClient,
) -> None:
    session_id, version = _start_npc_turn_session(client)
    service = client.app.state.session_service
    declared = _declare_npc_maneuver(client, session_id, version)
    _use_rolls(client, 20, 80)
    resolved = _resolve_npc_maneuver(client, session_id, declared.state_version)
    assert resolved.applied_effect is not None
    effect_id = resolved.applied_effect.effect_id
    before = _get_snapshot(client, session_id)

    with pytest.raises(ValueError, match="明确确认"):
        service.clear_keeper_investigator_fighting_maneuver_effect(
            session_id,
            KeeperInvestigatorFightingManeuverEffectClearRequest(
                operator_id=KEEPER_ID,
                actor_id="investigator-1",
                effect_id=effect_id,
                expected_state_version=resolved.state_version,
                removal_confirmed=False,
            ),
        )
    assert _get_snapshot(client, session_id) == before

    cleared = service.clear_keeper_investigator_fighting_maneuver_effect(
        session_id,
        KeeperInvestigatorFightingManeuverEffectClearRequest(
            operator_id=KEEPER_ID,
            actor_id="investigator-1",
            effect_id=effect_id,
            expected_state_version=resolved.state_version,
            removal_confirmed=True,
        ),
    )
    assert cleared.removed_effect.effect == FightingManeuverEffect.RESTRAIN
    assert cleared.character_state.fighting_maneuver_effects == []
    with pytest.raises(ConflictError):
        service.clear_keeper_investigator_fighting_maneuver_effect(
            session_id,
            KeeperInvestigatorFightingManeuverEffectClearRequest(
                operator_id=KEEPER_ID,
                actor_id="investigator-1",
                effect_id=effect_id,
                expected_state_version=resolved.state_version,
                removal_confirmed=True,
            ),
        )


def test_resolution_save_conflict_rolls_back_character_effect_and_combat(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_id, version = _start_npc_turn_session(client)
    declared = _declare_npc_maneuver(client, session_id, version)
    before = _get_snapshot(client, session_id)
    _use_rolls(client, 20, 80)
    service = client.app.state.session_service

    def reject_save(*_args: object, **_kwargs: object) -> None:
        raise ConflictError("simulated optimistic save conflict")

    monkeypatch.setattr(service, "_save_session", reject_save)
    with pytest.raises(ConflictError, match="simulated optimistic save conflict"):
        _resolve_npc_maneuver(client, session_id, declared.state_version)

    assert _get_snapshot(client, session_id) == before


def test_web_flow_separates_keeper_declaration_target_response_and_clear(
    client: TestClient,
) -> None:
    session_id, version = _start_npc_turn_session(
        client,
        include_second_participant=True,
    )
    keeper_page = client.get(f"/app/sessions/{session_id}/keeper")
    assert keeper_page.status_code == 200
    assert "声明 NPC 战技" in keeper_page.text
    assert "/keeper/combat/npc-fighting-maneuver/declare" in keeper_page.text
    assert "体格 1" in keeper_page.text
    assert "警棍 45" in keeper_page.text

    declared = client.post(
        f"/app/sessions/{session_id}/keeper/combat/npc-fighting-maneuver/declare",
        data={
            "operator_id": KEEPER_ID,
            "npc_id": NPC_ID,
            "target_actor_id": "investigator-1",
            "effect": FightingManeuverEffect.RESTRAIN.value,
            "expected_state_version": version,
            "declaration_confirmed": "true",
        },
    )
    assert declared.status_code == 200, declared.text
    assert "NPC 战技已声明" in declared.text
    assert "等待目标调查员本人选择闪避或反击" in declared.text

    target_page = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    assert target_page.status_code == 200
    assert "正在对你发动战技" in target_page.text
    assert "NPC 的精确 STR、SIZ、体格和格斗值" in target_page.text
    assert (
        "/investigator/investigator-1/npc-fighting-maneuver-defense"
        in target_page.text
    )
    assert NPC_SECRET not in target_page.text
    peer_page = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-2"
    )
    assert peer_page.status_code == 200
    assert "其他角色不能查看 NPC 精确资料或代答" in peer_page.text
    assert (
        "/investigator/investigator-2/npc-fighting-maneuver-defense"
        not in peer_page.text
    )

    pending = _get_snapshot(client, session_id)
    wrong_actor = client.post(
        f"/app/sessions/{session_id}/investigator/investigator-2/npc-fighting-maneuver-defense",
        data={
            "defense_mode": AttackDefenseMode.DODGE.value,
            "expected_state_version": pending["state_version"],
        },
    )
    assert wrong_actor.status_code == 403
    assert _get_snapshot(client, session_id) == pending

    _use_rolls(client, 20, 80)
    responded = client.post(
        f"/app/sessions/{session_id}/investigator/investigator-1/npc-fighting-maneuver-defense",
        data={
            "defense_mode": AttackDefenseMode.DODGE.value,
            "expected_state_version": pending["state_version"],
        },
    )
    assert responded.status_code == 200, responded.text
    assert "你已回应 NPC 战技" in responded.text
    assert "结果：NPC 战技成功" in responded.text
    assert "已应用状态：擒抱 / 控制" in responded.text
    assert NPC_SECRET not in responded.text

    target_after = client.get(
        f"/app/sessions/{session_id}/investigator/investigator-1"
    )
    assert "你的战技状态" in target_after.text
    assert "擒抱 / 控制" in target_after.text
    assert "investigator-fighting-maneuver-effect/clear" not in target_after.text
    keeper_after = client.get(f"/app/sessions/{session_id}/keeper")
    assert "调查员当前战技状态" in keeper_after.text
    assert "明确移除这项调查员战技状态" in keeper_after.text
    assert "investigator-fighting-maneuver-effect/clear" in keeper_after.text

    after_response = _get_snapshot(client, session_id)
    effect_id = after_response["character_states"]["investigator-1"][
        "fighting_maneuver_effects"
    ][0]["effect_id"]
    cleared = client.post(
        f"/app/sessions/{session_id}/keeper/combat/investigator-fighting-maneuver-effect/clear",
        data={
            "operator_id": KEEPER_ID,
            "actor_id": "investigator-1",
            "effect_id": effect_id,
            "expected_state_version": after_response["state_version"],
            "removal_confirmed": "true",
        },
    )
    assert cleared.status_code == 200, cleared.text
    assert "调查员战技状态已由 Keeper 移除" in cleared.text
    assert "已移除：擒抱 / 控制" in cleared.text
    assert _get_snapshot(client, session_id)["character_states"][
        "investigator-1"
    ].get("fighting_maneuver_effects") in (None, [])
